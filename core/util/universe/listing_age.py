"""A stock's age in trading days.

Dates are ISO text (YYYY-MM-DD) or date objects.
"""

from datetime import date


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
