"""The quarterly pass: the pool of stocks ranked 101 to 250 by traded value, their scores, the picks and the notes."""

import json
import math
from collections import namedtuple

from core.data.market import reader
from core.util.exits import api as exits
from core.util.indicators import api as indicators
from core.util.universe import api as universe_rules

from .config import DETAILS_ATR_PERIOD, EXIT, HISTORY_DAYS, PARAMS
from .signal_day import is_signal_day, quarter_start

PICKED = "picked"
NOT_PICKED = "not picked"

# (market database, index, review date, universe settings) -> the review's proposals.
_QUARTER_LISTS = {}

_Entry = namedtuple("_Entry", "symbol score adtv close ret vol atr stop")


def propose(as_of, market, universe):
    """The stocks to buy on as_of, best first.

    market is {"db_path", "ref_dir", "index_symbol"}; universe is the market's
    universe settings (this strategy's own over them) plus "turnover_unit_size" and
    "surveillance". Each proposal
    is a dict with symbol, rank, reference_price, stop and details (JSON text).
    On a signal day: the review's top hold + spare; empty if the calendar is shorter
    than ret_long sessions. On other days: empty, or with fill_daily the quarter's
    review list (those with a bar and eligible today), in the review's rank order.
    """
    db_path = market["db_path"]
    if is_signal_day(db_path, as_of, market["index_symbol"]):
        return _review_list(as_of, market, universe)
    if not PARAMS["fill_daily"]:
        return []
    return _fill(as_of, market, universe)


def _review_list(as_of, market, universe):
    """The review's proposals on a signal day, or [] if the calendar is too short."""
    db_path = market["db_path"]
    calendar = reader.sessions(db_path, as_of, index_symbol=market["index_symbol"])
    if len(calendar) < PARAMS["ret_long"]:
        return []
    window_start = calendar[-PARAMS["ret_long"]]
    traded = []
    for symbol, bars in universe_rules.eligible_stocks(as_of, market, universe, HISTORY_DAYS):
        value = universe_rules.adtv(
            [bar.close_raw for bar in bars],
            [bar.volume_raw for bar in bars],
            PARAMS["traded_sessions"],
            universe["turnover_unit_size"],
        )
        if value is not None:
            traded.append((value, symbol, bars))
    traded.sort(key=lambda item: (-item[0], item[1]))
    pool = traded[PARAMS["rank_from"] - 1: PARAMS["rank_to"]]
    entries = (_entry(symbol, bars, value, window_start) for value, symbol, bars in pool)
    ordered = sorted(
        (e for e in entries if e is not None), key=lambda e: (-e.score, -e.adtv, e.symbol)
    )
    count = PARAMS["hold"] + PARAMS["spare"]
    return [_proposal(count - place, entry) for place, entry in enumerate(ordered[:count])]


def _fill(as_of, market, universe):
    """Between reviews: the quarter's review list, in its rank order, for the stocks that
    have a bar today and are eligible today, priced and stopped from today's bars."""
    db_path = market["db_path"]
    calendar = reader.sessions(db_path, as_of, index_symbol=market["index_symbol"])
    if not calendar or calendar[-1] != as_of:
        return []
    review_date = next((day for day in calendar if day[:7] == quarter_start(as_of)), None)
    if review_date is None or review_date == calendar[0]:
        return []
    listed = _quarter_list(review_date, market, universe)
    if not listed:
        return []
    by_symbol = {p["symbol"]: p for p in listed}
    found = universe_rules.eligible_among(list(by_symbol), as_of, market, universe, HISTORY_DAYS)
    today = {symbol: bars for symbol, bars in found}
    proposals = []
    for symbol, review in by_symbol.items():
        bars = today.get(symbol)
        if bars is None:
            continue
        close = bars[-1].close
        if not (math.isfinite(close) and close > 0):
            continue
        stop = exits.initial_stop(EXIT["rule"], EXIT["params"], close, bars)
        if stop is None:
            continue
        atr = indicators.atr(
            [bar.high for bar in bars],
            [bar.low for bar in bars],
            [bar.close for bar in bars],
            DETAILS_ATR_PERIOD,
        )
        details = {**json.loads(review["details"]), "atr": atr, "stop_distance": stop.distance}
        proposals.append({
            "symbol": symbol,
            "rank": review["rank"],
            "reference_price": close,
            "stop": stop.price,
            "details": json.dumps(details),
        })
    return proposals


def _quarter_list(review_date, market, universe):
    """The review's list, worked out once per review and kept in this process."""
    settings = repr(sorted((k, v) for k, v in universe.items() if k != "surveillance"))
    key = (market["db_path"], market["index_symbol"], review_date, settings)
    if key not in _QUARTER_LISTS:
        if len(_QUARTER_LISTS) >= 4:
            _QUARTER_LISTS.pop(next(iter(_QUARTER_LISTS)))
        as_of_universe = {
            **universe,
            "surveillance": reader.surveillance(
                market["db_path"], review_date, market["index_symbol"],
                market.get("surveillance_lists"),
            ),
        }
        _QUARTER_LISTS[key] = _review_list(review_date, market, as_of_universe)
    return _QUARTER_LISTS[key]


def notes(as_of, market, universe, proposals, held):
    """On a review day, "picked" or "not picked" for every stock held.

    A held stock is picked when it is one of the proposals (by its newest name), so
    with spare proposals it is not picked only when it falls out of hold + spare (or
    out of the pool).
    Not a review day: no notes.
    """
    if not is_signal_day(market["db_path"], as_of, market["index_symbol"]):
        return {}
    ref_dir = market["ref_dir"]
    picks = {reader.newest_name(ref_dir, p["symbol"]) for p in proposals}
    return {
        symbol: PICKED if reader.newest_name(ref_dir, symbol) in picks else NOT_PICKED
        for symbol in held
    }


def _entry(symbol, bars, adtv, window_start):
    """A stock's numbers for ranking, or None if it does not qualify."""
    needed = PARAMS["ret_long"] + 1
    if len(bars) < needed:
        return None
    if sum(bar.trade_date >= window_start for bar in bars) < PARAMS["min_closes"]:
        return None
    closes = [bar.close for bar in bars[-needed:]]
    if not all(math.isfinite(close) and close > 0 for close in closes):
        return None
    recent = PARAMS["ret_long"] - PARAMS["ret_skip"]
    ret = indicators.total_return(closes[recent], closes[0])
    if not ret > 0:
        return None
    vol = indicators.log_return_volatility(closes[: recent + 1])
    if not (math.isfinite(vol) and vol > 0):
        return None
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
    return _Entry(symbol, ret / vol, adtv, close, ret, vol, atr, stop)


def _proposal(rank, entry):
    details = {
        "score": entry.score,
        "ret": entry.ret,
        "vol": entry.vol,
        "atr": entry.atr,
        "stop_distance": entry.stop.distance,
        "traded_value": entry.adtv,
    }
    return {
        "symbol": entry.symbol,
        "rank": rank,
        "reference_price": entry.close,
        "stop": entry.stop.price,
        "details": json.dumps(details),
    }
