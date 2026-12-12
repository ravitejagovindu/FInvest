"""Average daily traded value."""


def adtv(closes, volumes, window, unit_size):
    """The average daily traded value over the last window sessions, in the
    market's turnover unit (unit_size of the currency).

    closes and volumes are the stock's own raw values, oldest first. Returns
    None if there are fewer than window of them.
    """
    if window < 1:
        raise ValueError(f"window must be 1 or more, not {window}")
    if len(closes) != len(volumes):
        raise ValueError(
            f"closes and volumes differ in length: {len(closes)}, {len(volumes)}"
        )
    if len(closes) < window:
        return None
    traded = sum(c * v for c, v in zip(closes[-window:], volumes[-window:]))
    return traded / window / unit_size
