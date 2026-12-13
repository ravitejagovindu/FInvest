"""The figures the backend adds to door data. Pure functions, no I/O.

Door fields are never removed or renamed. A figure that cannot be worked out
is None. Percentages are rounded to 2 decimals, money figures to 2 decimals.
"""


def _pct(part, whole):
    if part is None or whole is None or whole == 0:
        return None
    return round(part / whole * 100, 2)


def _money(value):
    return None if value is None else round(value, 2)


def account(acct, daily, positions):
    """acct as the door returns it, its daily rows (oldest first), its positions."""
    result = dict(acct)
    latest = acct.get("latest_daily")
    result["value"] = None if latest is None else latest["equity"]
    result["cash"] = None if latest is None else latest["cash"]
    result["invested"] = None if latest is None else latest["holdings_value"]
    result["holdings_count"] = acct["open_position_count"]

    result["day_pct"] = None
    if len(daily) >= 2:
        result["day_pct"] = _pct(daily[-1]["equity"] - daily[-2]["equity"], daily[-2]["equity"])

    result["gain_amount"] = None
    result["gain_pct"] = None
    result["risk_used_pct"] = None
    if latest is not None:
        gain = latest["equity"] - acct["start_capital"]
        result["gain_amount"] = _money(gain)
        result["gain_pct"] = _pct(gain, acct["start_capital"])
        risk = sum(p.get("risk_amount") or 0 for p in positions)
        result["risk_used_pct"] = _pct(risk, latest["equity"])
    return result


def position(pos):
    result = dict(pos)
    entry, shares, last = pos["entry_price"], pos["shares_remaining"], pos["last_close"]
    first, current = pos["initial_stop"], pos["live_stop"]
    result["invested"] = _money(entry * shares)
    result["current_value"] = None if last is None else _money(last * shares)
    result["pnl_amount"] = None if last is None else _money((last - entry) * shares)
    result["pnl_pct"] = None if last is None else _pct(last - entry, entry)
    result["first_stop"] = first
    result["current_stop"] = current
    result["stop_increment"] = _money(current - first)
    result["distance_to_stop_pct"] = None if last is None else _pct(last - current, last)
    return result


def suggestion(ticket):
    result = dict(ticket)
    planned, bought = ticket.get("shares_planned"), ticket.get("shares_bought")
    result["reduced"] = bool(
        planned is not None and bought is not None and bought < planned
    )
    return result


def trade(row):
    result = dict(row)
    entry, exit_ = row.get("entry_price"), row.get("exit_price")
    result["return_pct"] = (
        None if entry is None or exit_ is None else _pct(exit_ - entry, entry)
    )
    return result
