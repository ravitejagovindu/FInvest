"""Gate: the window's return beats the market's benchmark index over the same sessions."""

from . import marks as config_marks

# Its pass mark in the config's [validation] section: the return minus the
# index return, in percent points, must be above this.
KEY = "min_alpha_pct"


def check(return_pct, index_return_pct, marks=None):
    """Both in percent over the window. A missing one: figure None, fails.

    marks is the [validation] section; read from the config when not given.
    """
    mark = (marks or config_marks.load())[KEY]
    if return_pct is None or index_return_pct is None:
        figure = None
    else:
        figure = return_pct - index_return_pct
    passed = figure is not None and figure > mark
    return {"gate": "alpha", "figure": figure, "mark": mark, "passed": passed}
