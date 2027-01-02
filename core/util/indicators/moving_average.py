"""Simple moving average."""


def moving_average(values, n):
    """The plain average of the last n values, or None with fewer than n."""
    if n < 1:
        raise ValueError(f"n must be 1 or more, not {n}")
    if len(values) < n:
        return None
    return sum(values[-n:]) / n
