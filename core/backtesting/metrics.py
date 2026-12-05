"""The summary numbers of a run: plain facts, compared with no limit."""


def total_return_pct(start_capital, end_equity):
    return (end_equity / start_capital - 1) * 100


def cagr_pct(start_capital, end_equity, start, end):
    """The yearly growth rate over the calendar days from start to end.

    start and end are dates. None if no day passes between them, or if the rate
    is too large to be a number.
    """
    days = (end - start).days
    if days <= 0:
        return None
    try:
        return ((end_equity / start_capital) ** (365.25 / days) - 1) * 100
    except OverflowError:
        return None


def max_drawdown_pct(start_capital, equities):
    """The largest fall from a peak, as a positive percent.

    The start capital is the first peak; equities are the daily ones in order.
    """
    peak, worst = start_capital, 0.0
    for equity in equities:
        peak = max(peak, equity)
        worst = max(worst, (peak - equity) / peak * 100)
    return worst


def win_rate_pct(net_pnls):
    """The share of trades that made money, or None without trades."""
    if not net_pnls:
        return None
    return sum(pnl > 0 for pnl in net_pnls) / len(net_pnls) * 100


def average_net_r(r_multiples):
    """The mean R of the trades that have one, or None if none does."""
    found = [r for r in r_multiples if r is not None]
    return sum(found) / len(found) if found else None
