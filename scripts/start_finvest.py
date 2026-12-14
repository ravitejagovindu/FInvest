"""The FInvest start script: brings up the scheduler and the backend, each only if it is not already running.

python -m scripts.start_finvest --settings <file> [--status]

Run from the repo root. It knows nothing about the machine: everything specific
to a machine is in the settings file (a TOML file outside the repo):

    data_dir      the live data folder (accounts and market files)
    backtest_dir  the backtest data folder
    host, port    where the backend listens
    log_dir       where backend.log (appended) and start.log go
    config        optional: the config file for the scheduler
    alpaca_key_file  optional: the file with the Alpaca key (line 1 the key ID,
                  line 2 the secret); its path is handed to the scheduler and the
                  backend as FINVEST_ALPACA_KEY_FILE, never its text

The scheduler is running when the scheduler lock of data_dir is held. The
backend is running when GET http://<host>:<port>/strategies with no token
answers 401. What is not running is started detached, at most once. Within 60
seconds both must be up. One line per run goes to start.log. It never stops or
restarts a running process.

--status: reads the settings, checks the two and logs the line; starts nothing.

Exit 0 when both are up, 1 when either is not, 2 when it cannot start (a
missing settings file, key or folder), with nothing started.
"""

import argparse
import os
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

from core.data.accounts import api as accounts_api
from core.markets import api as markets

_REPO_ROOT = Path(__file__).resolve().parent.parent

HEALTH_SECONDS = 60
POLL_SECONDS = 0.5
ANSWER_SECONDS = 3

_FOLDER_KEYS = ("data_dir", "backtest_dir", "log_dir")
_KEYS = (*_FOLDER_KEYS, "host", "port")
_OPTIONAL_KEYS = ("config", "alpaca_key_file")


class SettingsError(Exception):
    """The settings cannot be used."""


def now():
    """The home market's time now, without zone."""
    return markets.market(markets.HOME).clock.now().replace(tzinfo=None)


def read_settings(path):
    """The settings of the TOML file path, as a dict with the folders as Paths.

    A relative path in the file is taken from the folder of the file. Raises
    SettingsError, with a plain message, for a missing file, a missing or
    unknown key, a value of the wrong kind or a folder that does not exist.
    """
    path = Path(path)
    if not path.is_file():
        raise SettingsError(f"there is no settings file {path}")
    try:
        with open(path, "rb") as file:
            data = tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise SettingsError(f"cannot read the settings file {path}: {exc}") from exc
    for key in _KEYS:
        if key not in data:
            raise SettingsError(f"the settings file {path} has no {key}")
    for key in data:
        if key not in _KEYS and key not in _OPTIONAL_KEYS:
            raise SettingsError(f"the settings file {path} has an unknown key {key}")
    base = path.resolve().parent
    out = {}
    for key in _FOLDER_KEYS:
        value = data[key]
        if not isinstance(value, str) or not value.strip():
            raise SettingsError(f"{key} must be a folder path")
        folder = (base / value).resolve()
        if not folder.is_dir():
            raise SettingsError(f"there is no folder {folder} (the settings key {key})")
        out[key] = folder
    host = data["host"]
    if not isinstance(host, str) or not host.strip():
        raise SettingsError("host must be an address")
    out["host"] = host.strip()
    port = data["port"]
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise SettingsError("port must be a whole number from 1 to 65535")
    out["port"] = port
    out["config"] = None
    if "config" in data:
        value = data["config"]
        if not isinstance(value, str) or not value.strip():
            raise SettingsError("config must be a file path")
        config = (base / value).resolve()
        if not config.is_file():
            raise SettingsError(f"there is no config file {config}")
        out["config"] = config
    out["alpaca_key_file"] = None
    if "alpaca_key_file" in data:
        value = data["alpaca_key_file"]
        if not isinstance(value, str) or not value.strip():
            raise SettingsError("alpaca_key_file must be a file path")
        key_file = (base / value).resolve()
        if not key_file.is_file():
            raise SettingsError(f"there is no key file {key_file} (the settings key alpaca_key_file)")
        out["alpaca_key_file"] = key_file
    return out


def scheduler_running(settings):
    return accounts_api.is_scheduler_running(settings["data_dir"])


def _url(settings):
    """The address of the strategies list; a listen-on-all address is called on the machine itself."""
    host = settings["host"]
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f"http://{host}:{settings['port']}/strategies"


