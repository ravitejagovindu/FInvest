"""Accounts store: the layout, opening, plain reads and the save functions.

Rows come back as named tuples generated from the table layout. Free-form
fields (details, exit_state, flags, warnings) are text; the caller encodes them.
Dates are ISO text (YYYY-MM-DD).
"""

import json
import sqlite3
from collections import namedtuple
from functools import lru_cache

from core.markets import api as markets

# The layout the backtest uses. Layout 3 adds the strategies table; layout 4
# adds the validation columns to it; layout 5 (the live accounts file) adds the
# users, their sessions, each account's owner and costs, and the cost defaults;
# layout 6 (live) adds a strategy's active flag and an account's status reason;
# layout 7 (live) puts a market on each account, proposal, cost default and
# job run, and moves a strategy's statuses and validation to one row per market.
LAYOUT_VERSION = 2
LAYOUT_STRATEGIES = 3
LAYOUT_VALIDATION = 4
LAYOUT_USERS = 5
LAYOUT_ACTIVE = 6
LAYOUT_MARKETS = 7

# The status reason of an account paused because its strategy left the registry.
REASON_STRATEGY_INACTIVE = "strategy_inactive"

USER_ROLES = ("owner", "user")

# Live accounts cannot be created until live is built.
LIVE_ENABLED = False

STRATEGY_STATUSES = ("Not started", "Testing", "Approved")
VALIDATION_VERDICTS = ("Passed", "Not passed")

_LAYOUT = (
    """CREATE TABLE IF NOT EXISTS schema_version (
        version INTEGER NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS accounts (
        account_id TEXT NOT NULL PRIMARY KEY,
        name TEXT NOT NULL,
        mode TEXT NOT NULL CHECK (mode IN ('paper', 'live', 'backtest')),
        start_date TEXT NOT NULL,
        start_capital REAL NOT NULL,
        risk_per_trade_pct REAL NOT NULL,
        max_positions INTEGER NOT NULL,
        max_total_risk_pct REAL NOT NULL,
        max_sector_pct REAL NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('active', 'paused'))
    )""",
    """CREATE TABLE IF NOT EXISTS account_strategies (
        account_id TEXT NOT NULL REFERENCES accounts (account_id),
        strategy_id TEXT NOT NULL,
        config_hash TEXT,
        added_on TEXT NOT NULL,
        PRIMARY KEY (account_id, strategy_id)
    )""",
    """CREATE TABLE IF NOT EXISTS proposals (
        strategy_id TEXT NOT NULL,
        signal_date TEXT NOT NULL,
        symbol TEXT NOT NULL,
        rank INTEGER NOT NULL,
        reference_price REAL NOT NULL,
        stop REAL NOT NULL,
        details TEXT,
        PRIMARY KEY (strategy_id, signal_date, symbol)
    )""",
    "CREATE INDEX IF NOT EXISTS proposals_by_date ON proposals (signal_date)",
    # A strategy's notes on stocks, one value (JSON text) per stock and day. The
    # table is the same in every layout and is made in a file that lacks it.
    """CREATE TABLE IF NOT EXISTS notes (
        strategy_id TEXT NOT NULL,
        market TEXT NOT NULL,
        note_date TEXT NOT NULL,
        symbol TEXT NOT NULL,
        value TEXT NOT NULL,
        PRIMARY KEY (strategy_id, market, note_date, symbol)
    )""",
    """CREATE TABLE IF NOT EXISTS tickets (
        ticket_id TEXT NOT NULL PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts (account_id),
        strategy_id TEXT NOT NULL,
        signal_date TEXT NOT NULL,
        symbol TEXT NOT NULL,
        sector TEXT,
        rank INTEGER,
        shares_planned INTEGER,
        reference_price REAL,
        stop REAL,
        risk_amount REAL,
        status TEXT NOT NULL
            CHECK (status IN ('pending', 'filled', 'blocked', 'cancelled')),
        reason TEXT,
        stage TEXT,
        fill_date TEXT,
        UNIQUE (account_id, strategy_id, signal_date, symbol)
    )""",
    """CREATE INDEX IF NOT EXISTS tickets_by_date
        ON tickets (account_id, signal_date)""",
    """CREATE INDEX IF NOT EXISTS tickets_by_status
        ON tickets (account_id, status)""",
    """CREATE TABLE IF NOT EXISTS positions (
        position_id TEXT NOT NULL PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts (account_id),
        strategy_id TEXT NOT NULL,
        symbol TEXT NOT NULL,
        sector TEXT,
        entry_date TEXT NOT NULL,
        entry_price REAL NOT NULL,
        shares_initial INTEGER NOT NULL,
        shares_remaining INTEGER NOT NULL,
        initial_stop REAL NOT NULL,
        live_stop REAL NOT NULL,
        trailing_reference REAL,
        last_close REAL,
        days_held INTEGER NOT NULL DEFAULT 0,
        risk_amount REAL,
        costs_paid REAL NOT NULL DEFAULT 0,
        gross_pnl REAL NOT NULL DEFAULT 0,
        exit_rule TEXT,
        exit_state TEXT,
        pending_exit_shares INTEGER,
        pending_exit_reason TEXT,
        flags TEXT,
        UNIQUE (account_id, symbol)
    )""",
    """CREATE TABLE IF NOT EXISTS closed_trades (
        trade_id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts (account_id),
        strategy_id TEXT NOT NULL,
        symbol TEXT NOT NULL,
        sector TEXT,
        entry_date TEXT NOT NULL,
        exit_date TEXT NOT NULL,
        entry_price REAL NOT NULL,
        exit_price REAL NOT NULL,
        shares INTEGER NOT NULL,
        initial_stop REAL,
        risk_amount REAL,
        gross_pnl REAL NOT NULL,
        costs REAL NOT NULL,
        net_pnl REAL NOT NULL,
        r_multiple REAL,
        exit_reason TEXT,
        flags TEXT
    )""",
    """CREATE INDEX IF NOT EXISTS closed_trades_by_date
        ON closed_trades (account_id, exit_date)""",
    """CREATE TABLE IF NOT EXISTS fills (
        fill_id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts (account_id),
        strategy_id TEXT NOT NULL,
        symbol TEXT NOT NULL,
        ticket_id TEXT,
        position_id TEXT,
        date TEXT NOT NULL,
        side TEXT NOT NULL,
        price REAL NOT NULL,
        shares INTEGER NOT NULL,
        costs REAL NOT NULL DEFAULT 0,
        reason TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS fills_by_date ON fills (account_id, date)",
    """CREATE TABLE IF NOT EXISTS daily (
        account_id TEXT NOT NULL REFERENCES accounts (account_id),
        date TEXT NOT NULL,
        equity REAL NOT NULL,
        cash REAL NOT NULL,
        holdings_value REAL NOT NULL,
        open_positions INTEGER NOT NULL,
        warnings TEXT,
        PRIMARY KEY (account_id, date)
    )""",
    """CREATE TABLE IF NOT EXISTS job_runs (
        run_date TEXT NOT NULL,
        started TEXT NOT NULL,
        finished TEXT,
        retries INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
        outcome TEXT,
        message TEXT
    )""",
)

_STRATEGIES_TABLE = """CREATE TABLE IF NOT EXISTS strategies (
    strategy_id TEXT NOT NULL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    frequency TEXT NOT NULL,
    backtest_status TEXT NOT NULL DEFAULT 'Not started'
        CHECK (backtest_status IN ('Not started', 'Testing', 'Approved')),
    paper_status TEXT NOT NULL DEFAULT 'Not started'
        CHECK (paper_status IN ('Not started', 'Testing', 'Approved')),
    approved_version TEXT NOT NULL DEFAULT '',
    current_version TEXT NOT NULL,
    updated TEXT NOT NULL
)"""

# Layout 4: the latest validation of a strategy, all empty until one is saved.
_VALIDATION_COLUMNS = (
    ("validated_version", "TEXT"),
    (
        "validation_verdict",
        "TEXT CHECK (validation_verdict IN ('Passed', 'Not passed'))",
    ),
    ("validated_at", "TEXT"),
    ("validation_figures", "TEXT"),
)
VALIDATION_COLUMNS = tuple(name for name, _ in _VALIDATION_COLUMNS)

# Layout 5: users, their sessions, the cost defaults, and two account columns.
_USERS_LAYOUT = (
    """CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        display_name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        recovery_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('owner', 'user')),
        created TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT NOT NULL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users (user_id),
        created TEXT NOT NULL,
        last_used TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS sessions_by_user ON sessions (user_id)",
    """CREATE TABLE IF NOT EXISTS cost_defaults (
        costs TEXT NOT NULL,
        updated TEXT NOT NULL
    )""",
)
_ACCOUNT_USER_COLUMNS = (
    ("user_id", "INTEGER REFERENCES users (user_id)"),
    ("costs", "TEXT"),
)

