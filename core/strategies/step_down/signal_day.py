"""Whether a date is the strategy's review day, or its weekly check day."""

from datetime import date

from core.data.market import reader

from .config import PARAMS


def is_signal_day(db_path, as_of, index_symbol):
    """Whether as_of is the first session (of the index) of a review month.

    The review months are those whose number minus 1 divides by review_every_months
    (3: January, April, July, October; 1: every month). False for a date that is
    not a session, and for the first session of all.
    """
    found = reader.sessions(db_path, as_of, index_symbol=index_symbol)
    if len(found) < 2 or found[-1] != as_of:
        return False
    # ISO dates: characters 0-6 are the year and month, 5-6 the month.
    month = int(as_of[5:7])
    return found[-2][:7] != as_of[:7] and (month - 1) % PARAMS["review_every_months"] == 0


def review_month(as_of):
    """The year and month (YYYY-MM) of the review month that as_of is in."""
    month = int(as_of[5:7])
    return f"{as_of[:4]}-{month - (month - 1) % PARAMS['review_every_months']:02d}"


def is_check_day(db_path, as_of, index_symbol):
    """Whether as_of is the first session (of the index) of an ISO week.

    False for a date that is not a session, and for the first session of all.
    """
    found = reader.sessions(db_path, as_of, index_symbol=index_symbol)
    if len(found) < 2 or found[-1] != as_of:
        return False
    return date.fromisoformat(found[-2]).isocalendar()[:2] != date.fromisoformat(as_of).isocalendar()[:2]
