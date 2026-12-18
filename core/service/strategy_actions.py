"""The door's strategy actions, all owner only: whether a validation may start,
a validation's progress, and setting a strategy's statuses.

The statuses and validation are those of one market (default home). The validation lock
(validation.lock) and the progress file (validation_progress.json) are in the
live data folder itself, not a market's folder; the validation run is
their only writer, and the door only reads them.
"""

import json
from pathlib import Path

from core.data.accounts import api as accounts_api
from core.data.accounts import store

from .commands import check_account_numbers
from .reads import (
    Invalid, NotFound, Refused, approved_for_current, connect, get_strategy, market_named,
    owner_only, require_set_up,
)

_PROGRESS_FILE = "validation_progress.json"  # written by the validation run only
_PROGRESS_FIELDS = ("strategy_id", "started", "step", "done", "total", "finished", "outcome")


def _strategy(conn, strategy_id, market_name):
    row = store.strategy(conn, strategy_id, market_name)
    if row is None:
        raise NotFound("strategy_not_found", f"no strategy {strategy_id!r}")
    return row


def _refuse_inactive(row):
    if not getattr(row, "active", 1):
        raise Refused(
            "strategy_inactive",
            f"{row.name} is no longer supported (it is not in the code any more)",
        )


def _validation_running(data_dir):
    return accounts_api.is_locked(data_dir, accounts_api.VALIDATION_LOCK_FILE)


def validation_allowed(data_dir, user, strategy_id, market_name=None, account=None):
    """None when the owner may start a validation of the strategy in the market
    (default home) now; otherwise Refused (owner_only, market_not_set_up, strategy_inactive,
    already_approved, validation_running) or NotFound (strategy_not_found), or
    Invalid (bad_market).

    account, when given, holds the five numbers the validation's accounts get
    (start_capital, risk_per_trade_pct, max_positions, max_total_risk_pct,
    max_sector_pct); they are checked with the rules of a new account, and a bad
    one is Invalid (bad_start_capital, bad_max_positions, ...)."""
    the_market = market_named(market_name)
    with connect(data_dir) as conn:
        owner_only(conn, user)
        require_set_up(data_dir, the_market)
        row = _strategy(conn, strategy_id, the_market.name)
        _refuse_inactive(row)
        if account is not None:
            check_account_numbers(**account)
        if approved_for_current(row):
            raise Refused(
                "already_approved",
                "This strategy is approved for its current settings",
            )
    if _validation_running(data_dir):
        raise Refused("validation_running", "a validation is already running")


def _progress(data_dir):
    """The progress file's fields, or None when it is missing or unreadable."""
    try:
        with open(Path(data_dir) / _PROGRESS_FILE, encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(found, dict):
        return None
    return {field: found.get(field) for field in _PROGRESS_FIELDS}


def validation_progress(data_dir, user, strategy_id, market_name=None):
    """Owner only: {"running", "progress"}. running is true while any validation
    holds the lock; progress is the progress file's content when it is about
    this strategy, else None."""
    the_market = market_named(market_name)
    with connect(data_dir) as conn:
        owner_only(conn, user)
        _strategy(conn, strategy_id, the_market.name)
    found = _progress(data_dir)
    if found is not None and found.get("strategy_id") != strategy_id:
        found = None
    return {"running": _validation_running(data_dir), "progress": found}


def set_status(data_dir, user, strategy_id, backtest=None, paper=None, market_name=None):
    """Owner only: set a strategy's backtest and/or paper status (Not started,
    Testing or Approved) in a market (default home); returns the strategy as
    get_strategy does for that market.

    Backtest Approved needs the latest validation to have Passed for the current
    settings (the shared approval check), else Refused(not_validated). An
    inactive strategy cannot be set (Refused strategy_inactive). No status, or
    an unknown one, is Invalid.
    """
    given = {"backtest": backtest, "paper": paper}
    if backtest is None and paper is None:
        raise Invalid("no_status", "give a backtest or a paper status")
    for kind, value in given.items():
        if value is not None and value not in store.STRATEGY_STATUSES:
            raise Invalid(
                "bad_status",
                f"the {kind} status must be one of {', '.join(store.STRATEGY_STATUSES)}",
            )
    the_market = market_named(market_name)
    with connect(data_dir) as conn:
        owner_only(conn, user)
        row = _strategy(conn, strategy_id, the_market.name)
        _refuse_inactive(row)
        if backtest == "Approved":
            refusal = store.approval_refusal(row)
            if refusal is not None:
                raise Refused("not_validated", refusal)
        store.set_strategy_status(
            conn, strategy_id, backtest=backtest, paper=paper, market=the_market.name
        )
    return get_strategy(data_dir, user, strategy_id, the_market.name)