# Layout 6: whether a strategy is in the registry, and why an account is paused.
_STRATEGY_ACTIVE_COLUMN = (
    "active", "INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))"
)
_ACCOUNT_REASON_COLUMN = ("status_reason", "TEXT")

# Layout 7: a strategy's statuses and validation are kept per market.
_STRATEGY_MARKETS_TABLE = """CREATE TABLE IF NOT EXISTS strategy_markets (
    strategy_id TEXT NOT NULL,
    market TEXT NOT NULL,
    backtest_status TEXT NOT NULL DEFAULT 'Not started'
        CHECK (backtest_status IN ('Not started', 'Testing', 'Approved')),
    paper_status TEXT NOT NULL DEFAULT 'Not started'
        CHECK (paper_status IN ('Not started', 'Testing', 'Approved')),
    approved_version TEXT NOT NULL DEFAULT '',
    validated_version TEXT,
    validation_verdict TEXT CHECK (validation_verdict IN ('Passed', 'Not passed')),
    validated_at TEXT,
    validation_figures TEXT,
    PRIMARY KEY (strategy_id, market)
)"""
_MARKET_COLUMNS = (
    "backtest_status", "paper_status", "approved_version", "validated_version",
    "validation_verdict", "validated_at", "validation_figures",
)

_LAYOUTS = (
    LAYOUT_VERSION, LAYOUT_STRATEGIES, LAYOUT_VALIDATION, LAYOUT_USERS, LAYOUT_ACTIVE,
    LAYOUT_MARKETS,
)

# The upgrades open_store makes, as (layout in the file, layout asked for).
_UPGRADES = {
    (found, wanted)
    for found in _LAYOUTS
    for wanted in _LAYOUTS
    if LAYOUT_VERSION <= found < wanted and wanted >= LAYOUT_STRATEGIES
}

_CHANGE_KEYS = (
    "tickets",
    "fills",
    "positions_insert",
    "positions_update",
    "positions_remove",
    "closed_trades",
    "daily",
)


@lru_cache(maxsize=None)
def _record_type(columns):
    # A name that cannot be a field, such as count(*), becomes _0, _1, ...
    return namedtuple("Record", columns, rename=True)


def _record(cursor, row):
    return _record_type(tuple(d[0] for d in cursor.description))._make(row)


def open_store(path, layout=LAYOUT_VERSION, costs=None):
    """Open the accounts database at path (or ':memory:') and return it.

    A file is put in write-ahead mode, so other connections can read while a
    day is being saved. The layout (2, 3 with the strategies table, 4 with its
    validation columns, 5 with the users, 6 with a strategy's active flag
    and an account's status reason, or 7 with a market on each account) is
    created if missing. The layout
    number in the file must equal the one asked for, except that a file is
    upgraded in one transaction to a higher layout from 3 on (2 to 3, 2 to 4,
    3 to 4, and so on, through the layouts between). A file at 2 is not
    upgraded if it holds a backtest account (RuntimeError). A lock is waited
    for up to 30 seconds.

    costs (the eight COST_KEYS, as the config's [costs]; or a function that
    returns them) is needed only when layout 5 is created or reached by an
    upgrade: it fills every existing account's costs and the cost defaults.
    Without it that open raises RuntimeError. Upgrading leaves user_id null.
    Upgrading to 6 makes every strategy active and leaves status_reason null.
    Upgrading to 7 gives every existing account, proposal, job run and cost
    default the home market, and every strategy one strategy_markets row for
    it holding the statuses and validation the strategy had.
    """
    if layout not in _LAYOUTS:
        raise ValueError(f"unknown accounts layout {layout!r}")
    conn = sqlite3.connect(str(path), isolation_level=None, timeout=30)
    try:
        conn.row_factory = _record
        conn.execute("PRAGMA foreign_keys = ON")
        if str(path) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        _in_transaction(conn, lambda conn: _create_layout(conn, layout, costs))
    except BaseException:
        conn.close()
        raise
    return conn


