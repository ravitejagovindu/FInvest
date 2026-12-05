"""Position sizing, portfolio caps, trading costs and R-multiples."""

import math
from collections import namedtuple
from collections.abc import Mapping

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


def buy_cost(value, costs):
    """The charges on a buy order of the given value, in rupees."""
    return value * (
        costs["stt_buy_pct"] + costs["stamp_duty_buy_pct"]
    ) / 100 + _brokerage_and_fees(value, costs)


def sell_cost(value, costs):
    """The charges on a sell order of the given value, in rupees."""
    return (
        value * costs["stt_sell_pct"] / 100
        + costs["dp_charge_per_sell_inr"]
        + _brokerage_and_fees(value, costs)
    )


def initial_risk(shares_initial, entry, initial_stop):
    """The money at risk when the position was opened."""
    return shares_initial * (entry - initial_stop)


def r_multiple(profit, initial_risk_amount):
    """Profit in units of the initial risk, or 0.0 if there was none.

    Profit before costs gives gross R; profit after costs gives net R.
    """
    if initial_risk_amount > 0:
        return profit / initial_risk_amount
    return 0.0


def _brokerage_and_fees(value, costs):
    """Brokerage and exchange and SEBI fees, with GST on them."""
    fees = value * (costs["exchange_txn_pct"] + costs["sebi_fee_pct"]) / 100
    return (costs["brokerage_per_order_inr"] + fees) * (1 + costs["gst_pct"] / 100)


def _field(record, name):
    return record[name] if isinstance(record, Mapping) else getattr(record, name)
