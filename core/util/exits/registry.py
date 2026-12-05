"""Exit rules, chosen by the name in a strategy's settings."""

from collections import namedtuple

from .trailing_atr_floor import (
    _trailing_apply_price_factor,
    _trailing_initial_state,
    _trailing_step,
)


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
