"""Backend settings: environment variables, never written in code."""

import os
from typing import NamedTuple, Optional


class Settings(NamedTuple):
    data_dir: str
    auth_enabled: bool
    api_key: Optional[str]  # None when auth is off


def _read_key(path):
    if not path:
        raise RuntimeError("FINVEST_API_KEY_FILE is required when FINVEST_AUTH_ENABLED is true")
    try:
        with open(path, "r", encoding="utf-8") as f:
            key = f.read().strip()
    except OSError as exc:
        raise RuntimeError(f"cannot read the key file FINVEST_API_KEY_FILE: {exc}") from None
    if not key:
        raise RuntimeError("the key file named by FINVEST_API_KEY_FILE is empty")
    return key


def load():
    """Read the settings; raise RuntimeError when the backend must not start."""
    switch = os.environ.get("FINVEST_AUTH_ENABLED")
    if switch is None or switch == "":
        auth_enabled = False
    elif switch == "true":
        auth_enabled = True
    elif switch == "false":
        auth_enabled = False
    else:
        raise RuntimeError("FINVEST_AUTH_ENABLED must be 'true' or 'false'")

    data_dir = os.environ.get("FINVEST_DATA_DIR", "")
    if not data_dir:
        raise RuntimeError("missing environment variable: FINVEST_DATA_DIR")

    api_key = _read_key(os.environ.get("FINVEST_API_KEY_FILE", "")) if auth_enabled else None
    return Settings(data_dir, auth_enabled, api_key)
