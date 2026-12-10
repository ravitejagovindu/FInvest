"""The validation lock and the progress file.

The lock is validation.lock in the live data folder (core.data.accounts'
operating-system lock, as for the pass lock): one validation at a time. It
never blocks a sync, and a sync never blocks it.

The progress file is validation_progress.json next to the live accounts file,
written whole to a temporary file and then moved into place:
{strategy_id, started, step, done, total, finished, outcome}. The steps are
"Starting", "In-sample backtest", "Out-of-sample backtest", "Random run k of N",
"Checking the gates", then "Finished" or "Failed: <reason>". done and total
count the run's parts: the in-sample backtest, the out-of-sample backtest, each
random run, and the gates. outcome is null while it runs, then the verdict
(Passed or Not passed), or Failed.
"""

import json
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.data.accounts import api as accounts_api

LOCK_FILE = accounts_api.VALIDATION_LOCK_FILE
PROGRESS_FILE = "validation_progress.json"
FAILED = "Failed"

_INDIA = timezone(timedelta(hours=5, minutes=30))


def _now():
    return datetime.now(_INDIA).replace(microsecond=0, tzinfo=None).isoformat()


def try_lock(live_dir):
    """The validation lock of the live folder, held, or None when a validation
    already holds it."""
    return accounts_api.try_lock(live_dir, LOCK_FILE)


def is_locked(live_dir):
    """True while a validation holds the lock."""
    return accounts_api.is_locked(live_dir, LOCK_FILE)


def read(live_dir):
    """The progress file's content, or None when it is missing or unreadable."""
    try:
        with open(Path(live_dir) / PROGRESS_FILE, encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


class Progress:
    """The progress of one validation run, written to the file at every step.

    A write that cannot be made never stops the run.
    """

    def __init__(self, live_dir, strategy_id, total):
        self.path = Path(live_dir) / PROGRESS_FILE
        self.state = {
            "strategy_id": strategy_id,
            "started": _now(),
            "step": "Starting",
            "done": 0,
            "total": total,
            "finished": False,
            "outcome": None,
        }
        self._write()

    def step(self, step, done=None, total=None):
        """Move on to a step; done (and total) when given."""
        self.state["step"] = step
        if done is not None:
            self.state["done"] = done
        if total is not None:
            self.state["total"] = total
        self._write()

    def finished(self, verdict):
        """The run wrote its result."""
        self.state.update(
            step="Finished", done=self.state["total"], finished=True, outcome=verdict
        )
        self._write()

    def failed(self, reason):
        """The run stopped without a result."""
        self.state.update(step=f"Failed: {reason}", finished=True, outcome=FAILED)
        self._write()

    def _write(self):
        try:
            fd, temp = tempfile.mkstemp(
                prefix=".validation_progress.", suffix=".tmp", dir=self.path.parent
            )
        except OSError:
            return
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.state, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            for attempt in range(5):  # a reader may hold the file for a moment
                try:
                    os.replace(temp, self.path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.1)
        except OSError:
            try:
                os.unlink(temp)
            except OSError:
                pass
