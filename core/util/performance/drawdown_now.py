"""The drawdown on the last day."""

from .falls import falls_pct


def drawdown_now_pct(start_capital, equities):
    """The fall from the peak on the last day, as a positive percent (0.0 for no days).

    The start capital is the first peak; equities are the daily ones in order.
    """
    found = falls_pct(start_capital, equities)
    return found[-1] if found else 0.0
