"""Calendar updater: keeps the market_holidays table of a market's market.db current.

python -m scripts.calendar_updater --data-dir <live folder> [--market <name>]
    [--config <file>]

The market (default: the home market) gives its holiday feed, its clock and its folder
(<live folder>/<market folder>/market.db).

Exit codes: 0 updated, 1 the feed failed or was refused, 2 cannot start (bad
arguments, no market.db, bad config). Writes only market_holidays and
market_special_days, never the price tables. Run it against the live data
folder only.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from core.config import loader
from core.markets import api as markets
from scripts.daily_ingestor import log

_TABLES = ("market_holidays", "market_special_days")


def create_tables(conn):
    for table in _TABLES:
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {table} ("
            "day TEXT PRIMARY KEY, name TEXT NOT NULL, "
            "source TEXT NOT NULL, updated TEXT NOT NULL)"
        )


def update_holidays(fetcher, conn, the_market):
    """Refresh market_holidays from the market's holiday feed. Raises the feed's
    FeedRefused or FetchError.

    Returns a one-line summary.
    """
    days, last = the_market.feeds.holidays(fetcher)
    moment = the_market.clock.now()
    stamp = moment.replace(microsecond=0, tzinfo=None).isoformat(timespec="seconds")
    today = moment.date().isoformat()
    source = the_market.feeds.HOLIDAY_SOURCE
    added = renamed = removed = 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        stored = {
            r[0]: (r[1], r[2])
            for r in conn.execute("SELECT day, name, source FROM market_holidays")
        }
        for day, name in days.items():
            if day not in stored:
                conn.execute(
                    "INSERT INTO market_holidays (day, name, source, updated) "
                    "VALUES (?, ?, ?, ?)",
                    (day, name, source, stamp),
                )
                added += 1
            elif stored[day][1] == source and stored[day][0] != name:
                conn.execute(
                    "UPDATE market_holidays SET name = ?, updated = ? WHERE day = ?",
                    (name, stamp, day),
                )
                renamed += 1
        # The feed has no year and may move to the next year's list early, so a
        # stored day is removed only when the feed lists a day of its year.
        feed_years = {day[:4] for day in days}
        for day, (_, feed_source) in stored.items():
            if (
                source == feed_source
                and day > today
                and day[:4] in feed_years
                and day not in days
            ):
                conn.execute("DELETE FROM market_holidays WHERE day = ?", (day,))
                removed += 1
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return (
        f"holidays: {len(days)} weekday entries read, {added} added, "
        f"{renamed} renamed, {removed} removed, last date in the reply {last}"
    )


def update_special_days():
    """Not built. Design for later (phase 8 design, 12.3 step 7):

    Read the market's circulars list (the address and its date parameters belong
    in core/markets/india/feeds.py; the parameter names are verified; the reply must echo the same fromDate
    and toDate, otherwise refuse it, because wrong names return the latest week
    with status 200). Match each `sub` text, ignoring case, on "live trading
    session on <Month dd, yyyy>" and take the date from the subject. Take the
    Muhurat date from the feed entry whose description ends with `*`. Keep
    `manual` rows.

    Later still: the due-date rule becomes calendar-driven (every day is due; a
    weekday is a trading day unless it is a holiday; a weekend only if it is a
    special day) with one file probe, without retries, for a weekend that has no
    row.
    """


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.calendar_updater")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--market", default=markets.HOME)
    parser.add_argument("--config")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")
    try:
        cfg = loader.load(config_path)["ingestor"]
    except loader.ConfigError as exc:
        log(f"cannot start: {exc}")
        return 2
    try:
        the_market = markets.market(args.market)
    except ValueError as exc:
        log(f"cannot start: {exc}")
        return 2
    market_path = Path(args.data_dir) / the_market.folder / "market.db"
    if not market_path.is_file():
        log(f"cannot start: there is no market database at {market_path}")
        return 2
    try:
        conn = sqlite3.connect(str(market_path), isolation_level=None, timeout=60)
    except sqlite3.Error as exc:
        log(f"cannot start: {exc}")
        return 2
    with closing(conn):
        try:
            create_tables(conn)
        except sqlite3.Error as exc:
            log(f"cannot start: the calendar tables cannot be created: {exc}")
            return 2
        feeds = the_market.feeds
        fetcher = feeds.Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
        try:
            log(update_holidays(fetcher, conn, the_market))
        except (feeds.FeedRefused, feeds.FetchError, sqlite3.Error) as exc:
            log(f"holiday update failed: {exc}")
            return 1
        # update_special_days()  # when the special-day logic is built
    return 0


if __name__ == "__main__":
    sys.exit(main())
