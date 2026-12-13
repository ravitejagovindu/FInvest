"""The worst drawdown."""

from .falls import falls_pct


def drawdown_worst_pct(start_capital, equities):
    """The largest fall from a peak, as a positive percent (0.0 for no days).

    The start capital is the first peak; equities are the daily ones in order.
    """
    return max(falls_pct(start_capital, equities), default=0.0)
