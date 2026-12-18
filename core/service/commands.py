"""The door's commands: create and delete an account."""

import math
import re
from datetime import date, datetime

from core.data.accounts import store
from core.markets import api as markets

from .reads import (
    Invalid,
    NotFound,
    Refused,
    account_dict,
    _account_row,
    connect,
    own_accounts,
    require_set_up,
    user_row,
)

def _costs(given, defaults, cost_keys):
    """The new account's cost values (the market's cost keys): given over the
    defaults. Percentages are at most 100."""
    pct_keys = {key for key in cost_keys if key.endswith("_pct")}
    if given is None:
        given = {}
    if not isinstance(given, dict):
        raise Invalid("bad_costs", "costs must be an object of cost values")
    unknown = sorted(set(given) - set(cost_keys))
    if unknown:
        raise Invalid("bad_costs", f"unknown cost keys {unknown}")
    result = {}
    for key in cost_keys:
        value = given.get(key, None if defaults is None else defaults.get(key))
        if value is None:
            raise Invalid("bad_costs", f"no value for the cost {key}")
        ok = (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value >= 0
            and (key not in pct_keys or value <= 100)
        )
        if not ok:
            limit = "from 0 to 100" if key in pct_keys else "0 or more"
            raise Invalid("bad_costs", f"the cost {key} must be a number {limit}")
        result[key] = float(value)
    return result


def _today(the_market):
    return the_market.clock.today()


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


def check_account_numbers(
    start_capital, risk_per_trade_pct, max_positions, max_total_risk_pct, max_sector_pct
):
    """The rules for an account's five numbers, shared by a new account and a
    validation's accounts; Invalid with a plain reason for the first bad one."""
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


def create_account(
    data_dir,
    user,
    name,
    mode,
    start_capital,
    risk_per_trade_pct,
    max_positions,
    max_total_risk_pct,
    max_sector_pct,
    strategy_id,
    start_date=None,
    costs=None,
    market=markets.HOME,
):
    """Create an active account of the user in a market (default: the home market) running
    one strategy; returns it as get_account. The strategy must be active and
    approved for that market. costs holds any of the market's cost values; a
    missing one comes from that market's cost defaults. Names are unique per
    user."""
    try:
        the_market = markets.market(market)
    except ValueError as error:
        raise Invalid("bad_market", str(error)) from None
    require_set_up(data_dir, the_market)
    if mode not in ("paper", "live"):
        raise Invalid("bad_mode", "mode must be paper or live")
    if mode == "live" and not store.LIVE_ENABLED:
        raise Refused("live_not_enabled", "live accounts are not enabled")
    if not isinstance(name, str) or not name.strip():
        raise Refused("name_empty", "the name must not be empty")
    name = name.strip()
    check_account_numbers(
        start_capital, risk_per_trade_pct, max_positions, max_total_risk_pct, max_sector_pct
    )

    if costs is not None and not isinstance(costs, dict):
        raise Invalid("bad_costs", "costs must be an object of cost values")

    with connect(data_dir) as conn:
        owner = user_row(conn, user)
        account_costs = _costs(
            costs, store.cost_defaults(conn, the_market.name), the_market.cost_keys
        )
        taken = {row.name.lower() for row in own_accounts(conn, user)}
        if name.lower() in taken:
            raise Refused("name_taken", f"an account named {name!r} already exists")
        strategy = store.strategy(conn, strategy_id, the_market.name)
        if strategy is None:
            raise NotFound("strategy_not_found", f"no strategy {strategy_id!r}")
        if not getattr(strategy, "active", 1):
            raise Refused(
                "strategy_inactive",
                f"{strategy.name} is no longer supported; choose another strategy",
            )
        if strategy.backtest_status != "Approved":
            raise Refused(
                "strategy_not_approved",
                f"{strategy.name} has not passed its backtest in {the_market.name} "
                f"(status {strategy.backtest_status})",
            )
        today = _today(the_market)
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
            user_id=owner.user_id,
            costs=account_costs,
            market=the_market.name,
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
        return account_dict(conn, _account_row(conn, account_id, user), user, True)


def delete_account(data_dir, user, account_id):
    """Delete one of the user's accounts and its history; returns its id. The
    user's last account cannot be deleted, except one paused because its
    strategy is no longer supported (reason strategy_inactive). Another user's
    account, and a backtest account, are reported as unknown."""
    with connect(data_dir) as conn:
        rows = own_accounts(conn, user)
        found = [row for row in rows if row.account_id == account_id]
        if not found:
            raise NotFound("account_not_found", f"no account {account_id!r}")
        inactive = (
            found[0].status == "paused"
            and getattr(found[0], "status_reason", None) == store.REASON_STRATEGY_INACTIVE
        )
        if len(rows) == 1 and not inactive:
            raise Refused("last_account", "the only account cannot be deleted")
        store.delete_account(conn, account_id)
        return account_id
