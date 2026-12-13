"""The fall from the peak on each day."""


def falls_pct(start_capital, equities):
    """The fall from the running peak on each day, as positive percents.

    The start capital is the first peak; equities are the daily ones in order.
    A day whose peak is 0 or less has a fall of 0.
    """
    peak = start_capital
    found = []
    for equity in equities:
        peak = max(peak, equity)
        found.append(0.0 if peak <= 0 else (peak - equity) / peak * 100)
    return found
