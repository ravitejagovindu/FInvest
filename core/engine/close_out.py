"""Closing every open position at the end of a backtest window."""

from .stepping import close_position

END_OF_WINDOW = "END_OF_WINDOW"


def close_all(as_of, positions, changes, settings, market):
    """The day's changes with every position still open sold at its last close.

    positions are the rows that were passed to run_day for this session and
    changes is what it returned. Neither is modified.
    """
    as_of = str(as_of)
    book = {p["position_id"]: dict(p) for p in positions}
    for row in changes.get("positions_insert", ()):
        book[row["position_id"]] = dict(row)
    for row in changes.get("positions_update", ()):
        book[row["position_id"]].update(row)
    for position_id in changes.get("positions_remove", ()):
        book.pop(position_id, None)

    result = {key: list(rows) for key, rows in changes.items()}
    for key in ("fills", "closed_trades", "positions_remove"):
        result.setdefault(key, [])
    daily = dict(changes["daily"][0])
    cash = daily["cash"]
    for position in sorted(book.values(), key=lambda p: p["symbol"]):
        sale = close_position(
            position, as_of, position["last_close"], END_OF_WINDOW, settings, market
        )
        cash += sale.proceeds
        result["fills"].append(sale.fill)
        result["closed_trades"].append(sale.trade)
        result["positions_remove"].append(position["position_id"])
    daily.update(cash=cash, holdings_value=0.0, open_positions=0, equity=cash)
    result["daily"] = [daily]
    return result
