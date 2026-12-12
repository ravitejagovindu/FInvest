"""Exit rules, chosen by the name in a strategy's settings."""

from collections import namedtuple

from .trailing_atr_floor import (
    _trailing_apply_price_factor,
    _trailing_initial_state,
    _trailing_initial_stop,
    _trailing_step,
)


def initial_stop(name, params, close, bars):
    """The rule's starting stop for a new position, or None.

    close is the signal-day close; bars are the recent adjusted bars (with
    high, low and close), oldest first, the last one the signal day. Returns
    the stop price and its distance below the close, or None when the rule
    cannot give a stop above 0.
    """
    return _rule(name).initial_stop(params, close, bars)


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


_Rule = namedtuple("_Rule", "initial_stop initial_state step apply_price_factor")

_RULES = {
    "trailing_atr_floor": _Rule(
        _trailing_initial_stop,
        _trailing_initial_state,
        _trailing_step,
        _trailing_apply_price_factor,
    ),
}


def _rule(name):
    try:
        return _RULES[name]
    except KeyError:
        known = ", ".join(sorted(_RULES))
        raise ValueError(f"unknown exit rule {name!r}; known: {known}") from None
