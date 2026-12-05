"""Exit rules, chosen by the name in a strategy's settings.

A rule's numbers come from the strategy; there are no defaults here. State is a
plain mapping, and the functions return a new one rather than changing it.
"""

from collections import namedtuple

from core.util.indicators import indicators

ATR_UNAVAILABLE = "ATR_UNAVAILABLE"

# new_stop is None when the live stop does not change.
Step = namedtuple("Step", "new_stop state flags")


def initial_state(name, entry_price):
    """The rule's state for a new position."""
    return _rule(name).initial_state(entry_price)


def step(name, params, live_stop, state, close, highs, lows, closes):
    """Move the rule on by one day.

    close is the day's close; highs, lows and closes are the recent adjusted
    bars, oldest first.
    """
    return _rule(name).step(params, live_stop, state, close, highs, lows, closes)


def apply_price_factor(name, state, factor):
    """The rule's state after a split or bonus with the given price factor."""
    return _rule(name).apply_price_factor(state, factor)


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


_Rule = namedtuple("_Rule", "initial_state step apply_price_factor")

_RULES = {
    "trailing_atr_floor": _Rule(
        _trailing_initial_state, _trailing_step, _trailing_apply_price_factor
    ),
}


def _rule(name):
    try:
        return _RULES[name]
    except KeyError:
        known = ", ".join(sorted(_RULES))
        raise ValueError(f"unknown exit rule {name!r}; known: {known}") from None
