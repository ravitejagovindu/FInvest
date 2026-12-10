"""Gate: the strategy's return beats enough random-pick runs."""

from . import marks as config_marks

# Its pass mark in the config's [validation] section: the share of random runs
# beaten, in percent, at least this.
KEY = "min_random_beaten_pct"


def beaten(return_pct, random_returns_pct):
    """How many random runs have a return strictly below the strategy's."""
    return sum(other < return_pct for other in random_returns_pct)


def check(return_pct, random_returns_pct, marks=None):
    """The figure is the share of random runs beaten, in percent. No run: None, fails.

    marks is the [validation] section; read from the config when not given.
    """
    mark = (marks or config_marks.load())[KEY]
    runs = len(random_returns_pct)
    figure = beaten(return_pct, random_returns_pct) / runs * 100 if runs else None
    passed = figure is not None and figure >= mark
    return {"gate": "random_baseline", "figure": figure, "mark": mark, "passed": passed}
