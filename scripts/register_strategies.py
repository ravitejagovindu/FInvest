"""Register strategies: make the live strategies table match the registry.

python -m scripts.register_strategies --data-dir <live folder> [--config <file>]

In one transaction on the live accounts file (layout 7): every strategy in the
registry without a row gets one (active), and every strategy gets a
strategy_markets row, with both statuses Not started, no approved version and
no validation, for each market that has none (all markets, one pass); a row
whose strategy is in the registry gets
its name, description, frequency and current version refreshed, and is active;
a row whose strategy is not in the registry becomes inactive, and every
non-backtest account that follows it is paused with the reason
strategy_inactive (it stays paused if the strategy comes back).

Prints what it added, refreshed and marked inactive. Exit 0, or 2 when it
cannot start (no folder, no accounts file, the config or the file cannot be
read). The config is read only for the costs an upgrade of the accounts layout
needs. It runs at the start of every pass and on the app's refresh.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from core.config import loader
from core.markets import api as markets
from core.data.accounts import store
from core.strategies import registry

# The layout the live accounts file is opened with.
LAYOUT = store.LAYOUT_MARKETS


def log(text):
    print(text, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.register_strategies")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--config")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    if not data_dir.is_dir():
        log(f"cannot start: there is no folder {data_dir}")
        return 2
    path = data_dir / "accounts.db"
    if not path.is_file():
        log(f"cannot start: there is no accounts file at {path}")
        return 2
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")

    def config_costs():
        return dict(markets.market(markets.HOME).settings["costs"])

    try:
        described = registry.registry()
        with closing(store.open_store(path, layout=LAYOUT, costs=config_costs)) as conn:
            report = store.register_strategies(conn, described)
    except (RuntimeError, sqlite3.Error, loader.ConfigError) as exc:
        log(f"cannot start: {exc}")
        return 2
    log(f"added: {', '.join(report['added']) or 'none'}")
    refreshed = [
        f"{item['strategy_id']}{'' if item['changed'] else ' (unchanged)'}"
        for item in report["refreshed"]
    ]
    log(f"refreshed: {', '.join(refreshed) or 'none'}")
    log(f"marked inactive: {', '.join(report['inactive']) or 'none'}")
    if report["paused"]:
        log(f"accounts paused (strategy inactive): {', '.join(report['paused'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
