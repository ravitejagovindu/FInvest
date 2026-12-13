"""The door for the backend: sign-in, reads and commands on the accounts file,
the daily job (the pass lock, and the market file's seal, read only), and the
owner's strategy actions (the validation lock and progress file, read only)
and market setup (the setup lock and progress file, read only). From
the market file it also reads, read only, the benchmark index closes and the
holidays; from the config, read only, the trading costs (only to upgrade the
accounts file through layout 5).

Every function takes data_dir (the folder that holds accounts.db) first, opens
the file with the live layout, closes it before returning, and returns plain
data. Account functions take the signed-in user (as the sign-in functions
return it) next: an account that is not the user's is NotFound, exactly as an
unknown one. Errors are ServiceError subclasses: NotFound, Refused and Invalid.
"""

from .auth import (
    change_password,
    login,
    logout,
    owner_reset_user,
    register,
    reset_password,
    whoami,
)
from .commands import create_account, delete_account
from .jobs import catch_up_allowed, clear_stuck_run, jobs, run_pass_allowed
from .setup import PROGRESS_FILE as SETUP_PROGRESS_FILE, setup_allowed, setup_state
from .setup import (
    PROGRESS_FILE as SETUP_PROGRESS_FILE, hold_setup_lock, setup_allowed, setup_markets, setup_state,
)
from .strategy_actions import set_status, validation_allowed, validation_progress
from .reads import (
    Invalid,
    NotFound,
    Refused,
    ServiceError,
    benchmark,
    closed_trades,
    cost_defaults,
    account_performance,
    daily_values,
    data_status,
    get_account,
    get_strategy,
    list_accounts,
    market_list,
    market_named,
    open_positions,
    strategies,
    suggestions,
)
