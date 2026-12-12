"""The pass lock: an operating-system file lock on pass.lock in a market's data folder.

A pass of a market (the calendar updater, the ingestor, the runner) holds that
market's lock for as long as it runs; each market has its own, in its own folder
(Live_Data/<market>). The lock is exclusive and never waited for. The operating system
releases it when the holding process ends, also on a crash. The file itself
stays; only the lock on it matters.

The validation lock is the same kind of lock on validation.lock in the live
data folder (Live_Data itself, not a market's folder), held for a whole validation run. The two never block each other.

The setup lock is the same kind of lock on setup.lock in the live data folder,
held for as long as a market setup job runs.

The scheduler lock is the same kind of lock on scheduler.lock in the live data
folder, held for as long as the scheduler runs. It is separate from the pass
lock, which the scheduler takes only for the length of each pass.
"""

import os
from pathlib import Path

LOCK_FILE = "pass.lock"
VALIDATION_LOCK_FILE = "validation.lock"
SCHEDULER_LOCK_FILE = "scheduler.lock"
SETUP_LOCK_FILE = "setup.lock"

if os.name == "nt":
    import msvcrt

    def _lock(file):
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(file):
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock(file):
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(file):
        fcntl.flock(file.fileno(), fcntl.LOCK_UN)


class PassLock:
    """A held pass lock. release() (or leaving a with block) lets it go."""

    def __init__(self, file):
        self._file = file

    @property
    def held(self):
        return self._file is not None

    def release(self):
        file, self._file = self._file, None
        if file is None:
            return
        try:
            _unlock(file)
        except OSError:
            pass
        finally:
            file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()


def try_lock(data_dir, name=LOCK_FILE):
    """The lock of data_dir (the pass lock, or the lock file name), held, or None
    when another holder has it.

    Creates the lock file if it is missing. The folder must exist.
    """
    file = open(Path(data_dir) / name, "a+b")
    try:
        _lock(file)
    except OSError:
        file.close()
        return None
    return PassLock(file)


def is_locked(data_dir, name=LOCK_FILE):
    """True when a holder has the lock of data_dir (the pass lock, or the lock
    file name). The lock is not kept.

    False when there is no lock file (nothing has ever held it there).
    """
    if not (Path(data_dir) / name).is_file():
        return False
    lock = try_lock(data_dir, name)
    if lock is None:
        return True
    lock.release()
    return False


def try_scheduler_lock(data_dir):
    """The scheduler lock of data_dir, held, or None when a scheduler holds it."""
    return try_lock(data_dir, SCHEDULER_LOCK_FILE)


def is_scheduler_running(data_dir):
    """True when a scheduler holds the scheduler lock of data_dir. The lock is
    not kept."""
    return is_locked(data_dir, SCHEDULER_LOCK_FILE)