def costs_json(costs, market_name=markets.HOME):
    """The market's cost values as JSON text (sorted keys). Any other key, a missing
    key, or a value that is not a number of 0 or more raises ValueError."""
    if not isinstance(costs, dict) and hasattr(costs, "keys"):
        costs = dict(costs)
    if not isinstance(costs, dict):
        raise ValueError("costs must be a mapping of the eight cost keys")
    cost_keys = markets.market(market_name).cost_keys
    unknown = sorted(set(costs) - set(cost_keys))
    missing = [key for key in cost_keys if key not in costs]
    if unknown or missing:
        raise ValueError(f"costs: unknown keys {unknown}, missing keys {missing}")
    values = {}
    for key in cost_keys:
        value = costs[key]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or value != value
            or value in (float("inf"), float("-inf"))
            or value < 0
        ):
            raise ValueError(f"costs: {key} must be a number of 0 or more, got {value!r}")
        values[key] = float(value)
    return json.dumps(values, sort_keys=True)


def _create_layout(conn, layout, costs=None):
    # A file at 2 must not get the strategies table before the version is known.
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name = 'schema_version'"
    ).fetchone()
    found = None
    if row is not None:
        version = conn.execute("SELECT version FROM schema_version").fetchone()
        found = None if version is None else version.version
    if found is not None and found != layout:
        if (found, layout) not in _UPGRADES:
            raise RuntimeError(f"accounts layout version {found}, expected {layout}")
        backtest = conn.execute(
            "SELECT account_id FROM accounts WHERE mode = 'backtest' LIMIT 1"
        ).fetchone()
        if found == LAYOUT_VERSION and backtest is not None:
            raise RuntimeError(
                f"cannot upgrade accounts layout 2 to {layout}: the file holds a "
                f"backtest account ({backtest.account_id})"
            )
    def reaches(step):  # the file is new or is upgraded through layout step
        return layout >= step and (found is None or found < step)

    for statement in _LAYOUT:
        conn.execute(statement)
    if layout >= LAYOUT_STRATEGIES:
        conn.execute(_STRATEGIES_TABLE)
    if reaches(LAYOUT_VALIDATION):
        for name, kind in _VALIDATION_COLUMNS:
            conn.execute(f"ALTER TABLE strategies ADD COLUMN {name} {kind}")
    if reaches(LAYOUT_USERS):
        if costs is None:
            raise RuntimeError(
                f"accounts layout {layout} needs the config's costs to be created "
                "or upgraded to"
            )
        text = costs_json(costs() if callable(costs) else costs)
        for statement in _USERS_LAYOUT:
            conn.execute(statement)
        for name, kind in _ACCOUNT_USER_COLUMNS:
            conn.execute(f"ALTER TABLE accounts ADD COLUMN {name} {kind}")
        conn.execute("UPDATE accounts SET costs = ? WHERE costs IS NULL", (text,))
        conn.execute("DELETE FROM cost_defaults")
        conn.execute(
            "INSERT INTO cost_defaults (costs, updated) VALUES (?, ?)", (text, _stamp())
        )
    if reaches(LAYOUT_ACTIVE):
        conn.execute("ALTER TABLE strategies ADD COLUMN %s %s" % _STRATEGY_ACTIVE_COLUMN)
        conn.execute("ALTER TABLE accounts ADD COLUMN %s %s" % _ACCOUNT_REASON_COLUMN)
    if reaches(LAYOUT_MARKETS):
        _upgrade_to_markets(conn)
    if found is None:
        conn.execute("INSERT INTO schema_version (version) VALUES (?)", (layout,))
    elif found != layout:
        conn.execute("UPDATE schema_version SET version = ?", (layout,))


def _upgrade_to_markets(conn):
    """Layout 7, inside the open transaction. Every existing row is the home market's."""
    home = markets.HOME
    conn.execute(f"ALTER TABLE accounts ADD COLUMN market TEXT NOT NULL DEFAULT '{home}'")
    conn.execute(f"ALTER TABLE job_runs ADD COLUMN market TEXT NOT NULL DEFAULT '{home}'")
    conn.execute("ALTER TABLE proposals RENAME TO proposals_old")
    conn.execute("DROP INDEX IF EXISTS proposals_by_date")
    conn.execute(
        """CREATE TABLE proposals (
            market TEXT NOT NULL,
            strategy_id TEXT NOT NULL,
            signal_date TEXT NOT NULL,
            symbol TEXT NOT NULL,
            rank INTEGER NOT NULL,
            reference_price REAL NOT NULL,
            stop REAL NOT NULL,
            details TEXT,
            PRIMARY KEY (market, strategy_id, signal_date, symbol)
        )"""
    )
    conn.execute(
        "INSERT INTO proposals (market, strategy_id, signal_date, symbol, rank, "
        "reference_price, stop, details) SELECT ?, strategy_id, signal_date, symbol, "
        "rank, reference_price, stop, details FROM proposals_old",
        (home,),
    )
    conn.execute("DROP TABLE proposals_old")
    conn.execute(
        "CREATE INDEX proposals_by_date ON proposals (market, signal_date)"
    )
    conn.execute("ALTER TABLE cost_defaults RENAME TO cost_defaults_old")
    conn.execute(
        """CREATE TABLE cost_defaults (
            market TEXT NOT NULL PRIMARY KEY,
            costs TEXT NOT NULL,
            updated TEXT NOT NULL
        )"""
    )
    conn.execute(
        "INSERT INTO cost_defaults (market, costs, updated) "
        "SELECT ?, costs, updated FROM cost_defaults_old",
        (home,),
    )
    conn.execute("DROP TABLE cost_defaults_old")
    conn.execute(_STRATEGY_MARKETS_TABLE)
    columns = ", ".join(_MARKET_COLUMNS)
    conn.execute(
        f"INSERT INTO strategy_markets (strategy_id, market, {columns}) "
        f"SELECT strategy_id, ?, {columns} FROM strategies",
        (home,),
    )
    conn.execute("ALTER TABLE strategies RENAME TO strategies_old")
    conn.execute(
        """CREATE TABLE strategies (
            strategy_id TEXT NOT NULL PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            frequency TEXT NOT NULL,
            current_version TEXT NOT NULL,
            updated TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
        )"""
    )
    conn.execute(
        "INSERT INTO strategies (strategy_id, name, description, frequency, "
        "current_version, updated, active) SELECT strategy_id, name, description, "
        "frequency, current_version, updated, active FROM strategies_old"
    )
    conn.execute("DROP TABLE strategies_old")


