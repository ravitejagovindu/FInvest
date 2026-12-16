"""One position through one day, and the closing of a position."""

import json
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

# fill and trade are the closing rows of a sold position.
Sale = namedtuple("Sale", "fill trade proceeds")
# sale is None if the position stays open; cash is what the day added to cash.
Stepped = namedtuple("Stepped", "position sale cash flags")


def step_position(position, as_of, is_new, exit_settings, settings, market):
    """Take one open position through today: stale exit, actions, then stepping.

    A position that is new, filled today, has no corporate actions due. The
    position passed in is not changed.
    """
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    symbol = position["symbol"]
    start = date.fromisoformat(as_of) - timedelta(days=_HISTORY_DAYS)
    history = reader.bars(
        db_path, ref_dir, symbol, as_of, start=start, overlap=market["rename_overlap"]
    )
    if not history or history[-1].trade_date != as_of:
        return _without_bar(position, as_of, settings, market)
    bar = history[-1]

    cash, flags = 0.0, []
    if not is_new and len(history) > 1:
        # Due since the stock's previous bar, so that an action whose ex-date
        # had no bar is not lost.
        previous_bar = history[-2].trade_date
        actions = reader.corporate_actions(db_path, ref_dir, symbol, previous_bar, as_of)
        position, cash, flags = apply_actions(position, actions, bar.open)
        position["flags"] = _add_flags(position["flags"], flags)

    stop = position["live_stop"]
    if bar.low <= stop:
        gapped = [GAP_THROUGH_STOP] if bar.open < stop else []
        sale = close_position(
            position, as_of, min(bar.open, stop), STOP_HIT, settings, market, gapped
        )
        return Stepped(position, sale, cash + sale.proceeds, flags + gapped)

    result = exits.step(
        position["exit_rule"],
        exit_settings[position["strategy_id"]]["params"],
        stop,
        json.loads(position["exit_state"]),
        bar.close,
        [b.high for b in history],
        [b.low for b in history],
        [b.close for b in history],
    )
    position = dict(position)
    position["days_held"] += 1
    position["last_close"] = bar.close
    if result.new_stop is not None and result.new_stop > stop:
        position["live_stop"] = result.new_stop
    position["exit_state"] = json.dumps(result.state)
    position["trailing_reference"] = result.state.get("highest_close")
    position["flags"] = _add_flags(position["flags"], result.flags)
    return Stepped(position, None, cash, flags + list(result.flags))


def close_position(
    position, as_of, price_before_slippage, reason, settings, market, flags=()
):
    """Sell the whole position: its fill row, closed-trade row and cash proceeds."""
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
        "exit_price": price,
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
        db_path, ref_dir, position["symbol"], as_of, start=window[0],
        overlap=market["rename_overlap"],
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
