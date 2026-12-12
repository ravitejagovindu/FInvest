"""Copy a market's live price data into its backtest folder.

python -m scripts.market_setup.copy_market_to_backtest --market <name>
    --data-dir <live folder> --backtest-dir <backtest folder> [--progress <file>]

Works for any market with data (a live market.db), enabled or not, with or
without a source. Copies <live folder>/<name>/market.db (through SQLite's backup, into a
file of another name that is moved into place when whole, so the copy is never
half-written) and the reference folder into <backtest folder>/<name>.
Never touches the backtest accounts file or its runs folder. Holds the market's
pass lock while it copies. With --progress <file> it keeps a small JSON of its
steps (see progress.py).

Exit codes: 0 copied, 1 the copy failed, 2 cannot start (not a valid market name, no live
market database), 7 the pass lock is held.
"""

import argparse
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from core.data.accounts import api as accounts_api
from core.markets import api as markets
from scripts.market_setup.progress import Progress


def log(text):
    print(text, flush=True)


def copy_database(source, target):
    """Copy the SQLite file source to target through the backup; target is
    replaced whole, or left as it was."""
    partial = target.with_name(target.name + ".copying")
    for suffix in ("", "-wal", "-shm"):
        stale = target.with_name(partial.name + suffix)
        if stale.exists():
            stale.unlink()
    with closing(sqlite3.connect(str(source), timeout=60)) as live:
        live.execute("PRAGMA query_only = ON")
        with closing(sqlite3.connect(str(partial))) as copy:
            live.backup(copy)
    # A -wal or -shm left beside the old file is not the new file's.
    for suffix in ("-wal", "-shm"):
        stale = target.with_name(target.name + suffix)
        if stale.exists():
            stale.unlink()
    os.replace(partial, target)


def copy_reference(source, target):
    """Copy the reference folder source to target; target is replaced whole."""
    partial = target.with_name(target.name + ".copying")
    old = target.with_name(target.name + ".old")
    for leftover in (partial, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    shutil.copytree(source, partial)
    if target.exists():
        os.replace(target, old)
    os.replace(partial, target)
    if old.exists():
        shutil.rmtree(old)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.market_setup.copy_market_to_backtest")
    parser.add_argument("--market", required=True)
    parser.add_argument("--data-dir", required=True, help="the live data folder")
    parser.add_argument("--backtest-dir", required=True, help="the backtest data folder")
    parser.add_argument("--progress", help="a file to keep a small JSON of the progress in")
    args = parser.parse_args(argv)
    name = args.market
    if not markets.valid_name(name):
        log(f"cannot start: {name!r} is not a market name")
        return 2
    try:
        clock = markets.source(name).clock
    except ValueError:  # no source: the home market's clock stamps the progress
        clock = markets.market(markets.HOME).clock
    progress = Progress(args.progress, "copy", name, clock)
    try:
        code = _run(args, name, progress)
    except Exception as exc:
        progress.finish(1, message=f"{type(exc).__name__}: {exc}")
        raise
    progress.finish(code)
    return code


def _run(args, name, progress):
    log = progress.say
    live = Path(args.data_dir) / name
    backtest = Path(args.backtest_dir) / name
    if not (live / "market.db").is_file():
        log(f"cannot start: there is no market database at {live / 'market.db'}")
        return 2
    if not (live / "reference").is_dir():
        log(f"cannot start: there is no reference folder at {live / 'reference'}")
        return 2
    if not Path(args.backtest_dir).is_dir():
        log(f"cannot start: the backtest data folder {args.backtest_dir} does not exist")
        return 2
    lock = accounts_api.try_lock(live)
    if lock is None:
        log(f"a pass of {name} is running (its pass lock is held)")
        return 7
    with lock:
        try:
            backtest.mkdir(exist_ok=True)
            progress.step("Copying the price data", 0, 2)
            copy_database(live / "market.db", backtest / "market.db")
            progress.step("Copying the reference lists", 1, 2)
            copy_reference(live / "reference", backtest / "reference")
            progress.advance(2)
        except (OSError, sqlite3.Error, shutil.Error) as exc:
            log(f"the copy failed: {exc}")
            return 1
    log(f"{name}: copied market.db and reference to {backtest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
