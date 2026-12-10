"""Gate: the worst fall from a peak of daily equity is not too deep."""

from ... import metrics
from . import marks as config_marks

# Its pass mark in the config's [validation] section: the drawdown, in
# percent, may be at most this.
KEY = "max_drawdown_pct"


def check(start_capital, equities, marks=None):
    """equities are the daily equities in order; the start capital is the first peak.

    The figure is the worst fall as a positive percent. marks is the
    [validation] section; read from the config when not given.
    """
    mark = (marks or config_marks.load())[KEY]
    worst = metrics.max_drawdown_pct(start_capital, equities)
    return {"gate": "max_drawdown", "figure": worst, "mark": mark, "passed": worst <= mark}
