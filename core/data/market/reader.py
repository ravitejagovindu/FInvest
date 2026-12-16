"""Read-only access to the market database and the reference lists.

Everything read from the database is seen as of a given date: rows after it are
never visible. Dates are ISO text (YYYY-MM-DD); date objects are accepted.

A stock may be asked for by any name in its rename chain. Its history is
returned under the newest one.

A database can be loaded into memory (load_into_memory). Every function then
answers for that db_path from the copy, with the same results.
"""

import csv
import sqlite3
from collections import namedtuple
from contextlib import closing
from datetime import date
from pathlib import Path

from core.markets import api as markets

from . import memory

# The surveillance lists a complete snapshot holds (the surveillance updater's).
SURVEILLANCE_LISTS = markets.market(markets.HOME).surveillance_lists
# The India time the market opens: a snapshot dated the next session counts for
# the session before only when all its lists were fetched before it.
SURVEILLANCE_OPEN = "09:15"

# open, high, low and close are adjusted; traded_as is the name on that date.
Bar = namedtuple(
    "Bar", "symbol trade_date open high low close close_raw volume_raw traded_as"
)
Duplicate = namedtuple("Duplicate", "symbols trade_date")
# factor is the price factor of a split or bonus, None for any other action.
Action = namedtuple("Action", "ex_date action_type factor")

# Parsed reference lists: {(file path, columns): ((size, modified time), rows)}.
_reference_cache = {}
# The databases loaded into memory: {resolved db path: memory.Snapshot}.
_loaded = {}


class DuplicateBarsError(ValueError):
    """Linked symbols both have a bar on the same date."""

    def __init__(self, duplicates):
        self.duplicates = duplicates
        listed = "; ".join(
            f"{' / '.join(d.symbols)} on {d.trade_date}" for d in duplicates
        )
        super().__init__(f"same-date bars in a rename chain: {listed}")


def load_into_memory(db_path, ref_dir, last_date, restricted_series=None):
    """Read the database up to last_date once, and answer from memory after.

    The stock and index bars, the corporate actions and the non-EQ rows are
    kept until release_memory. Asking this db_path about a date after last_date
    is then a ValueError. The reference lists are read as before. Loading a
    database again replaces its copy. restricted_series are the series whose
    trading days are kept for traded_in_series; None means the home market's.
    """
    last_date = _day(last_date)
    if restricted_series is None:
        restricted_series = _home().restricted_series
    release_memory(db_path)
    _loaded[_key(db_path)] = memory.Snapshot(db_path, last_date, restricted_series)


def release_memory(db_path=None):
    """Free the copy of one database, or of all of them."""
    keys = list(_loaded) if db_path is None else [_key(db_path)]
    for key in keys:
        snapshot = _loaded.pop(key, None)
        if snapshot is not None:
            snapshot.close()


def sealed_through(db_path):
    """The date prices are loaded through (the market_data_lake seal), or None.

    Always read from the file, never from a copy in memory. None when the file,
    the seal table or its row is missing.
    """
    path = Path(db_path)
    if not path.is_file():
        return None
    try:
        rows = _query(
            path,
            "SELECT sealed_through FROM _guard_seal WHERE tbl = 'market_data_lake'",
            (),
        )
    except sqlite3.Error:
        return None
    return rows[0][0] if rows and rows[0][0] else None


def holidays(db_path):
    """The set of dates (ISO text) in market_holidays.

    Always read from the file, never from a copy in memory. Empty when the file
    or the table is missing.
    """
    path = Path(db_path)
    if not path.is_file():
        return set()
    try:
        rows = _query(path, "SELECT day FROM market_holidays", ())
    except sqlite3.Error:
        return set()
    return {row[0] for row in rows if row[0]}


