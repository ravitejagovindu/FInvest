"""Load a market's price history, day by day, through the market's own feed.

python -m scripts.market_setup.fill_market_history --market <name>
    --from YYYY-MM-DD --to YYYY-MM-DD --data-dir <live folder> [--config <file>]
    [--progress <file>]

Works for any market with a source (core/markets/<name>/), enabled or not.
Takes each weekday of the range that is not a known holiday, downloads it through
the market's feed and writes and seals it exactly as the daily ingestor does for
one day (the same function). A day at or before the seal is skipped, so a run
that was stopped is resumed by running it again. A day with no file published is
taken as a day without a session and skipped. The seal only moves forward, so a
skipped day is not loaded later. Holds the market's pass lock for the whole run.
Writes only the market database: no job_runs rows. Before any price day is
sealed it loads the market's corporate actions for the whole range, in
month-long pieces, with the daily ingestor's own function (same table, same
handling of new, identical and differing rows); when that fails nothing is
sealed and the run exits 1. At the end it lists, by date, every day loaded,
every day skipped as not published and every day that failed. With --progress
<file> it also keeps a small JSON of its steps and those lists (see progress.py).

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
from scripts.daily_ingestor import add_symbol_links, due_dates, load_actions, load_one_day, log
from scripts.market_setup.progress import Progress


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


def month_pieces(first, last):
    """(first, last) ISO dates of each calendar month of the range, the first and
    last pieces cut to the range."""
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    pieces = []
    while start <= end:
        month_end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        stop = min(month_end, end)
        pieces.append((start.isoformat(), stop.isoformat()))
        start = stop + timedelta(days=1)
    return pieces


def fill_actions(conn, first, last, fetcher, the_market, progress, ref_dir):
    """Store the market's corporate actions of the range, and add its renames to
    the market's symbol_links.csv in ref_dir (a pair already there is not added
    again, a conflicting pair is skipped with a note). Returns True when all
    pieces are in, False (after logging why) when one could not be read."""
    new_total = differing_total = links_total = 0
    pieces = month_pieces(first, last)
    for number, (piece_first, piece_last) in enumerate(pieces):
        progress.step("Corporate actions", number, len(pieces), piece_first)
        try:
            wanted = the_market.feeds.corporate_actions(fetcher, piece_first, piece_last)
            new, differing = load_actions(conn, wanted, the_market, ref_dir)
            links = the_market.feeds.symbol_links(fetcher, piece_first, piece_last)
            added, notes = add_symbol_links(ref_dir, links, conn) if links else (0, [])
        except Exception as exc:
            progress.say(f"corporate actions {piece_first} to {piece_last}: FAILED: {exc}")
            return False
        new_total += new
        differing_total += differing
        links_total += added
        line = f"corporate actions {piece_first} to {piece_last}: {len(wanted)} listed, {new} new"
        if differing:
            line += f", {differing} already stored with other values (unchanged)"
        if links:
            line += f"; {len(links)} renames listed, {added} new in symbol_links.csv"
        progress.say(line)
        for note in notes:
            progress.say(f"  note: {note}")
    progress.advance(len(pieces))
    progress.say(f"corporate actions {first} to {last}: {new_total} new in all"
        + (f", {differing_total} differing (unchanged)" if differing_total else "")
        + (f"; {links_total} symbol links added" if links_total else ""))
    return True


def fill(conn, first, last, fetcher, cfg, the_market, progress):
    """Load each day from first to last. Returns (exit code, days loaded, days
    skipped as not published, days failed, the failure line or None)."""
    say = progress.say
    loaded_days = []
    skipped = []
    failed = []
    failure_line = None
    days = due_dates((date.fromisoformat(first) - timedelta(days=1)).isoformat(),
                     last, "23:59", "00:00")
    for number, day in enumerate(days):
        progress.step("Price days", number, len(days), day)
        sealed = _seal(conn)
        if day <= sealed:
            say(f"{day}: already loaded (sealed through {sealed})")
            continue
        name = date_validator.holiday(conn, day)
        if name is not None:
            say(f"{day}: holiday ({name})")
            continue
        failure = None
        for attempt in range(cfg["max_retries"] + 1):
            if attempt:
                say(f"{day}: retry {attempt} of {cfg['max_retries']} after: {failure}")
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
            say(f"{day}: no file, taken as no session ({failure})")
            skipped.append(day)
            continue
        if failure is not None:
            failure_line = f"{day}: FAILED ({failure.cause}): {failure}"
            say(failure_line)
            failed.append(day)
            break
        loaded_days.append(day)
        line = f"{day}: loaded {len(parts.tradable)} tradable and {len(parts.restricted)} restricted rows"
        say(line + ("; " + "; ".join(notes) if notes else ""))
    else:
        progress.advance(len(days))
    say("days loaded: " + (", ".join(loaded_days) or "none"))
    say("days skipped as not published: " + (", ".join(skipped) or "none"))
    say("days failed: " + (", ".join(failed) or "none"))
    return (1 if failed else 0), loaded_days, skipped, failed, failure_line


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.market_setup.fill_market_history")
    parser.add_argument("--market", required=True)
    parser.add_argument("--from", dest="first", required=True)
    parser.add_argument("--to", dest="last", required=True)
    parser.add_argument("--data-dir", required=True, help="the live data folder")
    parser.add_argument("--config")
    parser.add_argument("--progress", help="a file to keep a small JSON of the progress in")
    args = parser.parse_args(argv)
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")
    try:
        the_market = markets.source(args.market)
    except ValueError as exc:
        log(f"cannot start: {exc}")
        return 2
    progress = Progress(args.progress, "fill", the_market.name, the_market.clock)
    lists = {"loaded": [], "skipped": [], "failed": []}
    try:
        code, message = _run(args, config_path, the_market, progress, lists)
    except Exception as exc:
        progress.finish(1, message=f"{type(exc).__name__}: {exc}", **lists)
        raise
    progress.finish(code, message=message, **lists)
    return code


def _run(args, config_path, the_market, progress, lists):
    """The work of main: returns (exit code, the one-line message)."""
    log = progress.say
    try:
        cfg = loader.load(config_path)["ingestor"]
        first = date.fromisoformat(args.first).isoformat()
        last = date.fromisoformat(args.last).isoformat()
    except (loader.ConfigError, ValueError) as exc:
        log(f"cannot start: {exc}")
        return 2, progress.message
    if first > last:
        log(f"cannot start: --from {first} is after --to {last}")
        return 2, progress.message
    folder = Path(args.data_dir) / the_market.folder
    market_path = folder / "market.db"
    if not market_path.is_file():
        log(f"cannot start: {the_market.name} is not created (no {market_path}); "
            "run create_market_data first")
        return 2, progress.message
    lock = accounts_api.try_lock(folder)
    if lock is None:
        log(f"a pass of {the_market.name} is running (its pass lock is held)")
        return 7, progress.message
    with lock, closing(sqlite3.connect(str(market_path), isolation_level=None, timeout=60)) as conn:
        try:
            sealed = _seal(conn)
            newest = latest_finished_day(conn, the_market)
        except sqlite3.Error as exc:
            log(f"cannot start: the market database cannot be read: {exc}")
            return 2, progress.message
        if sealed is None:
            log("cannot start: market_data_lake has no seal row")
            return 2, progress.message
        if last > newest:
            log(f"cannot start: --to {last} is after the latest finished trading day {newest}")
            return 2, progress.message
        fetcher = the_market.feeds.Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
        if not fill_actions(conn, first, last, fetcher, the_market, progress, folder / "reference"):
            message = progress.message
            log("days loaded: none")
            log("days skipped as not published: none")
            log("days failed: none (the corporate actions failed, so no price day was loaded)")
            return 1, message
        code, loaded, skipped, failed, failure_line = fill(
            conn, first, last, fetcher, cfg, the_market, progress)
        lists.update(loaded=loaded, skipped=skipped, failed=failed)
        log(f"{the_market.name}: {len(loaded)} days loaded, sealed through {_seal(conn)}")
        return code, (failure_line if failure_line else progress.message)

if __name__ == "__main__":
    sys.exit(main())
