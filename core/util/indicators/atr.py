"""Average true range."""

import math

# ATR looks no further back than this, so every day is computed the same way.
ATR_MAX_BARS = 252


def atr(highs, lows, closes, period=14):
    """Wilder's average true range at the last bar, from adjusted values.

    Only the last 252 bars are used. Returns None with fewer than period + 1
    bars, or if a value used or the result is not a finite number.
    """
    if period < 1:
        raise ValueError(f"period must be 1 or more, not {period}")
    if not len(highs) == len(lows) == len(closes):
        raise ValueError(
            f"highs, lows and closes differ in length: "
            f"{len(highs)}, {len(lows)}, {len(closes)}"
        )
    highs, lows, closes = (v[-ATR_MAX_BARS:] for v in (highs, lows, closes))
    if len(closes) < period + 1:
        return None
    # Checked up front because max() can silently pass over a NaN.
    if not all(map(math.isfinite, (*highs, *lows, *closes))):
        return None

    ranges = [highs[0] - lows[0]]
    for high, low, previous in zip(highs[1:], lows[1:], closes):
        ranges.append(max(high - low, abs(high - previous), abs(low - previous)))

    average = sum(ranges[:period]) / period
    for true_range in ranges[period:]:
        average = (average * (period - 1) + true_range) / period
    return average if math.isfinite(average) else None
