"""Whether the book has no room left for another position."""

import math

from .caps import _field


def caps_full(limits, equity, open_positions):
    """True when the position limit or the total-risk limit has been reached.

    limits and open_positions have the same shapes as for check_caps.
    """
    if len(open_positions) >= _field(limits, "max_positions"):
        return True
    if not (math.isfinite(equity) and equity > 0):
        raise ValueError(f"equity must be a finite number above 0, not {equity}")
    total_risk = sum(_field(p, "risk_amount") for p in open_positions)
    # Multiplying first keeps a value exactly on a limit from rounding below it.
    return total_risk * 100 / equity >= float(_field(limits, "max_total_risk_pct"))
