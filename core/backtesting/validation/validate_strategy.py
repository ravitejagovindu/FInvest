"""Validating a strategy on the years it was not tuned on.

The in-sample window runs from the first session of the market's backtest data to the
strategy's TUNED_THROUGH; the out-of-sample window from the session after it to
the last sealed session. Both run as normal backtests, with this strategy only,
on their own val accounts; the out-of-sample window also runs against random
picks in memory. The gates judge the out-of-sample run; the in-sample figures
are for reference. The result goes to the strategy's row for that market in the
live accounts file (strategy_markets). Only Backtest_Data/<market folder> is opened.

A run holds the validation lock of the live folder from start to end (one
validation at a time; it never blocks a sync), writes its progress to
validation_progress.json there, and at its start sets the strategy's backtest
status to Testing. It approves nothing.
"""

import shutil
from contextlib import closing
from pathlib import Path

from core.config import loader
from core.data.accounts import store
from core.data.market import reader
from core.markets import api as markets
from core.strategies import registry

from ..backtest_runner import ACCOUNT_DEFAULTS, Refused, registered, run_backtest
from . import progress
from .gates import api as gates

# The JSON figures keep this many decimals.
_DECIMALS = 4
# Read when the market file has no seal: every session counts.
_FAR_FUTURE = "9999-12-31"
# The layout the live accounts file is opened with.
_LIVE_LAYOUT = store.LAYOUT_MARKETS


class CannotStart(Exception):
    """The validation cannot start: nothing was run or written."""


def validate_strategy(strategy_id, backtest_dir, live_dir, runs=None, config_path=None,
                      market_name=markets.HOME, account=None):
    """Validate a strategy in a market and write the result to its row for that
    market in the live file.

    runs is the number of random-baseline runs; by default the config's
    [validation] random_runs. The gates' pass marks come from the same section
    and the market's own [validation] section.

    account holds the five numbers every account of the validation gets
    (start_capital, risk_per_trade_pct, max_positions, max_total_risk_pct,
    max_sector_pct); a missing one is the market's start capital or the
    backtest runner's default. They are saved with the result.

    Returns {"strategy_id", "version", "verdict", "figures"}. Raises
    CannotStart for an unknown strategy, a missing folder or file, a validation
    already running (the lock is held), a strategy without a row in the live
    file, no backtest data, or a run the backtest refuses. Once the lock is
    held, every step is written to the progress file, ending with Finished or
    Failed.
    """
    strategy = registered().get(strategy_id)
    if strategy is None:
        raise CannotStart(f"unknown strategy {strategy_id!r}; known: {sorted(registered())}")
    try:
        config = _config(config_path)
    except loader.ConfigError as error:
        raise CannotStart(f"the config cannot be read: {error}") from None
    try:
        the_market = markets.market(market_name)
    except ValueError as error:
        raise CannotStart(str(error)) from None
    marks = _marks(config, the_market)  # the gates' pass marks
    account = {
        "start_capital": the_market.settings["backtest"]["start_capital"],
        **ACCOUNT_DEFAULTS,
        **{key: value for key, value in (account or {}).items() if value is not None},
    }
    live_costs = dict(the_market.settings["costs"])  # only used to upgrade the live accounts layout
    if runs is None:
        runs = marks["random_runs"]
    if runs < 1:
        raise CannotStart(f"runs must be 1 or more, not {runs}")
    backtest_dir, live_dir = Path(backtest_dir).resolve(), Path(live_dir).resolve()
    for folder in (backtest_dir, live_dir):
        if not folder.is_dir():
            raise CannotStart(f"there is no folder {folder}")
    lock = progress.try_lock(live_dir)
    if lock is None:
        raise CannotStart("a validation is already running")
    with lock:
        track = progress.Progress(live_dir, strategy_id, runs + 3)
        try:
            result = _validate(
                strategy_id, strategy, backtest_dir, live_dir, runs, marks,
                live_costs, config_path, track, the_market, account,
            )
        except BaseException as error:
            track.failed(str(error) or type(error).__name__)
            raise
        track.finished(result["verdict"])
        return result


