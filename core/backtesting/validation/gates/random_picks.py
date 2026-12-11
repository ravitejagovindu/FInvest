"""Random picks: the strategy's proposals replaced by stocks chosen at random.

On each session the strategy proposes, as many stocks as it proposed are chosen
at random (with the run's seed) from the session's eligible universe, each with
a stop from the strategy's own exit rule. The ranks are the strategy's, so the
sizing, stops and limits work as for the strategy.
"""

import json
import random
from datetime import date, timedelta

from core.data.market import reader
from core.util.indicators import api as indicators
from core.util.universe import api as universe_rules

# How far back each stock's bars are read, in calendar days (as the strategy).
_HISTORY_DAYS = 600
# The exit rule whose initial stop is built here.
_RULE = "trailing_atr_floor"


def picker(seed, cache=None):
    """A picker for the backtest runner, seeded with seed.

    cache, a dict, keeps each session's eligible universe so that runs over the
    same market can share it; the picks do not depend on it.
    """
    rng = random.Random(seed)
    pools = {} if cache is None else cache

    def pick(strategy, session, found, market, universe):
        if not found:
            return []
        key = (market["db_path"], strategy.ID, session)
        if key not in pools:
            pools[key] = eligible(session, market, universe, strategy.EXIT)
        pool = pools[key]
        chosen = rng.sample(pool, min(len(found), len(pool)))
        ranks = sorted((p["rank"] for p in found), reverse=True)
        return [
            {
                "symbol": symbol,
                "rank": rank,
                "reference_price": close,
                "stop": stop,
                "details": json.dumps({"random_seed": seed}),
            }
            for rank, (symbol, close, stop) in zip(ranks, chosen)
        ]

    return pick


def eligible(as_of, market, universe, exit_settings):
    """The session's eligible stocks as (symbol, close, stop), by symbol.

    A stock counts when it has a bar on as_of, passes the universe rules, and
    the exit rule gives it a stop above 0.
    """
    if exit_settings["rule"] != _RULE:
        raise ValueError(f"random picks know only the {_RULE} rule")
    params = exit_settings["params"]
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    index_first = reader.sessions(db_path, as_of)[0]
    start = date.fromisoformat(as_of) - timedelta(days=_HISTORY_DAYS)
    found = []
    for symbol in reader.symbols(db_path, ref_dir, as_of):
        bars = reader.bars(db_path, ref_dir, symbol, as_of, start=start)
        if not bars or bars[-1].trade_date != as_of:
            continue
        if not universe_rules.is_eligible(
            is_fund=reader.is_fund(ref_dir, symbol),
            first_bar=reader.first_bar_date(db_path, ref_dir, symbol, as_of),
            as_of=as_of,
            index_first=index_first,
            own_sessions=len(bars),
            closes=[bar.close_raw for bar in bars],
            volumes=[bar.volume_raw for bar in bars],
            min_listing_age_trading_days=universe["min_listing_age_trading_days"],
            adtv_window_days=universe["adtv_window_days"],
            min_adtv_cr=universe["min_adtv_cr"],
            symbol=symbol,
            surveillance=universe["surveillance"],
            exclude_surveillance=universe["exclude_surveillance"],
        ):
            continue
        atr = indicators.atr(
            [bar.high for bar in bars],
            [bar.low for bar in bars],
            [bar.close for bar in bars],
            params["atr_period"],
        )
        if atr is None:
            continue
        close = bars[-1].close
        stop = close - max(params["atr_mult"] * atr, params["floor_pct"] / 100 * close)
        if stop > 0:
            found.append((symbol, close, stop))
    return found
