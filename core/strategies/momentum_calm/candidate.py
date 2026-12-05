"""One stock's history checks and numbers.

Bars are the reader's records, oldest first, the last one dated the signal day.
"""

import math
from collections import namedtuple

from core.util.indicators import api as indicators

from .config import EXIT, PARAMS

Momentum = namedtuple("Momentum", "ret vol score")
Stop = namedtuple("Stop", "price distance")


def history(bars, window_start):
    """The last ret_long + 1 adjusted closes, or None if the history fails.

    The stock needs that many bars of its own, at least min_closes of them dated
    on or after window_start, and every one of the closes finite and above 0.
    """
    needed = PARAMS["ret_long"] + 1
    if len(bars) < needed:
        return None
    if sum(bar.trade_date >= window_start for bar in bars) < PARAMS["min_closes"]:
        return None
    closes = [bar.close for bar in bars[-needed:]]
    if not all(math.isfinite(close) and close > 0 for close in closes):
        return None
    return closes


def sigma(closes):
    """The volatility of the daily log returns over all the closes."""
    return indicators.log_return_volatility(closes)


def momentum(closes):
    """Return, volatility and score up to ret_skip sessions ago, or None.

    closes are those from history(). None unless the return is above 0 and the
    volatility is finite and above 0.
    """
    recent = PARAMS["ret_long"] - PARAMS["ret_skip"]
    ret = indicators.total_return(closes[recent], closes[0])
    if not ret > 0:
        return None
    vol = indicators.log_return_volatility(closes[: recent + 1])
    if not (math.isfinite(vol) and vol > 0):
        return None
    return Momentum(ret, vol, ret / vol)


def average_true_range(bars):
    """The ATR of the adjusted bars over the exit rule's period, or None."""
    return indicators.atr(
        [bar.high for bar in bars],
        [bar.low for bar in bars],
        [bar.close for bar in bars],
        EXIT["params"]["atr_period"],
    )


def initial_stop(close, atr):
    """The stop and its distance below the close, or None if it is not above 0."""
    params = EXIT["params"]
    distance = max(params["atr_mult"] * atr, params["floor_pct"] / 100 * close)
    price = close - distance
    if not price > 0:
        return None
    return Stop(price, distance)
