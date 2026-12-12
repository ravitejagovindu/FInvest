"""Surveillance updater: stores a market's surveillance lists in its market.db.

python -m scripts.surveillance_updater --data-dir <live folder> [--market <name>]
    [--config <file>]

The market (default: the home market) gives its lists (for India ASM_LT, ASM_ST and GSM),
the feeds that read them, its clock and its folder. A market with no lists is
left alone (exit 0).

snapshot_date is the market's date of the fetch. A list already stored OK for
today is not fetched again. Each list is stored in its own transaction; a list
that fails writes a FAILED log row and nothing else. An empty list that loads
correctly is OK with 0 rows.

Exit codes: 0 every list stored (or already stored today), 1 any list failed,
2 cannot start (bad arguments, no market.db, bad config). Writes only
surveillance_daily and surveillance_log. Run it against the live data folder
only.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from core.config import loader
from core.markets import api as markets
from scripts.daily_ingestor import log


def create_tables(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS surveillance_daily ("
        "snapshot_date TEXT NOT NULL, list TEXT NOT NULL, symbol TEXT NOT NULL, "
        "isin TEXT, company TEXT, stage TEXT, surv_code TEXT, surv_desc TEXT, "
        "fetched_at TEXT NOT NULL, "
        "PRIMARY KEY (snapshot_date, list, symbol))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS surveillance_log ("
        "snapshot_date TEXT NOT NULL, list TEXT NOT NULL, "
        "status TEXT NOT NULL CHECK (status IN ('OK', 'FAILED')), "
        "rows INTEGER NOT NULL, message TEXT, fetched_at TEXT NOT NULL, "
        "PRIMARY KEY (snapshot_date, list))"
    )


def _stored_ok(conn, snapshot_date, name):
    row = conn.execute(
        "SELECT 1 FROM surveillance_log WHERE snapshot_date = ? AND list = ? "
        "AND status = 'OK'",
        (snapshot_date, name),
    ).fetchone()
    return row is not None


def _write_failed(conn, snapshot_date, name, message, stamp):
    """A FAILED log row for the list (nothing else is written)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "INSERT OR REPLACE INTO surveillance_log "
            "(snapshot_date, list, status, rows, message, fetched_at) "
            "VALUES (?, ?, 'FAILED', 0, ?, ?)",
            (snapshot_date, name, message, stamp),
        )
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def _write_ok(conn, snapshot_date, name, rows, stamp):
    """The list's rows and its OK log row, in one transaction."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "DELETE FROM surveillance_daily WHERE snapshot_date = ? AND list = ?",
            (snapshot_date, name),
        )
        conn.executemany(
            "INSERT INTO surveillance_daily (snapshot_date, list, symbol, isin, "
            "company, stage, surv_code, surv_desc, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(snapshot_date, name, *row, stamp) for row in rows],
        )
        conn.execute(
            "INSERT OR REPLACE INTO surveillance_log "
            "(snapshot_date, list, status, rows, message, fetched_at) "
            "VALUES (?, ?, 'OK', ?, NULL, ?)",
            (snapshot_date, name, len(rows), stamp),
        )
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def update(fetcher, conn, the_market):
    """Fetch and store every list not yet stored OK today. Returns True when
    every list is stored OK for today."""
    feeds = the_market.feeds
    reader = feeds.SurveillanceReader(fetcher)
    clock = the_market.clock
    snapshot_date = clock.today().isoformat()

    def stamp_now():
        return clock.now().replace(microsecond=0, tzinfo=None).isoformat(timespec="seconds")

    all_ok = True
    for name in the_market.surveillance_lists:
        if _stored_ok(conn, snapshot_date, name):
            log(f"{name}: already stored for {snapshot_date}")
            continue
        try:
            rows = reader.rows(name)
        except (feeds.FetchError, feeds.ListRefused) as exc:
            all_ok = False
            log(f"{name}: FAILED: {exc}")
            try:
                _write_failed(conn, snapshot_date, name, str(exc), stamp_now())
            except sqlite3.Error as db_exc:
                log(f"{name}: the FAILED row cannot be written: {db_exc}")
            continue
        stamp = stamp_now()
        try:
            _write_ok(conn, snapshot_date, name, rows, stamp)
        except sqlite3.Error as exc:
            all_ok = False
            log(f"{name}: FAILED: {exc}")
            try:
                _write_failed(conn, snapshot_date, name, str(exc), stamp)
            except sqlite3.Error as db_exc:
                log(f"{name}: the FAILED row cannot be written: {db_exc}")
            continue
        log(f"{name}: {len(rows)} rows stored for {snapshot_date}")
    return all_ok


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.surveillance_updater")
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
    if not the_market.surveillance_lists:
        log(f"{the_market.name} has no surveillance lists")
        return 0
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
            log(f"cannot start: the surveillance tables cannot be created: {exc}")
            return 2
        fetcher = the_market.feeds.Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
        return 0 if update(fetcher, conn, the_market) else 1


if __name__ == "__main__":
    sys.exit(main())
