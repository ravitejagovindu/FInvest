"""Gate: the worst fall from a peak of daily equity is not too deep."""

from ... import metrics

# Pass mark: the drawdown, in percent, may be at most this.
MARK = 30.0


def check(start_capital, equities):
    """equities are the daily equities in order; the start capital is the first peak.

    The figure is the worst fall as a positive percent.
    """
    worst = metrics.max_drawdown_pct(start_capital, equities)
    return {"gate": "max_drawdown", "figure": worst, "mark": MARK, "passed": worst <= MARK}
