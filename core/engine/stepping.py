"""One position through one day, and the closing of a position."""

import json
import math
from collections import namedtuple
from datetime import date, timedelta

from core.data.market import reader
from core.util.exits import api as exits
from core.util.risks import api as risks

from .corporate_actions import apply_actions

STOP_HIT = "STOP_HIT"
GAP_THROUGH_STOP = "GAP_THROUGH_STOP"
SYMBOL_NO_BARS = "SYMBOL_NO_BARS"
NO_BAR_POSITION_NOT_STEPPED = "NO_BAR_POSITION_NOT_STEPPED"

# The calendar days of bars the exit rule is given.
_HISTORY_DAYS = 400

# Keeps float noise from adding a whole share to what is kept.
_KEEP_TOLERANCE = 1e-9

# fill and trade are the closing rows of a sold position; trade is None for a sale
# of part of it, which leaves the position open.
Sale = namedtuple("Sale", "fill trade proceeds")
# sale is None if the position stays open; cash is what the day added to cash.
# After a part sale (sale.trade None) position is the position with its actions
# applied and the sale made, and it goes on through the day as an open one.
Stepped = namedtuple("Stepped", "position sale cash flags")


def sell_pending(position, as_of, settings, market):
    """Sell, at today's open, a position the exit rule decided to sell earlier.

    Returns Stepped with the sale, or None when the position has no such
    decision or its stock has no bar today (the decision then waits for the
    next bar). A stop sits above the decision: if the open is at or below the
    live stop, the whole position is sold as the stop's (STOP_HIT,
    GAP_THROUGH_STOP) and not the rule's. When pending_exit_shares is less than
    the shares held, only those are sold, at the open: the sale has a fill and
    no trade, and the position stays open. The position passed in is not changed.
    """
    reason = position.get("pending_exit_reason")
    if not reason:
        return None
    history = _history(position, as_of, market)
    if not history or history[-1].trade_date != as_of:
        return None
    bar = history[-1]
    position, cash, flags = _with_actions(position, history, as_of, market)
    stop = position["live_stop"]
    if bar.open <= stop:
        gapped = [GAP_THROUGH_STOP] if bar.open < stop else []
        sale = close_position(position, as_of, bar.open, STOP_HIT, settings, market, gapped)
    else:
        gapped = []
        pending = position.get("pending_exit_shares")
        if pending is not None and pending < position["shares_remaining"]:
            if pending <= 0:
                return Stepped(_cleared(position), None, cash, flags)
            position, sale = _sell_part(
                position, as_of, bar.open, pending, reason, settings, market
            )
            return Stepped(position, sale, cash + sale.proceeds, flags)
        sale = close_position(position, as_of, bar.open, reason, settings, market)
    return Stepped(position, sale, cash + sale.proceeds, flags + gapped)


def step_position(
    position, as_of, is_new, exit_settings, settings, market, note=None, actions_done=False
):
    """Take one open position through today: stale exit, actions, then stepping.

    A position that is new, filled today, has no corporate actions due; nor has
    one with actions_done (sell_pending applied them already, with a part sale).
    note is the strategy's latest note for the stock, as an exits.Note, or None.
    The position passed in is not changed.
    """
    history = _history(position, as_of, market)
    if not history or history[-1].trade_date != as_of:
        return _without_bar(position, as_of, settings, market)
    bar = history[-1]

    cash, flags = 0.0, []
    if not is_new and not actions_done:
        position, cash, flags = _with_actions(position, history, as_of, market)

    stop = position["live_stop"]
    if bar.low <= stop:
        gapped = [GAP_THROUGH_STOP] if bar.open < stop else []
        sale = close_position(
            position, as_of, min(bar.open, stop), STOP_HIT, settings, market, gapped
        )
        return Stepped(position, sale, cash + sale.proceeds, flags + gapped)

    context = exits.Context(
        exits.Held(
            position["entry_date"],
            position["entry_price"],
            position["days_held"] + 1,
            stop,
            json.loads(position["exit_state"]),
        ),
        [
            exits.Bar(b.trade_date, b.open, b.high, b.low, b.close, b.volume_raw)
            for b in history
        ],
        as_of,
        note,
    )
    result = exits.step(
        position["exit_rule"],
        exit_settings[position["strategy_id"]]["params"],
        context,
    )
    position = dict(position)
    position["days_held"] += 1
    position["last_close"] = bar.close
    if result.stop > stop:
        position["live_stop"] = result.stop
    if result.sell is not None:
        to_sell = position["shares_remaining"]
        if result.keep is not None:
            # The kept part of the initial shares, rounded up to a whole share.
            kept = math.ceil(result.keep * position["shares_initial"] - _KEEP_TOLERANCE)
            to_sell -= kept
        # Nothing to sell of a part that is already gone: no sale, nothing pending.
        if to_sell > 0:
            position["pending_exit_shares"] = to_sell
            position["pending_exit_reason"] = result.sell
    position["exit_state"] = json.dumps(result.state)
    position["trailing_reference"] = result.state.get("highest_close")
    position["flags"] = _add_flags(position["flags"], result.flags)
    return Stepped(position, None, cash, flags + list(result.flags))


