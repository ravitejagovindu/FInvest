"""The gates and the price for filling one ticket."""

import json
from collections import namedtuple
from datetime import date, timedelta

from core.data.market import reader
from core.util.exits import api as exits
from core.util.risks import api as risks

# position and fill are None for a blocked ticket; cash is what is left.
Filling = namedtuple("Filling", "ticket position fill cash")


def fill_ticket(
    ticket, as_of, account, equity, cash, held, exit_settings, sizing_settings, settings, market
):
    """Try to fill one pending ticket at today's open.

    held says whether the stock is already held, under any of its names. equity
    is the sizing equity as at the previous close; cash is what is available.
    The shares come from the rule in sizing_settings for the ticket's strategy.
    """
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    execution = settings["execution"]
    symbol, stop = ticket["symbol"], ticket["stop"]

    if reader.traded_in_series(
        db_path, ref_dir, symbol, as_of, as_of, market["restricted_series"]
    ):
        return _blocked(ticket, "RESTRICTED_SERIES_AT_FILL", cash)
    today = reader.bars(db_path, ref_dir, symbol, as_of, start=as_of)
    if not today or held:
        return _blocked(ticket, "NO_BAR_OR_ALREADY_HELD", cash)
    yesterday = date.fromisoformat(as_of) - timedelta(days=1)
    if reader.corporate_actions(
        db_path, ref_dir, symbol, yesterday, as_of, include_dividends=True
    ):
        return _blocked(ticket, "CORP_ACTION_ON_EXEC_DATE", cash)
    open_price = today[-1].open
    if open_price <= stop:
        return _blocked(ticket, "GAP_THROUGH_STOP", cash)
    # Compared in hundredths, so that an open exactly on the cap is not refused
    # because of rounding.
    cap = ticket["reference_price"] * (100 + execution["max_entry_gap_up_pct"])
    if open_price * 100 > cap:
        return _blocked(ticket, "GAP_UP_TOO_LARGE", cash)
    price = open_price * (1 + execution["entry_slippage_pct"] / 100)
    if price <= stop:
        return _blocked(ticket, risks.NONPOSITIVE_RISK, cash)
    sizing = sizing_settings[ticket["strategy_id"]]
    size = risks.size(
        sizing["rule"], sizing["params"], equity, account["risk_per_trade_pct"], price, stop, cash
    )
    if size.reason != risks.OK:
        return _blocked(ticket, size.reason, cash)

    shares = size.shares
    costs = risks.buy_cost(shares * price, settings["costs"], market["name"], shares)
    rule = exit_settings[ticket["strategy_id"]]["rule"]
    state = exits.initial_state(rule, price)
    position_id = f"{account['account_id']}:{ticket['strategy_id']}:{symbol}:{as_of}"
    position = {
        "position_id": position_id,
        "account_id": account["account_id"],
        "strategy_id": ticket["strategy_id"],
        "symbol": symbol,
        "sector": ticket["sector"],
        "entry_date": as_of,
        "entry_price": price,
        "shares_initial": shares,
        "shares_remaining": shares,
        "initial_stop": stop,
        "live_stop": stop,
        "trailing_reference": state.get("highest_close"),
        "last_close": price,
        "days_held": 0,
        "risk_amount": risks.initial_risk(shares, price, stop),
        "costs_paid": costs,
        "gross_pnl": 0.0,
        "exit_rule": rule,
        "exit_state": json.dumps(state),
        "pending_exit_shares": None,
        "pending_exit_reason": None,
        "flags": None,
    }
    fill = {
        "ticket_id": ticket["ticket_id"],
        "position_id": position_id,
        "strategy_id": ticket["strategy_id"],
        "symbol": symbol,
        "side": "buy",
        "price": price,
        "shares": shares,
        "costs": costs,
        "reason": None,
    }
    update = {
        "ticket_id": ticket["ticket_id"],
        "status": "filled",
        "reason": None,
        "stage": None,
        "fill_date": as_of,
    }
    return Filling(update, position, fill, cash - (shares * price + costs))


def _blocked(ticket, reason, cash):
    update = {
        "ticket_id": ticket["ticket_id"],
        "status": "blocked",
        "reason": reason,
        "stage": "fill",
        "fill_date": None,
    }
    return Filling(update, None, None, cash)
