"""Gate: the average net profit per closed trade, after costs, is above the mark."""

from . import marks as config_marks

# Its pass mark in the config's [validation] section: the average must be
# above this, in rupees.
KEY = "min_expectancy_inr"


def check(net_pnls, marks=None):
    """net_pnls is each closed trade's net profit. No trade: figure None, fails.

    marks is the [validation] section; read from the config when not given.
    """
    mark = (marks or config_marks.load())[KEY]
    figure = sum(net_pnls) / len(net_pnls) if net_pnls else None
    passed = figure is not None and figure > mark
    return {"gate": "expectancy", "figure": figure, "mark": mark, "passed": passed}
