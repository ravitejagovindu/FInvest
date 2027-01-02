"""Equal-weight position sizing: each position is a fixed share of equity."""

import math

from .sizing import NONPOSITIVE_RISK, OK, SIZE_ZERO, Size

NOT_ENOUGH_CASH = "NOT_ENOUGH_CASH"


def size_equal_weight(params, equity, risk_pct, entry, stop, cash=None):
    """The shares to buy so that the position is 100 / params["slots"] percent of equity.

    If cash is given, the shares must also be affordable out of it; with
    params["min_fill_pct"], a buy that the cash cuts below that percent of its
    full size is refused, reason NOT_ENOUGH_CASH (without it, a cut is accepted
    down to one share). risk_pct is
    not used; it is there so every sizing rule is called the same way. The
    risk_per_share is entry minus stop; a stop at or above the entry is refused.
    """
    slots = params["slots"]
    if isinstance(slots, bool) or not isinstance(slots, int) or slots < 1:
        raise ValueError(f"slots must be a whole number above 0, not {slots}")
    for name, value in (("equity", equity), ("entry", entry)):
        if not (math.isfinite(value) and value > 0):
            raise ValueError(f"{name} must be a finite number above 0, not {value}")
    if not math.isfinite(stop):
        raise ValueError(f"stop must be a finite number, not {stop}")

    risk_per_share = entry - stop
    if risk_per_share <= 0:
        return Size(0, risk_per_share, 0.0, 0.0, NONPOSITIVE_RISK)

    shares = math.floor(equity / slots / entry)
    full = shares
    if cash is not None:
        shares = min(shares, math.floor(cash / entry))
        minimum = params.get("min_fill_pct")
        if minimum is not None and full >= 1 and shares < full * minimum / 100:
            return Size(0, risk_per_share, 0.0, 0.0, NOT_ENOUGH_CASH)
    if shares < 1:
        return Size(0, risk_per_share, 0.0, 0.0, SIZE_ZERO)
    return Size(shares, risk_per_share, shares * risk_per_share, shares * entry, OK)
