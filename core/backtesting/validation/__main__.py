"""The command line: python -m core.backtesting.validation.

python -m core.backtesting.validation --strategy <id> --backtest-dir <Backtest_Data>
    --live-dir <Live_Data> [--market <name>] [--runs N]

Exit 0 when a result was written (passed or not), 2 when it cannot start.
"""

import argparse
import sys

from core.markets import api as markets

from .api import CannotStart, validate_strategy


def main(arguments=None):
    parser = argparse.ArgumentParser(
        prog="python -m core.backtesting.validation",
        description="Validate a strategy on the years it was not tuned on.",
    )
    parser.add_argument("--strategy", required=True, help="the strategy id")
    parser.add_argument("--backtest-dir", required=True, help="the backtest data folder")
    parser.add_argument("--live-dir", required=True, help="the folder of the live accounts file")
    parser.add_argument("--market", default=markets.HOME, help="the market to validate in")
    parser.add_argument(
        "--runs", type=int, default=None,
        help="random runs (default: the config's [validation] random_runs)",
    )
    given = parser.parse_args(arguments)
    try:
        result = validate_strategy(
            given.strategy, given.backtest_dir, given.live_dir, given.runs,
            market_name=given.market,
        )
    except CannotStart as error:
        print(f"cannot start: {error}", flush=True)
        return 2
    figures = result["figures"]
    for gate in figures["gates"]:
        mark = "passed" if gate["passed"] else "not passed"
        print(f"{gate['gate']}: {gate['figure']} (mark {gate['mark']}) {mark}")
    if figures["reason"]:
        print(f"reason: {figures['reason']}")
    print(f"{result['strategy_id']} {result['version']}: {result['verdict']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
