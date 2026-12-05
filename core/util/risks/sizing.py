"""Position sizing."""

import math
from collections import namedtuple

OK = "OK"
NONPOSITIVE_RISK = "NONPOSITIVE_RISK"
SIZE_ZERO = "SIZE_ZERO"

Size = namedtuple("Size", "shares risk_per_share risk_amount position_value reason")


def size_position(equity, risk_pct, entry, stop, cash=None):
    """The shares to buy so that a fall to the stop loses risk_pct of equity.

    If cash is given, the shares must also be affordable out of it.
    """
    for name, value in (("equity", equity), ("risk_pct", risk_pct), ("entry", entry)):
        if not (math.isfinite(value) and value > 0):
            raise ValueError(f"{name} must be a finite number above 0, not {value}")
    if not math.isfinite(stop):
        raise ValueError(f"stop must be a finite number, not {stop}")

    risk_per_share = entry - stop
    if risk_per_share <= 0:
        return Size(0, risk_per_share, 0.0, 0.0, NONPOSITIVE_RISK)

    shares = math.floor(equity * risk_pct / 100 / risk_per_share)
    if cash is not None:
        shares = min(shares, math.floor(cash / entry))
    if shares < 1:
        return Size(0, risk_per_share, 0.0, 0.0, SIZE_ZERO)
    return Size(shares, risk_per_share, shares * risk_per_share, shares * entry, OK)
