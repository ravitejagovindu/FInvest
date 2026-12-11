"""Date validator: answers whether a market's exchange is closed on a day, from the calendar tables.

Reads only. The tables are kept by scripts.calendar_updater.
"""

import sqlite3


def holiday(conn, day):
    """The holiday name of day (YYYY-MM-DD) from market_holidays, or None.

    conn is the market database connection. None also when the table does not
    exist yet, so every weekday counts as open until the updater has run.
    """
    try:
        row = conn.execute(
            "SELECT name FROM market_holidays WHERE day = ?", (day,)
        ).fetchone()
    except sqlite3.OperationalError:
        return None
    return None if row is None else row[0]


def special_day(conn, day):
    """Not built. Will answer whether day is a special trading session (a weekend
    or holiday on which the exchange trades) from market_special_days, as holiday() does
    for market_holidays.
    """
