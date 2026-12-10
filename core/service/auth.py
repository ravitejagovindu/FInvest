"""The door's sign-in rules: register, log in and out, who is signed in,
passwords and recovery codes, and the owner's reset of a user.

Passwords and recovery codes are kept only as salted scrypt hashes (a fresh
16-byte salt each; the parameters are stored with the hash). A token is a
random 32-byte value given to the caller once; only its SHA-256 is stored.
Sessions do not expire: they end at log out, a password change or reset, or an
owner reset.
"""

import hashlib
import hmac
import re
import secrets

from core.data.accounts import store

from .reads import Invalid, NotFound, Refused, connect

# scrypt parameters for new hashes (stored with each hash, so they can change).
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_LEN = 32
_SALT_BYTES = 16
_TOKEN_BYTES = 32

MIN_PASSWORD = 8
_USERNAME = re.compile(r"[A-Za-z0-9._-]{3,30}")
_DISPLAY_MAX = 60
# Recovery codes and reset passwords: no 0/O, 1/I/L, so they read back safely.
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 12

# Checked when the username is unknown, so a wrong name takes as long as a
# wrong password.
_DUMMY_HASH = None


def _scrypt(secret, salt, n, r, p, length):
    return hashlib.scrypt(
        secret.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=length,
        maxmem=128 * r * n * 2,
    )


def hash_secret(secret):
    """A salted scrypt hash as text: scrypt$n$r$p$salt_hex$hash_hex."""
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = _scrypt(secret, salt, _SCRYPT_N, _SCRYPT_R, _SCRYPT_P, _SCRYPT_LEN)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def check_secret(secret, stored):
    """True when secret matches the stored hash."""
    try:
        kind, n, r, p, salt, digest = stored.split("$")
        if kind != "scrypt":
            return False
        expected = bytes.fromhex(digest)
        found = _scrypt(secret, bytes.fromhex(salt), int(n), int(r), int(p), len(expected))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(found, expected)


def _dummy_check(secret):
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_secret(secrets.token_hex(8))
    check_secret(secret, _DUMMY_HASH)


def token_hash(token):
    """The SHA-256 of a token, as stored."""
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def _new_token():
    return secrets.token_urlsafe(_TOKEN_BYTES)


def _new_code():
    return "".join(secrets.choice(_ALPHABET) for _ in range(_CODE_LENGTH))


def _normal_code(code):
    """A recovery code as typed, without spaces or dashes and in capitals."""
    return re.sub(r"[\s-]", "", str(code)).upper()


def user_dict(row):
    """A user as the door returns it: never a hash."""
    return {
        "user_id": row.user_id,
        "username": row.username,
        "display_name": row.display_name,
        "role": row.role,
        "created": row.created,
    }


def _check_password(password, code="short_password"):
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        raise Invalid(code, f"the password must be at least {MIN_PASSWORD} characters")


def _check_username(username):
    if not isinstance(username, str) or not _USERNAME.fullmatch(username):
        raise Invalid(
            "bad_username",
            "the username must be 3 to 30 letters, digits, dots, dashes or underscores",
        )


def _check_display_name(display_name):
    if (
        not isinstance(display_name, str)
        or not display_name.strip()
        or len(display_name.strip()) > _DISPLAY_MAX
    ):
        raise Invalid("bad_display_name", f"the name must be 1 to {_DISPLAY_MAX} characters")
    return display_name.strip()


def _start_session(conn, user_id):
    token = _new_token()
    store.save_session(conn, token_hash(token), user_id)
    return token


def signed_in(conn, token):
    """The user row of a token, with the session's last_used updated;
    NotFound(not_signed_in) for a missing or unknown token."""
    if not isinstance(token, str) or not token:
        raise NotFound("not_signed_in", "you are not signed in")
    row = store.session_user(conn, token_hash(token))
    if row is None:
        raise NotFound("not_signed_in", "you are not signed in")
    return row


