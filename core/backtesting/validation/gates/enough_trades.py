"""Gate: enough closed trades in the window to judge."""

from . import marks as config_marks

# Its pass mark in the config's [validation] section: at least this many
# closed trades.
KEY = "min_trades"


def check(trades, marks=None):
    """trades is the number of closed trades in the window.

    marks is the [validation] section; read from the config when not given.
    """
    mark = (marks or config_marks.load())[KEY]
    return {"gate": "enough_trades", "figure": trades, "mark": mark, "passed": trades >= mark}
