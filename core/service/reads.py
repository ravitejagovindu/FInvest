"""The door's reads, and its errors. Every read returns plain data."""

import json
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.data.accounts import store
from core.data.market import reader as market

_INDIA = timezone(timedelta(hours=5, minutes=30))
# India time from which today's session counts as due: the ingestor's today_from
# in core/config/shared.toml (the door does not read the config).
_TODAY_FROM = "19:00"


class ServiceError(Exception):
    """Base of the door's errors: a short code and a plain message."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class NotFound(ServiceError):
    """Something asked for does not exist."""


class Refused(ServiceError):
    """A rule says no."""


class Invalid(ServiceError):
    """Bad input."""


@contextmanager
def connect(data_dir):
    """The accounts file in data_dir, opened with layout 4 and closed after use."""
    path = Path(data_dir) / "accounts.db"
    if not path.is_file():
        raise NotFound("no_database", f"there is no accounts database at {path}")
    with closing(store.open_store(path, layout=4)) as conn:
        yield conn


def _count(conn, table, account_id):
    return conn.execute(
        f"SELECT COUNT(*) AS n FROM {table} WHERE account_id = ?", (account_id,)
    ).fetchone().n


def _account_row(conn, account_id):
    """The stored row of a non-backtest account; NotFound otherwise."""
    for row in store.accounts(conn):
        if row.account_id == account_id and row.mode != "backtest":
            return row
    raise NotFound("account_not_found", f"no account {account_id!r}")


def _settings_changed(row):
    return bool(row.approved_version) and row.approved_version != row.current_version


def _users(conn, strategy_id):
    """The non-backtest accounts running a strategy, by account id."""
    users = []
    for account in store.accounts(conn):
        if account.mode == "backtest":
            continue
        if any(s.strategy_id == strategy_id for s in store.account_strategies(
                conn, account.account_id)):
            users.append(account)
    return users


def _strategy_row(row):
    """A strategy row as a dict, without the validation columns of layout 4."""
    return {
        k: v for k, v in row._asdict().items() if k not in store.VALIDATION_COLUMNS
    }


def _validation(row):
    """The strategy's latest validation, or None when nothing is saved.

    {version, verdict, at, figures, current}: figures is the saved JSON read
    back (None if it cannot be read); current is true when the validated version
    is the strategy's current_version.
    """
    if row.validation_verdict is None:
        return None
    try:
        figures = json.loads(row.validation_figures)
    except (TypeError, ValueError):
        figures = None
    return {
        "version": row.validated_version,
        "verdict": row.validation_verdict,
        "at": row.validated_at,
        "figures": figures,
        "current": row.validated_version is not None
        and row.validated_version == row.current_version,
    }


def _strategy_dict(conn, row):
    result = _strategy_row(row)
    result["settings_changed"] = _settings_changed(row)
    result["validation"] = _validation(row)
    result["accounts_using"] = [
        {
            "account_id": a.account_id,
            "name": a.name,
            "mode": a.mode,
            "start_date": a.start_date,
        }
        for a in _users(conn, row.strategy_id)
    ]
    return result


def account_dict(conn, row, with_strategies=False):
    """An account as list_accounts shows it; get_account adds its strategies."""
    latest = store.latest_daily(conn, row.account_id)
    links = store.account_strategies(conn, row.account_id)
    result = {
        "account_id": row.account_id,
        "name": row.name,
        "mode": row.mode,
        "status": row.status,
        "start_date": row.start_date,
        "start_capital": row.start_capital,
        "risk_per_trade_pct": row.risk_per_trade_pct,
        "max_positions": row.max_positions,
        "max_total_risk_pct": row.max_total_risk_pct,
        "max_sector_pct": row.max_sector_pct,
        "strategy_ids": [link.strategy_id for link in links],
        "open_position_count": _count(conn, "positions", row.account_id),
        "closed_trade_count": _count(conn, "closed_trades", row.account_id),
        "latest_daily": None
        if latest is None
        else {
            "date": latest.date,
            "equity": latest.equity,
            "cash": latest.cash,
            "holdings_value": latest.holdings_value,
        },
    }
    if with_strategies:
        strategies = []
        for link in links:
            stored = store.strategy(conn, link.strategy_id)
            if stored is None:  # attached to a strategy that has no row
                strategies.append(
                    {
                        "strategy_id": link.strategy_id,
                        "name": None,
                        "description": None,
                        "frequency": None,
                        "backtest_status": None,
                        "paper_status": None,
                        "approved_version": None,
                        "current_version": None,
                        "updated": None,
                        "settings_changed": False,
                        "validation": None,
                        "accounts_using": [],
                    }
                )
            else:
                strategies.append(_strategy_dict(conn, stored))
        result["strategies"] = strategies
    return result


def list_accounts(data_dir):
    """Every non-backtest account, by id, with its counts and latest daily row."""
    with connect(data_dir) as conn:
        return [
            account_dict(conn, row)
            for row in store.accounts(conn)
            if row.mode != "backtest"
        ]


def get_account(data_dir, account_id):
    """One account as list_accounts shows it, plus its strategies."""
    with connect(data_dir) as conn:
        return account_dict(conn, _account_row(conn, account_id), True)


def daily_values(data_dir, account_id, since=None):
    """Every daily row from the date since (inclusive) on, oldest first."""
    if since is not None:
        try:
            since = date.fromisoformat(str(since)).isoformat()
        except ValueError:
            raise Invalid("bad_date", f"since {since!r} is not a YYYY-MM-DD date")
    with connect(data_dir) as conn:
        _account_row(conn, account_id)
        return [
            {
                "date": row.date,
                "equity": row.equity,
                "cash": row.cash,
                "holdings_value": row.holdings_value,
                "open_positions": row.open_positions,
            }
            for row in store.history(conn, account_id)["daily"]
            if since is None or row.date >= since
        ]


def open_positions(data_dir, account_id):
    """Every open position, by symbol, without the unused pending-exit fields."""
    with connect(data_dir) as conn:
        _account_row(conn, account_id)
        unused = ("pending_exit_shares", "pending_exit_reason")
        return [
            {k: v for k, v in row._asdict().items() if k not in unused}
            for row in store.open_positions(conn, account_id)
        ]


def closed_trades(data_dir, account_id):
    """Every closed trade, newest exit first."""
    with connect(data_dir) as conn:
        _account_row(conn, account_id)
        rows = store.history(conn, account_id)["closed_trades"]
        rows.sort(key=lambda r: r.trade_id)
        rows.sort(key=lambda r: r.exit_date, reverse=True)
        return [row._asdict() for row in rows]


def suggestions(data_dir, account_id):
    """Every ticket with its fill, by signal date (newest first) then rank."""
    with connect(data_dir) as conn:
        _account_row(conn, account_id)
        history = store.history(conn, account_id)
        buys = {}
        for fill in history["fills"]:
            if fill.ticket_id is not None and fill.side == "buy":
                buys[fill.ticket_id] = fill
        tickets = history["tickets"]
        tickets.sort(
            key=lambda t: (t.rank is None, t.rank or 0, t.strategy_id, t.symbol)
        )
        tickets.sort(key=lambda t: t.signal_date, reverse=True)
        result = []
        for ticket in tickets:
            fill = buys.get(ticket.ticket_id)
            item = ticket._asdict()
            item["fill_price"] = None if fill is None else fill.price
            item["shares_bought"] = None if fill is None else fill.shares
            item["fill_costs"] = None if fill is None else fill.costs
            item["reduced_reason"] = None
            result.append(item)
        return result


def strategies(data_dir):
    """Every strategy row, with settings_changed and a count of accounts using it."""
    with connect(data_dir) as conn:
        result = []
        for row in store.strategies(conn):
            item = _strategy_row(row)
            item["settings_changed"] = _settings_changed(row)
            item["validation"] = _validation(row)
            item["accounts_using"] = len(_users(conn, row.strategy_id))
            result.append(item)
        return result


def get_strategy(data_dir, strategy_id):
    """One strategy row, settings_changed, and the accounts using it."""
    with connect(data_dir) as conn:
        row = store.strategy(conn, strategy_id)
        if row is None:
            raise NotFound("strategy_not_found", f"no strategy {strategy_id!r}")
        return _strategy_dict(conn, row)


def _market_path(data_dir):
    return Path(data_dir) / "market.db"


def benchmark(data_dir, start, end):
    """The Nifty 50 index close for each trading day from start to end, both
    included, oldest first: [{"date", "close"}]. Days with no index bar are left
    out. Read only, from the market file."""
    try:
        start = date.fromisoformat(str(start)).isoformat()
        end = date.fromisoformat(str(end)).isoformat()
    except ValueError:
        raise Invalid("bad_date", "start and end must be YYYY-MM-DD dates")
    path = _market_path(data_dir)
    if not path.is_file():
        raise NotFound("no_market", f"there is no market database at {path}")
    if start > end:
        return []
    bars = market.bars(
        path, Path(data_dir) / "reference", market.INDEX_SYMBOL, end, start=start
    )
    return [{"date": bar.trade_date, "close": bar.close} for bar in bars]


def expected_through(holidays, now):
    """The latest date on or before now's date that is a weekday and not in
    holidays; now's date counts only from _TODAY_FROM, otherwise the search
    starts the day before. now is an India-time datetime; returns ISO text."""
    day = now.date()
    if now.strftime("%H:%M") < _TODAY_FROM:
        day -= timedelta(days=1)
    while day.weekday() >= 5 or day.isoformat() in holidays:
        day -= timedelta(days=1)
    return day.isoformat()


def _expected_through(data_dir):
    path = _market_path(data_dir)
    if not path.is_file():
        return None
    return expected_through(market.holidays(path), datetime.now(_INDIA))


def data_status(data_dir):
    """The latest SUCCESS day of the evening scripts, their newest row, and the
    latest day whose prices are expected (null without a market file)."""
    with connect(data_dir) as conn:
        success = store.job_runs(conn, status="SUCCESS")
        newest = store.job_runs(conn)
        return {
            "last_success": None
            if not success
            else {"run_date": success[0].run_date, "finished": success[0].finished},
            "latest": None
            if not newest
            else {
                "run_date": newest[0].run_date,
                "status": newest[0].status,
                "outcome": newest[0].outcome,
            },
            "expected_through": _expected_through(data_dir),
        }
