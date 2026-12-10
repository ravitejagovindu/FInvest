"""Gate: gross profit over gross loss of the closed trades is high enough."""

# Pass mark: the factor must be at least this.
MARK = 1.3
# With no losing trade the factor has no value; it passes with this many trades.
MIN_TRADES_WITHOUT_LOSS = 30


def check(net_pnls):
    """net_pnls is each closed trade's net profit, after costs.

    The figure is the sum of the gains over the sum of the losses. With no
    losing trade it is None and passes only with MIN_TRADES_WITHOUT_LOSS trades.
    """
    gains = sum(p for p in net_pnls if p > 0)
    losses = -sum(p for p in net_pnls if p < 0)
    if losses > 0:
        figure = gains / losses
        passed = figure >= MARK
    else:
        figure = None
        passed = len(net_pnls) >= MIN_TRADES_WITHOUT_LOSS
    return {"gate": "profit_factor", "figure": figure, "mark": MARK, "passed": passed}
