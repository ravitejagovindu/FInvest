"""The door's market-setup functions: what a market's data looks like and whether
the owner may start a setup job (create the market's data, fill its history, copy
it to the backtest folder). A market is set up by typing its name: any valid name
(core.markets.api.valid_name), enabled or not; the rules for each action are here.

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
from core.data.market.schema import START_SEAL
from core.markets import api as markets

from .reads import Invalid, Refused, connect, owner_only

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


def _history(path, the_source):
    """(first day, last day) of the benchmark's closes in the market file; each None
    when there are none. The benchmark is read, not every stock, so the answer is
    quick on a large file."""
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as conn:
            row = conn.execute(
                "SELECT MIN(trade_date), MAX(trade_date) FROM market_data_lake WHERE symbol = ?",
                (the_source.benchmark["symbol"],),
            ).fetchone()
    except sqlite3.Error:
        return None, None
    return row[0], row[1]


def _copied_at(backtest_dir, name, clock):
    """When the backtest copy's market.db was last written (the market's time,
    ISO text), or None when there is no copy or no backtest folder."""
    if backtest_dir is None:
        return None
    path = Path(backtest_dir) / name / "market.db"
    try:
        written = path.stat().st_mtime
    except OSError:
        return None
    zone = clock.now().tzinfo
    return datetime.fromtimestamp(written, zone).replace(microsecond=0, tzinfo=None).isoformat()


def _owner(data_dir, user):
    """Refused (not_owner) unless the user is the owner."""
    with connect(data_dir) as conn:
        try:
            owner_only(conn, user)
        except Refused:
            raise Refused("not_owner", "only the owner can set up a market") from None


def _name(market_name):
    """The typed market name (None means the home market); Invalid(bad_market_name)
    for a name that cannot be a market name."""
    name = markets.HOME if market_name is None else market_name
    if not markets.valid_name(name):
        raise Invalid(
            "bad_market_name",
            "a market name starts with a lower case letter and has 2 to 31 lower case "
            "letters, digits or _",
        )
    return name


def _live(data_dir, name):
    return Path(data_dir) / name


def _taken(live):
    """Whether the live folder is used for something else: it exists, holds no
    market.db and holds more than a create that stopped half way leaves."""
    if not live.is_dir() or (live / "market.db").is_file():
        return False
    leftovers = {"market.db.new", "market.db.new-wal", "market.db.new-shm", "reference"}
    return any(entry.name not in leftovers for entry in live.iterdir())


def _reason(code, text):
    return {"code": code, "text": text}


def _verdicts(data_dir, name, running, created, source, history):
    """{action: None when allowed, else (code, text)} in the core's own words."""
    if running:
        busy = _reason("setup_running", "A market setup job is running")
        return {"create": busy, "fill": busy, "copy": busy}
    if created:
        create = _reason("already_set_up", f"Data already created for {name}")
    elif _taken(_live(data_dir, name)):
        create = _reason("bad_market_name", f"{name} cannot be used: its folder is already used")
    else:
        create = None
    needs_data = _reason("market_not_set_up", "Create data first")
    if not created:
        fill = copy = needs_data
    else:
        fill = None if source else _reason("source_missing", f"Market source missing for {name}")
        copy = None if history else _reason("no_history", "Fill history first")
    return {"create": create, "fill": fill, "copy": copy}


def _facts(data_dir, name):
    """What the rules look at: (created, source or None, whether history is loaded,
    sealed through or None, the path of the live market.db)."""
    path = _live(data_dir, name) / "market.db"
    created = path.is_file()
    try:
        the_source = markets.source(name)
    except ValueError:
        the_source = None
    sealed = market.sealed_through(path) if created else None
    if sealed == START_SEAL:  # an empty file: the seal starts before any trading day
        sealed = None
    return created, the_source, sealed is not None, sealed, path


