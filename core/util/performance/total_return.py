"""An account's total return."""


def total_return_pct(start_capital, end_equity):
    """The return from the start capital to the end equity, in percent."""
    return (end_equity / start_capital - 1) * 100