def _in_transaction(conn, work):
    conn.execute("BEGIN IMMEDIATE")
    try:
        work(conn)
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def accounts(conn, status=None):
    """All accounts, or only those with the given status."""
    return conn.execute(
        "SELECT * FROM accounts WHERE ?1 IS NULL OR status = ?1 "
        "ORDER BY account_id",
        (status,),
    ).fetchall()


def account_strategies(conn, account_id):
    """The strategies an account runs."""
    return conn.execute(
        "SELECT * FROM account_strategies WHERE account_id = ? "
        "ORDER BY strategy_id",
        (account_id,),
    ).fetchall()


def open_positions(conn, account_id):
    """The open holdings of an account."""
    return conn.execute(
        "SELECT * FROM positions WHERE account_id = ? ORDER BY symbol",
        (account_id,),
    ).fetchall()


def pending_tickets(conn, account_id):
    """The tickets of an account still waiting to be filled."""
    return conn.execute(
        "SELECT * FROM tickets WHERE account_id = ? AND status = 'pending' "
        "ORDER BY signal_date, strategy_id, rank, symbol",
        (account_id,),
    ).fetchall()


def _scoped(conn, table, market):
    """True when the table has a market column (layout 7), in which case the
    market is required; a table without one takes no market (ValueError)."""
    scoped = "market" in _columns(conn, table)
    if scoped and market is None:
        raise ValueError(f"{table} needs a market")
    if not scoped and market is not None:
        raise ValueError(f"{table} has no market column (accounts layout below 7)")
    return scoped


def proposals(conn, signal_date, strategy_id=None, market=None):
    """The proposals for a signal date, for one strategy or all. In a layout 7
    file only those of the given market (required there)."""
    scoped = _scoped(conn, "proposals", market)
    return conn.execute(
        "SELECT * FROM proposals WHERE signal_date = ?1 "
        "AND (?2 IS NULL OR strategy_id = ?2) "
        + ("AND market = ?3 " if scoped else "")
        + "ORDER BY strategy_id, rank, symbol",
        (str(signal_date), strategy_id, *((market,) if scoped else ())),
    ).fetchall()


def latest_daily(conn, account_id):
    """The account's most recent daily row (cash, equity), or None."""
    return conn.execute(
        "SELECT * FROM daily WHERE account_id = ? ORDER BY date DESC LIMIT 1",
        (account_id,),
    ).fetchone()


def history(conn, account_id):
    """Everything saved for an account, each list oldest first.

    A dict with the keys daily, fills, closed_trades, tickets and positions.
    """
    orders = {
        "daily": "date",
        "fills": "date, fill_id",
        "closed_trades": "exit_date, trade_id",
        "tickets": "signal_date, strategy_id, rank, symbol",
        "positions": "entry_date, symbol",
    }
    return {
        table: conn.execute(
            f"SELECT * FROM {table} WHERE account_id = ? ORDER BY {order}",
            (account_id,),
        ).fetchall()
        for table, order in orders.items()
    }


def job_runs(conn, status=None, run_date=None, market=None):
    """The evening scripts' rows, newest first, each with its row_id.

    Only rows with the given status, run_date and market, when those are given.
    """
    scoped = "market" in _columns(conn, "job_runs")
    if market is not None and not scoped:
        raise ValueError("job_runs has no market column (accounts layout below 7)")
    return conn.execute(
        "SELECT rowid AS row_id, * FROM job_runs "
        "WHERE (?1 IS NULL OR status = ?1) AND (?2 IS NULL OR run_date = ?2) "
        "AND (?3 IS NULL OR market = ?3) "
        "ORDER BY rowid DESC",
        (status, None if run_date is None else str(run_date), market),
    ).fetchall()


def save_job_run(conn, row):
    """Add a job_runs row (a dict keyed by column name) and return its row id.
    In a layout 7 file the row needs its market."""
    row = dict(row)
    if "market" in _columns(conn, "job_runs") and "market" not in row:
        raise ValueError("a job_runs row needs its market")
    ids = []

    def work(conn):
        _insert(conn, "job_runs", _columns(conn, "job_runs"), row)
        ids.append(conn.execute("SELECT last_insert_rowid() AS id").fetchone().id)

    _in_transaction(conn, work)
    return ids[0]


def update_job_run(conn, row_id, **fields):
    """Change finished, retries, status, outcome or message of a job_runs row.

    Any other field, no field, or an unknown row id raises ValueError.
    """
    allowed = {"finished", "retries", "status", "outcome", "message"}
    unknown = set(fields) - allowed
    if unknown or not fields:
        raise ValueError(
            f"job_runs can change only {sorted(allowed)}, got {sorted(fields)}"
        )
    settings = ", ".join(f"{name} = :{name}" for name in fields)

    def work(conn):
        cursor = conn.execute(
            f"UPDATE job_runs SET {settings} WHERE rowid = :row_id",
            {**fields, "row_id": row_id},
        )
        if cursor.rowcount != 1:
            raise ValueError(f"no job_runs row {row_id!r}")

    _in_transaction(conn, work)


def create_account(
    conn,
    account_id,
    name,
    mode,
    start_date,
    start_capital,
    risk_per_trade_pct,
    max_positions,
    max_total_risk_pct,
    max_sector_pct,
    status="active",
    user_id=None,
    costs=None,
    market=None,
):
    """Add an account. An existing account_id raises sqlite3.IntegrityError.

    A live account raises ValueError while LIVE_ENABLED is False. user_id (its
    owner), costs (the market's cost keys) and market are layout 5 and 7
    columns; each is written only when given, and a market needs a layout 7
    file and a market the door knows (ValueError). costs are checked against the
    cost keys of the account's market (the home market when none is given).
    """
    if mode == "live" and not LIVE_ENABLED:
        raise ValueError("live accounts are not enabled")
    extra = {}
    if user_id is not None:
        extra["user_id"] = user_id
    if market is not None:
        markets.market(market)  # an unknown market raises ValueError
        extra["market"] = market
    if costs is not None:
        extra["costs"] = costs_json(costs, markets.HOME if market is None else market)
    row = {
        "account_id": account_id,
        "name": name,
        "mode": mode,
        "start_date": str(start_date),
        "start_capital": start_capital,
        "risk_per_trade_pct": risk_per_trade_pct,
        "max_positions": max_positions,
        "max_total_risk_pct": max_total_risk_pct,
        "max_sector_pct": max_sector_pct,
        "status": status,
        **extra,
    }
    _in_transaction(
        conn, lambda conn: _insert(conn, "accounts", _columns(conn, "accounts"), row)
    )


