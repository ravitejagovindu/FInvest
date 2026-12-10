"""Gate: gross profit over gross loss of the closed trades is high enough."""

from . import marks as config_marks

# Its pass mark in the config's [validation] section: the factor must be at
# least this. With no losing trade the factor has no value; it then passes with
# the enough_trades mark's number of trades.
KEY = "min_profit_factor"
TRADES_KEY = "min_trades"


def check(net_pnls, marks=None):
    """net_pnls is each closed trade's net profit, after costs.

    The figure is the sum of the gains over the sum of the losses. With no
    losing trade it is None and passes only with at least min_trades trades.
    marks is the [validation] section; read from the config when not given.
    """
    marks = marks or config_marks.load()
    mark = marks[KEY]
    gains = sum(p for p in net_pnls if p > 0)
    losses = -sum(p for p in net_pnls if p < 0)
    if losses > 0:
        figure = gains / losses
        passed = figure >= mark
    else:
        figure = None
        passed = len(net_pnls) >= marks[TRADES_KEY]
    return {"gate": "profit_factor", "figure": figure, "mark": mark, "passed": passed}
