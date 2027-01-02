"""One trading day for one account: the order of work and the changes."""

from core.data.market import reader
from core.util.exits import api as exits

from .admission import admission_order, admit
from .fills import fill_ticket
from .stepping import sell_pending, step_position


def run_day(
    as_of,
    previous_day,
    account,
    positions,
    tickets,
    proposals,
    exit_settings,
    sizing_settings,
    settings,
    market,
    notes=None,
):
    """Run the session as_of and return the changes for the accounts store.

    previous_day is the last applied session, or None on the account's first
    day; as_of must be the session right after it, else ValueError. account
    holds the cash after that day and the account's limits. positions and
    tickets are the open positions and pending tickets as table rows. notes is
    the strategy's latest note for each stock it has given one for, as
    {symbol: (date, value)}; sizing_settings is {strategy_id: {"rule",
    "params"}}, the sizing rule of each strategy, beside exit_settings; the
    Engine hands each note to the exit rule of the
    stock's position and reads none. Nothing passed in is changed and nothing is
    written.

    A position whose exit rule said sell on an earlier day is sold at today's
    open, before any ticket is filled, and its cash is there for the buys. When
    the rule said to sell only part of it, that part is sold and the rest goes
    on as an open position.
    """
    as_of = str(as_of)
    if previous_day is not None:
        previous_day = str(previous_day)
        _check_next_session(market["db_path"], previous_day, as_of, market["index_symbol"])
    ref_dir = market["ref_dir"]
    changes = {
        "tickets": [],
        "fills": [],
        "positions_insert": [],
        "positions_update": [],
        "positions_remove": [],
        "closed_trades": [],
        "daily": [],
    }
    cash = account["cash"]
    still_open, warnings = [], []

    # Yesterday's tickets, at today's open, sized on yesterday's closing equity.
    equity = cash + _holdings(positions)
    held = {reader.newest_name(ref_dir, p["symbol"]) for p in positions}
    # Sells the exit rules decided on an earlier day come first, at the open.
    # A part sale leaves the position open: it goes on below, as it stands after
    # the sale, with its actions already applied.
    sold, reduced = set(), {}
    for before in sorted(positions, key=lambda p: p["symbol"]):
        stepped = sell_pending(before, as_of, settings, market)
        if stepped is None:
            continue
        cash += stepped.cash
        warnings.extend(f"{before['symbol']}:{flag}" for flag in stepped.flags)
        if stepped.sale is not None and stepped.sale.trade is None:
            changes["fills"].append(stepped.sale.fill)
            reduced[before["position_id"]] = stepped.position
        elif stepped.sale is None:
            reduced[before["position_id"]] = stepped.position
        else:
            _record_sale(changes, stepped.sale, before["position_id"])
            sold.add(before["position_id"])

    filled = []
    for ticket in admission_order(tickets):
        name = reader.newest_name(ref_dir, ticket["symbol"])
        filling = fill_ticket(
            ticket,
            as_of,
            account,
            equity,
            cash,
            name in held,
            exit_settings,
            sizing_settings,
            settings,
            market,
        )
        cash = filling.cash
        changes["tickets"].append(filling.ticket)
        if filling.position is not None:
            held.add(name)
            filled.append(filling.position)
            changes["fills"].append(filling.fill)

    # Every open position through today. One filled today has no actions due.
    book = [(p, False) for p in positions if p["position_id"] not in sold]
    book += [(position, True) for position in filled]
    latest = _latest_notes(notes, ref_dir)
    for before, is_new in sorted(book, key=lambda entry: entry[0]["symbol"]):
        part = reduced.get(before["position_id"])
        stepped = step_position(
            before if part is None else part,
            as_of,
            is_new,
            exit_settings,
            settings,
            market,
            latest.get(reader.newest_name(ref_dir, before["symbol"])) if latest else None,
            actions_done=part is not None,
        )
        after = stepped.position
        cash += stepped.cash
        warnings.extend(f"{after['symbol']}:{flag}" for flag in stepped.flags)
        if is_new:
            changes["positions_insert"].append(dict(after))
        if stepped.sale is not None:
            _record_sale(changes, stepped.sale, after["position_id"])
            continue
        still_open.append(after)
        if not is_new:
            changed = {k: v for k, v in after.items() if v != before[k]}
            if changed:
                changes["positions_update"].append(
                    {"position_id": after["position_id"], **changed}
                )

    holdings = _holdings(still_open)
    equity = cash + holdings
    changes["tickets"].extend(
        admit(proposals, as_of, account, equity, still_open, sizing_settings, market)
    )
    changes["daily"].append(
        {
            "cash": cash,
            "holdings_value": holdings,
            "equity": equity,
            "open_positions": len(still_open),
            "warnings": ";".join(warnings) or None,
        }
    )
    return changes


def _record_sale(changes, sale, position_id):
    changes["fills"].append(sale.fill)
    changes["closed_trades"].append(sale.trade)
    changes["positions_remove"].append(position_id)


def _latest_notes(notes, ref_dir):
    """{newest name: exits.Note} of the notes given; a stock with notes under
    two of its names keeps the later one."""
    latest = {}
    for symbol, (given_on, value) in (notes or {}).items():
        name = reader.newest_name(ref_dir, symbol)
        kept = latest.get(name)
        if kept is None or str(given_on) >= kept.date:
            latest[name] = exits.Note(str(given_on), value)
    return latest


def _check_next_session(db_path, previous_day, as_of, index_symbol):
    found = reader.sessions(db_path, as_of, start=previous_day, index_symbol=index_symbol)
    if found != [previous_day, as_of]:
        raise ValueError(
            f"{as_of} is not the session right after {previous_day}; "
            "run each missed session in order"
        )


def _holdings(positions):
    return sum(p["shares_remaining"] * p["last_close"] for p in positions)