def _validate(strategy_id, strategy, backtest_dir, live_dir, runs, marks, live_costs,
              config_path, track, the_market, account):
    """The run itself, while holding the lock."""
    market_dir = backtest_dir / the_market.folder
    db_path = market_dir / "market.db"
    live_file = live_dir / "accounts.db"
    if not db_path.is_file():
        raise CannotStart(f"there is no backtest data: no market database at {db_path}")
    if not live_file.is_file():
        raise CannotStart(f"there is no accounts file at {live_file}")
    with closing(
        store.open_store(live_file, layout=_LIVE_LAYOUT, costs=live_costs)
    ) as conn:
        if store.strategy(conn, strategy_id, the_market.name) is None:
            raise CannotStart(f"the live accounts file has no row for {strategy_id!r}")

    version = registry.describe(strategy)["version"]
    market = {
        "name": the_market.name,
        "db_path": str(db_path),
        "ref_dir": str(market_dir / "reference"),
        "restricted_series": the_market.restricted_series,
        "index_symbol": the_market.benchmark["symbol"],
        "surveillance_lists": the_market.surveillance_lists,
    }
    last = reader.sealed_through(db_path) or _FAR_FUTURE
    every = reader.sessions(market["db_path"], last, index_symbol=market["index_symbol"])
    if not every:
        raise CannotStart(f"there is no backtest data in {db_path}")
    tuned = strategy.TUNED_THROUGH
    inside = [s for s in every if s <= tuned]
    outside = [s for s in every if s > tuned]

    with closing(
        store.open_store(live_file, layout=_LIVE_LAYOUT, costs=live_costs)
    ) as conn:
        store.set_backtest_testing(conn, strategy_id, market=the_market.name)

    # The parts counted in the progress: each backtest, each random run, the gates.
    total = (1 if inside else 0) + ((1 + runs) if outside else 0) + 1
    done = 0
    track.step(track.state["step"], done, total)
    try:
        in_figures = None
        if inside:
            track.step("In-sample backtest", done)
            run = _run_window(
                strategy_id, "in", inside, backtest_dir, market, config_path, the_market, account
            )
            in_figures = {g["gate"]: g["figure"] for g in _window_gates(run, marks)}
            done += 1
        gate_list, beaten, made, reason = [], 0, 0, None
        if outside:
            track.step("Out-of-sample backtest", done)
            run = _run_window(
                strategy_id, "out", outside, backtest_dir, market, config_path, the_market, account
            )
            done += 1

            def each_run(k):
                track.step(f"Random run {k} of {runs}", done + k - 1)

            randoms = _random_returns(
                strategy_id, outside, backtest_dir, market, runs, config_path, each_run, account
            )
            done += runs
            track.step("Checking the gates", done)
            gate_list = [
                *_window_gates(run, marks),
                gates.random_baseline.check(run["return_pct"], randoms, marks),
            ]
            beaten = gates.random_baseline.beaten(run["return_pct"], randoms)
            made = len(randoms)
            if run["failures"]:
                reason = (
                    f"the out-of-sample run failed {run['failures']} integrity checks"
                )
        else:
            track.step("Checking the gates", done)
            reason = "no out-of-sample sessions"
    except Refused as error:
        raise CannotStart(f"the backtest refused a run: {error}") from None

    passed = reason is None and all(g["passed"] for g in gate_list)
    verdict = "Passed" if passed else "Not passed"
    figures = {
        "windows": {
            "in": [inside[0], inside[-1]] if inside else None,
            "out": [outside[0], outside[-1]] if outside else None,
        },
        "runs": made,
        "gates": [{**g, "figure": _rounded(g["figure"])} for g in gate_list],
        "in_sample": (
            None
            if in_figures is None
            else {name: _rounded(value) for name, value in in_figures.items()}
        ),
        "baseline": {"beaten": beaten, "runs": made},
        "reason": reason,
        "account": account,
    }
    with closing(
        store.open_store(live_file, layout=_LIVE_LAYOUT, costs=live_costs)
    ) as conn:
        store.save_validation(
            conn, strategy_id, version, verdict, figures, market=the_market.name
        )
    return {"strategy_id": strategy_id, "version": version, "verdict": verdict, "figures": figures}


