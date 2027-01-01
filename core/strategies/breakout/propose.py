"""The daily pass: the stocks that broke out today, ranked by today's traded value."""

import json
import math
from collections import namedtuple

from core.data.market import reader
from core.util.exits import api as exits
from core.util.indicators import api as indicators
from core.util.universe import api as universe_rules

from .config import DETAILS_ATR_PERIOD, EXIT, HISTORY_DAYS, PARAMS
from .signal_day import is_signal_day

_Entry = namedtuple("_Entry", "symbol ratio adtv close prior_high atr stop")


def propose(as_of, market, universe):
    """The stocks to buy on as_of, best first.

    market is {"db_path", "ref_dir", "index_symbol"}; universe is the market's
    universe settings plus "turnover_unit_size" and "surveillance". Each proposal is
    a dict with symbol, rank, reference_price, stop and details (JSON text). Only
    today's signals are proposed. Empty when as_of is not a session, or the calendar
    is shorter than high_sessions + fresh_sessions + 1 sessions.
    """
    db_path = market["db_path"]
    if not is_signal_day(db_path, as_of, market["index_symbol"]):
        return []
    calendar = reader.sessions(db_path, as_of, index_symbol=market["index_symbol"])
    needed = PARAMS["high_sessions"] + PARAMS["fresh_sessions"] + 1
    if len(calendar) < needed:
        return []
    window_start = calendar[-needed]
    entries = []
    for symbol, bars in universe_rules.eligible_stocks(as_of, market, universe, HISTORY_DAYS):
        entry = _entry(symbol, bars, window_start, universe["turnover_unit_size"])
        if entry is not None:
            entries.append(entry)
    entries.sort(key=lambda e: (-e.ratio, -e.adtv, e.symbol))
    count = PARAMS["hold"] + PARAMS["spare"]
    return [_proposal(count - place, entry) for place, entry in enumerate(entries[:count])]


def _entry(symbol, bars, window_start, unit_size):
    """A stock's numbers if it broke out today and not in the sessions before, else None."""
    high, fresh, value = PARAMS["high_sessions"], PARAMS["fresh_sessions"], PARAMS["value_sessions"]
    needed = high + fresh + 1
    if len(bars) < needed:
        return None
    if sum(bar.trade_date >= window_start for bar in bars) < PARAMS["min_closes"]:
        return None
    closes = [bar.close for bar in bars[-needed:]]
    if not all(math.isfinite(close) and close > 0 for close in closes):
        return None
    prior_high = max(closes[-1 - high: -1])
    if not closes[-1] > prior_high:
        return None
    for back in range(1, fresh + 1):
        day = len(closes) - 1 - back
        if closes[day] > max(closes[day - high: day]):
            return None
    traded = [bar.close_raw * bar.volume_raw for bar in bars]
    base = sum(traded[-1 - value: -1]) / value
    if not (math.isfinite(base) and base > 0):
        return None
    ratio = traded[-1] / base
    if not math.isfinite(ratio):
        return None
    adtv = universe_rules.adtv(
        [bar.close_raw for bar in bars], [bar.volume_raw for bar in bars], value, unit_size
    )
    close = closes[-1]
    stop = exits.initial_stop(EXIT["rule"], EXIT["params"], close, bars)
    if stop is None:
        return None
    atr = indicators.atr(
        [bar.high for bar in bars],
        [bar.low for bar in bars],
        [bar.close for bar in bars],
        DETAILS_ATR_PERIOD,
    )
    return _Entry(symbol, ratio, adtv, close, prior_high, atr, stop)


def _proposal(rank, entry):
    details = {
        "value_ratio": entry.ratio,
        "prior_high": entry.prior_high,
        "atr": entry.atr,
        "stop_distance": entry.stop.distance,
    }
    return {
        "symbol": entry.symbol,
        "rank": rank,
        "reference_price": entry.close,
        "stop": entry.stop.price,
        "details": json.dumps(details),
    }
