"""Closed trades: their arithmetic and the fills behind them."""

from .failure import TOLERANCE, Failure

CHECK = "trades_fills"

_R_TOLERANCE = 1e-6


def check(history):
    """The failures in the closed trades."""
    fills = {}
    for fill in history["fills"]:
        fills.setdefault((fill.symbol, fill.date, fill.side), []).append(fill)
    found = []
    for trade in history["closed_trades"]:
        found.extend(
            Failure(CHECK, trade.exit_date, trade.symbol, f"trade {trade.trade_id}: {m}")
            for m in _trade(trade, fills)
        )
    return found + _overlaps(history["closed_trades"])


def _trade(trade, fills):
    """What is wrong with one trade, as messages."""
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