def _marks(config, the_market):
    """The gates' pass marks: the config's [validation] section and the market's."""
    return {**config["validation"], **the_market.settings["validation"]}


def _config(config_path):
    """The whole config at config_path (default: the shared config)."""
    return loader.load(config_path or Path(loader.__file__).with_name("shared.toml"))


def _run_window(strategy_id, side, sessions, backtest_dir, market, config_path, the_market,
                account):
    """Run one window as a normal backtest on its val account, made with the
    account's numbers; its numbers."""
    name = f"val_{strategy_id}_{side}"
    # The validation's own run folder from an earlier validation is replaced.
    old = backtest_dir / the_market.folder / "runs" / name
    if old.is_dir():
        shutil.rmtree(old)
    # An earlier validation's val account may hold other numbers: it starts afresh.
    with closing(store.open_store(backtest_dir / the_market.folder / "accounts.db")) as conn:
        if any(a.account_id == name for a in store.accounts(conn)):
            store.delete_account(conn, name)
    outcome = run_backtest(
        name,
        sessions[0],
        sessions[-1],
        backtest_dir,
        name,
        config_path,
        dict(account),
        strategy=strategy_id,
        market_name=the_market.name,
    )
    with closing(store.open_store(backtest_dir / the_market.folder / "accounts.db")) as conn:
        capital = next(
            a.start_capital for a in store.accounts(conn) if a.account_id == name
        )
        history = store.history(conn, name)
    equities = [row.equity for row in history["daily"]]
    return {
        "start_capital": capital,
        "equities": equities,
        "net_pnls": [trade.net_pnl for trade in history["closed_trades"]],
        "return_pct": (equities[-1] / capital - 1) * 100,
        "index_return_pct": _index_return_pct(market, sessions, the_market),
        "failures": len(outcome.failures),
    }


def _window_gates(run, marks):
    """The five gates that judge one window, as their results."""
    return [
        gates.enough_trades.check(len(run["net_pnls"]), marks),
        gates.expectancy.check(run["net_pnls"], marks),
        gates.profit_factor.check(run["net_pnls"], marks),
        gates.max_drawdown.check(run["start_capital"], run["equities"], marks),
        gates.alpha.check(run["return_pct"], run["index_return_pct"], marks),
    ]


def _index_return_pct(market, sessions, the_market):
    """The market's benchmark index return from the first session's close to the last's.

    None if the index has no bar on either of them.
    """
    bars = reader.bars(
        market["db_path"], market["ref_dir"],
        the_market.benchmark["symbol"], sessions[-1],
        start=sessions[0],
    )
    closes = {bar.trade_date: bar.close for bar in bars}
    first, last = closes.get(sessions[0]), closes.get(sessions[-1])
    if not first or last is None:
        return None
    return (last / first - 1) * 100


def _random_returns(strategy_id, sessions, backtest_dir, market, runs, config_path,
                    each_run=None, account=None):
    """The returns of the random-pick runs over the window, seeds 1 to runs,
    each on an account with the validation's numbers.

    each_run(k), when given, is called before run k starts."""
    cache = {}
    returns = []
    reader.load_into_memory(
        market["db_path"], market["ref_dir"], sessions[-1], market["restricted_series"]
    )
    try:
        for seed in range(1, runs + 1):
            if each_run is not None:
                each_run(seed)
            result = run_backtest(
                f"val_{strategy_id}_random",
                sessions[0],
                sessions[-1],
                backtest_dir,
                f"val_{strategy_id}_random",
                config_path,
                dict(account or {}),
                strategy=strategy_id,
                picker=gates.picker(seed, cache),
                in_memory=True,
                market_loaded=True,
                market_name=market["name"],
            )
            returns.append(result["return_pct"])
    finally:
        reader.release_memory(market["db_path"])
    return returns


def _rounded(value):
    return round(value, _DECIMALS) if isinstance(value, float) else value
