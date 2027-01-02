"""The daily rows: one a session, adding up, and following from the fills."""

from core.data.market import reader

from .failure import TOLERANCE, Failure

CHECK = "cash_equity"


def check(history, account, market, sessions):
    """The failures in the daily rows."""
    daily = history["daily"]
    found = _one_row_a_session(daily, sessions)
    found += _equity_rows(daily)
    found += _cash_replay(
        daily, history["fills"], history["closed_trades"], account, market
    )
    found += _closed_at_end(daily, sessions)
    return found


def _one_row_a_session(daily, sessions):
    dates = [row.date for row in daily]
    if dates == list(sessions):
        return []
    found = [
        _failure(day, None, f"{dates.count(day)} daily rows for the session, expected 1")
        for day in sessions
        if dates.count(day) != 1
    ]
    expected = set(sessions)
    found += [
        _failure(day, None, "daily row for a date that is not a session of the run")
        for day in dates
        if day not in expected
    ]
    return found or [_failure(None, None, "daily rows are not in session order")]


def _equity_rows(daily):
    return [
        _failure(
            row.date,
            None,
            f"equity {row.equity:.2f} is not cash {row.cash:.2f} "
            f"plus holdings {row.holdings_value:.2f}",
        )
        for row in daily
        if abs(row.equity - (row.cash + row.holdings_value)) > TOLERANCE
    ]


def _cash_replay(daily, fills, trades, account, market):
    """Each day's change in cash is its fills, plus any cash for fractions.

    A stock is held until the sell fill that closes its position (the position
    has a closed trade on that date); sells of part of it leave it held.
    """
    closing = {(trade.trade_id.rsplit(":", 1)[0], trade.exit_date) for trade in trades}
    by_date = {}
    for fill in fills:
        by_date.setdefault(fill.date, []).append(fill)
    waiting = sorted(by_date)
    held = {}  # {position_id: symbol} as at the previous close
    cash = account["start_capital"]
    found = []
    for row in daily:
        # Fills dated before this day, to arrive at the previous close.
        while waiting and waiting[0] < row.date:
            _replay(held, by_date[waiting.pop(0)], closing)
        expected = 0.0
        for fill in by_date.get(row.date, ()):
            value = fill.price * fill.shares
            if fill.side == "buy":
                expected -= value + fill.costs
            else:
                expected += value - fill.costs
        leftover = row.cash - cash - expected
        cash = row.cash
        if abs(leftover) <= TOLERANCE:
            continue
        limit = _fraction_limit(set(held.values()), row.date, market)
        if 0 < leftover < limit:
            continue
        explained = (
            f"fractional shares can explain less than {limit:.2f}"
            if limit
            else "no split or bonus was due on a held stock"
        )
        found.append(
            _failure(
                row.date,
                None,
                f"cash {row.cash:.2f} leaves {leftover:+.2f} "
                f"not explained by the fills; {explained}",
            )
        )
    return found


def _replay(held, fills, closing):
    for fill in fills:
        if fill.side == "buy":
            held[fill.position_id] = fill.symbol
        elif (fill.position_id, fill.date) in closing:
            held.pop(fill.position_id, None)


def _fraction_limit(symbols, day, market):
    """What the day's fraction cash must stay below: 0 if nothing was due.

    For each held stock, its open times the number of its splits and bonuses
    due, by the Engine's rule: ex-date after the stock's previous bar and on or
    before the day.
    """
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    limit = 0.0
    for symbol in sorted(symbols):
        bars = reader.bars(db_path, ref_dir, symbol, day)
        if len(bars) < 2 or bars[-1].trade_date != day:
            continue
        actions = reader.corporate_actions(
            db_path, ref_dir, symbol, bars[-2].trade_date, day
        )
        due = sum(action.factor is not None for action in actions)
        limit += bars[-1].open * due
    return limit


def _closed_at_end(daily, sessions):
    last = [row for row in daily if row.date == sessions[-1]]
    if not last:
        return [_failure(sessions[-1], None, "no daily row on the last session")]
    row = last[-1]
    found = []
    if row.open_positions != 0:
        found.append(f"{row.open_positions} positions open on the last session")
    if abs(row.holdings_value) > TOLERANCE:
        found.append(f"holdings {row.holdings_value:.2f} on the last session")
    if abs(row.cash - row.equity) > TOLERANCE:
        found.append(
            f"cash {row.cash:.2f} is not equity {row.equity:.2f} on the last session"
        )
    return [_failure(row.date, None, message) for message in found]


def _failure(day, symbol, message):
    return Failure(CHECK, day, symbol, message)
