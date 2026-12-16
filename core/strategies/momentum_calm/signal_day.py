"""Whether a date is the strategy's signal day."""

from core.data.market import reader


def is_signal_day(db_path, as_of, index_symbol):
    """Whether as_of is the first session (of the index) of a calendar month.

    False for a date that is not a session, and for the first session of all.
    """
    found = reader.sessions(db_path, as_of, index_symbol=index_symbol)
    if len(found) < 2 or found[-1] != as_of:
        return False
    # ISO dates: the first seven characters are the year and month.
    return found[-2][:7] != as_of[:7]
