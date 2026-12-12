"""India time (UTC+05:30)."""

from datetime import datetime, timedelta, timezone

_ZONE = timezone(timedelta(hours=5, minutes=30))

# The zone's name in the IANA list (the app shows dates in it).
ZONE_NAME = "Asia/Kolkata"


def now():
    """The current India time, with its offset."""
    return datetime.now(_ZONE)


def today():
    """Today's date in India."""
    return now().date()