def _complete_snapshots(conn, lists=None):
    """The snapshots that have an OK log row for every surveillance list, oldest
    first, as (snapshot date, the latest fetched_at of those rows). lists are the
    market's lists (default the home market's)."""
    lists = SURVEILLANCE_LISTS if lists is None else tuple(lists)
    marks = _marks(lists)
    rows = conn.execute(
        "SELECT snapshot_date, MAX(fetched_at) FROM surveillance_log "
        f"WHERE status = 'OK' AND list IN ({marks}) "
        "GROUP BY snapshot_date HAVING COUNT(DISTINCT list) = ? "
        "ORDER BY snapshot_date",
        (*lists, len(lists)),
    ).fetchall()
    return [(row[0], row[1] or "") for row in rows]


def _snapshot_symbols(conn, snapshot_date):
    rows = conn.execute(
        "SELECT DISTINCT symbol FROM surveillance_daily WHERE snapshot_date = ?",
        (snapshot_date,),
    ).fetchall()
    return frozenset(row[0].strip().upper() for row in rows if row[0])


def _home():
    return markets.market(markets.HOME)


def _index(index_symbol):
    """The index to read: the one asked for, else the home market's benchmark."""
    return _home().benchmark["symbol"] if index_symbol is None else index_symbol


def surveillance(db_path, session, index_symbol=None, lists=None):
    """The symbols on any surveillance list (ASM_LT, ASM_ST, GSM) for a session,
    or None when there is no complete snapshot for it.

    The snapshot taken on the session's date is used; when there is no complete
    one, the first complete snapshot taken after it and before the next session
    (the morning pass): one dated before the next session's date, or dated that
    date with every list fetched before the market opens (SURVEILLANCE_OPEN).
    With no next session yet, any later one. A snapshot is complete when every
    list has an OK log row for its date. Always read from the file, never from a
    copy in memory. A file without the tables gives None. lists are the market's
    surveillance lists (default the home market's); a market with none gets None.
    """
    session = _day(session)
    index_symbol = _index(index_symbol)
    if lists is not None and not lists:
        return None
    path = Path(db_path)
    if not path.is_file():
        return None
    try:
        with closing(_connect(path)) as conn:
            complete = _complete_snapshots(conn, lists)
            if not complete:
                return None
            if any(day == session for day, _ in complete):
                return _snapshot_symbols(conn, session)
            following = conn.execute(
                "SELECT MIN(trade_date) FROM market_data_lake "
                "WHERE symbol = ? AND trade_date > ?",
                (index_symbol, session),
            ).fetchone()[0]
            for day, fetched in complete:
                if day <= session:
                    continue
                if (
                    following is None
                    or day < following
                    or (day == following and fetched < f"{day}T{SURVEILLANCE_OPEN}")
                ):
                    return _snapshot_symbols(conn, day)
                break
    except sqlite3.Error:
        return None
    return None


def surveillance_latest(db_path, on_or_before=None):
    """The latest complete surveillance snapshot taken on or before a date (any
    date when on_or_before is None), as (snapshot date, frozenset of symbols),
    or None when there is none. Always read from the file. A file without the
    tables gives None."""
    limit = None if on_or_before is None else _day(on_or_before)
    path = Path(db_path)
    if not path.is_file():
        return None
    try:
        with closing(_connect(path)) as conn:
            found = [
                day for day, _ in _complete_snapshots(conn)
                if limit is None or day <= limit
            ]
            if not found:
                return None
            return found[-1], _snapshot_symbols(conn, found[-1])
    except sqlite3.Error:
        return None


def sessions(db_path, as_of, start=None, end=None, index_symbol=None):
    """The session dates from start to end inclusive, oldest first.

    The sessions are the days of the index (the home market's benchmark unless
    index_symbol is given).
    """
    index_symbol = _index(index_symbol)
    as_of = _day(as_of)
    last = as_of if end is None else min(_day(end), as_of)
    first = "" if start is None else _day(start)
    snapshot = _snapshot(db_path, as_of)
    if snapshot is not None:
        return snapshot.dates(index_symbol, first, last)
    rows = _query(
        db_path,
        "SELECT trade_date FROM market_data_lake "
        "WHERE symbol = ? AND trade_date BETWEEN ? AND ? ORDER BY trade_date",
        (index_symbol, first, last),
    )
    return [row[0] for row in rows]


