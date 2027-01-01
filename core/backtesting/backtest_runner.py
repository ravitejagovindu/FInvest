"""One backtest run: replay the window, save every day, check and report."""

from collections import namedtuple
from contextlib import closing
from datetime import date
from pathlib import Path

from core.config import loader
from core.data.accounts import store
from core.data.market import reader
from core.engine import api as engine
from core.markets import api as markets
from core.strategies import registry

from . import metrics, results
from .integrity import api as integrity

# The strategies a backtest can run (the registry's).
_STRATEGIES = tuple(registry.modules().values())

# The account's numbers when it is created and an argument is not given (the start
# capital then comes from the market's [backtest] settings).
_DEFAULTS = {
    "risk_per_trade_pct": 1.0,
    "max_positions": 12,
    "max_total_risk_pct": 15.0,
    "max_sector_pct": 15.0,
}

# The same numbers, for a caller that fills in the ones it was not given.
ACCOUNT_DEFAULTS = _DEFAULTS

_MODE = "backtest"

# folder is the run's result folder; failures is what the checks found.
Outcome = namedtuple("Outcome", "folder failures")


class Refused(ValueError):
    """The run cannot be made with what was asked."""


def registered():
    """Every strategy a backtest can run, as {strategy id: its api module}."""
    return {strategy.ID: strategy for strategy in _STRATEGIES}


def run_backtest(
    name,
    start,
    end,
    data_dir,
    account_id,
    config_path,
    account_details,
    strategy,
    picker=None,
    in_memory=False,
    market_loaded=False,
    market_name=markets.HOME,
):
    """Run the sessions from start to end and write the results under
    <data_dir>/<market folder>/runs/name.

    account_details holds start_capital, risk_per_trade_pct, max_positions,
    max_total_risk_pct and max_sector_pct, each None if not given. config_path
    None means the shared config beside its loader. Returns the result folder
    and the list of failed checks. Raises Refused, with nothing written, if the
    run cannot be made.

    strategy: the one strategy id the run uses (required).
    picker: called as picker(strategy, session, found, market, universe); the
    list it returns replaces the strategy's proposals for the session.
    in_memory: the accounts store is opened in memory, no run folder is written
    and no check is run; the run returns only {start_capital, final_equity,
    return_pct}. market_loaded: the caller has loaded the market into memory
    through end, so the run neither loads nor releases it. market_name: the
    market the run is in; its costs and universe are used, and only its
    folder in data_dir (market.db, reference, accounts.db, runs) is opened.
    """
    try:
        the_market = markets.market(market_name)
    except ValueError as error:
        raise Refused(str(error)) from None
    data_dir = Path(data_dir).resolve() / the_market.folder
    db_path = data_dir / "market.db"
    market = {
        "name": the_market.name,
        "db_path": str(db_path),
        "ref_dir": str(data_dir / "reference"),
        "restricted_series": the_market.restricted_series,
        "index_symbol": the_market.benchmark["symbol"],
        "surveillance_lists": the_market.surveillance_lists,
    }
    folder = data_dir / "runs" / name
    chosen = _chosen(strategy)

    if not in_memory:
        if name in ("", ".", "..") or Path(name).name != name:
            raise Refused(f"the run name {name!r} is not a plain folder name")
        if folder.exists():
            raise Refused(f"{folder} already exists")
    start, end = _day("start", start), _day("end", end)
    if start > end:
        raise Refused(f"the start {start} is after the end {end}")
    if not db_path.is_file():
        raise Refused(f"there is no market database at {db_path}")
    sessions = reader.sessions(
        market["db_path"], end, start, end, index_symbol=market["index_symbol"]
    )
    if not sessions:
        raise Refused(f"there is no session from {start} to {end}")

    if config_path is None:
        config_path = Path(loader.__file__).with_name("shared.toml")
    cfg = loader.load(config_path)
    settings = {
        "costs": dict(the_market.settings["costs"]),
        "execution": dict(cfg["execution"]),
        "stale_exit_sessions": cfg["engine"]["stale_exit_sessions"],
    }
    universe = {
        **the_market.settings["universe"],
        "turnover_unit_size": the_market.turnover_unit["size"],
    }
    try:
        universe = registry.universe(chosen, universe)
    except ValueError as error:
        raise Refused(str(error)) from None
    slippage_pct = max(
        cfg["execution"]["entry_slippage_pct"], cfg["execution"]["exit_slippage_pct"]
    )

    accounts_path = ":memory:" if in_memory else data_dir / "accounts.db"
    with closing(store.open_store(accounts_path)) as conn:
        account = _set_up_account(
            conn,
            account_id,
            start,
            account_details,
            chosen,
            the_market.settings["backtest"]["start_capital"],
        )
        if not market_loaded:
            reader.load_into_memory(
                market["db_path"], market["ref_dir"], end, market["restricted_series"]
            )
        # The strategy's latest note on each stock, {symbol: (date, value)}: kept
        # in memory for the run (an account's are stored, by the suggestion runner).
        notes = {}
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
                    chosen,
                    picker,
                    notes,
                )
            if in_memory:
                return _in_memory_summary(conn, account)
            history = store.history(conn, account_id)
            failures = integrity.check_run(
                history, account, market, sessions, slippage_pct
            )
            run = {
                "name": name,
                "account_id": account_id,
                "strategy_id": chosen.ID,
                "start": start,
                "end": end,
                "sessions": len(sessions),
                "start_capital": account["start_capital"],
            }
            results.write(folder, run, history, failures)
        finally:
            if not market_loaded:
                reader.release_memory(market["db_path"])
    return Outcome(folder, failures)


