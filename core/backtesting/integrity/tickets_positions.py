"""Tickets, the buys they led to, and the number of positions."""

from .failure import Failure

CHECK = "tickets_positions"


def check(history, account, sessions):
    """The failures in the tickets, the buy fills and the open positions."""
    found = []

    def fail(day, symbol, message):
        found.append(Failure(CHECK, day, symbol, message))

    tickets = {ticket.ticket_id: ticket for ticket in history["tickets"]}
    buys = {}
    for fill in history["fills"]:
        if fill.side == "buy":
            buys.setdefault(fill.ticket_id, []).append(fill)
    following = dict(zip(sessions, sessions[1:]))

    for position in history["positions"]:
        fail(position.entry_date, position.symbol, "position still open at the end")

    for ticket in history["tickets"]:
        day, symbol, name = ticket.signal_date, ticket.symbol, ticket.ticket_id
        if ticket.status == "pending":
            fail(day, symbol, f"ticket {name} still pending at the end")
        elif ticket.status == "blocked":
            if not ticket.reason or not ticket.stage:
                fail(day, symbol, f"blocked ticket {name} lacks a reason or a stage")
        elif ticket.status == "filled":
            dated = [f for f in buys.get(name, ()) if f.date == ticket.fill_date]
            if not dated:
                fail(day, symbol, f"filled ticket {name} has no buy on {ticket.fill_date}")
            expected = following.get(ticket.signal_date)
            if expected is None or ticket.fill_date != expected:
                fail(
                    day,
                    symbol,
                    f"ticket {name} filled on {ticket.fill_date}, "
                    f"the session after its signal is {expected}",
                )

    for fill in history["fills"]:
        if fill.side != "buy":
            continue
        ticket = tickets.get(fill.ticket_id)
        if ticket is None or ticket.status != "filled":
            state = "missing" if ticket is None else ticket.status
            fail(fill.date, fill.symbol, f"buy for ticket {fill.ticket_id}, which is {state}")

    limit = account["max_positions"]
    for row in history["daily"]:
        if row.open_positions > limit:
            fail(row.date, None, f"{row.open_positions} open positions, the limit is {limit}")
    return found
