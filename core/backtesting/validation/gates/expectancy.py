"""Gate: the average net profit per closed trade, after costs, is above 0."""

# Pass mark: the average must be above this, in rupees.
MARK = 0.0


def check(net_pnls):
    """net_pnls is each closed trade's net profit. No trade: figure None, fails."""
    figure = sum(net_pnls) / len(net_pnls) if net_pnls else None
    passed = figure is not None and figure > MARK
    return {"gate": "expectancy", "figure": figure, "mark": MARK, "passed": passed}
