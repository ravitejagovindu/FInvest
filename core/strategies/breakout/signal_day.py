"""Whether a date is the strategy's signal day."""

from core.data.market import reader


def is_signal_day(db_path, as_of, index_symbol):
    """Whether as_of is a session of the index: every session is a signal day."""
    found = reader.sessions(db_path, as_of, index_symbol=index_symbol)
    return bool(found) and found[-1] == as_of