def setup_state(data_dir, backtest_dir, user, market_name=None):
    """Owner only (Refused not_owner). The state of a market's setup, for any valid
    market name (Invalid bad_market_name otherwise):

    market, label (the source's, or the name when there is no source), enabled
    (listed in markets.toml), has_source, data_created (its live market.db exists),
    first_day and last_day (the benchmark's history; None without a source or
    history), sealed_through (None while nothing is loaded), backtest_copied_at,
    running (a setup job of any market holds setup.lock), job (the running job's
    action, market, step, done, total, current_day and started; step "Starting"
    before its first write; None when none runs), last_result (the finished job of
    this market: action, started, finished, exit_code, loaded, skipped, failed,
    message; None when there is none; a job that ended without finishing has
    finished None) and actions: for create, fill and copy, {"allowed": bool,
    "reason": None, or {"code", "text"} the core's words for why not}.
    """
    _owner(data_dir, user)
    name = _name(market_name)
    created, the_source, history, sealed, path = _facts(data_dir, name)
    first_day, last_day = _history(path, the_source) if created and the_source else (None, None)
    running = accounts_api.is_locked(data_dir, accounts_api.SETUP_LOCK_FILE)
    progress = _read_progress(data_dir)
    job = None
    last_result = None
    if progress is not None:
        unfinished = progress.get("finished") is None
        if running and unfinished:
            job = {field: progress.get(field) for field in _JOB_FIELDS}
            job["step"] = job["step"] or "Starting"  # before its first step
        if progress.get("market") == name and not (running and unfinished):
            last_result = {field: progress.get(field) for field in _RESULT_FIELDS}
            if unfinished:
                last_result["message"] = "the job stopped before it finished"
    if running and job is None:  # started, not yet writing its progress
        job = {"action": None, "market": None, "step": "Starting", "done": 0, "total": 0,
               "current_day": None, "started": None}
    verdicts = _verdicts(data_dir, name, running, created, the_source, history)
    return {
        "market": name,
        "label": the_source.label if the_source else name,
        "enabled": name in markets.names(),
        "has_source": the_source is not None,
        "data_created": created,
        "first_day": first_day,
        "last_day": last_day,
        "sealed_through": sealed,
        "backtest_copied_at": _copied_at(
            backtest_dir, name, (the_source or markets.market(markets.HOME)).clock),
        "running": running,
        "job": job,
        "last_result": last_result,
        "actions": {
            action: {"allowed": verdicts[action] is None, "reason": verdicts[action]}
            for action in ACTIONS
        },
    }


def setup_markets(data_dir, user):
    """Owner only. Every market name that is enabled, has a source or has data
    (a live folder with a market.db): [{"name", "enabled", "has_source",
    "has_data"}], the enabled ones first in markets.toml's order, then the others
    in alphabetical order."""
    _owner(data_dir, user)
    sourced = set(markets.sources())
    names = set(markets.names()) | sourced
    root = Path(data_dir)
    if root.is_dir():
        names |= {
            entry.name for entry in root.iterdir()
            if markets.valid_name(entry.name) and (entry / "market.db").is_file()
        }
    enabled = list(markets.names())
    ordered = enabled + sorted(names - set(enabled))
    return [
        {
            "name": name,
            "enabled": name in enabled,
            "has_source": name in sourced or name in enabled,
            "has_data": (root / name / "market.db").is_file(),
        }
        for name in ordered
    ]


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
    Refused or Invalid with a plain code: not_owner, bad_market_name, bad_action,
    setup_running, already_set_up and bad_market_name (create),
    market_not_set_up, source_missing (fill), no_history (copy), bad_dates (fill
    needs both dates, start not after end). The rules are the "actions" of
    setup_state."""
    _owner(data_dir, user)
    name = _name(market_name)
    if action not in ACTIONS:
        raise Invalid("bad_action", f"the action must be one of {', '.join(ACTIONS)}")
    running = accounts_api.is_locked(data_dir, accounts_api.SETUP_LOCK_FILE)
    created, the_source, history, _sealed, _path = _facts(data_dir, name)
    verdict = _verdicts(data_dir, name, running, created, the_source, history)[action]
    if verdict is not None:
        raise Refused(verdict["code"], verdict["text"])
    if action == "fill":
        if start is None or end is None:
            raise Invalid("bad_dates", "fill needs a start and an end date")
        if _iso(start, "start") > _iso(end, "end"):
            raise Invalid("bad_dates", "the start date is after the end date")
