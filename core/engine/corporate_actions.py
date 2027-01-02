"""Rescaling a held position for splits and bonuses."""

import json
import math

from core.util.exits import api as exits

CORPORATE_ACTION_HOLD = "CORPORATE_ACTION_HOLD"

# Keeps float noise from losing a whole share.
_SHARE_TOLERANCE = 1e-9


def apply_actions(position, actions, open_price):
    """The position after its due actions, applied in the order given.

    open_price is today's open, the new price basis. Returns the new position,
    the cash paid for fractional shares and the flags raised. The position
    passed in is not changed.
    """
    position = dict(position)
    cash = 0.0
    flags = []
    for action in actions:
        factor = action.factor
        if factor is None:
            flags.append(CORPORATE_ACTION_HOLD)
            continue
        for column in ("entry_price", "initial_stop", "live_stop", "last_close"):
            position[column] *= factor
        exact = position["shares_remaining"] / factor
        whole = _whole_shares(exact)
        fraction = max(exact - whole, 0.0)
        position["shares_remaining"] = whole
        position["shares_initial"] = _whole_shares(position["shares_initial"] / factor)
        pending = position.get("pending_exit_shares")
        if pending is not None:
            position["pending_exit_shares"] = min(
                _whole_shares(pending / factor), whole
            )
        state = exits.apply_price_factor(
            position["exit_rule"], json.loads(position["exit_state"]), factor
        )
        position["exit_state"] = json.dumps(state)
        position["trailing_reference"] = state.get("highest_close")
        cash += fraction * open_price
    if cash:
        # Once, after all the actions: each fraction is in its own share basis, so
        # the total cash is restated as shares at today's open and the final entry.
        position["gross_pnl"] += cash / open_price * (open_price - position["entry_price"])
    return position, cash, flags


def _whole_shares(shares):
    return math.floor(shares + _SHARE_TOLERANCE)
