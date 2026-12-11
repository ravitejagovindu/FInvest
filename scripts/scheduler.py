"""Scheduler: keeps each market's clock and starts that market's passes.

python -m scripts.scheduler --data-dir <live folder> [--config <file>]

Runs until stopped. At start-up it runs one pass of every market at once; after
that it runs a pass of a market once for each of the market's slots (its
[schedule] slots, in the market's own time, from the door) when the slot has
passed and has not run today. A pass is scripts.run_pass's: the register step
and the market's calendar updater (their exit codes are only logged), then its
ingestor, and its runner only if the ingestor exited 0, all while holding the
market's pass lock. When another pass of the market holds the lock, the slot is
skipped and logged. It never opens a database.

It holds the scheduler lock (scheduler.lock in the data folder, one for all markets) for as long as
it runs. If another scheduler holds it, it logs "a scheduler is already
running" and exits 7, doing nothing else. Exit 2 if it cannot start.
"""

import argparse
import sys
import time
from pathlib import Path

from core.config import loader
from core.data.accounts import api as accounts_api
from core.markets import api as markets

from scripts import run_pass as pass_code

CHECK_SECONDS = 60

LOCK_HELD = 7


def now(the_market=None):
    """The market's time now, without zone (the home market's by default)."""
    the_market = the_market or markets.market(markets.HOME)
    return the_market.clock.now().replace(tzinfo=None)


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


def schedules():
    """Every market's slots (HH:MM texts), from the door: {market name: slots}."""
    return {
        name: tuple(markets.market(name).settings["schedule"]["slots"])
        for name in markets.names()
    }


def run_pass(data_dir, config_path, log, the_market, what="the start-up pass"):
    """One locked pass of the market; when its lock is held elsewhere, log that
    what is skipped."""
    if not pass_code.locked_pass(data_dir, config_path, log, the_market):
        log(f"{what} of {the_market.name} skipped: a pass is already running")


def passed_slots(slots, moment):
    """The slots (HH:MM texts) whose time has come on moment's day."""
    clock = moment.strftime("%H:%M")
    return {slot for slot in slots if slot <= clock}


def serve(data_dir, config_path, log, check_seconds=CHECK_SECONDS, clock=now,
          sleep=time.sleep, stop=lambda: False):
    """Run a pass of each market at once, then a pass of a market whenever one of
    its slots has newly passed by its own clock (clock(market) is its time).

    Slots that have passed when it starts count as done. A slot is only counted
    for the day it belongs to; each market's record starts again each day. Returns
    when stop() is true.
    """
    found = {name: markets.market(name) for name in markets.names()}
    state = {}
    for name, the_market in found.items():
        slots = tuple(the_market.settings["schedule"]["slots"])
        moment = clock(the_market)
        state[name] = [moment.date(), passed_slots(slots, moment), slots]
        log(
            f"scheduler started, {name} slots {', '.join(sorted(slots))} "
            f"({name} time)"
        )
    for name, the_market in found.items():
        run_pass(data_dir, config_path, log, the_market)
    while not stop():
        sleep(check_seconds)
        if stop():
            break
        for name, the_market in found.items():
            day, done, slots = state[name]
            moment = clock(the_market)
            if moment.date() != day:
                state[name][0] = moment.date()
                done = state[name][1] = set()
            due = passed_slots(slots, moment) - done
            if due:
                done |= due
                slot = ", ".join(sorted(due))
                log(f"{name} slot {slot} reached")
                run_pass(data_dir, config_path, log, the_market, f"slot {slot}")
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
        loader.load(config_path)  # a bad config stops the scheduler, not each pass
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
            serve(data_dir, config_path, log)
        except KeyboardInterrupt:
            log("scheduler stopped (interrupted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
