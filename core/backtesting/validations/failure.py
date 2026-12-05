"""The record of one thing a check found wrong, and the run of all the checks."""

from collections import namedtuple

# date and symbol are None where the failure is not about one.
Failure = namedtuple("Failure", "check date symbol message")

# Money comparisons allow this much, in rupees.
TOLERANCE = 0.01


def check_run(history, account, market, sessions, slippage_pct):
    """Run the four checks on a saved run; an empty list means all passed.

    history is what the accounts store saved for the account, account its row as
    a dict, sessions the run's sessions in order, slippage_pct the room allowed
    around a day's low and high. Nothing is written.
    """
    # Imported here: the checks themselves import this file for Failure.
    from . import cash_equity, prices_in_range, tickets_positions, trades_fills

    return [
        *cash_equity.check(history, account, market, sessions),
        *trades_fills.check(history),
        *tickets_positions.check(history, account, sessions),
        *prices_in_range.check(history, market, slippage_pct),
    ]
