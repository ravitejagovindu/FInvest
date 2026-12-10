"""Surveillance updater: stores NSE's surveillance lists (ASM and GSM) in market.db.

python -m scripts.surveillance_updater --data-dir <live folder> [--config <file>]

Three lists, from two NSE addresses (the calendar updater's fetcher):
- https://www.nseindia.com/api/reportASM: longterm.data (ASM_LT) and
  shortterm.data (ASM_ST); the stage is asmSurvIndicator.
- https://www.nseindia.com/api/reportGSM: a list (GSM); the stage is gsmStage.

snapshot_date is the India date of the fetch. A list already stored OK for
today is not fetched again. Each list is stored in its own transaction; a list
that fails writes a FAILED log row and nothing else. An empty list that loads
correctly is OK with 0 rows.

Exit codes: 0 every list stored (or already stored today), 1 any list failed,
2 cannot start (bad arguments, no market.db, bad config). Writes only
surveillance_daily and surveillance_log. Run it against the live data folder
only.
"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from core.config import loader
from scripts.daily_ingestor import FetchError, Fetcher, NotFound, log, now

ASM_URL = "https://www.nseindia.com/api/reportASM"
GSM_URL = "https://www.nseindia.com/api/reportGSM"

# Each list: (name, address, how to find its entries in the reply, stage field).
LISTS = (
    ("ASM_LT", ASM_URL, ("longterm", "data"), "asmSurvIndicator"),
    ("ASM_ST", ASM_URL, ("shortterm", "data"), "asmSurvIndicator"),
    ("GSM", GSM_URL, (), "gsmStage"),
)


class ListRefused(Exception):
    """A reply is not usable for a list; nothing is written for it."""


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


def _text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_list(data, path, stage_field):
    """The entries of one list in a reply, as row tuples (symbol, isin, company,
    stage, surv_code, surv_desc), one per symbol. Raises ListRefused."""
    try:
        reply = json.loads(data)
    except ValueError:
        raise ListRefused("the reply is not JSON") from None
    entries = reply
    for key in path:
        if not isinstance(entries, dict) or key not in entries:
            raise ListRefused(f"the reply has no {'.'.join(path)}")
        entries = entries[key]
    if not isinstance(entries, list):
        raise ListRefused(f"{'.'.join(path) or 'the reply'} is not a list")
    rows = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ListRefused("an entry is not an object")
        symbol = _text(entry.get("symbol"))
        if symbol is None:
            raise ListRefused("an entry has no symbol")
        symbol = symbol.upper()
        rows[symbol] = (
            symbol,
            _text(entry.get("isin")),
            _text(entry.get("companyName")),
            _text(entry.get(stage_field)),
            _text(entry.get("survCode")),
            _text(entry.get("survDesc")),
        )
    return [rows[symbol] for symbol in sorted(rows)]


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


def update(fetcher, conn):
    """Fetch and store every list not yet stored OK today. Returns True when
    every list is stored OK for today."""
    snapshot_date = now().date().isoformat()
    replies = {}  # address -> bytes, or the error text; each address once a run
    all_ok = True
    for name, url, path, stage_field in LISTS:
        if _stored_ok(conn, snapshot_date, name):
            log(f"{name}: already stored for {snapshot_date}")
            continue
        if url not in replies:
            try:
                replies[url] = fetcher.fetch(url, accept="application/json")
            except NotFound as exc:
                replies[url] = FetchError(f"{exc}: 404")
            except FetchError as exc:
                replies[url] = exc
        stamp = now().isoformat(timespec="seconds")
        try:
            reply = replies[url]
            if isinstance(reply, Exception):
                raise reply
            rows = parse_list(reply, path, stage_field)
        except (FetchError, ListRefused) as exc:
            all_ok = False
            log(f"{name}: FAILED: {exc}")
            try:
                _write_failed(conn, snapshot_date, name, str(exc), stamp)
            except sqlite3.Error as db_exc:
                log(f"{name}: the FAILED row cannot be written: {db_exc}")
            continue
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
            log(f"cannot start: the surveillance tables cannot be created: {exc}")
            return 2
        fetcher = Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
        return 0 if update(fetcher, conn) else 1


if __name__ == "__main__":
    sys.exit(main())
