"""Ordering, sizing and cap checks for the day's proposals."""

from itertools import zip_longest

from core.data.market import reader
from core.util.risks import api as risks


def admission_order(items):
    """Proposals or tickets in the order they are tried.

    Each strategy's own by higher rank first, then symbol; the strategies in id
    order, taken round-robin.
    """
    queues = {}
    for item in sorted(
        items, key=lambda i: (i["strategy_id"], -i["rank"], i["symbol"])
    ):
        queues.setdefault(item["strategy_id"], []).append(item)
    return [
        item
        for turn in zip_longest(*queues.values())
        for item in turn
        if item is not None
    ]


def admit(proposals, as_of, account, equity, open_positions, sizing_settings, market):
    """The ticket rows, pending or blocked, for today's proposals.

    equity and open_positions are those after today's moves. sizing_settings is
    {strategy_id: {"rule", "params"}}; each proposal is sized by its strategy's
    rule. Duplicates come first: a duplicate shares its ticket_id with the
    proposal it repeats, and saving the rows in order must leave that
    proposal's own ticket.
    """
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    duplicates, tickets, sized, seen = [], [], [], set()

    for proposal in proposals:
        ticket = _ticket(proposal, as_of, account, ref_dir)
        key = (proposal["strategy_id"], proposal["symbol"])
        if reader.traded_in_series(
            db_path, ref_dir, proposal["symbol"], as_of, as_of, market["restricted_series"]
        ):
            tickets.append(_blocked(ticket, "RESTRICTED_SERIES", "propose"))
        elif key in seen:
            duplicates.append(_blocked(ticket, "DUPLICATE_PROPOSAL", "propose"))
        else:
            sizing = sizing_settings[proposal["strategy_id"]]
            size = risks.size(
                sizing["rule"],
                sizing["params"],
                equity,
                account["risk_per_trade_pct"],
                proposal["reference_price"],
                proposal["stop"],
            )
            ticket["shares_planned"] = size.shares
            ticket["risk_amount"] = size.risk_amount
            if size.reason != risks.OK:
                tickets.append(_blocked(ticket, size.reason, "sizing"))
            else:
                sized.append({**proposal, "ticket": ticket, "size": size})
        seen.add(key)

    # A position whose whole holding is sold at the next open (pending_exit_reason
    # set) still counts as held, but is left out of the book the caps see: its slot
    # is free for today's pick. A part sale leaves it in.
    book = [_held(position, ref_dir) for position in open_positions]
    capped = [
        entry
        for entry, position in zip(book, open_positions)
        if not _whole_pending(position)
    ]
    for item in admission_order(sized):
        ticket, size = item["ticket"], item["size"]
        name = reader.newest_name(ref_dir, item["symbol"])
        holder = next((entry for entry in book if entry["stock"] == name), None)
        if holder is not None:
            reason = (
                "ALREADY_HELD"
                if holder["strategy_id"] == item["strategy_id"]
                else "SYMBOL_HELD_BY_OTHER_STRATEGY"
            )
        elif risks.caps_full(account, equity, capped):
            reason = "BLOCKED_BY_RISK"
        else:
            reason = risks.check_caps(
                account,
                equity,
                capped,
                ticket["sector"],
                size.position_value,
                size.risk_amount,
            )
        if reason is not None:
            tickets.append(_blocked(ticket, reason, "risk"))
            continue
        tickets.append(ticket)
        admitted = {
            "stock": name,
            "strategy_id": item["strategy_id"],
            "sector": ticket["sector"],
            "position_value": size.position_value,
            "risk_amount": size.risk_amount,
        }
        book.append(admitted)
        capped.append(admitted)
    return duplicates + tickets


def _whole_pending(position):
    """True when the whole holding is to be sold at the next open."""
    if not position.get("pending_exit_reason"):
        return False
    pending = position.get("pending_exit_shares")
    return pending is None or pending >= position["shares_remaining"]


def _ticket(proposal, as_of, account, ref_dir):
    """A pending ticket for the proposal, not yet sized."""
    return {
        "ticket_id": (
            f"{account['account_id']}:{proposal['strategy_id']}:"
            f"{proposal['symbol']}:{as_of}"
        ),
        "account_id": account["account_id"],
        "strategy_id": proposal["strategy_id"],
        "signal_date": as_of,
        "symbol": proposal["symbol"],
        "sector": reader.sector(ref_dir, proposal["symbol"]),
        "rank": proposal["rank"],
        "shares_planned": None,
        "reference_price": proposal["reference_price"],
        "stop": proposal["stop"],
        "risk_amount": None,
        "status": "pending",
        "reason": None,
        "stage": None,
        "fill_date": None,
    }


def _blocked(ticket, reason, stage):
    return {**ticket, "status": "blocked", "reason": reason, "stage": stage}


def _held(position, ref_dir):
    """An open position as the caps see it: value at entry, risk to the live stop."""
    shares = position["shares_remaining"]
    return {
        "stock": reader.newest_name(ref_dir, position["symbol"]),
        "strategy_id": position["strategy_id"],
        "sector": position["sector"],
        "position_value": shares * position["entry_price"],
        "risk_amount": max(0.0, shares * (position["entry_price"] - position["live_stop"])),
    }
