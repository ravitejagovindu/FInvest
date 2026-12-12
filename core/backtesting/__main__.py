"""The command line: python -m core.backtesting."""

import argparse
import sys

from core.markets import api as markets

from .backtest_runner import Refused, run_backtest


def main(arguments=None):
    parser = argparse.ArgumentParser(
        prog="python -m core.backtesting",
        description="Replay a window of past sessions and check the saved books.",
    )
    parser.add_argument("--name", required=True, help="run name, and its folder under runs")
    parser.add_argument("--start", required=True, help="first date of the window (ISO)")
    parser.add_argument("--end", required=True, help="last date of the window (ISO)")
    parser.add_argument(
        "--data-dir", required=True,
        help="the backtest data folder (the market's own folder is opened inside it)",
    )
    parser.add_argument("--account", default="backtest", help="account id")
    parser.add_argument("--config", help="path to the shared config")
    parser.add_argument("--market", default=markets.HOME, help="the market the run is in")
    parser.add_argument(
        "--strategy",
        required=True,
        help="the one strategy id the run uses",
    )
    # These are used when the account is created; later they must match it.
    parser.add_argument("--capital", type=float, dest="start_capital")
    parser.add_argument("--risk-per-trade", type=float, dest="risk_per_trade_pct")
    parser.add_argument("--max-positions", type=int, dest="max_positions")
    parser.add_argument("--max-total-risk", type=float, dest="max_total_risk_pct")
    parser.add_argument("--max-sector", type=float, dest="max_sector_pct")
    given = parser.parse_args(arguments)

    details = {
        key: getattr(given, key)
        for key in (
            "start_capital",
            "risk_per_trade_pct",
            "max_positions",
            "max_total_risk_pct",
            "max_sector_pct",
        )
    }
    try:
        outcome = run_backtest(
            given.name,
            given.start,
            given.end,
            given.data_dir,
            given.account,
            given.config,
            details,
            strategy=given.strategy,
            market_name=given.market,
        )
    except Refused as error:
        parser.exit(1, f"refused: {error}\n")
    status = 1 if outcome.failures else 0
    print(f"{outcome.folder}  exit status {status}  failed checks {len(outcome.failures)}")
    return status


if __name__ == "__main__":
    sys.exit(main())
