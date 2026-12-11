"""One pass of a market: the register step, the market's calendar updater, ingestor, surveillance updater, then its runner if the ingestor exited 0.

python -m scripts.run_pass --data-dir <live folder> --market <name>
    [--config <file>] [--account <id>]

Holds the pass lock of the market's folder (<live folder>/<market folder>) for
the whole pass. If another pass of that market holds it, it logs "a pass is
already running" and exits 7, changing nothing. Exit 0 when the pass ran
(whatever the scripts' own exit codes, which are logged), 2 if it cannot start
(an unknown market, no folder, no config). It never opens a database. The
scheduler runs its passes through locked_pass.

The register step covers every market; the other steps are started with
--market. The surveillance updater runs only if the market has surveillance
lists.

With --account <id>, the pass (still holding the lock) starts only the runner
with --account <id>: no calendar updater, no ingestor.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from core.config import loader
from core.data.accounts import api as accounts_api
from core.markets import api as markets

# The scripts a pass starts, as `python -m` module names.
REGISTER = "scripts.register_strategies"
UPDATER = "scripts.calendar_updater"
INGESTOR = "scripts.daily_ingestor"
SURVEILLANCE = "scripts.surveillance_updater"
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
    """The home market's time now, without zone."""
    return markets.market(markets.HOME).clock.now().replace(tzinfo=None)


def print_log(text):
    """One line with the time on the screen (the pass log when started detached)."""
    try:
        print(f"{now():%Y-%m-%d %H:%M:%S} {text}", flush=True)
    except (OSError, ValueError):  # no screen
        pass


def _start(module, data_dir, config_path, log, extra=()):
    """Run a script to its end, copy its output to the log, return its exit code."""
    command = [
        sys.executable, "-m", module, "--data-dir", str(data_dir),
        "--config", str(config_path), *extra,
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


def market_dir(data_dir, the_market):
    """The market's folder in the data folder."""
    return Path(data_dir) / the_market.folder


def run_pass(data_dir, config_path, log, the_market):
    """One pass of the market, without the lock: the register step (the
    strategies table made to match the registry, for every market), the calendar
    updater, the ingestor, the surveillance updater (whatever the ingestor's exit
    code; only if the market has lists), then the runner if the ingestor exited
    0. The register step's and both updaters' exit codes are only logged."""
    extra = ("--market", the_market.name)
    try:
        code = _start(REGISTER, data_dir, config_path, log)
        log(f"{REGISTER} exited {code}" + ("" if code == 0 else " (the pass goes on)"))
    except OSError as exc:
        log(f"cannot start {REGISTER}: {exc}; the pass goes on")
    try:
        code = _start(UPDATER, data_dir, config_path, log, extra)
        log(f"{UPDATER} exited {code}" + ("" if code == 0 else " (the pass goes on)"))
    except OSError as exc:
        log(f"cannot start {UPDATER}: {exc}; the pass goes on")
    try:
        code = _start(INGESTOR, data_dir, config_path, log, extra)
    except OSError as exc:
        log(f"cannot start {INGESTOR}: {exc}")
        return
    if the_market.surveillance_lists:
        try:
            listed = _start(SURVEILLANCE, data_dir, config_path, log, extra)
            log(f"{SURVEILLANCE} exited {listed}" + ("" if listed == 0 else " (the pass goes on)"))
        except OSError as exc:
            log(f"cannot start {SURVEILLANCE}: {exc}; the pass goes on")
    if code != 0:
        meaning = _INGESTOR_EXITS.get(code, "unexpected exit code")
        log(f"{INGESTOR} exited {code} ({meaning}); the pass ends")
        return
    log(f"{INGESTOR} exited 0; starting the runner")
    try:
        code = _start(RUNNER, data_dir, config_path, log, extra)
    except OSError as exc:
        log(f"cannot start {RUNNER}: {exc}")
        return
    log(f"{RUNNER} exited {code}" + ("" if code == 0 else " (an account failed)"))


def catch_up(data_dir, config_path, account_id, log, the_market):
    """A catch-up pass, without the lock: only the runner, for one account."""
    try:
        code = _start(
            RUNNER, data_dir, config_path, log,
            ("--market", the_market.name, "--account", account_id),
        )
    except OSError as exc:
        log(f"cannot start {RUNNER}: {exc}")
        return
    meaning = {0: "", 1: " (the account failed)", 2: " (it could not start)"}
    log(f"{RUNNER} exited {code}" + meaning.get(code, " (unexpected exit code)"))


def locked_pass(data_dir, config_path, log, the_market):
    """One pass of the market while holding its pass lock. False, with nothing
    run, when the lock is held elsewhere."""
    lock = accounts_api.try_lock(market_dir(data_dir, the_market))
    if lock is None:
        return False
    with lock:
        run_pass(data_dir, config_path, log, the_market)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.run_pass")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--market", required=True)
    parser.add_argument("--config")
    parser.add_argument("--account")
    args = parser.parse_args(argv)

    try:
        the_market = markets.market(args.market)
    except ValueError as exc:
        print_log(f"cannot start: {exc}")
        return 2
    data_dir = Path(args.data_dir).resolve()
    folder = market_dir(data_dir, the_market)
    if not folder.is_dir():
        print_log(f"cannot start: there is no data folder {folder}")
        return 2
    lock = accounts_api.try_lock(folder)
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
        if args.account is None:
            print_log(f"pass started ({the_market.name})")
            run_pass(data_dir, config_path, print_log, the_market)
        else:
            print_log(f"catch-up pass started for {args.account} ({the_market.name})")
            catch_up(data_dir, config_path, args.account, print_log, the_market)
        print_log("pass ended")
    return 0


if __name__ == "__main__":
    sys.exit(main())
