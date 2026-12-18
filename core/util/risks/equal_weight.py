"""Equal-weight position sizing: each position is a fixed share of equity."""

import math

from .sizing import NONPOSITIVE_RISK, OK, SIZE_ZERO, Size


def size_equal_weight(params, equity, risk_pct, entry, stop, cash=None):
    """The shares to buy so that the position is params["weight_pct"] percent of equity.

    If cash is given, the shares must also be affordable out of it. risk_pct is
    not used; it is there so every sizing rule is called the same way. The
    risk_per_share is entry minus stop; a stop at or above the entry is refused.
    """
    weight_pct = params["weight_pct"]
    for name, value in (("equity", equity), ("weight_pct", weight_pct), ("entry", entry)):
        if not (math.isfinite(value) and value > 0):
            raise ValueError(f"{name} must be a finite number above 0, not {value}")
    if not math.isfinite(stop):
        raise ValueError(f"stop must be a finite number, not {stop}")

    risk_per_share = entry - stop
    if risk_per_share <= 0:
        return Size(0, risk_per_share, 0.0, 0.0, NONPOSITIVE_RISK)

    shares = math.floor(equity * weight_pct / 100 / entry)
    if cash is not None:
        shares = min(shares, math.floor(cash / entry))
    if shares < 1:
        return Size(0, risk_per_share, 0.0, 0.0, SIZE_ZERO)
    return Size(shares, risk_per_share, shares * risk_per_share, shares * entry, OK)
