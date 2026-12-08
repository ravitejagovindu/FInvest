"""The door's commands: create and delete an account."""

import math
import re
from datetime import date, datetime, timedelta, timezone

from core.data.accounts import store

from .reads import (
    Invalid,
    NotFound,
    Refused,
    account_dict,
    _account_row,
    connect,
)


def _today():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def _number(name, value, top=None):
    ok = (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
        and (top is None or value <= top)
    )
    if not ok:
        limit = "above 0" if top is None else f"above 0 and at most {top:g}"
        raise Invalid(f"bad_{name}", f"{name} must be a number {limit}")


def create_account(
    data_dir,
    name,
    mode,
    start_capital,
    risk_per_trade_pct,
    max_positions,
    max_total_risk_pct,
    max_sector_pct,
    strategy_id,
    start_date=None,
):
    """Create an active account running one strategy; returns it as get_account."""
    if mode not in ("paper", "live"):
        raise Invalid("bad_mode", "mode must be paper or live")
    if mode == "live" and not store.LIVE_ENABLED:
        raise Refused("live_not_enabled", "live accounts are not enabled")
    if not isinstance(name, str) or not name.strip():
        raise Refused("name_empty", "the name must not be empty")
    name = name.strip()
    _number("start_capital", start_capital)
    _number("risk_per_trade_pct", risk_per_trade_pct, 100)
    _number("max_total_risk_pct", max_total_risk_pct, 100)
    _number("max_sector_pct", max_sector_pct, 100)
    if (
        not isinstance(max_positions, int)
        or isinstance(max_positions, bool)
        or max_positions < 1
    ):
        raise Invalid("bad_max_positions", "max_positions must be a whole number, 1 or more")

    with connect(data_dir) as conn:
        taken = {row.name.lower() for row in store.accounts(conn)
                 if row.mode != "backtest"}
        if name.lower() in taken:
            raise Refused("name_taken", f"an account named {name!r} already exists")
        strategy = store.strategy(conn, strategy_id)
        if strategy is None:
            raise NotFound("strategy_not_found", f"no strategy {strategy_id!r}")
        if mode == "paper" and strategy.backtest_status != "Approved":
            raise Refused(
                "strategy_not_approved",
                f"{strategy.name} has not passed its backtest (status "
                f"{strategy.backtest_status})",
            )
        today = _today()
        if start_date is None:
            start = today
        else:
            try:
                if isinstance(start_date, datetime):
                    start = start_date.date()
                elif isinstance(start_date, date):
                    start = start_date
                else:
                    start = datetime.strptime(str(start_date), "%Y-%m-%d").date()
            except ValueError:
                raise Invalid("bad_start_date", "start_date must be YYYY-MM-DD")
            if start < today:
                raise Invalid("start_date_past", "start_date may not be before today")
        pattern = re.compile(rf"{mode}_(\d+)")
        used = [
            int(m.group(1))
            for row in store.accounts(conn)
            if (m := pattern.fullmatch(row.account_id))
        ]
        account_id = f"{mode}_{max(used, default=0) + 1}"
        store.create_account(
            conn,
            account_id,
            name,
            mode,
            start.isoformat(),
            start_capital,
            risk_per_trade_pct,
            max_positions,
            max_total_risk_pct,
            max_sector_pct,
        )
        try:
            store.attach_strategy(
                conn,
                account_id,
                strategy_id,
                start.isoformat(),
                config_hash=strategy.current_version,
            )
        except BaseException:
            store.delete_account(conn, account_id)
            raise
        return account_dict(conn, _account_row(conn, account_id), True)


def delete_account(data_dir, account_id):
    """Delete a paper account and its history; returns its id."""
    with connect(data_dir) as conn:
        rows = store.accounts(conn)
        found = [row for row in rows if row.account_id == account_id]
        if not found:
            raise NotFound("account_not_found", f"no account {account_id!r}")
        if found[0].mode == "backtest":
            raise Refused("backtest_account", "a backtest account cannot be deleted")
        if sum(1 for row in rows if row.mode != "backtest") == 1:
            raise Refused("last_account", "the only account cannot be deleted")
        store.delete_account(conn, account_id)
        return account_id
