"""Whether a date is the strategy's signal day."""

from core.data.market import reader

# The months whose first session is a review day.
REVIEW_MONTHS = ("01", "04", "07", "10")


def is_signal_day(db_path, as_of, index_symbol):
    """Whether as_of is the first session (of the index) of January, April, July or October.

    False for a date that is not a session, and for the first session of all.
    """
    found = reader.sessions(db_path, as_of, index_symbol=index_symbol)
    if len(found) < 2 or found[-1] != as_of:
        return False
    # ISO dates: characters 0-6 are the year and month, 5-6 the month.
    return found[-2][:7] != as_of[:7] and as_of[5:7] in REVIEW_MONTHS


def quarter_start(as_of):
    """The year and month (YYYY-MM) of the review month of the quarter as_of is in."""
    month = int(as_of[5:7])
    return f"{as_of[:4]}-{month - (month - 1) % 3:02d}"
