"""Volatility of daily returns."""

import math
import statistics


def log_return_volatility(closes):
    """The sample standard deviation of the daily log returns of the closes."""
    if len(closes) < 3:
        raise ValueError(f"volatility needs at least 3 closes, not {len(closes)}")
    if not all(math.isfinite(close) and close > 0 for close in closes):
        raise ValueError("volatility needs closes that are finite and above 0")
    returns = [math.log(later / earlier) for earlier, later in zip(closes, closes[1:])]
    return statistics.stdev(returns)
