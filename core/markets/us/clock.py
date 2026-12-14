"""New York time (the US exchanges' clock; the zone handles the clock change)."""

from datetime import datetime
from zoneinfo import ZoneInfo

# The zone's name in the IANA list (the app shows dates in it).
ZONE_NAME = "America/New_York"

_ZONE = ZoneInfo(ZONE_NAME)


def now():
    """The current New York time, with its offset."""
    return datetime.now(_ZONE)


def today():
    """Today's date in New York."""
    return now().date()