def symbols(db_path, ref_dir, as_of, index_symbol=None):
    """The stocks with at least one bar, each under its newest name.

    The index (the home market's benchmark unless index_symbol is given) is not a stock.
    """
    index_symbol = _index(index_symbol)
    chains = _chain_index(rename_chains(ref_dir))
    as_of = _day(as_of)
    snapshot = _snapshot(db_path, as_of)
    if snapshot is not None:
        found = [name for name in snapshot.symbols(as_of) if name != index_symbol]
    else:
        rows = _query(
            db_path,
            "SELECT DISTINCT symbol FROM market_data_lake "
            "WHERE trade_date <= ? AND symbol <> ?",
            (as_of, index_symbol),
        )
        found = [name for (name,) in rows]
    return sorted({chains.get(name, (name,))[-1] for name in found})


def bars(db_path, ref_dir, symbol, as_of, start=None, max_gap=0, index_symbol=None,
         overlap="refuse"):
    """The bars of a stock from start (or its first bar), oldest first.

    Prices are adjusted for every split and bonus with an ex-date on or before
    as_of; volume stays raw. Raises DuplicateBarsError if two linked symbols
    have a bar on the same date. max_gap is the market's gap rule (0 = off):
    when the stock went more than max_gap sessions of the index (index_symbol,
    default the home market's benchmark) with no bar, the bars before that gap
    are left out. overlap is the market's rename_overlap: "refuse" raises
    DuplicateBarsError for a date on which two names both have a bar; "newest"
    keeps the newest name's bar on such a date and ignores the older ones.
    """
    as_of = _day(as_of)
    names = _chain(ref_dir, symbol)
    marks = _marks(names)
    bar_sql = (
        "SELECT trade_date, open_raw, high_raw, low_raw, close_raw, "
        "volume_raw, symbol FROM market_data_lake "
        f"WHERE symbol IN ({marks}) AND trade_date <= ? "
        "ORDER BY trade_date, symbol"
    )
    action_sql = (
        "SELECT ex_date, action_type, ratio_numerator, ratio_denominator "
        "FROM corporate_actions_log "
        f"WHERE symbol IN ({marks}) AND ex_date <= ? "
        "AND action_type IN ('SPLIT', 'BONUS') ORDER BY ex_date"
    )
    values = (*names, as_of)
    snapshot = _snapshot(db_path, as_of)
    if snapshot is None:
        with closing(_connect(db_path)) as conn:
            rows = conn.execute(bar_sql, values).fetchall()
            actions = conn.execute(action_sql, values).fetchall()
        dated = ((row[0], row[6]) for row in rows)
    else:
        # Only the bars asked for: the older ones do not change their factors.
        rows = snapshot.rows(names, "" if start is None else _day(start), as_of)
        actions = snapshot.query_actions(action_sql, values)
        dated = snapshot.dated_symbols(names, as_of) if snapshot.may_repeat(names) else ()

    if overlap == "newest":
        rows = _newest_only(rows, names)
    else:
        duplicates = _duplicates(names, dated)
        if duplicates:
            raise DuplicateBarsError(duplicates)

    # Walk back from the newest bar, taking in each action once its ex-date is
    # later than the bar.
    pending = [(action[0], _factor(names[-1], *action)) for action in actions]
    factor = 1.0
    result = []
    cut = _gap_end(db_path, names, as_of, snapshot, max_gap, index_symbol)
    if cut is not None:
        rows = [row for row in rows if row[0] >= cut]
    for trade_date, open_, high, low, close, volume, traded_as in reversed(rows):
        while pending and pending[-1][0] > trade_date:
            factor *= pending.pop()[1]
        result.append(
            Bar(
                names[-1],
                trade_date,
                open_ * factor,
                high * factor,
                low * factor,
                close * factor,
                close,
                volume,
                traded_as,
            )
        )
    result.reverse()
    if start is not None:
        first = _day(start)
        result = [bar for bar in result if bar.trade_date >= first]
    return result


