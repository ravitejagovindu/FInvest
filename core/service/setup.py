"""The door's market-setup functions: what a market's data looks like and whether
the owner may start a setup job (create the market's data, fill its history, copy
it to the backtest folder).

A setup job is one of the scripts in scripts/market_setup. It holds setup.lock in
the live data folder for as long as it runs, so only one runs at a time, and
keeps its progress in setup_progress.json there. This module only reads both.
"""

import json
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from core.data.accounts import api as accounts_api
from core.data.market import reader as market

from .reads import Invalid, Refused, connect, market_dir, market_named, owner_only

ACTIONS = ("create", "fill", "copy")
PROGRESS_FILE = "setup_progress.json"  # in the live data folder
_JOB_FIELDS = ("action", "market", "step", "done", "total", "current_day", "started")
_RESULT_FIELDS = (
    "action", "market", "started", "finished", "exit_code", "loaded", "skipped",
    "failed", "message",
)


def _read_progress(data_dir):
    """The progress file as a dict, or None when there is none or it is unreadable."""
    try:
        with open(Path(data_dir) / PROGRESS_FILE, encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _history(path, the_market):
    """(first day, last day) of the benchmark's closes in the market file; each None
    when there are none. The benchmark is read, not every stock, so the answer is
    quick on a large file."""
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as conn:
            row = conn.execute(
                "SELECT MIN(trade_date), MAX(trade_date) FROM market_data_lake WHERE symbol = ?",
                (the_market.benchmark["symbol"],),
            ).fetchone()
    except sqlite3.Error:
        return None, None
    return row[0], row[1]


def _copied_at(backtest_dir, the_market):
    """When the backtest copy's market.db was last written (the market's time,
    ISO text), or None when there is no copy or no backtest folder."""
    if backtest_dir is None:
        return None
    path = Path(backtest_dir) / the_market.folder / "market.db"
    try:
        written = path.stat().st_mtime
    except OSError:
        return None
    zone = the_market.clock.now().tzinfo
    return datetime.fromtimestamp(written, zone).replace(microsecond=0, tzinfo=None).isoformat()


def _owner(data_dir, user):
    """Refused (not_owner) unless the user is the owner."""
    with connect(data_dir) as conn:
        try:
            owner_only(conn, user)
        except Refused:
            raise Refused("not_owner", "only the owner can set up a market") from None


def setup_state(data_dir, backtest_dir, user, market_name=None):
    """Owner only (Refused not_owner). The state of a market's setup:

    market, label, set_up (its live market.db exists), first_day and last_day (the
    benchmark's history), sealed_through, backtest_copied_at, running (a setup job
    of any market holds setup.lock), job (the running job's action, market, step,
    done, total, current_day and started; step "Starting" before its first write;
    None when none runs) and last_result (the finished job of this market: action,
    started, finished, exit_code, loaded, skipped, failed, message; None when
    there is none; a job that ended without finishing has finished None).
    """
    _owner(data_dir, user)
    the_market = market_named(market_name)
    path = market_dir(data_dir, the_market.name) / "market.db"
    set_up = path.is_file()
    first_day, last_day = _history(path, the_market) if set_up else (None, None)
    running = accounts_api.is_locked(data_dir, accounts_api.SETUP_LOCK_FILE)
    progress = _read_progress(data_dir)
    job = None
    last_result = None
    if progress is not None:
        unfinished = progress.get("finished") is None
        if running and unfinished:
            job = {field: progress.get(field) for field in _JOB_FIELDS}
            job["step"] = job["step"] or "Starting"  # before its first step
        if progress.get("market") == the_market.name and not (running and unfinished):
            last_result = {field: progress.get(field) for field in _RESULT_FIELDS}
            if unfinished:
                last_result["message"] = "the job stopped before it finished"
    if running and job is None:  # started, not yet writing its progress
        job = {"action": None, "market": None, "step": "Starting", "done": 0, "total": 0,
               "current_day": None, "started": None}
    return {
        "market": the_market.name,
        "label": the_market.label,
        "set_up": set_up,
        "first_day": first_day,
        "last_day": last_day,
        "sealed_through": market.sealed_through(path) if set_up else None,
        "backtest_copied_at": _copied_at(backtest_dir, the_market),
        "running": running,
        "job": job,
        "last_result": last_result,
    }


def hold_setup_lock(data_dir):
    """The setup lock, held (release it when the job ends); Refused(setup_running)
    when a job holds it."""
    lock = accounts_api.try_lock(data_dir, accounts_api.SETUP_LOCK_FILE)
    if lock is None:
        raise Refused("setup_running", "a market setup job is running")
    return lock


def _iso(value, name):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise Invalid("bad_dates", f"{name} {value!r} is not a YYYY-MM-DD date") from None


def setup_allowed(data_dir, user, market_name, action, start=None, end=None):
    """None when the user may start the setup job `action` now; otherwise
    Refused or Invalid with a plain code: not_owner, bad_market, bad_action,
    setup_running, already_set_up (create), market_not_set_up (fill, copy),
    bad_dates (fill needs both dates, start not after end)."""
    _owner(data_dir, user)
    the_market = market_named(market_name)
    if action not in ACTIONS:
        raise Invalid("bad_action", f"the action must be one of {', '.join(ACTIONS)}")
    if accounts_api.is_locked(data_dir, accounts_api.SETUP_LOCK_FILE):
        raise Refused("setup_running", "a market setup job is running")
    exists = (market_dir(data_dir, the_market.name) / "market.db").is_file()
    if action == "create" and exists:
        raise Refused("already_set_up", f"the market {the_market.label} is already set up")
    if action != "create" and not exists:
        raise Refused(
            "market_not_set_up",
            f"the market {the_market.label} has no data folder yet; create its data first",
        )
    if action == "fill":
        if start is None or end is None:
            raise Invalid("bad_dates", "fill needs a start and an end date")
        if _iso(start, "start") > _iso(end, "end"):
            raise Invalid("bad_dates", "the start date is after the end date")
