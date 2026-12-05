"""The run of all the checks."""

from . import cash_equity, prices_in_range, tickets_positions, trades_fills
from .failure import Failure


def check_run(history, account, market, sessions, slippage_pct):
    """Run the four checks on a saved run and return the list of each Failure.

    An empty list means all passed.

    history is what the accounts store saved for the account, account its row as
    a dict, sessions the run's sessions in order, slippage_pct the room allowed
    around a day's low and high. Nothing is written.
    """
    return [
        *cash_equity.check(history, account, market, sessions),
        *trades_fills.check(history),
        *tickets_positions.check(history, account, sessions),
        *prices_in_range.check(history, market, slippage_pct),
    ]
