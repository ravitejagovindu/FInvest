"""The door's reads, and its errors. Every read returns plain data."""

import json
from contextlib import closing, contextmanager
from datetime import date, timedelta
from pathlib import Path

from core.data.accounts import store
from core.data.market import reader as market
from core.markets import api as markets
from core.util.performance import api as performance

# The layout the door opens the live accounts file with.
LAYOUT = store.LAYOUT_MARKETS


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


def config_costs():
    """The home market's [costs] values, read only (used only when the accounts
    file is upgraded through layout 5)."""
    return dict(markets.market(markets.HOME).settings["costs"])


def market_named(name=None):
    """The market asked for (None means the home market); Invalid(bad_market)
    for an unknown name."""
    try:
        return markets.market(markets.HOME if name is None else name)
    except ValueError as error:
        raise Invalid("bad_market", str(error)) from None


def market_list():
    """Every market there is, in the config's order: name, label, currency
    (code, symbol, grouping, decimals), benchmark name, cost fields (key, label,
    unit), its default backtest start capital, the label of its restriction chip, whether it has restriction lists and
    its time zone (IANA name)."""
    result = []
    for name in markets.names():
        one = markets.market(name)
        result.append(
            {
                "name": one.name,
                "label": one.label,
                "currency": {
                    "code": one.currency["code"],
                    "symbol": one.currency["symbol"],
                    "grouping": one.currency["grouping"],
                    "decimals": one.currency["decimals"],
                },
                "benchmark": {"name": one.benchmark["name"]},
                "cost_fields": [
                    {"key": f["key"], "label": f["label"], "unit": f["unit"]}
                    for f in one.cost_fields
                ],
                "restriction_label": one.restriction_label,
                "has_lists": one.has_lists,
                "time_zone": one.time_zone,
                "backtest_start_capital": one.settings["backtest"]["start_capital"],
            }
        )
    return result


def require_set_up(data_dir, the_market):
    """Refused (market_not_set_up) when the market has no data folder yet."""
    if not market_dir(data_dir, the_market.name).is_dir():
        raise Refused(
            "market_not_set_up",
            f"the market {the_market.label} has no data folder yet; set it up first",
        )


def market_today_from(name=markets.HOME):
    """The market's [schedule] today_from: its time (HH:MM) from which today's
    session counts as due."""
    return markets.today_from(markets.market(name))


def market_dir(data_dir, name=markets.HOME):
    """The market's folder in the live data folder: market.db, reference, the
    pass lock and the last-failure record are in it."""
    return Path(data_dir) / markets.market(name).folder


@contextmanager
def connect(data_dir):
    """The accounts file in data_dir, opened with LAYOUT and closed after use."""
    path = Path(data_dir) / "accounts.db"
    if not path.is_file():
        raise NotFound("no_database", f"there is no accounts database at {path}")
    with closing(store.open_store(path, layout=LAYOUT, costs=config_costs)) as conn:
        yield conn


def _count(conn, table, account_id):
    return conn.execute(
        f"SELECT COUNT(*) AS n FROM {table} WHERE account_id = ?", (account_id,)
    ).fetchone().n


def user_row(conn, user):
    """The stored row of the signed-in user (a dict with user_id, as the door's
    sign-in functions return it); NotFound(not_signed_in) when there is none."""
    user_id = user.get("user_id") if isinstance(user, dict) else None
    row = None if user_id is None else store.user(conn, user_id)
    if row is None:
        raise NotFound("not_signed_in", "you are not signed in")
    return row


def owner_only(conn, user):
    """The user's row when they are the owner; Refused(owner_only) otherwise."""
    row = user_row(conn, user)
    if row.role != "owner":
        raise Refused("owner_only", "only the owner can do this")
    return row


def own_accounts(conn, user):
    """The user's non-backtest accounts, by id."""
    user_id = user_row(conn, user).user_id
    return [
        row for row in store.accounts(conn)
        if row.mode != "backtest" and row.user_id == user_id
    ]


def _account_row(conn, account_id, user):
    """The stored row of one of the user's non-backtest accounts; NotFound
    otherwise (another user's account is reported as an unknown one)."""
    for row in own_accounts(conn, user):
        if row.account_id == account_id:
            return row
    raise NotFound("account_not_found", f"no account {account_id!r}")


def _settings_changed(row):
    return bool(row.approved_version) and row.approved_version != row.current_version


def approved_for_current(row):
    """True when the strategy's backtest status is Approved for its current
    version (approved_version equals current_version)."""
    return (
        row.backtest_status == "Approved"
        and bool(row.approved_version)
        and row.approved_version == row.current_version
    )


def _users(conn, strategy_id, user, market_name=None):
    """The user's own non-backtest accounts running a strategy (in one market
    when market_name is given), by account id."""
    users = []
    for account in own_accounts(conn, user):
        if market_name is not None and account.market != market_name:
            continue
        if any(s.strategy_id == strategy_id for s in store.account_strategies(
                conn, account.account_id)):
            users.append(account)
    return users