def corporate_actions(db_path, ref_dir, symbol, after, as_of, include_dividends=False):
    """The actions of a stock with an ex-date after `after` and up to as_of.

    Oldest first, from all its names. A split or bonus carries the price factor
    used to adjust the bars; any other action has the factor None. Dividends are
    left out unless include_dividends is True; then they are returned too, with
    the factor None.
    """
    names = _chain(ref_dir, symbol)
    skip = "" if include_dividends else "AND action_type NOT LIKE '%DIVIDEND%' "
    sql = (
        "SELECT ex_date, action_type, ratio_numerator, ratio_denominator "
        "FROM corporate_actions_log "
        f"WHERE symbol IN ({_marks(names)}) AND ex_date > ? AND ex_date <= ? "
        f"{skip}ORDER BY ex_date, action_type"
    )
    after, as_of = _day(after), _day(as_of)
    values = (*names, after, as_of)
    snapshot = _snapshot(db_path, as_of)
    if snapshot is None:
        rows = _query(db_path, sql, values)
    else:
        rows = snapshot.query_actions(sql, values)
    result = []
    for ex_date, action_type, numerator, denominator in rows:
        factor = None
        if action_type in ("SPLIT", "BONUS"):
            factor = _factor(names[-1], ex_date, action_type, numerator, denominator)
        result.append(Action(ex_date, action_type, factor))
    return result


def first_bar_date(db_path, ref_dir, symbol, as_of, max_gap=0, index_symbol=None):
    """The date of the stock's first bar, or None if it has none yet.

    With the gap rule (max_gap, see bars) it is the first bar after the last gap.
    """
    names = _chain(ref_dir, symbol)
    as_of = _day(as_of)
    snapshot = _snapshot(db_path, as_of)
    cut = _gap_end(db_path, names, as_of, snapshot, max_gap, index_symbol)
    if cut is not None:
        return cut
    if snapshot is not None:
        return snapshot.first_date(names, as_of)
    rows = _query(
        db_path,
        "SELECT MIN(trade_date) FROM market_data_lake "
        f"WHERE symbol IN ({_marks(names)}) AND trade_date <= ?",
        (*names, as_of),
    )
    return rows[0][0]


def traded_in_series(db_path, ref_dir, symbol, trade_date, as_of, series):
    """Whether the stock traded in one of the series on trade_date.

    Series not listed (such as BL, the block-deal window) do not count. The non-EQ table may use a
    stock's older names, so those the lake records in source_symbol are looked
    up along with the rename chain.
    Old names are fixed identity: they are looked up regardless of as_of.
    """
    trade_date, as_of = _day(trade_date), _day(as_of)
    snapshot = _snapshot(db_path, as_of)
    if trade_date > as_of:
        return False
    names = _chain(ref_dir, symbol)
    series = tuple(series)
    if snapshot is not None and snapshot.series == series:
        names = (*names, *snapshot.source_symbols(names))
        return snapshot.traded_in_series(names, trade_date)
    with closing(_connect(db_path)) as conn:
        recorded = conn.execute(
            "SELECT DISTINCT source_symbol FROM market_data_lake "
            f"WHERE symbol IN ({_marks(names)}) "
            "AND source_symbol IS NOT NULL AND source_symbol <> symbol",
            names,
        ).fetchall()
        names = tuple(dict.fromkeys((*names, *(row[0] for row in recorded))))
        found = conn.execute(
            "SELECT 1 FROM market_data_non_eq "
            f"WHERE symbol IN ({_marks(names)}) AND trade_date = ? "
            f"AND series IN ({_marks(series)}) LIMIT 1",
            (*names, trade_date, *series),
        ).fetchone()
    return found is not None


