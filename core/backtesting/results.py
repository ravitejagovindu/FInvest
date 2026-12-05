"""Writing the three result files of a run."""

import csv
import json
from datetime import date

from . import metrics

# The saved columns, all but account_id.
_TRADE_COLUMNS = (
    "trade_id", "strategy_id", "symbol", "sector", "entry_date", "exit_date",
    "entry_price", "exit_price", "shares", "initial_stop", "risk_amount",
    "gross_pnl", "costs", "net_pnl", "r_multiple", "exit_reason", "flags",
)
_DAILY_COLUMNS = (
    "date", "equity", "cash", "holdings_value", "open_positions", "warnings",
)

_LISTED_FAILURES = 50
_DECIMALS = 4


def write(folder, run, history, failures):
    """Create the run's folder and write trades.csv, daily.csv and summary.json.

    run holds name, account_id, strategy_id, start, end, sessions and
    start_capital. history is the account's saved rows, already in order.
    """
    folder.mkdir(parents=True)
    _write_csv(folder / "trades.csv", _TRADE_COLUMNS, history["closed_trades"])
    _write_csv(folder / "daily.csv", _DAILY_COLUMNS, history["daily"])
    text = json.dumps(_summary(run, history, failures), indent=2)
    (folder / "summary.json").write_text(text + "\n", encoding="utf-8")


def _write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows([getattr(row, column) for column in columns] for row in rows)


def _summary(run, history, failures):
    capital = run["start_capital"]
    equities = [row.equity for row in history["daily"]]
    trades = history["closed_trades"]
    end_equity = equities[-1]
    numbers = {
        "start_capital": capital,
        "end_equity": end_equity,
        "total_return_pct": metrics.total_return_pct(capital, end_equity),
        "cagr_pct": metrics.cagr_pct(
            capital,
            end_equity,
            date.fromisoformat(run["start"]),
            date.fromisoformat(run["end"]),
        ),
        "max_drawdown_pct": metrics.max_drawdown_pct(capital, equities),
        "trades": len(trades),
        "win_rate_pct": metrics.win_rate_pct([t.net_pnl for t in trades]),
        "average_net_r": metrics.average_net_r([t.r_multiple for t in trades]),
    }
    return {
        **{key: run[key] for key in ("name", "account_id", "strategy_id")},
        **{key: run[key] for key in ("start", "end", "sessions")},
        **{key: _rounded(value) for key, value in numbers.items()},
        "checks": {
            "passed": not failures,
            "failures": len(failures),
            "listed": [f._asdict() for f in failures[:_LISTED_FAILURES]],
        },
    }


def _rounded(value):
    return round(value, _DECIMALS) if isinstance(value, float) else value
