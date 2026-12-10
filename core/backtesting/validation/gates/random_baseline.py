"""Gate: the strategy's return beats enough random-pick runs."""

# Pass mark: the share of random runs beaten, in percent, at least this.
MARK = 90.0


def beaten(return_pct, random_returns_pct):
    """How many random runs have a return strictly below the strategy's."""
    return sum(other < return_pct for other in random_returns_pct)


def check(return_pct, random_returns_pct):
    """The figure is the share of random runs beaten, in percent. No run: None, fails."""
    runs = len(random_returns_pct)
    figure = beaten(return_pct, random_returns_pct) / runs * 100 if runs else None
    passed = figure is not None and figure >= MARK
    return {"gate": "random_baseline", "figure": figure, "mark": MARK, "passed": passed}
