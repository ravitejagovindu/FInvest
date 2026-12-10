"""Gate: the window's return beats the Nifty 50 index over the same sessions."""

# Pass mark: the return minus the index return, in percent points, above this.
MARK = 0.0


def check(return_pct, index_return_pct):
    """Both in percent over the window. A missing one: figure None, fails."""
    if return_pct is None or index_return_pct is None:
        figure = None
    else:
        figure = return_pct - index_return_pct
    passed = figure is not None and figure > MARK
    return {"gate": "alpha", "figure": figure, "mark": MARK, "passed": passed}