def attach_strategy(conn, account_id, strategy_id, added_on, config_hash=None):
    """Have an account run a strategy.

    An account runs exactly one strategy, fixed here: an account that already
    has a link raises ValueError. An unknown account raises
    sqlite3.IntegrityError.
    """
    if conn.execute(
        "SELECT 1 FROM account_strategies WHERE account_id = ?", (account_id,)
    ).fetchone():
        raise ValueError(f"account {account_id} already runs a strategy")
    row = {
        "account_id": account_id,
        "strategy_id": strategy_id,
        "config_hash": config_hash,
        "added_on": str(added_on),
    }
    _in_transaction(
        conn, lambda conn: _insert(conn, "account_strategies", set(row), row)
    )


def delete_account(conn, account_id):
    """Remove an account and everything saved for it, in one transaction.

    Its tickets, positions, fills, closed trades, daily rows and strategy
    links go, then the account. Proposals belong to strategies and stay. An
    unknown account raises ValueError.
    """

    def work(conn):
        found = conn.execute(
            "SELECT account_id FROM accounts WHERE account_id = ?", (account_id,)
        ).fetchone()
        if found is None:
            raise ValueError(f"no such account {account_id!r}")
        for table in (
            "tickets",
            "positions",
            "fills",
            "closed_trades",
            "daily",
            "account_strategies",
        ):
            conn.execute(f"DELETE FROM {table} WHERE account_id = ?", (account_id,))
        conn.execute("DELETE FROM accounts WHERE account_id = ?", (account_id,))

    _in_transaction(conn, work)


# A strategy as one market sees it: the strategy and its row for that market (a
# strategy with no row there reads as Not started), in the columns the strategy
# row had before layout 7.
_STRATEGY_SELECT = (
    "SELECT s.strategy_id, s.name, s.description, s.frequency, "
    "COALESCE(m.backtest_status, 'Not started') AS backtest_status, "
    "COALESCE(m.paper_status, 'Not started') AS paper_status, "
    "COALESCE(m.approved_version, '') AS approved_version, "
    "s.current_version, s.updated, m.validated_version, m.validation_verdict, "
    "m.validated_at, m.validation_figures, s.active "
    "FROM strategies s LEFT JOIN strategy_markets m "
    "ON m.strategy_id = s.strategy_id AND m.market = ? "
)


def strategies(conn, market=markets.HOME):
    """Every strategy row as the market sees it (layout 7), by strategy_id."""
    return conn.execute(
        _STRATEGY_SELECT + "ORDER BY s.strategy_id", (market,)
    ).fetchall()


def strategy(conn, strategy_id, market=markets.HOME):
    """One strategy row as the market sees it, or None."""
    return conn.execute(
        _STRATEGY_SELECT + "WHERE s.strategy_id = ?", (market, strategy_id)
    ).fetchone()


def _ensure_market_rows(conn, strategy_id):
    """Give the strategy a Not started row for every market that has none."""
    for name in markets.names():
        conn.execute(
            "INSERT OR IGNORE INTO strategy_markets (strategy_id, market) VALUES (?, ?)",
            (strategy_id, name),
        )


def _market_row(conn, strategy_id, market):
    """Make sure the strategy has its row for the market. An unknown market or
    strategy raises ValueError."""
    markets.market(market)
    found = conn.execute(
        "SELECT 1 FROM strategies WHERE strategy_id = ?", (strategy_id,)
    ).fetchone()
    if found is None:
        raise ValueError(f"no such strategy {strategy_id!r}")
    conn.execute(
        "INSERT OR IGNORE INTO strategy_markets (strategy_id, market) VALUES (?, ?)",
        (strategy_id, market),
    )


def _touch(conn, strategy_id):
    conn.execute(
        "UPDATE strategies SET updated = ? WHERE strategy_id = ?", (_stamp(), strategy_id)
    )


def _stamp():
    return markets.market(markets.HOME).clock.now().isoformat(timespec="seconds")


def save_strategy(conn, row):
    """Insert or update a strategy row.

    row is a dict with strategy_id, name, description, frequency and
    current_version. A new row starts with both statuses Not started and no
    approved_version, in every market. An update changes only those four
    fields and leaves the statuses and approved_version alone; a row that would
    not change is not touched, so updated keeps its time.
    """
    fields = ("name", "description", "frequency", "current_version")
    missing = [name for name in ("strategy_id", *fields) if name not in row]
    if missing:
        raise ValueError(f"a strategy row needs {missing}")
    values = {name: row[name] for name in ("strategy_id", *fields)}

    def work(conn):
        stored = strategy(conn, values["strategy_id"])
        if stored is None:
            _insert(
                conn,
                "strategies",
                _columns(conn, "strategies"),
                {**values, "updated": _stamp()},
            )
        elif any(getattr(stored, name) != values[name] for name in fields):
            settings = ", ".join(f"{name} = :{name}" for name in fields)
            conn.execute(
                f"UPDATE strategies SET {settings}, updated = :updated "
                "WHERE strategy_id = :strategy_id",
                {**values, "updated": _stamp()},
            )
        _ensure_market_rows(conn, values["strategy_id"])

    _in_transaction(conn, work)


def set_strategy_status(conn, strategy_id, backtest=None, paper=None, *, market):
    """Set the backtest and/or paper status of a strategy in a market.

    Also sets that market's approved_version to the strategy's current_version.
    An unknown strategy or market, a status other than Not started, Testing or
    Approved, or no status at all raises ValueError.
    """
    given = {
        column: value
        for column, value in (("backtest_status", backtest), ("paper_status", paper))
        if value is not None
    }
    if not given:
        raise ValueError("no status given")
    for value in given.values():
        if value not in STRATEGY_STATUSES:
            raise ValueError(
                f"status {value!r} is not one of {list(STRATEGY_STATUSES)}"
            )

    def work(conn):
        _market_row(conn, strategy_id, market)
        settings = ", ".join(f"{column} = :{column}" for column in given)
        conn.execute(
            f"UPDATE strategy_markets SET {settings}, approved_version = "
            "(SELECT current_version FROM strategies WHERE strategy_id = :strategy_id) "
            "WHERE strategy_id = :strategy_id AND market = :market",
            {**given, "strategy_id": strategy_id, "market": market},
        )
        _touch(conn, strategy_id)

    _in_transaction(conn, work)


