"""A wide ATR stop that never moves, and a sale in parts as warning signs come.

The strategy gives a note for a stock on its check days: the count of its own
warning signs. On a day with a note dated today, the rule adds one sign of its own
when the close is peak_fall_pct or more below the highest close since the buy.
Each time the signs are more than ever before (steps_done), the stock is sold
down to keep = 1 - signs / steps of the initial shares (STEP_DOWN), and with
steps signs all of it is sold (STEPPED_OUT). Fewer signs later change nothing:
nothing is bought back. Without a note dated today, only the stop acts.
"""

from . import trailing_atr_floor as trailing
from .types import Step

STEP_DOWN = "STEP_DOWN"
STEPPED_OUT = "STEPPED_OUT"


def _no_floor(params):
    return {**params, "floor_pct": 0.0}


def _step_down_initial_stop(params, close, bars):
    return trailing._trailing_initial_stop(_no_floor(params), close, bars)


def _step_down_initial_state(entry_price):
    return {"highest_close": entry_price, "steps_done": 0}


def _step_down_step(params, context):
    held = context.position
    close = context.bars[-1].close
    highest = max(held.state["highest_close"], close)
    done = held.state["steps_done"]
    state = {**held.state, "highest_close": highest}
    sell, keep = None, None

    note = context.note
    if note is not None and note.date == context.today:
        count = note.value
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"step_down: the note value {count!r} is not a count")
        signs = count + (1 if close <= highest * (1 - params["peak_fall_pct"] / 100) else 0)
        steps = params["steps"]
        if signs > done:
            state["steps_done"] = signs
            if signs >= steps:
                sell = STEPPED_OUT
            else:
                sell, keep = STEP_DOWN, 1 - signs / steps
    # The stop never moves.
    return Step(held.live_stop, sell, state, (), keep)
