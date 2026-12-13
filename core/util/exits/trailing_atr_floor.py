"""The trailing ATR stop with a percentage floor.

A rule's numbers come from the strategy; there are no defaults here. State is a
plain mapping, and the functions return a new one rather than changing it.
"""

from collections import namedtuple

from core.util.indicators import api as indicators

ATR_UNAVAILABLE = "ATR_UNAVAILABLE"

# new_stop is None when the live stop does not change.
Step = namedtuple("Step", "new_stop state flags")

# A new position's stop price and its distance below the close.
InitialStop = namedtuple("InitialStop", "price distance")


def _trailing_initial_stop(params, close, bars):
    atr = indicators.atr(
        [bar.high for bar in bars],
        [bar.low for bar in bars],
        [bar.close for bar in bars],
        params["atr_period"],
    )
    if atr is None:
        return None
    distance = max(params["atr_mult"] * atr, params["floor_pct"] / 100 * close)
    price = close - distance
    if not price > 0:
        return None
    return InitialStop(price, distance)


def _trailing_initial_state(entry_price):
    return {"highest_close": entry_price}


def _trailing_step(params, live_stop, state, close, highs, lows, closes):
    atr_mult = params["atr_mult"]
    floor_pct = params["floor_pct"]
    atr = indicators.atr(highs, lows, closes, period=params["atr_period"])

    highest = max(state["highest_close"], close)
    distance = floor_pct / 100 * highest
    flags = ()
    if atr is None:
        flags = (ATR_UNAVAILABLE,)
    else:
        distance = max(atr_mult * atr, distance)
    candidate = highest - distance

    new_stop = candidate if candidate > live_stop else None
    return Step(new_stop, {**state, "highest_close": highest}, flags)


def _trailing_apply_price_factor(state, factor):
    return {**state, "highest_close": state["highest_close"] * factor}
