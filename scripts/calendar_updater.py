"""Calendar updater: keeps the market_holidays table of market.db current.

python -m scripts.calendar_updater --data-dir <live folder> [--config <file>]

Exit codes: 0 updated, 1 the feed failed or was refused, 2 cannot start (bad
arguments, no market.db, bad config). Writes only market_holidays and
market_special_days, never the price tables. Run it against the live data
folder only.
"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

from core.config import loader
from scripts.daily_ingestor import FetchError, Fetcher, NotFound, log, now

_FEED_URL = "https://www.nseindia.com/api/holiday-master?type=trading"
_TABLES = ("market_holidays", "market_special_days")


class FeedRefused(Exception):
    """The holiday reply is not usable; nothing is written."""


def create_tables(conn):
    for table in _TABLES:
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {table} ("
            "day TEXT PRIMARY KEY, name TEXT NOT NULL, "
            "source TEXT NOT NULL, updated TEXT NOT NULL)"
        )


def parse_feed(data):
    """The Monday to Friday entries of the CM list as {YYYY-MM-DD: description},
    and the last date in the reply. Raises FeedRefused for any bad reply."""
    try:
        reply = json.loads(data)
    except ValueError:
        raise FeedRefused("the reply is not JSON") from None
    if not isinstance(reply, dict):
        raise FeedRefused("the reply is not a JSON object")
    entries = reply.get("CM")
    if not isinstance(entries, list):
        raise FeedRefused("the reply has no CM list")
    if not entries:
        raise FeedRefused("the CM list is empty")
    days, last = {}, ""
    for entry in entries:
        if not isinstance(entry, dict):
            raise FeedRefused("an entry is not an object")
        try:
            day = datetime.strptime(str(entry.get("tradingDate", "")).strip(), "%d-%b-%Y").date()
        except ValueError:
            raise FeedRefused(f"unreadable date {entry.get('tradingDate')!r}") from None
        name = entry.get("description")
        if not isinstance(name, str) or not name.strip():
            raise FeedRefused(f"empty description on {day}")
        last = max(last, day.isoformat())
        if day.weekday() < 5:
            days[day.isoformat()] = name.strip()
    return days, last


def update_holidays(fetcher, conn):
    """Refresh market_holidays from the NSE feed. Raises FeedRefused or FetchError.

    Returns a one-line summary.
    """
    try:
        data = fetcher.fetch(_FEED_URL, accept="application/json")
    except NotFound as exc:
        raise FetchError(f"{exc}: 404") from None
    days, last = parse_feed(data)
    stamp = now().isoformat(timespec="seconds")
    today = now().date().isoformat()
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
                    "VALUES (?, ?, 'nse_feed', ?)",
                    (day, name, stamp),
                )
                added += 1
            elif stored[day][1] == "nse_feed" and stored[day][0] != name:
                conn.execute(
                    "UPDATE market_holidays SET name = ?, updated = ? WHERE day = ?",
                    (name, stamp, day),
                )
                renamed += 1
        # The feed has no year and may move to the next year's list early, so a
        # stored day is removed only when the feed lists a day of its year.
        feed_years = {day[:4] for day in days}
        for day, (_, source) in stored.items():
            if (
                source == "nse_feed"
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

    Read the circulars list
    https://www.nseindia.com/api/circulars?fromDate=DD-MM-YYYY&toDate=DD-MM-YYYY
    (those parameter names are verified; the reply must echo the same fromDate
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
    market_path = Path(args.data_dir) / "market.db"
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
        fetcher = Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
        try:
            log(update_holidays(fetcher, conn))
        except (FeedRefused, FetchError, sqlite3.Error) as exc:
            log(f"holiday update failed: {exc}")
            return 1
        # update_special_days()  # when the special-day logic is built
    return 0


if __name__ == "__main__":
    sys.exit(main())
