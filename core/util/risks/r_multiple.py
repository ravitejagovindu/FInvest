"""Initial risk and R-multiples."""


def initial_risk(shares_initial, entry, initial_stop):
    """The money at risk when the position was opened."""
    return shares_initial * (entry - initial_stop)


def r_multiple(profit, initial_risk_amount):
    """Profit in units of the initial risk, or 0.0 if there was none.

    Profit before costs gives gross R; profit after costs gives net R.
    """
    if initial_risk_amount > 0:
        return profit / initial_risk_amount
    return 0.0
