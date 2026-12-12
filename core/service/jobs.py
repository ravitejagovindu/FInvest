"""The door's daily-job functions: the recent runs, clearing a stuck run, whether
a pass may start, and whether one account may be caught up."""

import json
from pathlib import Path

from core.data.accounts import api as accounts_api
from core.data.accounts import store
from core.data.market import reader as market

from .reads import (
    Invalid, NotFound, Refused, connect, market_dir, market_named, own_accounts, owner_only,
)

_RUN_FIELDS = ("run_date", "started", "finished", "retries", "status", "outcome", "message")
_SEALED_MESSAGE = "closed by owner: the run did not finish, the prices were loaded"
_CLEARED_MESSAGE = "cleared by owner: the run did not finish"
_FAILURES_FILE = "account_failures.json"  # written by the runner only


def _now_text(the_market):
    return the_market.clock.now().replace(microsecond=0, tzinfo=None).isoformat()


def _folder(data_dir, the_market):
    """The market's folder in the live data folder."""
    return market_dir(data_dir, the_market.name)


def _require_set_up(data_dir, the_market):
    """Refused (market_not_set_up) when the market has no data folder yet."""
    if not _folder(data_dir, the_market).is_dir():
        raise Refused(
            "market_not_set_up",
            f"the market {the_market.label} has no data folder yet; set it up first",
        )


def _seal(data_dir, the_market):
    return market.sealed_through(_folder(data_dir, the_market) / "market.db")


def _surveillance_through(data_dir, the_market):
    """The date of the latest complete surveillance snapshot, or None (also for
    a market with no restriction lists)."""
    if not the_market.has_lists:
        return None
    found = market.surveillance_latest(_folder(data_dir, the_market) / "market.db")
    return None if found is None else found[0]


def _run_dict(row):
    return {field: getattr(row, field) for field in _RUN_FIELDS}


def _refuse_running():
    raise Refused("pass_running", "a pass is running")


def _last_failures(data_dir, the_market):
    """The runner's last-failure record by account id. A missing or unreadable
    file, or an entry that is not well formed, counts as no failure."""
    try:
        with open(_folder(data_dir, the_market) / _FAILURES_FILE, encoding="utf-8") as handle:
            entries = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(entries, list):
        return {}
    found = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("account_id"), str):
            continue
        found[entry["account_id"]] = {
            "session": _text(entry.get("session")),
            "reason": _text(entry.get("reason")),
            "at": _text(entry.get("at")),
        }
    return found


def _text(value):
    return None if value is None else str(value)


def _success_dates(conn, market_name):
    return [row.run_date for row in store.job_runs(conn, status="SUCCESS", market=market_name)]


def _progress(conn, account, success_dates):
    """(processed_through, behind) of an account, as jobs reports them."""
    latest = store.latest_daily(conn, account.account_id)
    processed = None if latest is None else latest.date
    due = max((d for d in success_dates if d >= account.start_date), default=None)
    return processed, due is not None and (processed is None or processed < due)


def jobs(data_dir, user, limit=10, market_name=None):
    """The daily job of a market (default home): running, stuck, loaded_through,
    the newest runs (shared), and the user's own accounts of that market."""
    the_market = market_named(market_name)
    _require_set_up(data_dir, the_market)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise Invalid("bad_limit", "limit must be a whole number, 1 or more")
    with connect(data_dir) as conn:
        running = accounts_api.is_locked(_folder(data_dir, the_market))
        rows = store.job_runs(conn, market=the_market.name)
        in_progress = any(row.status == "IN_PROGRESS" for row in rows)
        success_dates = [row.run_date for row in rows if row.status == "SUCCESS"]
        failures = _last_failures(data_dir, the_market)
        accounts = []
        for row in own_accounts(conn, user):
            if row.market != the_market.name:
                continue
            processed, behind = _progress(conn, row, success_dates)
            accounts.append(
                {
                    "account_id": row.account_id,
                    "name": row.name,
                    "processed_through": processed,
                    "behind": behind,
                    "last_failure": failures.get(row.account_id),
                }
            )
        return {
            "running": running,
            "stuck": in_progress and not running,
            "loaded_through": _seal(data_dir, the_market),
            "surveillance_through": _surveillance_through(data_dir, the_market),
            "runs": [_run_dict(row) for row in rows[:limit]],
            "accounts": accounts,
        }


def clear_stuck_run(data_dir, user, market_name=None):
    """Owner only: close every IN_PROGRESS row of a market (default home) while
    no pass runs; returns the changed rows.

    A row whose day is sealed becomes SUCCESS, any other FAILED with outcome
    CLEARED. The pass lock is held while the rows change, so no pass can start
    meanwhile.
    """
    the_market = market_named(market_name)
    _require_set_up(data_dir, the_market)
    with connect(data_dir) as conn:
        owner_only(conn, user)
        lock = accounts_api.try_lock(_folder(data_dir, the_market))
        if lock is None:
            _refuse_running()
        with lock:
            stuck = store.job_runs(conn, status="IN_PROGRESS", market=the_market.name)
            if not stuck:
                raise Refused("no_stuck_run", "no run is in progress")
            seal = _seal(data_dir, the_market)
            changed = []
            for row in reversed(stuck):  # oldest first
                finished = _now_text(the_market)
                if seal is not None and row.run_date <= seal:
                    store.update_job_run(
                        conn, row.row_id, status="SUCCESS", finished=finished,
                        message=_SEALED_MESSAGE,
                    )
                else:
                    store.update_job_run(
                        conn, row.row_id, status="FAILED", finished=finished,
                        outcome="CLEARED", message=_CLEARED_MESSAGE,
                    )
                changed.append(row.row_id)
            rows = {row.row_id: row for row in store.job_runs(conn, market=the_market.name)}
            return [_run_dict(rows[row_id]) for row_id in changed]


def run_pass_allowed(data_dir, user, market_name=None):
    """Owner only (Refused owner_only); Refused (pass_running) while a pass of
    the market (default home) holds its lock; otherwise None."""
    the_market = market_named(market_name)
    with connect(data_dir) as conn:
        owner_only(conn, user)
    _require_set_up(data_dir, the_market)
    if accounts_api.is_locked(_folder(data_dir, the_market)):
        _refuse_running()


def catch_up_allowed(data_dir, user, account_id):
    """None when one of the user's accounts may be caught up now; otherwise
    NotFound (account_not_found, also for another user's account) or Refused
    (account_not_active, pass_running, not_behind)."""
    with connect(data_dir) as conn:
        account = None
        for row in own_accounts(conn, user):
            if row.account_id == account_id:
                account = row
        if account is None:
            raise NotFound("account_not_found", f"no account {account_id!r}")
        if account.status != "active":
            raise Refused("account_not_active", f"account {account_id} is not active")
        the_market = market_named(account.market)
        _require_set_up(data_dir, the_market)
        if accounts_api.is_locked(_folder(data_dir, the_market)):
            _refuse_running()
        _, behind = _progress(conn, account, _success_dates(conn, the_market.name))
        if not behind:
            raise Refused("not_behind", f"account {account_id} is not behind")