def rename_duplicates(db_path, ref_dir, as_of, overlap="refuse"):
    """Every date on which two linked symbols both have a bar; none when the
    market's rename_overlap is "newest" (the newest name's bar is used then)."""
    as_of = _day(as_of)
    found = []
    if overlap == "newest":
        return found
    snapshot = _snapshot(db_path, as_of)
    if snapshot is not None:
        for names in rename_chains(ref_dir).values():
            found.extend(_duplicates(names, snapshot.dated_symbols(names, as_of)))
        return found
    with closing(_connect(db_path)) as conn:
        for names in rename_chains(ref_dir).values():
            rows = conn.execute(
                "SELECT trade_date, symbol FROM market_data_lake "
                f"WHERE symbol IN ({_marks(names)}) AND trade_date <= ? "
                "ORDER BY trade_date, symbol",
                (*names, as_of),
            )
            found.extend(_duplicates(names, rows))
    return found


def rename_chains(ref_dir):
    """The rename chains as {newest name: (oldest name, ..., newest name)}.

    Where two old names lead to the same new one, both are in its chain.
    """
    successor = {}
    for row in _reference(ref_dir, "symbol_links.csv", "old_symbol", "new_symbol"):
        old, new = row
        if successor.setdefault(old, new) != new:
            raise ValueError(f"{old} is renamed to both {successor[old]} and {new}")
    paths = {}
    for old in successor:
        path = [old]
        while path[-1] in successor:
            following = successor[path[-1]]
            if following in path:
                raise ValueError(f"rename loop through {following}")
            path.append(following)
        paths[old] = path
    chains = {}
    # Longest path first, so the names stay in order from oldest to newest.
    for path in sorted(paths.values(), key=len, reverse=True):
        members = chains.setdefault(path[-1], [path[-1]])
        position = len(members) - 1
        for name in reversed(path[:-1]):
            if name in members:
                position = members.index(name)
            else:
                members.insert(position, name)
    return {newest: tuple(members) for newest, members in chains.items()}


def newest_name(ref_dir, symbol):
    """The newest name of the stock, so that all its names count as one."""
    return _chain(ref_dir, symbol)[-1]


def fund_list(ref_dir):
    """The symbols on the fund list."""
    return frozenset(row[0] for row in _reference(ref_dir, "funds.csv", "symbol"))


def is_fund(ref_dir, symbol):
    """Whether the stock is on the fund list under any of its names."""
    return not fund_list(ref_dir).isdisjoint(_chain(ref_dir, symbol))


def sector(ref_dir, symbol):
    """The stock's sector, or UNMAPPED:<newest name> if it has no sector row.

    The row for the newest name wins, then the older names, newest first.
    """
    names = _chain(ref_dir, symbol)
    mapped = dict(_reference(ref_dir, "sectors.csv", "symbol", "sector"))
    for name in reversed(names):
        if name in mapped:
            return mapped[name]
    return f"UNMAPPED:{names[-1]}"


def _gap_end(db_path, names, as_of, snapshot, max_gap, index_symbol):
    """The date of the first bar after the last gap up to as_of, or None.

    A gap is two bars of the stock (under any of its names) with more than
    max_gap sessions of the index between them. None when the rule is off
    (max_gap 0) or the stock has no gap.
    """
    if not max_gap:
        return None
    index_symbol = _index(index_symbol)
    if snapshot is not None:
        return snapshot.gap_end(names, as_of, index_symbol, max_gap)
    marks = _marks(names)
    with closing(_connect(db_path)) as conn:
        found = conn.execute(
            "SELECT trade_date, before FROM ("
            "SELECT trade_date, LAG(trade_date) OVER (ORDER BY trade_date) AS before "
            "FROM (SELECT DISTINCT trade_date FROM market_data_lake "
            f"WHERE symbol IN ({marks}) AND trade_date <= ?)) "
            "WHERE before IS NOT NULL AND julianday(trade_date) - julianday(before) > ? "
            "ORDER BY trade_date",
            (*names, as_of, max_gap),
        ).fetchall()
        cut = None
        for trade_date, before in found:
            between = conn.execute(
                "SELECT COUNT(*) FROM market_data_lake "
                "WHERE symbol = ? AND trade_date > ? AND trade_date < ?",
                (index_symbol, before, trade_date),
            ).fetchone()[0]
            if between > max_gap:
                cut = trade_date
    return cut


