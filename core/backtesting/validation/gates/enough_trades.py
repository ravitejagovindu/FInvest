"""Gate: enough closed trades in the window to judge."""

# Pass mark: at least this many closed trades.
MARK = 30


def check(trades):
    """trades is the number of closed trades in the window."""
    return {"gate": "enough_trades", "figure": trades, "mark": MARK, "passed": trades >= MARK}
