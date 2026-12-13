"""Gate: the average net profit per closed trade, after costs, is above the mark."""

from . import marks as config_marks

# Its pass mark, from the account's market ([validation] in its market.toml): the
# average must be above this, in the market's currency.
KEY = "min_expectancy"


def check(net_pnls, marks=None):
    """net_pnls is each closed trade's net profit. No trade: figure None, fails.

    marks is the pass marks (the config's [validation] section and the market's);
    read from the config and the home market when not given.
    """
    mark = (marks or config_marks.load())[KEY]
    figure = sum(net_pnls) / len(net_pnls) if net_pnls else None
    passed = figure is not None and figure > mark
    return {"gate": "expectancy", "figure": figure, "mark": mark, "passed": passed}