def _cleared(position):
    return {**position, "pending_exit_shares": None, "pending_exit_reason": None}


def _sell_part(position, as_of, price_before_slippage, shares, reason, settings, market):
    """The position after selling some of its shares, and the sale (fill, no trade)."""
    price = price_before_slippage * (
        1 - settings["execution"]["exit_slippage_pct"] / 100
    )
    value = shares * price
    sell_costs = risks.sell_cost(value, settings["costs"], market["name"], shares)
    fill = {
        "ticket_id": None,
        "position_id": position["position_id"],
        "strategy_id": position["strategy_id"],
        "symbol": position["symbol"],
        "side": "sell",
        "price": price,
        "shares": shares,
        "costs": sell_costs,
        "reason": reason,
    }
    position = {
        **_cleared(position),
        "shares_remaining": position["shares_remaining"] - shares,
        "costs_paid": position["costs_paid"] + sell_costs,
        "gross_pnl": position["gross_pnl"] + (price - position["entry_price"]) * shares,
    }
    return position, Sale(fill, None, value - sell_costs)


def _history(position, as_of, market):
    """The stock's adjusted bars to as_of, a fixed span of calendar days."""
    start = date.fromisoformat(as_of) - timedelta(days=_HISTORY_DAYS)
    return reader.bars(
        market["db_path"], market["ref_dir"], position["symbol"], as_of, start=start
    )


def _with_actions(position, history, as_of, market):
    """The position with its due splits and bonuses applied, the cash paid for
    fractional shares and the flags raised. history has a bar today."""
    if len(history) < 2:
        return position, 0.0, []
    # Due since the stock's previous bar, so that an action whose ex-date had no
    # bar is not lost.
    previous_bar = history[-2].trade_date
    actions = reader.corporate_actions(
        market["db_path"], market["ref_dir"], position["symbol"], previous_bar, as_of
    )
    position, cash, flags = apply_actions(position, actions, history[-1].open)
    position["flags"] = _add_flags(position["flags"], flags)
    return position, cash, flags


def close_position(
    position, as_of, price_before_slippage, reason, settings, market, flags=()
):
    """Sell the whole position: its fill row, closed-trade row and cash proceeds.

    For a position that had part sales (fewer shares held than at the start), the
    closed trade is the whole round trip: the initial shares, the gross, costs
    and net of all its sales, and the average exit price.
    """
    price = price_before_slippage * (
        1 - settings["execution"]["exit_slippage_pct"] / 100
    )
    shares = position["shares_remaining"]
    value = shares * price
    sell_costs = risks.sell_cost(value, settings["costs"], market["name"], shares)
    costs = position["costs_paid"] + sell_costs
    # The position's own gross_pnl holds the gain on fractional shares paid in cash.
    gross = position["gross_pnl"] + (price - position["entry_price"]) * shares
    net = gross - costs
    exit_price = price
    if shares < position["shares_initial"]:
        exit_price = position["entry_price"] + gross / position["shares_initial"]
    fill = {
        "ticket_id": None,
        "position_id": position["position_id"],
        "strategy_id": position["strategy_id"],
        "symbol": position["symbol"],
        "side": "sell",
        "price": price,
        "shares": shares,
        "costs": sell_costs,
        "reason": reason,
    }
    trade = {
        # A position closes once: the same id in every rerun and in every account.
        "trade_id": f"{position['position_id']}:{as_of}",
        "strategy_id": position["strategy_id"],
        "symbol": position["symbol"],
        "sector": position["sector"],
        "entry_date": position["entry_date"],
        "exit_date": as_of,
        "entry_price": position["entry_price"],
        "exit_price": exit_price,
        "shares": position["shares_initial"],
        "initial_stop": position["initial_stop"],
        "risk_amount": position["risk_amount"],
        "gross_pnl": gross,
        "costs": costs,
        "net_pnl": net,
        "r_multiple": risks.r_multiple(net, position["risk_amount"]),
        "exit_reason": reason,
        "flags": _add_flags(position["flags"], flags),
    }
    return Sale(fill, trade, value - sell_costs)


def _without_bar(position, as_of, settings, market):
    """A held stock with no bar today: sold if stale, otherwise left as it is."""
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    count = settings["stale_exit_sessions"]
    # The last `count` sessions, today among them.
    window = reader.sessions(db_path, as_of, index_symbol=market["index_symbol"])[-count:]
    stale = len(window) == count and not reader.bars(
        db_path, ref_dir, position["symbol"], as_of, start=window[0]
    )
    if not stale:
        return Stepped(position, None, 0.0, [NO_BAR_POSITION_NOT_STEPPED])
    sale = close_position(
        position,
        as_of,
        position["last_close"],
        SYMBOL_NO_BARS,
        settings,
        market,
        [SYMBOL_NO_BARS],
    )
    return Stepped(position, sale, sale.proceeds, [SYMBOL_NO_BARS])


def _add_flags(existing, new):
    """The comma separated flags with the new ones added, or None if none."""
    flags = existing.split(",") if existing else []
    flags.extend(flag for flag in new if flag not in flags)
    return ",".join(flags) or None
