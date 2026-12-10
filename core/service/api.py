"""The door for the backend: reads and commands on the accounts file, and the
daily job (the pass lock, and the market file's seal, read only). From the
market file it also reads, read only, the Nifty index closes and the holidays.

Every function takes data_dir (the folder that holds accounts.db) first, opens
the file with layout 4, closes it before returning, and returns plain data.
Errors are ServiceError subclasses: NotFound, Refused and Invalid.
"""

from .commands import create_account, delete_account
from .jobs import catch_up_allowed, clear_stuck_run, jobs, run_pass_allowed
from .reads import (
    Invalid,
    NotFound,
    Refused,
    ServiceError,
    benchmark,
    closed_trades,
    daily_values,
    data_status,
    get_account,
    get_strategy,
    list_accounts,
    open_positions,
    strategies,
    suggestions,
)