def approval_refusal(row):
    """Why a strategy row's backtest status cannot be set to Approved, or None.

    The shared approval check (the status script and the door): Approved needs
    the row's latest validation to have Passed for its current settings
    (validated_version equals current_version).
    """
    if row.validation_verdict is None:
        return f"{row.strategy_id} has no validation result; run a validation first"
    if row.validation_verdict != "Passed":
        return f"{row.strategy_id}'s latest validation is {row.validation_verdict}"
    if row.validated_version != row.current_version:
        return (
            f"{row.strategy_id} passed its validation for older settings "
            f"({row.validated_version}); the settings are now {row.current_version}. "
            "Validate again"
        )
    return None


def set_backtest_testing(conn, strategy_id, *, market):
    """Set a strategy's backtest status in a market to Testing, as a validation
    run does at its start. It approves nothing: approved_version and the paper
    status stay. An unknown strategy or market raises ValueError."""

    def work(conn):
        _market_row(conn, strategy_id, market)
        conn.execute(
            "UPDATE strategy_markets SET backtest_status = 'Testing' "
            "WHERE strategy_id = ? AND market = ?",
            (strategy_id, market),
        )
        _touch(conn, strategy_id)

    _in_transaction(conn, work)


def register_strategies(conn, described):
    """Make the strategies table match the registry (layout 7), in one transaction.

    described is the registry's describe() of every strategy (strategy_id,
    name, description, frequency, version). A strategy without a row gets one
    (active) and a Not started row for every market in strategy_markets; a
    strategy that has a row but lacks one for a market gets that market's row.
    A row whose strategy is in the registry gets its name, description,
    frequency and current version refreshed, and is active. A row whose
    strategy is not in the registry becomes inactive, and every non-backtest
    account that follows it is paused with the reason strategy_inactive (an
    account stays paused when its strategy comes back).

    Returns {"added", "refreshed", "inactive", "paused"}: the strategy ids
    added, refreshed (with "changed": whether anything changed) and newly
    marked inactive, and the account ids newly paused.
    """
    fields = ("name", "description", "frequency", "current_version")
    wanted = {}
    for info in described:
        wanted[info["strategy_id"]] = {
            "strategy_id": info["strategy_id"],
            "name": info["name"],
            "description": info["description"],
            "frequency": info["frequency"],
            "current_version": info["version"],
        }
    report = {"added": [], "refreshed": [], "inactive": [], "paused": []}

    def work(conn):
        stored = {row.strategy_id: row for row in strategies(conn)}
        now = _stamp()
        for strategy_id in sorted(wanted):
            values = wanted[strategy_id]
            row = stored.get(strategy_id)
            if row is None:
                _insert(
                    conn,
                    "strategies",
                    _columns(conn, "strategies"),
                    {**values, "updated": now, "active": 1},
                )
                _ensure_market_rows(conn, strategy_id)
                report["added"].append(strategy_id)
                continue
            _ensure_market_rows(conn, strategy_id)
            changed = row.active != 1 or any(
                getattr(row, name) != values[name] for name in fields
            )
            if changed:
                settings = ", ".join(f"{name} = :{name}" for name in fields)
                conn.execute(
                    f"UPDATE strategies SET {settings}, active = 1, "
                    "updated = :updated WHERE strategy_id = :strategy_id",
                    {**values, "updated": now},
                )
            report["refreshed"].append({"strategy_id": strategy_id, "changed": changed})
        gone = sorted(set(stored) - set(wanted))
        for strategy_id in gone:
            if stored[strategy_id].active != 0:
                conn.execute(
                    "UPDATE strategies SET active = 0, updated = ? WHERE strategy_id = ?",
                    (now, strategy_id),
                )
                report["inactive"].append(strategy_id)
        if gone:
            marks = ", ".join("?" for _ in gone)
            followers = conn.execute(
                "SELECT DISTINCT a.account_id FROM accounts a "
                "JOIN account_strategies s ON s.account_id = a.account_id "
                f"WHERE a.mode != 'backtest' AND s.strategy_id IN ({marks}) "
                "AND (a.status != 'paused' OR a.status_reason IS NOT ?) "
                "ORDER BY a.account_id",
                (*gone, REASON_STRATEGY_INACTIVE),
            ).fetchall()
            for row in followers:
                conn.execute(
                    "UPDATE accounts SET status = 'paused', status_reason = ? "
                    "WHERE account_id = ?",
                    (REASON_STRATEGY_INACTIVE, row.account_id),
                )
                report["paused"].append(row.account_id)

    _in_transaction(conn, work)
    return report


def refresh_strategy_version(conn, strategy_id, version):
    """Set a strategy's current_version. Does nothing if there is no row."""

    def work(conn):
        conn.execute(
            "UPDATE strategies SET current_version = :version, updated = :updated "
            "WHERE strategy_id = :strategy_id AND current_version != :version",
            {"version": version, "updated": _stamp(), "strategy_id": strategy_id},
        )

    _in_transaction(conn, work)


def save_validation(conn, strategy_id, version, verdict, figures, at=None, *, market):
    """Record a strategy's latest validation in a market (layout 7).

    Writes validated_version, validation_verdict (Passed or Not passed),
    validated_at and validation_figures (figures as JSON text). validated_at is
    at when given (a validation recorded by hand), otherwise now (India time, to
    the second). Never changes a status or approved_version. An unknown strategy
    or market, or another verdict, raises ValueError.
    """
    if verdict not in VALIDATION_VERDICTS:
        raise ValueError(f"verdict {verdict!r} is not one of {list(VALIDATION_VERDICTS)}")
    now = _stamp()
    values = {
        "strategy_id": strategy_id,
        "version": version,
        "verdict": verdict,
        "at": now if at is None else at,
        "figures": json.dumps(figures),
    }

    def work(conn):
        _market_row(conn, strategy_id, market)
        conn.execute(
            "UPDATE strategy_markets SET validated_version = :version, "
            "validation_verdict = :verdict, validated_at = :at, "
            "validation_figures = :figures "
            "WHERE strategy_id = :strategy_id AND market = :market",
            {**values, "market": market},
        )
        _touch(conn, strategy_id)

    _in_transaction(conn, work)


# Layout 5: users, sessions and the cost defaults. Passwords, recovery codes
# and tokens arrive here already hashed; the store never sees them in plain text.


def users(conn):
    """Every user, by user_id."""
    return conn.execute("SELECT * FROM users ORDER BY user_id").fetchall()


