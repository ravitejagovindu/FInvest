"""The accounts door: the pass lock of a data folder.

The store is still imported as core.data.accounts.store.
"""

from .runlock import LOCK_FILE, PassLock, is_locked, try_lock

__all__ = ["LOCK_FILE", "PassLock", "is_locked", "try_lock"]
