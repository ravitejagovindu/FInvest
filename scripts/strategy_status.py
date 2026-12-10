"""Strategy status: registers a strategy and sets its backtest and paper status.

python -m scripts.strategy_status --data-dir <folder> --strategy <id>
    [--backtest <status>] [--paper <status>]

Opens the accounts file with layout 4, saves the strategy's row from its
description, then sets the statuses given (Not started, Testing or Approved).
A backtest status of Approved is refused unless the row's latest validation
Passed for its current settings (validated_version equals current_version).
Prints the row. Exit 0, 1 for a refused value, a refused approval or an unknown
strategy, 2 if it cannot start.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from core.data.accounts import store
from scripts import strategies_info


def log(text):
    print(text, flush=True)


def approval_refusal(row):
    """Why the backtest status cannot be Approved for the row, or None."""
    if row.validation_verdict is None:
        return f"{row.strategy_id} has no validation result; run a validation first"
    if row.validation_verdict != "Passed":
        return f"{row.strategy_id}'s latest validation is {row.validation_verdict}"
    if row.validated_version != row.current_version:
        return (
            f"{row.strategy_id} passed its validation for older settings "
            f"({row.validated_version}); the settings are now {row.current_version}. "
            "Validate again"
        )
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.strategy_status")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--strategy", required=True)
    parser.add_argument("--backtest")
    parser.add_argument("--paper")
    args = parser.parse_args(argv)

    known = {info["strategy_id"]: info for info in strategies_info.registry()}
    if args.strategy not in known:
        log(f"unknown strategy {args.strategy!r}; known: {sorted(known)}")
        return 1
    for value in (args.backtest, args.paper):
        if value is not None and value not in store.STRATEGY_STATUSES:
            log(f"status {value!r} is not one of {list(store.STRATEGY_STATUSES)}")
            return 1

    data_dir = Path(args.data_dir)
    if not data_dir.is_dir():
        log(f"cannot start: there is no folder {data_dir}")
        return 2
    info = known[args.strategy]
    try:
        with closing(store.open_store(data_dir / "accounts.db", layout=4)) as conn:
            store.save_strategy(
                conn,
                {
                    "strategy_id": info["strategy_id"],
                    "name": info["name"],
                    "description": info["description"],
                    "frequency": info["frequency"],
                    "current_version": info["version"],
                },
            )
            if args.backtest == "Approved":
                refusal = approval_refusal(store.strategy(conn, args.strategy))
                if refusal is not None:
                    log(f"refused: {refusal}")
                    return 1
            if args.backtest is not None or args.paper is not None:
                store.set_strategy_status(
                    conn, args.strategy, backtest=args.backtest, paper=args.paper
                )
            row = store.strategy(conn, args.strategy)
    except (RuntimeError, sqlite3.Error) as exc:
        log(f"cannot start: {exc}")
        return 2
    for name, value in row._asdict().items():
        log(f"{name}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