def _day(value):
    """The value as ISO date text; anything else is an error."""
    return date.fromisoformat(str(value)).isoformat()


def _key(db_path):
    return str(Path(db_path).resolve())


def _snapshot(db_path, as_of):
    """The in-memory copy of the database, or None if it is not loaded.

    A copy that does not reach as_of is an error.
    """
    if not _loaded:
        return None
    snapshot = _loaded.get(_key(db_path))
    if snapshot is not None:
        snapshot.check(as_of)
    return snapshot


def _connect(db_path):
    return sqlite3.connect(f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True)


def _query(db_path, sql, values):
    with closing(_connect(db_path)) as conn:
        return conn.execute(sql, values).fetchall()


def _marks(values):
    return ", ".join("?" * len(values))


def _reference(ref_dir, filename, *columns):
    """The named columns of a reference list, from the cache while it is current.

    The file is parsed again when its size or modified time changes.
    """
    path = Path(ref_dir).resolve() / filename
    status = path.stat()
    stamp = (status.st_size, status.st_mtime_ns)
    cached = _reference_cache.get((path, columns))
    if cached is None or cached[0] != stamp:
        cached = (stamp, _parse(path, columns))
        _reference_cache[path, columns] = cached
    return cached[1]


def _parse(path, columns):
    """The named columns of a CSV file, upper case, blank rows skipped."""
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = set(columns) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name} lacks columns {sorted(missing)}")
        rows = []
        for line in reader:
            row = tuple((line[column] or "").strip().upper() for column in columns)
            if not any(row):
                continue
            if not all(row):
                raise ValueError(f"{path.name} line {reader.line_num} is incomplete")
            rows.append(row)
    return tuple(rows)


def _chain_index(chains):
    return {name: members for members in chains.values() for name in members}


def _chain(ref_dir, symbol):
    name = symbol.strip().upper()
    return _chain_index(rename_chains(ref_dir)).get(name, (name,))


def _newest_only(rows, names):
    """The bars (rows ordered by date, then symbol; the symbol is the last field)
    with, on a date where several names have one, only the newest name's."""
    if len(names) < 2:
        return rows
    rank = {name: place for place, name in enumerate(names)}
    kept = {}
    for row in rows:
        old = kept.get(row[0])
        if old is None or rank[row[6]] > rank[old[6]]:
            kept[row[0]] = row
    return [kept[day] for day in sorted(kept)]


def _duplicates(names, dated_symbols):
    """Duplicates among (trade_date, symbol) pairs ordered by date."""
    by_date = {}
    for trade_date, name in dated_symbols:
        by_date.setdefault(trade_date, []).append(name)
    return [
        Duplicate(tuple(sorted(found, key=names.index)), trade_date)
        for trade_date, found in by_date.items()
        if len(found) > 1
    ]


def _factor(symbol, ex_date, action_type, numerator, denominator):
    if not (numerator and denominator and numerator > 0 and denominator > 0):
        raise ValueError(
            f"{symbol} {action_type} on {ex_date}: "
            f"unusable ratio {numerator}/{denominator}"
        )
    if action_type == "SPLIT":
        return numerator / denominator
    return denominator / (denominator + numerator)
