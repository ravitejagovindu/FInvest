"""One pass: the calendar updater, the ingestor, then the runner if the ingestor exited 0.

python -m scripts.run_pass --data-dir <live folder> [--config <file>]

Holds the pass lock of the data folder for the whole pass. If another pass holds
it, it logs "a pass is already running" and exits 7, changing nothing. Exit 0
when the pass ran (whatever the scripts' own exit codes, which are logged), 2 if
it cannot start. It never opens a database. The scheduler runs its passes
through locked_pass.
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.config import loader
from core.data.accounts import api as accounts_api

INDIA = timezone(timedelta(hours=5, minutes=30))

# The scripts a pass starts, as `python -m` module names.
UPDATER = "scripts.calendar_updater"
INGESTOR = "scripts.daily_ingestor"
RUNNER = "scripts.suggestion_runner"

LOCK_HELD = 7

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


def print_log(text):
    """One line with the India time on the screen (the pass log when started detached)."""
    try:
        print(f"{now():%Y-%m-%d %H:%M:%S} {text}", flush=True)
    except (OSError, ValueError):  # no screen
        pass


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
    """One pass, without the lock: the updater, the ingestor, then the runner if
    the ingestor exited 0."""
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


def locked_pass(data_dir, config_path, log):
    """One pass while holding the pass lock. False, with nothing run, when the
    lock is held elsewhere."""
    lock = accounts_api.try_lock(data_dir)
    if lock is None:
        return False
    with lock:
        run_pass(data_dir, config_path, log)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.run_pass")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--config")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir).resolve()
    if not data_dir.is_dir():
        print_log(f"cannot start: there is no data folder {data_dir}")
        return 2
    lock = accounts_api.try_lock(data_dir)
    if lock is None:
        print_log("a pass is already running")
        return LOCK_HELD
    with lock:
        config_path = Path(
            args.config or Path(loader.__file__).with_name("shared.toml")
        ).resolve()
        if not config_path.is_file():
            print_log(f"cannot start: there is no config file {config_path}")
            return 2
        print_log("pass started")
        run_pass(data_dir, config_path, print_log)
        print_log("pass ended")
    return 0


if __name__ == "__main__":
    sys.exit(main())
