"""Closed trades: their arithmetic and the fills behind them."""

from .failure import TOLERANCE, Failure

CHECK = "trades_fills"

_R_TOLERANCE = 1e-6


def check(history):
    """The failures in the closed trades."""
    fills, sold = {}, {}
    for fill in history["fills"]:
        fills.setdefault((fill.symbol, fill.date, fill.side), []).append(fill)
        if fill.side == "sell":
            sold.setdefault(fill.position_id, []).append(fill)
    found = []
    for trade in history["closed_trades"]:
        # A position sold in parts has more than one sell fill under its id.
        parts = sold.get(_position_id(trade), ())
        wrong = _trade(trade, fills, parts if len(parts) > 1 else None)
        found.extend(
            Failure(CHECK, trade.exit_date, trade.symbol, f"trade {trade.trade_id}: {m}")
            for m in wrong
        )
    return found + _overlaps(history["closed_trades"])


def _position_id(trade):
    """The id of the position a trade closed: the trade id without its exit date."""
    return trade.trade_id.rsplit(":", 1)[0]


def _trade(trade, fills, parts=None):
    """What is wrong with one trade, as messages.

    parts are the sell fills of a position sold in parts, or None; the trade is
    then compared with their sum, not with one sell.
    """
    wrong = []
    if _differ(trade.net_pnl, trade.gross_pnl - trade.costs):
        wrong.append(
            f"net P&L {trade.net_pnl:.2f} is not gross {trade.gross_pnl:.2f} "
            f"less costs {trade.costs:.2f}"
        )
    if trade.risk_amount is not None and trade.risk_amount > 0:
        r = trade.net_pnl / trade.risk_amount
        if trade.r_multiple is None or abs(trade.r_multiple - r) > _R_TOLERANCE:
            wrong.append(f"r_multiple {trade.r_multiple} is not {r:.6f}")

    if parts is not None:
        return wrong + _parts(trade, fills, parts)

    sells = [
        fill
        for fill in fills.get((trade.symbol, trade.exit_date, "sell"), ())
        if fill.shares == trade.shares and not _differ(fill.price, trade.exit_price)
    ]
    if len(sells) != 1:
        wrong.append(
            f"{len(sells)} sell fills of {trade.shares} shares at "
            f"{trade.exit_price:.4f} on {trade.exit_date}, expected 1"
        )

    buys = fills.get((trade.symbol, trade.entry_date, "buy"), ())
    if len(buys) != 1:
        wrong.append(f"{len(buys)} buy fills on {trade.entry_date}, expected 1")
    else:
        buy = buys[0]
        if len(sells) == 1 and _differ(trade.costs, buy.costs + sells[0].costs):
            wrong.append(
                f"costs {trade.costs:.2f} are not the buy's {buy.costs:.2f} "
                f"plus the sell's {sells[0].costs:.2f}"
            )
        # The same price means no split or bonus changed the position.
        if not _differ(buy.price, trade.entry_price):
            if trade.shares != buy.shares:
                wrong.append(f"{trade.shares} shares, but {buy.shares} were bought")
            gross = (trade.exit_price - trade.entry_price) * trade.shares
            if _differ(trade.gross_pnl, gross):
                wrong.append(f"gross P&L {trade.gross_pnl:.2f} is not {gross:.2f}")

    if trade.exit_date < trade.entry_date:
        wrong.append(f"exit before the entry on {trade.entry_date}")
    return wrong


def _parts(trade, fills, parts):
    """What is wrong with a trade of a position sold in parts, as messages."""
    wrong = []
    if max(fill.date for fill in parts) != trade.exit_date:
        wrong.append(f"the last of its sell fills is not on the exit date {trade.exit_date}")
    buys = fills.get((trade.symbol, trade.entry_date, "buy"), ())
    if len(buys) != 1:
        return wrong + [f"{len(buys)} buy fills on {trade.entry_date}, expected 1"]
    buy = buys[0]
    sell_costs = sum(fill.costs for fill in parts)
    if _differ(trade.costs, buy.costs + sell_costs):
        wrong.append(
            f"costs {trade.costs:.2f} are not the buy's {buy.costs:.2f} "
            f"plus its sells' {sell_costs:.2f}"
        )
    # The same price means no split or bonus changed the position.
    if not _differ(buy.price, trade.entry_price):
        sold = sum(fill.shares for fill in parts)
        if trade.shares != buy.shares or sold != buy.shares:
            wrong.append(
                f"{trade.shares} shares, {buy.shares} bought and {sold} sold in parts"
            )
        gross = sum((fill.price - trade.entry_price) * fill.shares for fill in parts)
        if _differ(trade.gross_pnl, gross):
            wrong.append(f"gross P&L {trade.gross_pnl:.2f} is not {gross:.2f} of its sells")
    return wrong


def _overlaps(trades):
    """A symbol's trades that start before an earlier one of its own has ended."""
    found = []
    ended = {}
    for trade in sorted(trades, key=lambda t: (t.symbol, t.entry_date, t.exit_date)):
        previous = ended.get(trade.symbol)
        if previous is not None and trade.entry_date < previous:
            found.append(
                Failure(
                    CHECK,
                    trade.entry_date,
                    trade.symbol,
                    f"trade {trade.trade_id}: overlaps the trade that exited on {previous}",
                )
            )
        ended[trade.symbol] = max(trade.exit_date, previous or "")
    return found


def _differ(left, right):
    return abs(left - right) > TOLERANCE
