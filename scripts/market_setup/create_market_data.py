"""Create a market's data folders: an empty market.db and empty reference lists.

python -m scripts.market_setup.create_market_data --market <name>
    --data-dir <live folder> --backtest-dir <backtest folder> [--progress <file>]

Works for any valid market name (core.markets.api.valid_name), enabled or not,
with or without a source. Makes <live folder>/<name>/market.db with the schema of
core/data/market/schema.py (every table, index and trigger of a market's
database, the day seals starting before any trading day), the reference lists
funds.csv, sectors.csv and symbol_links.csv with their headers and no rows, and
the folder <backtest folder>/<name>. A market whose market.db exists is
left exactly as it is, and the script says so. The backtest accounts file of a
market is made by its first backtest. With --progress <file> it keeps a small
JSON of its steps (see progress.py).

Exit codes: 0 made, or already there; 2 cannot start (not a valid market name, a
folder that does not exist).
"""

import argparse
import os
import sys
from pathlib import Path

from core.data.market import schema
from core.markets import api as markets
from scripts.market_setup.progress import Progress

# The reference lists and their headers.
REFERENCE = {
    "funds.csv": "symbol",
    "sectors.csv": "symbol,sector",
    "symbol_links.csv": "old_symbol,new_symbol",
}


def log(text):
    print(text, flush=True)


def create(data_dir, backtest_dir, name, progress=None):
    """Make the market's folders and files."""
    def step(done, text):
        if progress is not None:
            progress.step(text, done, 3)

    step(0, "Making the market database")
    folder = Path(data_dir) / name
    market_db = folder / "market.db"
    reference = folder / "reference"
    backtest = Path(backtest_dir) / name
    folder.mkdir(exist_ok=True)
    # The database is made under another name and moved into place, so a market.db
    # that exists is always whole.
    partial = folder / "market.db.new"
    for name in (partial.name, partial.name + "-wal", partial.name + "-shm"):
        if (folder / name).exists():
            (folder / name).unlink()
    schema.create(partial)
    os.replace(partial, market_db)
    step(1, "Making the reference lists")
    reference.mkdir(exist_ok=True)
    for name, header in REFERENCE.items():
        path = reference / name
        if not path.exists():
            path.write_text(header + "\n", encoding="utf-8", newline="")
    step(2, "Making the backtest folder")
    backtest.mkdir(exist_ok=True)
    step(3, "Done")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.market_setup.create_market_data")
    parser.add_argument("--market", required=True)
    parser.add_argument("--data-dir", required=True, help="the live data folder")
    parser.add_argument("--backtest-dir", required=True, help="the backtest data folder")
    parser.add_argument("--progress", help="a file to keep a small JSON of the progress in")
    args = parser.parse_args(argv)
    name = args.market
    if not markets.valid_name(name):
        log(f"cannot start: {name!r} is not a market name")
        return 2
    progress = Progress(args.progress, "create", name, _clock(name))
    try:
        code = _run(args, name, progress)
    except Exception as exc:
        progress.finish(1, message=f"{type(exc).__name__}: {exc}")
        raise
    progress.finish(code)
    return code


def _clock(name):
    """The market's own clock when it has a source, else the home market's."""
    try:
        return markets.source(name).clock
    except ValueError:
        return markets.market(markets.HOME).clock


def _run(args, name, progress):
    log = progress.say
    for label, path in (("live", args.data_dir), ("backtest", args.backtest_dir)):
        if not Path(path).is_dir():
            log(f"cannot start: the {label} data folder {path} does not exist")
            return 2
    market_db = Path(args.data_dir) / name / "market.db"
    if market_db.exists():
        log(f"{name} is already set up ({market_db} exists); nothing changed")
        return 0
    create(args.data_dir, args.backtest_dir, name, progress)
    log(f"{name}: made {market_db}, its reference lists and "
        f"{Path(args.backtest_dir) / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
