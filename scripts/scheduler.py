"""Scheduler: keeps its own clock and starts the updater, the ingestor and the runner.

python -m scripts.scheduler --data-dir <live folder> [--config <file>]

Runs until stopped. At start-up it runs one pass at once; after that it runs a
pass once for each slot of [scheduler] slots (India time) when the slot has
passed and has not run today. A pass starts the calendar updater (its exit code
is only logged), then the ingestor, and starts the runner only if the ingestor
exited 0. It never opens a database.
"""

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.config import loader

INDIA = timezone(timedelta(hours=5, minutes=30))

# The scripts a pass starts, as `python -m` module names.
UPDATER = "scripts.calendar_updater"
INGESTOR = "scripts.daily_ingestor"
RUNNER = "scripts.suggestion_runner"

CHECK_SECONDS = 60
_REPO_ROOT = Path(__file__).resolve().parent.parent

# What each ingestor exit code means, and whether the runner follows.
_INGESTOR_EXITS = {
    0: "everything due is loaded, or nothing was due",
    1: "a day failed after its retries",
    6: "every due day was a holiday",
    7: "a run is already in progress",
}


def now():
    """The India time now, without zone."""
    return datetime.now(INDIA).replace(tzinfo=None)


class Logger:
    """One line per event, on the screen and appended to scheduler.log."""

    def __init__(self, folder):
        self.path = Path(folder) / "logs" / "scheduler.log"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, text):
        line = f"{now():%Y-%m-%d %H:%M:%S} {text}"
        try:
            print(line, flush=True)
        except (OSError, ValueError):  # no screen when started detached
            pass
        with open(self.path, "a", encoding="utf-8") as file:
            file.write(line + "\n")


def _start(module, data_dir, config_path, log):
    """Run a script to its end, copy its output to the log, return its exit code."""
    command = [
        sys.executable, "-m", module, "--data-dir", str(data_dir),
        "--config", str(config_path),
    ]
    log(f"starting {module}")
    done = subprocess.run(
        command,
        cwd=_REPO_ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    for line in done.stdout.splitlines():
        log(f"  {module}: {line}")
    return done.returncode


def run_pass(data_dir, config_path, log):
    """One pass: the updater, the ingestor, then the runner if the ingestor exited 0."""
    try:
        code = _start(UPDATER, data_dir, config_path, log)
        log(f"{UPDATER} exited {code}" + ("" if code == 0 else " (the pass goes on)"))
    except OSError as exc:
        log(f"cannot start {UPDATER}: {exc}; the pass goes on")
    try:
        code = _start(INGESTOR, data_dir, config_path, log)
    except OSError as exc:
        log(f"cannot start {INGESTOR}: {exc}")
        return
    if code != 0:
        meaning = _INGESTOR_EXITS.get(code, "unexpected exit code")
        log(f"{INGESTOR} exited {code} ({meaning}); the pass ends")
        return
    log(f"{INGESTOR} exited 0; starting the runner")
    try:
        code = _start(RUNNER, data_dir, config_path, log)
    except OSError as exc:
        log(f"cannot start {RUNNER}: {exc}")
        return
    log(f"{RUNNER} exited {code}" + ("" if code == 0 else " (an account failed)"))


def passed_slots(slots, moment):
    """The slots (HH:MM texts) whose time has come on moment's day."""
    clock = moment.strftime("%H:%M")
    return {slot for slot in slots if slot <= clock}


def serve(data_dir, config_path, slots, log, check_seconds=CHECK_SECONDS, clock=now,
          sleep=time.sleep, stop=lambda: False):
    """Run a pass at once, then a pass whenever a slot has newly passed.

    Slots that have passed when it starts count as done. A slot is only counted
    for the day it belongs to; the record starts again each day. Returns when
    stop() is true.
    """
    moment = clock()
    day, done = moment.date(), passed_slots(slots, moment)
    log(f"scheduler started, slots {', '.join(sorted(slots))} (India time)")
    run_pass(data_dir, config_path, log)
    while not stop():
        sleep(check_seconds)
        if stop():
            break
        moment = clock()
        if moment.date() != day:
            day, done = moment.date(), set()
        due = passed_slots(slots, moment) - done
        if due:
            done |= due
            log(f"slot {', '.join(sorted(due))} reached")
            run_pass(data_dir, config_path, log)
    log("scheduler stopped")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.scheduler")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--config")
    args = parser.parse_args(argv)

    config_path = Path(
        args.config or Path(loader.__file__).with_name("shared.toml")
    ).resolve()
    try:
        slots = tuple(loader.load(config_path)["scheduler"]["slots"])
    except loader.ConfigError as exc:
        print(f"cannot start: {exc}", flush=True)
        return 2
    data_dir = Path(args.data_dir).resolve()
    log = Logger(data_dir)
    try:
        serve(data_dir, config_path, slots, log)
    except KeyboardInterrupt:
        log("scheduler stopped (interrupted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
