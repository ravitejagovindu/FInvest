"""Strategy status: registers a strategy and sets its backtest and paper status.

python -m scripts.strategy_status --data-dir <folder> --strategy <id>
    [--backtest <status>] [--paper <status>]
python -m scripts.strategy_status --data-dir <folder> --strategy <id>
    --record-validation <file>

Opens the accounts file with layout 5, saves the strategy's row from its
description, then sets the statuses given (Not started, Testing or Approved).
A backtest status of Approved is refused unless the row's latest validation
Passed for its current settings (validated_version equals current_version).

--record-validation records a validation done by hand (overridden): the file is
JSON {"verdict", "validated_at", "figures"}; its shape is checked (figures in
the validation run's shape plus "overridden": true) and it is saved for the
strategy's current version. It changes no status and no approved_version, and
cannot be given with --backtest or --paper.

Prints the row. Exit 0, 1 for a refused value, a refused approval, a malformed
validation file or an unknown strategy, 2 if it cannot start.
"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from core.config import loader
from core.data.accounts import store
from scripts import strategies_info


def log(text):
    print(text, flush=True)


def config_costs():
    """The shared config's [costs] (used only to upgrade the accounts layout)."""
    return dict(loader.load(Path(loader.__file__).with_name("shared.toml"))["costs"])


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


_RECORD_KEYS = {"verdict", "validated_at", "figures"}
_FIGURE_KEYS = {"overridden", "windows", "runs", "gates", "in_sample", "baseline", "reason"}
_GATE_KEYS = {"gate", "figure", "mark", "passed"}


def _is_count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_day(value):
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return len(value) == 10


def _keys_problem(what, given, wanted):
    if not isinstance(given, dict):
        return f"{what} is not an object"
    missing = sorted(wanted - given.keys())
    extra = sorted(given.keys() - wanted)
    if missing:
        return f"{what} has no {missing}"
    if extra:
        return f"{what} has unknown keys {extra}"
    return None


def record_problem(record):
    """Why a hand-recorded validation file is malformed, or None."""
    problem = _keys_problem("the file", record, _RECORD_KEYS)
    if problem:
        return problem
    if record["verdict"] not in store.VALIDATION_VERDICTS:
        return f"verdict {record['verdict']!r} is not one of {list(store.VALIDATION_VERDICTS)}"
    at = record["validated_at"]
    try:
        if not isinstance(at, str) or "T" not in at:
            raise ValueError
        datetime.fromisoformat(at)
    except ValueError:
        return f"validated_at {at!r} is not an ISO time"
    figures = record["figures"]
    problem = _keys_problem("figures", figures, _FIGURE_KEYS)
    if problem:
        return problem
    if figures["overridden"] is not True:
        return "figures.overridden must be true"
    windows = figures["windows"]
    problem = _keys_problem("figures.windows", windows, {"in", "out"})
    if problem:
        return problem
    for side in ("in", "out"):
        window = windows[side]
        if window is not None and not (
            isinstance(window, list) and len(window) == 2 and all(_is_day(d) for d in window)
        ):
            return f"figures.windows.{side} is not null or [start, end] dates"
    if not _is_count(figures["runs"]):
        return "figures.runs is not a whole number"
    gates = figures["gates"]
    if not isinstance(gates, list):
        return "figures.gates is not a list"
    for n, gate in enumerate(gates):
        problem = _keys_problem(f"figures.gates[{n}]", gate, _GATE_KEYS)
        if problem:
            return problem
        if not isinstance(gate["gate"], str) or not gate["gate"]:
            return f"figures.gates[{n}].gate is not a name"
        if gate["figure"] is not None and not _is_number(gate["figure"]):
            return f"figures.gates[{n}].figure is not a number or null"
        if not _is_number(gate["mark"]):
            return f"figures.gates[{n}].mark is not a number"
        if not isinstance(gate["passed"], bool):
            return f"figures.gates[{n}].passed is not true or false"
    in_sample = figures["in_sample"]
    if in_sample is not None and not (
        isinstance(in_sample, dict)
        and all(v is None or _is_number(v) for v in in_sample.values())
    ):
        return "figures.in_sample is not null or an object of figures"
    baseline = figures["baseline"]
    problem = _keys_problem("figures.baseline", baseline, {"beaten", "runs"})
    if problem:
        return problem
    if not (_is_count(baseline["beaten"]) and _is_count(baseline["runs"])):
        return "figures.baseline beaten and runs are not whole numbers"
    if figures["reason"] is not None and not isinstance(figures["reason"], str):
        return "figures.reason is not text or null"
    return None


def read_record(path):
    """The hand-recorded validation in the file, or (None, why it is refused)."""
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        return None, f"cannot read {path}: {exc}"
    except ValueError as exc:
        return None, f"{path} is not JSON: {exc}"
    problem = record_problem(record)
    if problem:
        return None, problem
    return record, None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.strategy_status")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--strategy", required=True)
    parser.add_argument("--backtest")
    parser.add_argument("--paper")
    parser.add_argument("--record-validation")
    args = parser.parse_args(argv)

    known = {info["strategy_id"]: info for info in strategies_info.registry()}
    if args.strategy not in known:
        log(f"unknown strategy {args.strategy!r}; known: {sorted(known)}")
        return 1
    for value in (args.backtest, args.paper):
        if value is not None and value not in store.STRATEGY_STATUSES:
            log(f"status {value!r} is not one of {list(store.STRATEGY_STATUSES)}")
            return 1
    record = None
    if args.record_validation is not None:
        if args.backtest is not None or args.paper is not None:
            log("refused: --record-validation changes no status; give it without --backtest or --paper")
            return 1
        record, problem = read_record(args.record_validation)
        if problem is not None:
            log(f"refused: {problem}")
            return 1

    data_dir = Path(args.data_dir)
    if not data_dir.is_dir():
        log(f"cannot start: there is no folder {data_dir}")
        return 2
    info = known[args.strategy]
    try:
        with closing(
            store.open_store(data_dir / "accounts.db", layout=5, costs=config_costs)
        ) as conn:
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
            if record is not None:
                store.save_validation(
                    conn,
                    args.strategy,
                    info["version"],
                    record["verdict"],
                    record["figures"],
                    at=record["validated_at"],
                )
            row = store.strategy(conn, args.strategy)
    except (RuntimeError, sqlite3.Error, loader.ConfigError) as exc:
        log(f"cannot start: {exc}")
        return 2
    for name, value in row._asdict().items():
        log(f"{name}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
