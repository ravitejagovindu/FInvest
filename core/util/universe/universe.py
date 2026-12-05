"""Whether a stock is eligible to be traded on a date.

Dates are ISO text (YYYY-MM-DD) or date objects.
"""

from datetime import date

RUPEES_PER_CRORE = 10_000_000


def listing_age(first_bar, as_of, index_first, own_sessions):
    """The stock's age in trading days.

    first_bar is the date of its first bar, index_first the first date of the
    index data, and own_sessions the number of its own bars up to as_of.
    """
    first_bar, as_of, index_first = (
        date.fromisoformat(str(day)) for day in (first_bar, as_of, index_first)
    )
    calendar_days = (as_of - first_bar).days
    # A stock already there when the index data starts may be much older.
    if first_bar <= index_first:
        return 252 + max(calendar_days - 365, 0)
    if calendar_days >= 550:
        return 252 + (calendar_days - 365)
    return own_sessions


def adtv_cr(closes, volumes, window):
    """The average daily traded value over the last window sessions, in crore.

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
    return traded / window / RUPEES_PER_CRORE


def is_eligible(
    is_fund,
    first_bar,
    as_of,
    index_first,
    own_sessions,
    closes,
    volumes,
    min_listing_age_trading_days,
    adtv_window_days,
    min_adtv_cr,
):
    """Whether the stock is not a fund, is seasoned and trades enough value.

    is_fund must say whether it is a fund under any of its names.
    """
    if is_fund:
        return False
    age = listing_age(first_bar, as_of, index_first, own_sessions)
    if age < min_listing_age_trading_days:
        return False
    traded = adtv_cr(closes, volumes, adtv_window_days)
    return traded is not None and traded > min_adtv_cr