def user(conn, user_id):
    """One user by id, or None."""
    return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def user_by_name(conn, username):
    """One user by username, ignoring case, or None."""
    return conn.execute(
        "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
    ).fetchone()


def register_user(conn, username, display_name, password_hash, recovery_hash):
    """Add a user and return the row, in one transaction.

    The first user ever becomes owner and is given every account with no
    user_id; everyone after is user. A username already taken (ignoring case)
    raises ValueError.
    """
    found = []

    def work(conn):
        if user_by_name(conn, username) is not None:
            raise ValueError(f"the username {username!r} is taken")
        first = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone().n == 0
        cursor = conn.execute(
            "INSERT INTO users (username, display_name, password_hash, "
            "recovery_hash, role, created) VALUES (?, ?, ?, ?, ?, ?)",
            (
                username,
                display_name,
                password_hash,
                recovery_hash,
                "owner" if first else "user",
                _stamp(),
            ),
        )
        user_id = cursor.lastrowid
        if first:
            conn.execute(
                "UPDATE accounts SET user_id = ? WHERE user_id IS NULL", (user_id,)
            )
        found.append(user(conn, user_id))

    _in_transaction(conn, work)
    return found[0]


def save_session(conn, token_hash, user_id):
    """Start a session for a user (the token's hash only)."""
    now = _stamp()
    _in_transaction(
        conn,
        lambda conn: conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created, last_used) "
            "VALUES (?, ?, ?, ?)",
            (token_hash, user_id, now, now),
        ),
    )


def session_user(conn, token_hash):
    """The user of a session, with its last_used set to now; None if there is no
    such session."""
    found = []

    def work(conn):
        row = conn.execute(
            "SELECT user_id FROM sessions WHERE token_hash = ?", (token_hash,)
        ).fetchone()
        if row is None:
            return
        conn.execute(
            "UPDATE sessions SET last_used = ? WHERE token_hash = ?",
            (_stamp(), token_hash),
        )
        found.append(user(conn, row.user_id))

    _in_transaction(conn, work)
    return found[0] if found else None


def delete_session(conn, token_hash):
    """End one session. True if there was one."""
    removed = []
    _in_transaction(
        conn,
        lambda conn: removed.append(
            conn.execute(
                "DELETE FROM sessions WHERE token_hash = ?", (token_hash,)
            ).rowcount
        ),
    )
    return removed[0] > 0


def sessions(conn, user_id):
    """A user's sessions, oldest first."""
    return conn.execute(
        "SELECT * FROM sessions WHERE user_id = ? ORDER BY created, token_hash",
        (user_id,),
    ).fetchall()


def set_credentials(conn, user_id, password_hash=None, recovery_hash=None,
                    keep_session=None):
    """Change a user's password hash and/or recovery hash, and end every session
    of the user except keep_session (a token hash), in one transaction. An
    unknown user raises ValueError."""
    given = {
        column: value
        for column, value in (
            ("password_hash", password_hash),
            ("recovery_hash", recovery_hash),
        )
        if value is not None
    }
    if not given:
        raise ValueError("no credential given")

    def work(conn):
        if user(conn, user_id) is None:
            raise ValueError(f"no such user {user_id!r}")
        settings = ", ".join(f"{column} = :{column}" for column in given)
        conn.execute(
            f"UPDATE users SET {settings} WHERE user_id = :user_id",
            {**given, "user_id": user_id},
        )
        conn.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash IS NOT ?",
            (user_id, keep_session),
        )

    _in_transaction(conn, work)


def cost_defaults(conn, market=markets.HOME):
    """The market's cost defaults as a dict of its cost keys, or None."""
    row = conn.execute(
        "SELECT costs FROM cost_defaults WHERE market = ?", (market,)
    ).fetchone()
    return None if row is None else json.loads(row.costs)


def save_cost_defaults(conn, costs, *, market):
    """Set the market's cost defaults (its cost keys). Unchanged values leave the
    row, and its updated time, alone. Returns True when it changed."""
    text = costs_json(costs, market)
    changed = []

    def work(conn):
        rows = conn.execute(
            "SELECT costs FROM cost_defaults WHERE market = ?", (market,)
        ).fetchall()
        if len(rows) == 1 and rows[0].costs == text:
            return
        conn.execute("DELETE FROM cost_defaults WHERE market = ?", (market,))
        conn.execute(
            "INSERT INTO cost_defaults (market, costs, updated) VALUES (?, ?, ?)",
            (market, text, _stamp()),
        )
        changed.append(True)

    _in_transaction(conn, work)
    return bool(changed)


def account_costs(account):
    """An account row's costs as a dict, or None when it has none (layout 2 to 4,
    or not set)."""
    text = getattr(account, "costs", None) if not isinstance(account, dict) else account.get("costs")
    return None if text is None else json.loads(text)


def save_proposals(conn, strategy_id, signal_date, proposals, market=None):
    """Store a strategy's ideas for a signal date, once.

    Each proposal is a dict with symbol, rank, reference_price, stop and
    optionally details. If the strategy already has proposals stored for that
    date (in that market, in a layout 7 file, where market is required), nothing
    changes.
    """
    key = {"strategy_id": strategy_id, "signal_date": str(signal_date)}

    def work(conn):
        if _scoped(conn, "proposals", market):
            key["market"] = market
        stored = conn.execute(
            "SELECT symbol FROM proposals WHERE "
            + " AND ".join(f"{name} = :{name}" for name in key),
            key,
        ).fetchone()
        if stored is None:
            columns = _columns(conn, "proposals")
            for proposal in proposals:
                _insert(conn, "proposals", columns, _owned(proposal, key))

    _in_transaction(conn, work)


def save_notes(conn, strategy_id, note_date, notes, market):
    """Store a strategy's notes for a date, once.

    notes is {symbol: value}; a value is anything json can write. If the
    strategy already has notes stored for that date in that market, nothing
    changes.
    """
    key = (strategy_id, market, str(note_date))

    def work(conn):
        stored = conn.execute(
            "SELECT symbol FROM notes WHERE strategy_id = ? AND market = ? "
            "AND note_date = ?",
            key,
        ).fetchone()
        if stored is None:
            for symbol, value in notes.items():
                conn.execute(
                    "INSERT INTO notes (strategy_id, market, note_date, symbol, value) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (*key, symbol, json.dumps(value, sort_keys=True)),
                )

    _in_transaction(conn, work)