def _strategy_row(row):
    """A strategy row as a dict, without the validation columns of layout 4;
    active (layout 6) is true or false."""
    result = {
        k: v for k, v in row._asdict().items() if k not in store.VALIDATION_COLUMNS
    }
    result["active"] = bool(getattr(row, "active", 1))
    return result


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


def _strategy_dict(conn, row, user, market_name=None):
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
        for a in _users(conn, row.strategy_id, user, market_name)
    ]
    return result


def account_dict(conn, row, user, with_strategies=False):
    """An account as list_accounts shows it (with its costs and status_reason,
    strategy_inactive for an account paused because its strategy is no longer
    supported); get_account adds its strategies."""
    latest = store.latest_daily(conn, row.account_id)
    links = store.account_strategies(conn, row.account_id)
    result = {
        "account_id": row.account_id,
        "name": row.name,
        "mode": row.mode,
        "status": row.status,
        "status_reason": getattr(row, "status_reason", None),
        "market": row.market,
        "start_date": row.start_date,
        "start_capital": row.start_capital,
        "risk_per_trade_pct": row.risk_per_trade_pct,
        "max_positions": row.max_positions,
        "max_total_risk_pct": row.max_total_risk_pct,
        "max_sector_pct": row.max_sector_pct,
        "costs": store.account_costs(row),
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
            stored = store.strategy(conn, link.strategy_id, row.market)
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
                        "active": False,
                        "settings_changed": False,
                        "validation": None,
                        "accounts_using": [],
                    }
                )
            else:
                strategies.append(_strategy_dict(conn, stored, user, row.market))
        result["strategies"] = strategies
    return result


def list_accounts(data_dir, user):
    """Every non-backtest account of the user, by id, with its counts and
    latest daily row."""
    with connect(data_dir) as conn:
        return [account_dict(conn, row, user) for row in own_accounts(conn, user)]


def get_account(data_dir, user, account_id):
    """One of the user's accounts as list_accounts shows it, plus its strategies."""
    with connect(data_dir) as conn:
        return account_dict(conn, _account_row(conn, account_id, user), user, True)


def daily_values(data_dir, user, account_id, since=None):
    """Every daily row from the date since (inclusive) on, oldest first."""
    if since is not None:
        try:
            since = date.fromisoformat(str(since)).isoformat()
        except ValueError:
            raise Invalid("bad_date", f"since {since!r} is not a YYYY-MM-DD date")
    with connect(data_dir) as conn:
        _account_row(conn, account_id, user)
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


def account_performance(data_dir, user, account_id):
    """The account's performance figures, from its start capital and daily
    equities, against its market's benchmark index: {"start_capital", "value",
    "return_pct", "benchmark_name", "benchmark_return_pct", "curve",
    "drawdown_now_pct", "drawdown_worst_pct"}. Percentages and money are rounded
    to 2 decimals. The curve has one entry per daily date, {"date", "account"
    (the equity), "benchmark" (the index scaled to the start capital)}. The
    figures are None, and the curve empty, when the account has no daily row (the
    return when the start capital is 0); the benchmark's figures are None when
    the index has no bar on the first or last daily date (an entry's benchmark
    when it has none on that date)."""
    with connect(data_dir) as conn:
        account = _account_row(conn, account_id, user)
        start = account.start_capital
        daily = store.history(conn, account_id)["daily"]
    equities = [row.equity for row in daily]
    result = {
        "start_capital": start,
        "value": None,
        "return_pct": None,
        "benchmark_name": market_named(account.market).benchmark["name"],
        "benchmark_return_pct": None,
        "curve": [],
        "drawdown_now_pct": None,
        "drawdown_worst_pct": None,
    }
    if not equities:
        return result
    result["value"] = round(equities[-1], 2)
    if start != 0:
        result["return_pct"] = round(performance.total_return_pct(start, equities[-1]), 2)
    result["drawdown_now_pct"] = round(performance.drawdown_now_pct(start, equities), 2)
    result["drawdown_worst_pct"] = round(performance.drawdown_worst_pct(start, equities), 2)

    closes = {
        bar["date"]: bar["close"]
        for bar in benchmark(data_dir, daily[0].date, daily[-1].date, account.market)
    }
    base = closes.get(daily[0].date)
    last = closes.get(daily[-1].date)
    if base is not None and last is not None and base != 0:
        result["benchmark_return_pct"] = round((last - base) / base * 100, 2)
    for row in daily:
        close = closes.get(row.date)
        result["curve"].append(
            {
                "date": row.date,
                "account": round(row.equity, 2),
                "benchmark": None
                if close is None or not base
                else round(close / base * start, 2),
            }
        )
    return result


def _listed_symbols(data_dir, on_or_before, market_name):
    """The symbols of the latest complete surveillance snapshot taken on or
    before a date; empty when there is no date or no such snapshot, or when the
    market has no restriction lists."""
    if on_or_before is None or not markets.market(market_name).has_lists:
        return frozenset()
    found = market.surveillance_latest(_market_path(data_dir, market_name), on_or_before)
    return frozenset() if found is None else found[1]


