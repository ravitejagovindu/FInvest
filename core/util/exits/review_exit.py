"""A wide trailing ATR stop, and a sale when the strategy no longer picks the stock.

The stop is the trailing_atr_floor rule's with no percentage floor. The sale
follows the strategy's latest note for the stock, when it is dated on or after
the buy and says the stock is not picked.
"""

from . import trailing_atr_floor as trailing
from .types import ATR_UNAVAILABLE, Step

NOT_PICKED = "NOT_PICKED"
# The note value that means the strategy no longer picks the stock.
NOT_PICKED_NOTE = "not picked"


def _no_floor(params):
    return {**params, "floor_pct": 0.0}


def _review_initial_stop(params, close, bars):
    return trailing._trailing_initial_stop(_no_floor(params), close, bars)


def _review_step(params, context):
    held = context.position
    result = trailing._trailing_step(_no_floor(params), context)
    # With no ATR the trailing maths has no distance, so the rule has no stop to give.
    stop = held.live_stop if ATR_UNAVAILABLE in result.flags else result.stop
    note = context.note
    sell = None
    if note is not None and note.date >= held.entry_date and note.value == NOT_PICKED_NOTE:
        sell = NOT_PICKED
    return Step(stop, sell, result.state, result.flags)
