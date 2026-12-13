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


def performance(acct, daily, benchmark, benchmark_name, figures):
    """The account against its market's benchmark index, with its own figures.

    acct as the door returns it, its daily rows (oldest first), and the
    benchmark closes from its first daily date to its last ([{"date", "close"}]);
    benchmark_name is the index's name; figures are the account's own
    performance figures as the door returns them (door.account_performance).
    """
    start = acct["start_capital"]
    result = {
        "start_capital": start,
        "value": figures["value"],
        "return_pct": figures["return_pct"],
        "benchmark_name": benchmark_name,
        "benchmark_return_pct": None,
        "curve": [],
        "drawdown_now_pct": figures["drawdown_now_pct"],
        "drawdown_worst_pct": figures["drawdown_worst_pct"],
    }
    if not daily:
        return result
    closes = {row["date"]: row["close"] for row in benchmark}
    base = closes.get(daily[0]["date"])
    last = closes.get(daily[-1]["date"])
    if base is not None and last is not None:
        result["benchmark_return_pct"] = _pct(last - base, base)

    for row in daily:
        close = closes.get(row["date"])
        result["curve"].append(
            {
                "date": row["date"],
                "account": _money(row["equity"]),
                "benchmark": None
                if close is None or not base
                else _money(close / base * start),
            }
        )
    return result


def trade(row):
    result = dict(row)
    entry, exit_ = row.get("entry_price"), row.get("exit_price")
    result["return_pct"] = (
        None if entry is None or exit_ is None else _pct(exit_ - entry, entry)
    )
    return result
