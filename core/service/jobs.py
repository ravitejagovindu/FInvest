"""The door's daily-job functions: the recent runs, clearing a stuck run, and
whether a pass may start."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.data.accounts import api as accounts_api
from core.data.accounts import store
from core.data.market import reader as market

from .reads import Invalid, Refused, connect

_INDIA = timezone(timedelta(hours=5, minutes=30))
_RUN_FIELDS = ("run_date", "started", "finished", "retries", "status", "outcome", "message")
_SEALED_MESSAGE = "closed by owner: the run did not finish, the prices were loaded"
_CLEARED_MESSAGE = "cleared by owner: the run did not finish"


def _now_text():
    return datetime.now(_INDIA).replace(microsecond=0, tzinfo=None).isoformat()


def _seal(data_dir):
    return market.sealed_through(Path(data_dir) / "market.db")


def _run_dict(row):
    return {field: getattr(row, field) for field in _RUN_FIELDS}


def _refuse_running():
    raise Refused("pass_running", "a pass is running")


def jobs(data_dir, limit=10):
    """The daily job: running, stuck, loaded_through, the newest runs, the accounts."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise Invalid("bad_limit", "limit must be a whole number, 1 or more")
    with connect(data_dir) as conn:
        running = accounts_api.is_locked(data_dir)
        rows = store.job_runs(conn)
        in_progress = any(row.status == "IN_PROGRESS" for row in rows)
        success_dates = [row.run_date for row in rows if row.status == "SUCCESS"]
        accounts = []
        for row in store.accounts(conn):
            if row.mode == "backtest":
                continue
            latest = store.latest_daily(conn, row.account_id)
            processed = None if latest is None else latest.date
            due = max((d for d in success_dates if d >= row.start_date), default=None)
            accounts.append(
                {
                    "account_id": row.account_id,
                    "name": row.name,
                    "processed_through": processed,
                    "behind": due is not None and (processed is None or processed < due),
                }
            )
        return {
            "running": running,
            "stuck": in_progress and not running,
            "loaded_through": _seal(data_dir),
            "runs": [_run_dict(row) for row in rows[:limit]],
            "accounts": accounts,
        }


def clear_stuck_run(data_dir):
    """Close every IN_PROGRESS row while no pass runs; returns the changed rows.

    A row whose day is sealed becomes SUCCESS, any other FAILED with outcome
    CLEARED. The pass lock is held while the rows change, so no pass can start
    meanwhile.
    """
    with connect(data_dir) as conn:
        lock = accounts_api.try_lock(data_dir)
        if lock is None:
            _refuse_running()
        with lock:
            stuck = store.job_runs(conn, status="IN_PROGRESS")
            if not stuck:
                raise Refused("no_stuck_run", "no run is in progress")
            seal = _seal(data_dir)
            changed = []
            for row in reversed(stuck):  # oldest first
                finished = _now_text()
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
            rows = {row.row_id: row for row in store.job_runs(conn)}
            return [_run_dict(rows[row_id]) for row_id in changed]


def run_pass_allowed(data_dir):
    """Refused (pass_running) while a pass holds the lock; otherwise None."""
    if accounts_api.is_locked(data_dir):
        _refuse_running()
