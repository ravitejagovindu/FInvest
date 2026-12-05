"""Portfolio caps."""

import math
from collections.abc import Mapping


def check_caps(limits, equity, open_positions, sector, position_value, risk_amount):
    """None if the new trade fits the limits, else the reason for the first breach.

    limits holds max_positions, max_total_risk_pct and max_sector_pct; each open
    position holds risk_amount, sector and position_value. Both may be mappings
    or records with those attributes.
    """
    count = len(open_positions) + 1
    max_positions = _field(limits, "max_positions")
    if count > max_positions:
        return f"BLOCKED_BY_RISK(positions:{count}>{max_positions})"

    if not (math.isfinite(equity) and equity > 0):
        raise ValueError(f"equity must be a finite number above 0, not {equity}")
    total_risk = sum(_field(p, "risk_amount") for p in open_positions) + risk_amount
    # Multiplying first keeps a value exactly on a limit from rounding above it.
    total_risk_pct = total_risk * 100 / equity
    max_total_risk_pct = float(_field(limits, "max_total_risk_pct"))
    if total_risk_pct > max_total_risk_pct:
        return (
            f"BLOCKED_BY_RISK(total_risk:{total_risk_pct:.1f}%>{max_total_risk_pct}%)"
        )

    if sector:  # equity is already known to be above 0
        held = sum(
            _field(p, "position_value")
            for p in open_positions
            if _field(p, "sector") == sector
        )
        sector_pct = (held + position_value) * 100 / equity
        max_sector_pct = float(_field(limits, "max_sector_pct"))
        if sector_pct > max_sector_pct:
            return f"BLOCKED_BY_RISK(sector_{sector}:{sector_pct:.1f}%>{max_sector_pct}%)"
    return None


def _field(record, name):
    return record[name] if isinstance(record, Mapping) else getattr(record, name)
