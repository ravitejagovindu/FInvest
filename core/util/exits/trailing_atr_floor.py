"""The trailing ATR stop with a percentage floor.

A rule's numbers come from the strategy; there are no defaults here. State is a
plain mapping, and the functions return a new one rather than changing it.
"""

from core.util.indicators import api as indicators

from .types import ATR_UNAVAILABLE, InitialStop, Step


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


def _trailing_step(params, context):
    # Gives the stop only; it never says sell.
    held = context.position
    highs = [bar.high for bar in context.bars]
    lows = [bar.low for bar in context.bars]
    closes = [bar.close for bar in context.bars]
    close = closes[-1]
    atr = indicators.atr(highs, lows, closes, period=params["atr_period"])

    highest = max(held.state["highest_close"], close)
    distance = params["floor_pct"] / 100 * highest
    flags = ()
    if atr is None:
        flags = (ATR_UNAVAILABLE,)
    else:
        distance = max(params["atr_mult"] * atr, distance)
    candidate = highest - distance

    stop = candidate if candidate > held.live_stop else held.live_stop
    return Step(stop, None, {**held.state, "highest_close": highest}, flags)


def _trailing_apply_price_factor(state, factor):
    return {**state, "highest_close": state["highest_close"] * factor}