def _chosen(strategy_id):
    """The api module of the one strategy asked for."""
    if not isinstance(strategy_id, str) or not strategy_id:
        raise Refused("exactly one strategy id is needed")
    known = registered()
    if strategy_id not in known:
        raise Refused(f"unknown strategy {strategy_id!r}; known: {sorted(known)}")
    return known[strategy_id]


def _in_memory_summary(conn, account):
    capital = account["start_capital"]
    final = store.latest_daily(conn, account["account_id"]).equity
    return {
        "start_capital": capital,
        "final_equity": final,
        "return_pct": metrics.total_return_pct(capital, final),
    }


def _day(label, value):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise Refused(f"the {label} {value!r} is not an ISO date") from None


def _set_up_account(conn, account_id, start, details, strategy, default_capital):
    """The account's row as a dict, created if new, with its history cleared."""
    unknown = set(details) - set(_DEFAULTS) - {"start_capital"}
    if unknown:
        raise Refused(f"unknown account numbers: {sorted(unknown)}")
    given = {key: value for key, value in details.items() if value is not None}
    saved = _account_row(conn, account_id)
    if saved is None:
        store.create_account(
            conn,
            account_id,
            account_id,
            _MODE,
            start,
            **{**_DEFAULTS, "start_capital": default_capital, **given},
        )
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
        attached = {s.strategy_id for s in store.account_strategies(conn, account_id)}
        if attached != {strategy.ID}:
            raise Refused(
                f"account {account_id} runs {sorted(attached)}, not "
                f"{[strategy.ID]}. Use another account id"
            )
    store.clear_history(conn, account_id)
    return saved


def _account_row(conn, account_id):
    for row in store.accounts(conn):
        if row.account_id == account_id:
            return row._asdict()
    return None


def _run_session(
    conn,
    account,
    session,
    previous_day,
    is_last,
    settings,
    universe,
    market,
    strategy,
    picker,
    notes,
):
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
    # The session's surveillance set (None for a day with no stored list).
    universe = {
        **universe,
        "surveillance": reader.surveillance(
            market["db_path"], session, market["index_symbol"], market["surveillance_lists"]
        ),
    }
    found = strategy.propose(session, market, universe)
    if picker is not None:
        found = picker(strategy, session, found, market, universe)
    if found:
        store.save_proposals(conn, strategy.ID, session, found)
    for symbol, value in registry.given_notes(
        strategy, session, market, universe, found, {p["symbol"] for p in positions}
    ).items():
        notes[symbol] = (session, value)
    proposals = [row._asdict() for row in store.proposals(conn, session, strategy.ID)]
    changes = engine.run_day(
        session,
        previous_day,
        state,
        positions,
        tickets,
        proposals,
        {strategy.ID: strategy.EXIT},
        {strategy.ID: registry.sizing(strategy)},
        settings,
        market,
        notes,
    )
    if is_last:
        changes = engine.close_all(session, positions, changes, settings, market)
    store.save_day(conn, account_id, session, changes)