def open_positions(data_dir, user, account_id):
    """Every open position, by symbol, without the unused pending-exit fields,
    with restricted: true when its symbol is in the latest complete
    surveillance snapshot taken on or before the account's latest daily date
    (in the account's market)."""
    with connect(data_dir) as conn:
        account = _account_row(conn, account_id, user)
        latest = store.latest_daily(conn, account_id)
        listed = _listed_symbols(
            data_dir, None if latest is None else latest.date, account.market
        )
        unused = ("pending_exit_shares", "pending_exit_reason")
        result = []
        for row in store.open_positions(conn, account_id):
            item = {k: v for k, v in row._asdict().items() if k not in unused}
            item["restricted"] = str(row.symbol).strip().upper() in listed
            result.append(item)
        return result


def closed_trades(data_dir, user, account_id):
    """Every closed trade, newest exit first."""
    with connect(data_dir) as conn:
        _account_row(conn, account_id, user)
        rows = store.history(conn, account_id)["closed_trades"]
        rows.sort(key=lambda r: r.trade_id)
        rows.sort(key=lambda r: r.exit_date, reverse=True)
        return [row._asdict() for row in rows]


def suggestions(data_dir, user, account_id):
    """Every ticket with its fill, by signal date (newest first) then rank."""
    with connect(data_dir) as conn:
        _account_row(conn, account_id, user)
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


def strategies(data_dir, user, market_name=None):
    """Every strategy row as the market (default home) sees it, with
    settings_changed and a count of the user's own accounts of that market using
    it."""
    the_market = market_named(market_name)
    with connect(data_dir) as conn:
        user_row(conn, user)
        result = []
        for row in store.strategies(conn, the_market.name):
            item = _strategy_row(row)
            item["settings_changed"] = _settings_changed(row)
            item["validation"] = _validation(row)
            item["accounts_using"] = len(_users(conn, row.strategy_id, user, the_market.name))
            result.append(item)
        return result


def get_strategy(data_dir, user, strategy_id, market_name=None):
    """One strategy row as the market (default home) sees it, settings_changed,
    can_validate (active and not approved for its current settings there), and
    the user's own accounts of that market using it."""
    the_market = market_named(market_name)
    with connect(data_dir) as conn:
        user_row(conn, user)
        row = store.strategy(conn, strategy_id, the_market.name)
        if row is None:
            raise NotFound("strategy_not_found", f"no strategy {strategy_id!r}")
        result = _strategy_dict(conn, row, user, the_market.name)
        result["can_validate"] = bool(getattr(row, "active", 1)) and not approved_for_current(row)
        return result


def _market_path(data_dir, name=markets.HOME):
    return market_dir(data_dir, name) / "market.db"


def benchmark(data_dir, start, end, market_name=None):
    """The market's (default home) benchmark index close for each trading day
    from start to end, both included, oldest first: [{"date", "close"}]. Days
    with no index bar are left out. Read only, from the market file."""
    the_market = market_named(market_name)
    try:
        start = date.fromisoformat(str(start)).isoformat()
        end = date.fromisoformat(str(end)).isoformat()
    except ValueError:
        raise Invalid("bad_date", "start and end must be YYYY-MM-DD dates")
    path = _market_path(data_dir, the_market.name)
    if not path.is_file():
        raise NotFound("no_market", f"there is no market database at {path}")
    if start > end:
        return []
    symbol = the_market.benchmark["symbol"]
    bars = market.bars(
        path, market_dir(data_dir, the_market.name) / "reference", symbol, end, start=start
    )
    return [{"date": bar.trade_date, "close": bar.close} for bar in bars]


def expected_through(holidays, now, today_from):
    """The latest date on or before now's date that is a weekday and not in
    holidays; now's date counts only from today_from (HH:MM, the config's
    [ingestor] today_from), otherwise the search starts the day before. now is
    an India-time datetime; returns ISO text."""
    day = now.date()
    if now.strftime("%H:%M") < today_from:
        day -= timedelta(days=1)
    while day.weekday() >= 5 or day.isoformat() in holidays:
        day -= timedelta(days=1)
    return day.isoformat()


def _expected_through(data_dir, the_market):
    path = _market_path(data_dir, the_market.name)
    if not path.is_file():
        return None
    return expected_through(
        market.holidays(path), the_market.clock.now(), market_today_from(the_market.name)
    )


def data_status(data_dir, market_name=None):
    """The latest SUCCESS day of the evening scripts, their newest row, and the
    latest day whose prices are expected (null without a market file), for a
    market (default home)."""
    the_market = market_named(market_name)
    with connect(data_dir) as conn:
        success = store.job_runs(conn, status="SUCCESS", market=the_market.name)
        newest = store.job_runs(conn, market=the_market.name)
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
            "expected_through": _expected_through(data_dir, the_market),
        }


def cost_defaults(data_dir, market_name=None):
    """The cost defaults: the trading-cost values a new account starts with, as
    a map of the market's cost keys (the market's, default home, refreshed from
    its market file by each pass)."""
    the_market = market_named(market_name)
    require_set_up(data_dir, the_market)
    with connect(data_dir) as conn:
        found = store.cost_defaults(conn, the_market.name)
        if found is None:
            raise NotFound("no_cost_defaults", "there are no cost defaults")
        return found
