"""The review pass (the pool of stocks ranked 101 to 250 by traded value, their scores, the picks) and the weekly notes."""

import json
import math
from collections import namedtuple

from core.data.market import reader
from core.util.exits import api as exits
from core.util.indicators import api as indicators
from core.util.universe import api as universe_rules

from .config import DETAILS_ATR_PERIOD, EXIT, HISTORY_DAYS, PARAMS
from .signal_day import is_check_day, is_signal_day, review_month


# (market database, index, review date, universe settings) -> the review's proposals.
_REVIEW_LISTS = {}

_Entry = namedtuple("_Entry", "symbol score adtv close ret vol atr stop")


def propose(as_of, market, universe):
    """The stocks to buy on as_of, best first.

    market is {"db_path", "ref_dir", "index_symbol"}; universe is the market's
    universe settings (this strategy's own over them) plus "turnover_unit_size" and
    "surveillance". Each proposal
    is a dict with symbol, rank, reference_price, stop and details (JSON text).
    On a signal day: the review's top hold + spare; empty if the calendar is shorter
    than ret_long sessions. On other days: empty, or with fill_daily the current
    review's list (those with a bar and eligible today), in the review's rank order.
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
    """Between reviews: the current review's list, in its rank order, for the stocks that
    have a bar today and are eligible today, priced and stopped from today's bars."""
    db_path = market["db_path"]
    calendar = reader.sessions(db_path, as_of, index_symbol=market["index_symbol"])
    if not calendar or calendar[-1] != as_of:
        return []
    review_date = next((day for day in calendar if day[:7] == review_month(as_of)), None)
    if review_date is None or review_date == calendar[0]:
        return []
    listed = _kept_list(review_date, market, universe)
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


def _kept_list(review_date, market, universe):
    """The review's list, worked out once per review and kept in this process."""
    settings = repr(sorted((k, v) for k, v in universe.items() if k != "surveillance"))
    key = (market["db_path"], market["index_symbol"], review_date, settings)
    if key not in _REVIEW_LISTS:
        if len(_REVIEW_LISTS) >= 4:
            _REVIEW_LISTS.pop(next(iter(_REVIEW_LISTS)))
        as_of_universe = {
            **universe,
            "surveillance": reader.surveillance(
                market["db_path"], review_date, market["index_symbol"],
                market.get("surveillance_lists"),
            ),
        }
        _REVIEW_LISTS[key] = _review_list(review_date, market, as_of_universe)
    return _REVIEW_LISTS[key]


def notes(as_of, market, universe, proposals, held):
    """On a check day (the first session of an ISO week), the count of warning signs
    for every stock held that has a bar today; other days, no notes.

    The signs: the close is below its average of average_sessions closes; its return
    over the last compare_sessions sessions is lower than Nifty 50's over the same
    dates (the stock's last close on or before the first date); it is not in the
    latest monthly review's list (on a review day, that day's proposals). A sign that
    cannot be worked out (too few bars) is not counted.
    """
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    if not held or not is_check_day(db_path, as_of, market["index_symbol"]):
        return {}
    calendar = reader.sessions(db_path, as_of, index_symbol=market["index_symbol"])

    first_date, index_return = None, None
    if len(calendar) > PARAMS["compare_sessions"]:
        first_date = calendar[-1 - PARAMS["compare_sessions"]]
        index_return = _return_since(
            reader.bars(db_path, ref_dir, market["index_symbol"], as_of), first_date
        )

    if is_signal_day(db_path, as_of, market["index_symbol"]):
        listed = proposals
    else:
        review_date = next((day for day in calendar if day[:7] == review_month(as_of)), None)
        listed = [] if review_date is None or review_date == calendar[0] else _kept_list(
            review_date, market, universe
        )
    picks = {reader.newest_name(ref_dir, p["symbol"]) for p in listed}

    given = {}
    for symbol in sorted(held):
        bars = reader.bars(db_path, ref_dir, symbol, as_of)
        if not bars or bars[-1].trade_date != as_of:
            continue
        closes = [bar.close for bar in bars]
        signs = 0
        average = indicators.moving_average(closes, PARAMS["average_sessions"])
        if average is not None and closes[-1] < average:
            signs += 1
        if index_return is not None:
            own = _return_since(bars, first_date)
            if own is not None and own < index_return:
                signs += 1
        if reader.newest_name(ref_dir, symbol) not in picks:
            signs += 1
        given[symbol] = signs
    return given


def _return_since(bars, first_date):
    """The return from the last close on or before first_date to the last close, or
    None if there is no close that early."""
    earlier = [bar.close for bar in bars if bar.trade_date <= first_date]
    if not earlier or not bars or not (earlier[-1] > 0):
        return None
    return indicators.total_return(bars[-1].close, earlier[-1])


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
