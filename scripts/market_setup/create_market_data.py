"""Create a market's data folders: an empty market.db and empty reference lists.

python -m scripts.market_setup.create_market_data --market <name>
    --data-dir <live folder> --backtest-dir <backtest folder>

Makes <live folder>/<market folder>/market.db with the schema of
core/data/market/schema.py (every table, index and trigger of a market's
database, the day seals starting before any trading day), the reference lists
funds.csv, sectors.csv and symbol_links.csv with their headers and no rows, and
the folder <backtest folder>/<market folder>. A market whose market.db exists is
left exactly as it is, and the script says so. The backtest accounts file of a
market is made by its first backtest.

Exit codes: 0 made, or already there; 2 cannot start (unknown market, a folder
that does not exist).
"""

import argparse
import os
import sys
from pathlib import Path

from core.data.market import schema
from core.markets import api as markets

# The reference lists and their headers.
REFERENCE = {
    "funds.csv": "symbol",
    "sectors.csv": "symbol,sector",
    "symbol_links.csv": "old_symbol,new_symbol",
}


def log(text):
    print(text, flush=True)


def create(data_dir, backtest_dir, the_market):
    """Make the market's folders and files. Returns the lines it logged."""
    folder = Path(data_dir) / the_market.folder
    market_db = folder / "market.db"
    reference = folder / "reference"
    backtest = Path(backtest_dir) / the_market.folder
    folder.mkdir(exist_ok=True)
    # The database is made under another name and moved into place, so a market.db
    # that exists is always whole.
    partial = folder / "market.db.new"
    for name in (partial.name, partial.name + "-wal", partial.name + "-shm"):
        if (folder / name).exists():
            (folder / name).unlink()
    schema.create(partial)
    os.replace(partial, market_db)
    reference.mkdir(exist_ok=True)
    for name, header in REFERENCE.items():
        path = reference / name
        if not path.exists():
            path.write_text(header + "\n", encoding="utf-8", newline="")
    backtest.mkdir(exist_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.market_setup.create_market_data")
    parser.add_argument("--market", required=True)
    parser.add_argument("--data-dir", required=True, help="the live data folder")
    parser.add_argument("--backtest-dir", required=True, help="the backtest data folder")
    args = parser.parse_args(argv)
    try:
        the_market = markets.market(args.market)
    except ValueError as exc:
        log(f"cannot start: {exc}")
        return 2
    for label, path in (("live", args.data_dir), ("backtest", args.backtest_dir)):
        if not Path(path).is_dir():
            log(f"cannot start: the {label} data folder {path} does not exist")
            return 2
    market_db = Path(args.data_dir) / the_market.folder / "market.db"
    if market_db.exists():
        log(f"{the_market.name} is already set up ({market_db} exists); nothing changed")
        return 0
    create(args.data_dir, args.backtest_dir, the_market)
    log(f"{the_market.name}: made {market_db}, its reference lists and "
        f"{Path(args.backtest_dir) / the_market.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
