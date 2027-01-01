"""The pass over all stocks, ending in the proposals."""

import json
import math
from collections import namedtuple

from core.data.market import reader
from core.util.exits import api as exits
from core.util.indicators import api as indicators
from core.util.universe import api as universe_rules

from . import candidate, ranking
from .config import DETAILS_ATR_PERIOD, EXIT, HISTORY_DAYS, PARAMS
from .signal_day import is_signal_day

# A stock that passed the history checks, and one that also qualified.
_Seen = namedtuple("_Seen", "bars closes sigma")
_Entry = namedtuple("_Entry", "symbol score adtv close momentum atr stop sigma")

# (market database, index, review date, universe settings) -> the review's proposals.
_REVIEW_LISTS = {}


def propose(as_of, market, universe):
    """The stocks to buy on as_of, best first.

    market is {"db_path", "ref_dir", "index_symbol"}; universe is {"adtv_window_days",
    "min_adtv", "turnover_unit_size", "min_listing_age_trading_days", "exclude_surveillance",
    "min_price", "max_gap_sessions", "surveillance"} (surveillance: the session's set of listed symbols, or
    None). Each proposal is a dict with
    symbol, rank, reference_price, stop and details (JSON text). Empty when
    as_of is not a signal day or the calendar is shorter than ret_long sessions.
    With fill_daily, on any other session: the month's review list, for the stocks
    with a bar and eligible today and closing above their close on the review day.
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
    seen = _seen(market, as_of, universe, window_start)
    if not seen:
        return []
    median, calm = ranking.calm_cut({name: s.sigma for name, s in seen.items()})
    entries = (_entry(name, seen[name], universe["turnover_unit_size"]) for name in calm)
    best = ranking.top_ranked([e for e in entries if e is not None])
    return [_proposal(rank, entry, median) for rank, entry in best]


def _fill(as_of, market, universe):
    """Between reviews: the month's review list, in its rank order, for the stocks that
    have a bar and are eligible today and closed above their review-day close, priced
    and stopped from today's bars."""
    db_path = market["db_path"]
    calendar = reader.sessions(db_path, as_of, index_symbol=market["index_symbol"])
    if not calendar or calendar[-1] != as_of:
        return []
    review_date = next((day for day in calendar if day[:7] == as_of[:7]), None)
    if review_date is None or review_date == calendar[0]:
        return []
    listed = _kept_list(review_date, market, universe)
    if not listed:
        return []
    by_symbol = {p["symbol"]: p for p in listed}
    found = universe_rules.eligible_among(list(by_symbol), as_of, market, universe, HISTORY_DAYS)
    proposals = []
    for symbol, bars in found:
        review = by_symbol[symbol]
        close = bars[-1].close
        if not (math.isfinite(close) and close > 0):
            continue
        review_bar = next((bar for bar in bars if bar.trade_date == review_date), None)
        if review_bar is None or not close > review_bar.close:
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

def _seen(market, as_of, universe, window_start):
    """The eligible stocks with enough history, as {symbol: _Seen}."""
    found = {}
    for symbol, bars in universe_rules.eligible_stocks(
        as_of, market, universe, HISTORY_DAYS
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