def register(data_dir, username, display_name, password):
    """Add a user and sign them in: {"user", "token", "recovery_code"}.

    The first user ever registered becomes owner and receives every account
    with no owner; everyone after is user. The recovery code is shown once.
    """
    _check_username(username)
    display_name = _check_display_name(display_name)
    _check_password(password)
    code = _new_code()
    password_hash, recovery_hash = hash_secret(password), hash_secret(code)
    with connect(data_dir) as conn:
        if store.user_by_name(conn, username) is not None:
            raise Refused("username_taken", f"the username {username!r} is taken")
        try:
            row = store.register_user(conn, username, display_name, password_hash, recovery_hash)
        except ValueError:
            raise Refused("username_taken", f"the username {username!r} is taken") from None
        token = _start_session(conn, row.user_id)
        return {"user": user_dict(row), "token": token, "recovery_code": code}


def _bad_credentials():
    return Refused("bad_credentials", "the username or password is wrong")


def login(data_dir, username, password):
    """Sign a user in: {"user", "token"}. A wrong username or password gives the
    same refusal, bad_credentials."""
    if not isinstance(username, str) or not isinstance(password, str):
        raise _bad_credentials()
    with connect(data_dir) as conn:
        row = store.user_by_name(conn, username)
        if row is None:
            _dummy_check(password)
            raise _bad_credentials()
        if not check_secret(password, row.password_hash):
            raise _bad_credentials()
        return {"user": user_dict(row), "token": _start_session(conn, row.user_id)}


def logout(data_dir, token):
    """End the token's session: {"logged_out": true}. An unknown token is
    NotFound(not_signed_in)."""
    with connect(data_dir) as conn:
        signed_in(conn, token)
        store.delete_session(conn, token_hash(token))
        return {"logged_out": True}


def whoami(data_dir, token):
    """The user of a token (updates the session's last_used); an unknown token
    is NotFound(not_signed_in)."""
    with connect(data_dir) as conn:
        return user_dict(signed_in(conn, token))


def change_password(data_dir, token, old_password, new_password):
    """Check the old password, set the new one, and end the user's other
    sessions; returns the user."""
    _check_password(new_password)
    with connect(data_dir) as conn:
        row = signed_in(conn, token)
        if not isinstance(old_password, str) or not check_secret(old_password, row.password_hash):
            raise Refused("wrong_password", "the current password is wrong")
        store.set_credentials(
            conn, row.user_id, password_hash=hash_secret(new_password),
            keep_session=token_hash(token),
        )
        return user_dict(store.user(conn, row.user_id))


def reset_password(data_dir, username, recovery_code, new_password):
    """Reset a password with the recovery code: sets the new password, ends all
    the user's sessions and returns {"user", "recovery_code"} with a new code
    (the used one no longer works). A wrong username or code gives the same
    refusal, bad_recovery_code."""
    _check_password(new_password)
    refusal = Refused("bad_recovery_code", "the username or recovery code is wrong")
    if not isinstance(username, str) or not isinstance(recovery_code, str):
        raise refusal
    code = _normal_code(recovery_code)
    with connect(data_dir) as conn:
        row = store.user_by_name(conn, username)
        if row is None:
            _dummy_check(code)
            raise refusal
        if not check_secret(code, row.recovery_hash):
            raise refusal
        new_code = _new_code()
        store.set_credentials(
            conn, row.user_id, password_hash=hash_secret(new_password),
            recovery_hash=hash_secret(new_code),
        )
        return {"user": user_dict(store.user(conn, row.user_id)), "recovery_code": new_code}


def owner_reset_user(data_dir, owner_token, username):
    """Owner only: give a user a new random password and recovery code, end
    their sessions, and return {"username", "password", "recovery_code"} once.
    Refused(owner_only) for anyone else; NotFound(user_not_found) for an
    unknown username; Refused(own_account) for the owner's own username (they
    use Change password)."""
    with connect(data_dir) as conn:
        owner = signed_in(conn, owner_token)
        if owner.role != "owner":
            raise Refused("owner_only", "only the owner can do this")
        row = store.user_by_name(conn, username) if isinstance(username, str) else None
        if row is None:
            raise NotFound("user_not_found", f"no user {username!r}")
        if row.user_id == owner.user_id:
            raise Refused("own_account", "use Change password for your own account")
        password, code = _new_code(), _new_code()
        store.set_credentials(
            conn, row.user_id, password_hash=hash_secret(password),
            recovery_hash=hash_secret(code),
        )
        return {"username": row.username, "password": password, "recovery_code": code}
