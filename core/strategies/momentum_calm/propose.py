"""The pass over all stocks, ending in the proposals."""

import json
from collections import namedtuple

from core.data.market import reader
from core.util.exits import api as exits
from core.util.universe import api as universe_rules

from . import candidate, ranking
from .config import EXIT, PARAMS
from .signal_day import is_signal_day

# How far back each stock's bars are read, in calendar days.
_HISTORY_DAYS = 600

# A stock that passed the history checks, and one that also qualified.
_Seen = namedtuple("_Seen", "bars closes sigma")
_Entry = namedtuple("_Entry", "symbol score adtv close momentum atr stop sigma")


def propose(as_of, market, universe):
    """The stocks to buy on as_of, best first.

    market is {"db_path", "ref_dir"}; universe is {"adtv_window_days",
    "min_adtv", "turnover_unit_size", "min_listing_age_trading_days", "exclude_surveillance",
    "surveillance"} (surveillance: the session's set of listed symbols, or
    None). Each proposal is a dict with
    symbol, rank, reference_price, stop and details (JSON text). Empty when
    as_of is not a signal day or the calendar is shorter than ret_long sessions.
    """
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    if not is_signal_day(db_path, as_of):
        return []
    calendar = reader.sessions(db_path, as_of)
    if len(calendar) < PARAMS["ret_long"]:
        return []
    window_start = calendar[-PARAMS["ret_long"]]
    seen = _seen(db_path, ref_dir, as_of, universe, window_start)
    if not seen:
        return []
    median, calm = ranking.calm_cut({name: s.sigma for name, s in seen.items()})
    entries = (_entry(name, seen[name], universe["turnover_unit_size"]) for name in calm)
    best = ranking.top_ranked([e for e in entries if e is not None])
    return [_proposal(rank, entry, median) for rank, entry in best]


def _seen(db_path, ref_dir, as_of, universe, window_start):
    """The eligible stocks with enough history, as {symbol: _Seen}."""
    market = {"db_path": db_path, "ref_dir": ref_dir}
    found = {}
    for symbol, bars in universe_rules.eligible_stocks(
        as_of, market, universe, _HISTORY_DAYS
    ):
        closes = candidate.history(bars, window_start)
        if closes is None:
            continue
        found[symbol] = _Seen(bars, closes, candidate.sigma(closes))
    return found


def _entry(symbol, seen, turnover_unit_size):
    """A calm stock's numbers for ranking, or None if it does not qualify."""
    momentum = candidate.momentum(seen.closes)
    if momentum is None:
        return None
    close = seen.closes[-1]
    stop = exits.initial_stop(EXIT["rule"], EXIT["params"], close, seen.bars)
    if stop is None:
        return None
    atr = candidate.average_true_range(seen.bars)
    adtv = universe_rules.adtv(
        [bar.close_raw for bar in seen.bars],
        [bar.volume_raw for bar in seen.bars],
        PARAMS["tie_adtv_sessions"],
        turnover_unit_size,
    )
    return _Entry(symbol, momentum.score, adtv, close, momentum, atr, stop, seen.sigma)


def _proposal(rank, entry, median):
    details = {
        "score": entry.score,
        "ret": entry.momentum.ret,
        "vol": entry.momentum.vol,
        "atr": entry.atr,
        "stop_distance": entry.stop.distance,
        "sigma252": entry.sigma,
        "median_sigma252": median,
    }
    return {
        "symbol": entry.symbol,
        "rank": rank,
        "reference_price": entry.close,
        "stop": entry.stop.price,
        "details": json.dumps(details),
    }
