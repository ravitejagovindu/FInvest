"""One backtest run: replay the window, save every day, check and report."""

from collections import namedtuple
from contextlib import closing
from datetime import date
from pathlib import Path

from core.config import loader
from core.data.accounts import store
from core.data.market import reader
from core.engine import api as engine
from core.strategies.momentum_calm import api as momentum_calm

from . import results
from .validations import api as validations

# The strategies a backtest runs.
_STRATEGIES = (momentum_calm,)

# The account's numbers when it is created and an argument is not given.
_DEFAULTS = {
    "start_capital": 1_000_000.0,
    "risk_per_trade_pct": 1.0,
    "max_positions": 12,
    "max_total_risk_pct": 15.0,
    "max_sector_pct": 15.0,
}

_MODE = "backtest"

# folder is the run's result folder; failures is what the checks found.
Outcome = namedtuple("Outcome", "folder failures")


class Refused(ValueError):
    """The run cannot be made with what was asked."""


def run_backtest(name, start, end, data_dir, account_id, config_path, account_details):
    """Run the sessions from start to end and write the results under runs/name.

    account_details holds start_capital, risk_per_trade_pct, max_positions,
    max_total_risk_pct and max_sector_pct, each None if not given. config_path
    None means the shared config beside its loader. Returns the result folder
    and the list of failed checks. Raises Refused, with nothing written, if the
    run cannot be made.
    """
    data_dir = Path(data_dir).resolve()
    db_path = data_dir / "market.db"
    market = {"db_path": str(db_path), "ref_dir": str(data_dir / "reference")}
    folder = data_dir / "runs" / name

    if name in ("", ".", "..") or Path(name).name != name:
        raise Refused(f"the run name {name!r} is not a plain folder name")
    if folder.exists():
        raise Refused(f"{folder} already exists")
    start, end = _day("start", start), _day("end", end)
    if start > end:
        raise Refused(f"the start {start} is after the end {end}")
    if not db_path.is_file():
        raise Refused(f"there is no market database at {db_path}")
    sessions = reader.sessions(market["db_path"], end, start, end)
    if not sessions:
        raise Refused(f"there is no session from {start} to {end}")

    if config_path is None:
        config_path = Path(loader.__file__).with_name("shared.toml")
    cfg = loader.load(config_path)
    settings = {
        "costs": dict(cfg["costs"]),
        "execution": dict(cfg["execution"]),
        "stale_exit_sessions": cfg["engine"]["stale_exit_sessions"],
    }
    universe = dict(cfg["universe"])
    slippage_pct = max(
        cfg["execution"]["entry_slippage_pct"], cfg["execution"]["exit_slippage_pct"]
    )

    with closing(store.open_store(data_dir / "accounts.db")) as conn:
        account = _set_up_account(conn, account_id, start, account_details)
        reader.load_into_memory(market["db_path"], market["ref_dir"], end)
        try:
            for previous_day, session in zip((None, *sessions), sessions):
                _run_session(
                    conn,
                    account,
                    session,
                    previous_day,
                    session == sessions[-1],
                    settings,
                    universe,
                    market,
                )
            history = store.history(conn, account_id)
            failures = validations.check_run(
                history, account, market, sessions, slippage_pct
            )
            run = {
                "name": name,
                "account_id": account_id,
                "strategy_id": ",".join(s.ID for s in _STRATEGIES),
                "start": start,
                "end": end,
                "sessions": len(sessions),
                "start_capital": account["start_capital"],
            }
            results.write(folder, run, history, failures)
        finally:
            reader.release_memory(market["db_path"])
    return Outcome(folder, failures)


def _day(label, value):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise Refused(f"the {label} {value!r} is not an ISO date") from None


def _set_up_account(conn, account_id, start, details):
    """The account's row as a dict, created if new, with its history cleared."""
    unknown = set(details) - set(_DEFAULTS)
    if unknown:
        raise Refused(f"unknown account numbers: {sorted(unknown)}")
    given = {key: value for key, value in details.items() if value is not None}
    saved = _account_row(conn, account_id)
    if saved is None:
        store.create_account(
            conn, account_id, account_id, _MODE, start, **{**_DEFAULTS, **given}
        )
        for strategy in _STRATEGIES:
            store.attach_strategy(conn, account_id, strategy.ID, start)
        saved = _account_row(conn, account_id)
    else:
        if saved["mode"] != _MODE:
            raise Refused(
                f"account {account_id} has mode {saved['mode']}, not {_MODE}. "
                "Use another account id"
            )
        differing = [
            f"{key} is {saved[key]}, not {value}"
            for key, value in given.items()
            if saved[key] != value
        ]
        if differing:
            raise Refused(
                f"account {account_id} was saved with other numbers: "
                f"{'; '.join(differing)}. Use another account id for these"
            )
    store.clear_history(conn, account_id)
    return saved


def _account_row(conn, account_id):
    for row in store.accounts(conn):
        if row.account_id == account_id:
            return row._asdict()
    return None


def _run_session(conn, account, session, previous_day, is_last, settings, universe, market):
    """One session: propose, run the Engine, and save the day once."""
    account_id = account["account_id"]
    positions = [row._asdict() for row in store.open_positions(conn, account_id)]
    tickets = [row._asdict() for row in store.pending_tickets(conn, account_id)]
    latest = store.latest_daily(conn, account_id)
    state = {
        "account_id": account_id,
        "cash": account["start_capital"] if latest is None else latest.cash,
        "risk_per_trade_pct": account["risk_per_trade_pct"],
        "max_positions": account["max_positions"],
        "max_total_risk_pct": account["max_total_risk_pct"],
        "max_sector_pct": account["max_sector_pct"],
    }
    for strategy in _STRATEGIES:
        found = strategy.propose(session, market, universe)
        if found:
            store.save_proposals(conn, strategy.ID, session, found)
    proposals = [row._asdict() for row in store.proposals(conn, session)]
    changes = engine.run_day(
        session,
        previous_day,
        state,
        positions,
        tickets,
        proposals,
        {strategy.ID: strategy.EXIT for strategy in _STRATEGIES},
        settings,
        market,
    )
    if is_last:
        changes = engine.close_all(session, positions, changes, settings)
    store.save_day(conn, account_id, session, changes)