def backend_up(settings):
    """True when the backend answers 401 to a call with no token. Anything else, or no answer, is False."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        opener.open(_url(settings), timeout=ANSWER_SECONDS).close()
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code == 401
    except (OSError, ValueError):  # no answer
        return False
    return False


def _detached():
    """The subprocess options that start a process on its own: a new process group on Windows, a new session elsewhere."""
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        return {"creationflags": flags}
    return {"start_new_session": True}


def _key_env(settings):
    """The environment entry that hands the Alpaca key file's path on, or nothing."""
    if settings["alpaca_key_file"] is None:
        return {}
    return {"FINVEST_ALPACA_KEY_FILE": str(settings["alpaca_key_file"])}


def start_scheduler(settings):
    """Start the scheduler detached, with the Alpaca key file's path if there is one; return the process."""
    command = [sys.executable, "-m", "scripts.scheduler", "--data-dir", str(settings["data_dir"])]
    if settings["config"] is not None:
        command += ["--config", str(settings["config"])]
    return subprocess.Popen(
        command,
        cwd=_REPO_ROOT,
        env={**os.environ, **_key_env(settings)},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        **_detached(),
    )


def start_backend(settings):
    """Start the backend detached, with its two folders set for it alone; return the process."""
    command = [
        sys.executable, "-m", "uvicorn", "backend.main:app",
        "--host", settings["host"], "--port", str(settings["port"]),
    ]
    env = {
        **os.environ,
        "FINVEST_DATA_DIR": str(settings["data_dir"]),
        "FINVEST_BACKTEST_DIR": str(settings["backtest_dir"]),
        **_key_env(settings),
    }
    with open(settings["log_dir"] / "backend.log", "ab") as out:
        return subprocess.Popen(
            command,
            cwd=_REPO_ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            close_fds=True,
            **_detached(),
        )


def wait_for(settings, watch, sleep=time.sleep, clock=time.monotonic, seconds=HEALTH_SECONDS):
    """Wait up to `seconds` for what was started. watch maps "scheduler" and
    "backend" to their process. Return the names still not up (a process that
    has already ended is given up on at once)."""
    waiting = dict(watch)
    gave_up = []
    deadline = clock() + seconds
    while waiting:
        for name, process in list(waiting.items()):
            up = scheduler_running(settings) if name == "scheduler" else backend_up(settings)
            if up:
                del waiting[name]
            elif process.poll() is not None:
                del waiting[name]
                gave_up.append(name)
        if not waiting or clock() >= deadline:
            break
        sleep(POLL_SECONDS)
    return sorted([*gave_up, *waiting])


def log_line(settings, text):
    """One line with the India time on the screen and appended to start.log."""
    line = f"{now():%Y-%m-%d %H:%M:%S} {text}"
    try:
        print(line, flush=True)
    except (OSError, ValueError):  # no screen
        pass
    try:
        with open(settings["log_dir"] / "start.log", "a", encoding="utf-8") as file:
            file.write(line + "\n")
    except OSError as exc:
        print(f"cannot write start.log: {exc}", file=sys.stderr, flush=True)


def run(settings, status_only=False):
    """Check the two, start what is missing (not with status_only), wait for the health, log one line. Return the exit code."""
    scheduler_found = scheduler_running(settings)
    backend_found = backend_up(settings)
    found = (
        f"scheduler {'running' if scheduler_found else 'not running'}, "
        f"backend {'up' if backend_found else 'not up'}"
    )
    started = []
    problems = []
    watch = {}
    if not status_only:
        if not scheduler_found:
            try:
                watch["scheduler"] = start_scheduler(settings)
                started.append(f"scheduler (pid {watch['scheduler'].pid})")
            except OSError as exc:
                problems.append(f"cannot start the scheduler: {exc}")
        if not backend_found:
            try:
                watch["backend"] = start_backend(settings)
                started.append(f"backend (pid {watch['backend'].pid})")
            except OSError as exc:
                problems.append(f"cannot start the backend: {exc}")
        for name in wait_for(settings, watch):
            problems.append(f"the {name} is not up")
    else:
        if not scheduler_found:
            problems.append("the scheduler is not up")
        if not backend_found:
            problems.append("the backend is not up")
    outcome = "both up" if not problems else "; ".join(problems)
    mode = "status" if status_only else "start"
    log_line(
        settings,
        f"{mode}: found: {found}; started: {', '.join(started) or 'nothing'}; outcome: {outcome}",
    )
    return 0 if not problems else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.start_finvest")
    parser.add_argument("--settings", required=True)
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args(argv)
    try:
        settings = read_settings(args.settings)
    except SettingsError as exc:
        print(f"cannot start: {exc}", flush=True)
        return 2
    return run(settings, status_only=args.status)


if __name__ == "__main__":
    sys.exit(main())