def latest_notes(conn, strategy_id, as_of, market):
    """The strategy's newest note for each stock, dated on or before as_of, as
    {symbol: (date, value)}."""
    rows = conn.execute(
        "SELECT symbol, note_date, value FROM notes WHERE strategy_id = ? "
        "AND market = ? AND note_date <= ? ORDER BY note_date",
        (strategy_id, market, str(as_of)),
    ).fetchall()
    return {row.symbol: (row.note_date, json.loads(row.value)) for row in rows}


def clear_history(conn, account_id):
    """Delete everything saved day by day for a backtest account, in one transaction.

    Its tickets, positions, fills, closed trades and daily rows go, and every
    saved proposal of the strategies it runs. The account and its strategies
    stay. Unless the account's mode is backtest, ValueError and nothing goes.
    """

    def work(conn):
        row = conn.execute(
            "SELECT mode FROM accounts WHERE account_id = ?", (account_id,)
        ).fetchone()
        if row is None or row.mode != "backtest":
            found = "no such account" if row is None else f"its mode is {row.mode}"
            raise ValueError(
                f"cannot clear {account_id}: {found}; only a backtest account "
                "can be cleared"
            )
        for table in ("tickets", "positions", "fills", "closed_trades", "daily"):
            conn.execute(f"DELETE FROM {table} WHERE account_id = ?", (account_id,))
        conn.execute(
            "DELETE FROM proposals WHERE strategy_id IN "
            "(SELECT strategy_id FROM account_strategies WHERE account_id = ?)",
            (account_id,),
        )

    _in_transaction(conn, work)


def save_day(conn, account_id, date, changes):
    """Apply one account's changes for one day in a single transaction.

    changes is a dict. Every value is a list of dicts keyed by column name,
    except where noted. account_id is filled in and may be left out.

    tickets           New or updated tickets, matched on ticket_id. A new
                      ticket needs the full row; an update needs ticket_id and
                      the changed columns.
    fills             The day's executions. date is filled in; fill_id is
                      assigned by the store.
    positions_insert  New positions, full rows including position_id.
    positions_update  position_id and the changed columns.
    positions_remove  A list of position_id values.
    closed_trades     The day's finished round trips, each with its trade_id.
                      exit_date is filled in.
    daily             A list holding exactly one row: equity, cash,
                      holdings_value, open_positions, warnings. date is filled
                      in.

    Missing keys other than daily mean no changes of that kind. A position
    listed in positions_remove ends the day removed, even if it was also
    inserted or updated.

    The daily row marks the day as applied. Saving the same day again with the
    same changes leaves the same result. A day earlier than the account's
    latest applied day is refused.
    """
    date = str(date)
    unknown = set(changes) - set(_CHANGE_KEYS)
    if unknown:
        raise ValueError(f"unknown kinds of change: {sorted(unknown)}")
    if len(changes.get("daily", ())) != 1:
        raise ValueError("changes['daily'] must hold exactly one row")

    def work(conn):
        later = conn.execute(
            "SELECT MAX(date) AS date FROM daily "
            "WHERE account_id = ? AND date > ?",
            (account_id, date),
        ).fetchone()
        if later.date is not None:
            raise ValueError(
                f"{account_id}: cannot save {date}, {later.date} is applied"
            )
        owner = {"account_id": account_id}

        for ticket in changes.get("tickets", ()):
            row = _owned(ticket, owner)
            columns = _columns(conn, "tickets")
            if not _update(conn, "tickets", columns, "ticket_id", row):
                _insert(conn, "tickets", columns, row)

        removed = set(changes.get("positions_remove", ()))
        for position_id in removed:
            conn.execute(
                "DELETE FROM positions WHERE position_id = ? AND account_id = ?",
                (position_id, account_id),
            )
        columns = _columns(conn, "positions")
        for position in changes.get("positions_insert", ()):
            row = _owned(position, owner)
            if row.get("position_id") in removed:
                continue
            if not _update(conn, "positions", columns, "position_id", row):
                _insert(conn, "positions", columns, row)
        for position in changes.get("positions_update", ()):
            row = _owned(position, owner)
            if row.get("position_id") in removed:
                continue
            if not _update(conn, "positions", columns, "position_id", row):
                raise ValueError(f"no open position {row.get('position_id')!r}")

        # Fills and closed trades belong to the day, so a re-save replaces them.
        for table, date_column, assigned in (
            ("fills", "date", {"fill_id"}),
            ("closed_trades", "exit_date", set()),
        ):
            conn.execute(
                f"DELETE FROM {table} "
                f"WHERE account_id = ? AND {date_column} = ?",
                (account_id, date),
            )
            columns = _columns(conn, table) - assigned
            for item in changes.get(table, ()):
                row = _owned(item, {**owner, date_column: date})
                # SQLite lets a text primary key be null, so it is asked for here.
                if table == "closed_trades" and not row.get("trade_id"):
                    raise ValueError("a closed_trades row needs trade_id")
                _insert(conn, table, columns, row)

        conn.execute(
            "DELETE FROM daily WHERE account_id = ? AND date = ?",
            (account_id, date),
        )
        _insert(
            conn,
            "daily",
            _columns(conn, "daily"),
            _owned(changes["daily"][0], {**owner, "date": date}),
        )

    _in_transaction(conn, work)


def _columns(conn, table):
    return {row.name for row in conn.execute(f"PRAGMA table_info({table})")}


def _owned(row, fixed):
    """The row with the fixed values filled in; a conflicting value is an error."""
    for column, value in fixed.items():
        if column in row and str(row[column]) != str(value):
            raise ValueError(f"{column} is {row[column]!r}, expected {value!r}")
    return {**row, **fixed}


def _check_columns(table, columns, row):
    unknown = set(row) - columns
    if unknown:
        raise ValueError(f"unknown columns for {table}: {sorted(unknown)}")


def _insert(conn, table, columns, row):
    _check_columns(table, columns, row)
    names = ", ".join(row)
    values = ", ".join(f":{name}" for name in row)
    conn.execute(f"INSERT INTO {table} ({names}) VALUES ({values})", row)


def _update(conn, table, columns, key, row):
    """Update the account's row matched on key. False if there is none."""
    _check_columns(table, columns, row)
    if row.get(key) is None:
        raise ValueError(f"a {table} change needs {key}")
    settings = ", ".join(f"{name} = :{name}" for name in row)
    cursor = conn.execute(
        f"UPDATE {table} SET {settings} "
        f"WHERE {key} = :{key} AND account_id = :account_id",
        row,
    )
    return cursor.rowcount > 0
