"""Exit rules, chosen by the name in a strategy's settings."""

from collections import namedtuple

from .review_exit import _review_initial_stop, _review_step
from .step_down import _step_down_initial_state, _step_down_initial_stop, _step_down_step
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


def step(name, params, context):
    """Move the rule on by one day: its Step for the Context given.

    The rule's answer is checked here, so that the engine can rely on it: stop
    is a number, sell is None or a non-empty text, keep is None or a number
    above 0 and below 1.
    """
    result = _rule(name).step(params, context)
    if isinstance(result.stop, bool) or not isinstance(result.stop, (int, float)):
        raise ValueError(f"exit rule {name!r} gave the stop {result.stop!r}, not a price")
    if result.sell is not None and not (isinstance(result.sell, str) and result.sell):
        raise ValueError(f"exit rule {name!r} gave the sell reason {result.sell!r}")
    keep = result.keep
    if keep is not None and (
        isinstance(keep, bool) or not isinstance(keep, (int, float)) or not 0 < keep < 1
    ):
        raise ValueError(f"exit rule {name!r} gave keep {keep!r}, not None or between 0 and 1")
    return result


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
    "review_exit": _Rule(
        _review_initial_stop,
        _trailing_initial_state,
        _review_step,
        _trailing_apply_price_factor,
    ),
    "step_down": _Rule(
        _step_down_initial_stop,
        _step_down_initial_state,
        _step_down_step,
        _trailing_apply_price_factor,
    ),
}


def _rule(name):
    try:
        return _RULES[name]
    except KeyError:
        known = ", ".join(sorted(_RULES))
        raise ValueError(f"unknown exit rule {name!r}; known: {known}") from None
