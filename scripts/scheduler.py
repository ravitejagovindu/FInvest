"""Scheduler: keeps its own clock and starts the updater, the ingestor and the runner.

python -m scripts.scheduler --data-dir <live folder> [--config <file>]

Runs until stopped. At start-up it runs one pass at once; after that it runs a
pass once for each slot of [scheduler] slots (India time) when the slot has
passed and has not run today. A pass is scripts.run_pass's: the register step
and the calendar updater (their exit codes are only logged), then the ingestor, and the runner only
if the ingestor exited 0, all while holding the pass lock. When another pass
holds the lock, the slot is skipped and logged. It never opens a database.

It holds the scheduler lock (scheduler.lock in the data folder) for as long as
it runs. If another scheduler holds it, it logs "a scheduler is already
running" and exits 7, doing nothing else. Exit 2 if it cannot start.
"""

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.config import loader
from core.data.accounts import api as accounts_api

from scripts import run_pass as pass_code

INDIA = timezone(timedelta(hours=5, minutes=30))

CHECK_SECONDS = 60

LOCK_HELD = 7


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


def run_pass(data_dir, config_path, log, what="the start-up pass"):
    """One locked pass; when the lock is held elsewhere, log that what is skipped."""
    if not pass_code.locked_pass(data_dir, config_path, log):
        log(f"{what} skipped: a pass is already running")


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
            slot = ", ".join(sorted(due))
            log(f"slot {slot} reached")
            run_pass(data_dir, config_path, log, f"slot {slot}")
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
    lock = accounts_api.try_scheduler_lock(data_dir)
    if lock is None:
        log("a scheduler is already running")
        return LOCK_HELD
    with lock:
        try:
            serve(data_dir, config_path, slots, log)
        except KeyboardInterrupt:
            log("scheduler stopped (interrupted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
