"""Load a market's price history, day by day, through the market's own feed.

python -m scripts.market_setup.fill_market_history --market <name>
    --from YYYY-MM-DD --to YYYY-MM-DD --data-dir <live folder> [--config <file>]

Takes each weekday of the range that is not a known holiday, downloads it through
the market's feed and writes and seals it exactly as the daily ingestor does for
one day (the same function). A day at or before the seal is skipped, so a run
that was stopped is resumed by running it again. A day with no file published is
taken as a day without a session and skipped. The seal only moves forward, so a
skipped day is not loaded later. Holds the market's pass lock for the whole run.
Writes only the market database: no job_runs rows, and no corporate actions.

Refuses (exit 2) a market that is not created (see create_market_data), a --to
after the market's latest finished trading day, and a --from after --to.
Exit codes: 0 done, 1 a day failed after its retries (the days before it stay
loaded), 2 cannot start, 7 the pass lock is held.
"""

import argparse
import sqlite3
import sys
import time
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from core.config import loader
from core.data.accounts import api as accounts_api
from core.markets import api as markets
from scripts import date_validator
from scripts.daily_ingestor import due_dates, load_one_day, log


def latest_finished_day(conn, the_market):
    """The latest weekday, not a known holiday, whose session is over by the
    market's clock (today only from the market's today_from)."""
    moment = the_market.clock.now()
    day = moment.date()
    if moment.strftime("%H:%M") < the_market.settings["schedule"]["today_from"]:
        day -= timedelta(days=1)
    while day.weekday() >= 5 or date_validator.holiday(conn, day.isoformat()) is not None:
        day -= timedelta(days=1)
    return day.isoformat()


def _seal(conn):
    row = conn.execute(
        "SELECT sealed_through FROM _guard_seal WHERE tbl = 'market_data_lake'"
    ).fetchone()
    return None if row is None else row[0]


def fill(conn, first, last, fetcher, cfg, the_market):
    """Load each day from first to last. Returns (exit code, days loaded)."""
    loaded = 0
    for day in due_dates((date.fromisoformat(first) - timedelta(days=1)).isoformat(),
                         last, "23:59", "00:00"):
        sealed = _seal(conn)
        if day <= sealed:
            log(f"{day}: already loaded (sealed through {sealed})")
            continue
        name = date_validator.holiday(conn, day)
        if name is not None:
            log(f"{day}: holiday ({name})")
            continue
        failure = None
        for attempt in range(cfg["max_retries"] + 1):
            if attempt:
                log(f"{day}: retry {attempt} of {cfg['max_retries']} after: {failure}")
                time.sleep(cfg["retry_wait_minutes"] * 60)
            try:
                parts, notes = load_one_day(conn, fetcher, day, the_market)
                failure = None
                break
            except the_market.feeds.DayError as exc:
                failure = exc
                if exc.cause == "FILE_NOT_PUBLISHED":
                    break
            except Exception as exc:  # anything unexpected fails the day
                failure = the_market.feeds.DayError("INGEST_FAILED", f"{type(exc).__name__}: {exc}")
        if failure is not None and failure.cause == "FILE_NOT_PUBLISHED":
            log(f"{day}: no file, taken as no session ({failure})")
            continue
        if failure is not None:
            log(f"{day}: FAILED ({failure.cause}): {failure}")
            return 1, loaded
        loaded += 1
        line = f"{day}: loaded {len(parts.tradable)} tradable and {len(parts.restricted)} restricted rows"
        log(line + ("; " + "; ".join(notes) if notes else ""))
    return 0, loaded


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.market_setup.fill_market_history")
    parser.add_argument("--market", required=True)
    parser.add_argument("--from", dest="first", required=True)
    parser.add_argument("--to", dest="last", required=True)
    parser.add_argument("--data-dir", required=True, help="the live data folder")
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")
    try:
        the_market = markets.market(args.market)
        cfg = loader.load(config_path)["ingestor"]
        first = date.fromisoformat(args.first).isoformat()
        last = date.fromisoformat(args.last).isoformat()
    except (loader.ConfigError, ValueError) as exc:
        log(f"cannot start: {exc}")
        return 2
    if first > last:
        log(f"cannot start: --from {first} is after --to {last}")
        return 2
    folder = Path(args.data_dir) / the_market.folder
    market_path = folder / "market.db"
    if not market_path.is_file():
        log(f"cannot start: {the_market.name} is not created (no {market_path}); "
            "run create_market_data first")
        return 2
    lock = accounts_api.try_lock(folder)
    if lock is None:
        log(f"a pass of {the_market.name} is running (its pass lock is held)")
        return 7
    with lock, closing(sqlite3.connect(str(market_path), isolation_level=None, timeout=60)) as conn:
        try:
            sealed = _seal(conn)
            newest = latest_finished_day(conn, the_market)
        except sqlite3.Error as exc:
            log(f"cannot start: the market database cannot be read: {exc}")
            return 2
        if sealed is None:
            log("cannot start: market_data_lake has no seal row")
            return 2
        if last > newest:
            log(f"cannot start: --to {last} is after the latest finished trading day {newest}")
            return 2
        fetcher = the_market.feeds.Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
        code, loaded = fill(conn, first, last, fetcher, cfg, the_market)
        log(f"{the_market.name}: {loaded} days loaded, sealed through {_seal(conn)}")
        return code


if __name__ == "__main__":
    sys.exit(main())
