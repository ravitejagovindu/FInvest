"""One trading day for one account: the order of work and the changes."""

from core.data.market import reader

from .admission import admission_order, admit
from .fills import fill_ticket
from .stepping import step_position


def run_day(
    as_of,
    previous_day,
    account,
    positions,
    tickets,
    proposals,
    exit_settings,
    settings,
    market,
):
    """Run the session as_of and return the changes for the accounts store.

    previous_day is the last applied session, or None on the account's first
    day; as_of must be the session right after it, else ValueError. account
    holds the cash after that day and the account's limits. positions and
    tickets are the open positions and pending tickets as table rows. Nothing
    passed in is changed and nothing is written.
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

    # Yesterday's tickets, at today's open, sized on yesterday's closing equity.
    equity = cash + _holdings(positions)
    held = {reader.newest_name(ref_dir, p["symbol"]) for p in positions}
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
    book = [(position, False) for position in positions]
    book += [(position, True) for position in filled]
    still_open, warnings = [], []
    for before, is_new in sorted(book, key=lambda entry: entry[0]["symbol"]):
        stepped = step_position(
            before,
            as_of,
            is_new,
            exit_settings,
            settings,
            market,
        )
        after = stepped.position
        cash += stepped.cash
        warnings.extend(f"{after['symbol']}:{flag}" for flag in stepped.flags)
        if is_new:
            changes["positions_insert"].append(dict(after))
        if stepped.sale is not None:
            changes["fills"].append(stepped.sale.fill)
            changes["closed_trades"].append(stepped.sale.trade)
            changes["positions_remove"].append(after["position_id"])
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
        admit(proposals, as_of, account, equity, still_open, market)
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


def _check_next_session(db_path, previous_day, as_of, index_symbol):
    found = reader.sessions(db_path, as_of, start=previous_day, index_symbol=index_symbol)
    if found != [previous_day, as_of]:
        raise ValueError(
            f"{as_of} is not the session right after {previous_day}; "
            "run each missed session in order"
        )


def _holdings(positions):
    return sum(p["shares_remaining"] * p["last_close"] for p in positions)
