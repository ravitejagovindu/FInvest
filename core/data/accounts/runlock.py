"""The pass lock: an operating-system file lock on pass.lock in the data folder.

A pass (the calendar updater, the ingestor, the runner) holds it for as long as
it runs. The lock is exclusive and never waited for. The operating system
releases it when the holding process ends, also on a crash. The file itself
stays; only the lock on it matters.
"""

import os
from pathlib import Path

LOCK_FILE = "pass.lock"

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


def try_lock(data_dir):
    """The pass lock of data_dir, held, or None when another holder has it.

    Creates pass.lock if it is missing. The folder must exist.
    """
    file = open(Path(data_dir) / LOCK_FILE, "a+b")
    try:
        _lock(file)
    except OSError:
        file.close()
        return None
    return PassLock(file)


def is_locked(data_dir):
    """True when a pass holds the lock of data_dir. The lock is not kept.

    False when there is no pass.lock file (no pass has ever run there).
    """
    if not (Path(data_dir) / LOCK_FILE).is_file():
        return False
    lock = try_lock(data_dir)
    if lock is None:
        return True
    lock.release()
    return False
