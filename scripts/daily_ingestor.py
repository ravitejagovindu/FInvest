"""Daily ingestor: loads the files of each due trading day of a market into its market.db.

python -m scripts.daily_ingestor --data-dir <live folder> [--market <name>]
    [--config <file>] [--date YYYY-MM-DD]

The market (default: the home market) is asked for its clock, its feeds and its folder
(<live folder>/<market folder>/market.db). The only writer of the market
database. Each day it loads is one job_runs row (carrying the market),
which it closes itself: SUCCESS when the day is loaded, FAILED when it fails. Exit codes: 0 done or
nothing due, 1 a day failed after its retries, 2 cannot start (bad arguments,
data or config), 6 every due day was a holiday (HOLIDAY rows), 7 a run is already in progress.

Every run that starts (not one that exits 7 or 2) then fetches the corporate
actions of the 7 calendar days up to and including the seal date, whether or
not it loaded a day. Their result line goes on the row of the last day loaded
in the run, or only to the log. A failure there never changes the exit code.
"""

import argparse
import csv
import sqlite3
import sys
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from core.config import loader
from core.markets import api as markets
from core.markets import feeds_contract
from core.data.accounts import store

from scripts import date_validator

# The corporate actions window: this many calendar days up to the seal date.
_ACTION_WINDOW_DAYS = 7


def now(the_market):
    """The market's time now, without microseconds or zone."""
    return the_market.clock.now().replace(microsecond=0, tzinfo=None)


def log(text):
    print(text, flush=True)


# ------------------------------------------------------------ write and seal


def _now_text(the_market):
    return now(the_market).isoformat(timespec="seconds")


def write_day(conn, day, parts, the_market):
    """Write one day in one transaction, check it, move the seal, commit.

    parts is the feed's DayParts (core/markets/feeds_contract.py). On any
    failure nothing is written and DayError is raised. Returns the notes for the
    job_runs message.
    """
    stamp = now(the_market)
    feeds = the_market.feeds
    loaded_at = stamp.strftime("%Y-%m-%d %H:%M:%S")
    try:
        conn.execute("BEGIN IMMEDIATE")
    except sqlite3.Error as exc:
        raise feeds.DayError("INGEST_FAILED", f"cannot write the market database: {exc}") from None
    try:
        sealed = conn.execute(
            "SELECT sealed_through FROM _guard_seal WHERE tbl = 'market_data_lake'"
        ).fetchone()
        if sealed is None:
            raise feeds.DayError("INGEST_FAILED", "market_data_lake has no seal row")
        if day <= sealed[0]:
            raise feeds.DayError("INGEST_FAILED", f"{day} is at or before the seal {sealed[0]}")
        conn.executemany(
            "INSERT INTO market_data_lake (symbol, trade_date, open_raw, high_raw, "
            "low_raw, close_raw, volume_raw, exchange, source, loaded_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (r["symbol"], day, r["open"], r["high"], r["low"], r["close"],
                 r["volume"], feeds.EXCHANGE, feeds.PRICE_SOURCE, loaded_at)
                for r in parts.tradable
            ],
        )
        conn.executemany(
            "INSERT INTO market_data_lake (symbol, trade_date, open_raw, high_raw, "
            "low_raw, close_raw, volume_raw, exchange, source, loaded_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (r["symbol"], day, r["open"], r["high"], r["low"], r["close"],
                 r.get("volume") or 0, feeds.EXCHANGE, parts.index_source, loaded_at)
                for r in parts.indexes
            ],
        )
        conn.executemany(
            "INSERT INTO market_data_non_eq (symbol, trade_date, series, isin, open_raw, "
            "high_raw, low_raw, close_raw, prev_close, volume_raw, trades, traded_value, "
            "source_file) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (r["symbol"], day, r["label"], r.get("isin"), r["open"], r["high"],
                 r["low"], r["close"], r.get("prev_close"), r["volume"], r.get("trades"),
                 r.get("traded_value"), parts.source)
                for r in parts.restricted
            ],
        )
        notes = _check_day(conn, day, parts, the_market)
        conn.execute(
            "UPDATE _guard_seal SET sealed_through = ?, sealed_at = ? "
            "WHERE tbl IN ('market_data_lake', 'market_data_non_eq')",
            (day, stamp.isoformat(timespec="seconds")),
        )
        conn.execute("COMMIT")
        return notes
    except sqlite3.Error as exc:
        _rollback(conn)
        raise feeds.DayError("INGEST_FAILED", f"database error: {exc}") from None
    except BaseException:
        _rollback(conn)
        raise


def _rollback(conn):
    if conn.in_transaction:
        conn.execute("ROLLBACK")


def load_one_day(conn, fetcher, day, the_market):
    """Download one day through the market's feed and write it (write_day).

    Returns (parts, notes). Raises the feed's DayError.
    """
    parts = the_market.feeds.download_day(fetcher, day)
    reason = feeds_contract.refusal(parts)
    if reason is not None:
        raise the_market.feeds.DayError("INGEST_FAILED", f"the feed gave a bad day: {reason}")
    return parts, write_day(conn, day, parts, the_market)


def _check_day(conn, day, parts, the_market):
    """The checks on the rows just written: the general ones here, then the
    market's own (its feed's checks). Returns the non-blocking notes."""
    feeds = the_market.feeds
    names = tuple(row["symbol"] for row in parts.indexes)
    marks = ",".join("?" for _ in names)

    def one(sql, *args):
        return conn.execute(sql, args).fetchone()[0]

    failures = []
    stored = one(
        "SELECT COUNT(*) FROM market_data_lake WHERE trade_date = ? "
        f"AND symbol NOT IN ({marks})",
        day,
        *names,
    )
    if stored != len(parts.tradable):
        failures.append(f"tradable rows {stored}, file {len(parts.tradable)}")
    if stored == 0:
        failures.append("no tradable rows")
    wanted = {}
    for row in parts.restricted:
        wanted[row["label"]] = wanted.get(row["label"], 0) + 1
    found = dict(
        conn.execute(
            "SELECT series, COUNT(*) FROM market_data_non_eq WHERE trade_date = ? "
            "GROUP BY series",
            (day,),
        ).fetchall()
    )
    for label in sorted(set(wanted) | set(found)):
        if found.get(label, 0) != wanted.get(label, 0):
            failures.append(f"{label} rows {found.get(label, 0)}, file {wanted.get(label, 0)}")
    total = one("SELECT COUNT(*) FROM market_data_non_eq WHERE trade_date = ?", day)
    if total != len(parts.restricted):
        failures.append(f"restricted rows {total}, file {len(parts.restricted)}")
    for symbol in names:
        close = conn.execute(
            "SELECT close_raw FROM market_data_lake WHERE symbol = ? AND trade_date = ?",
            (symbol, day),
        ).fetchone()
        if close is None or not close[0] > 0:
            failures.append(f"{symbol} has no positive close")
    for table in ("market_data_lake", "market_data_non_eq"):
        bad = one(
            f"SELECT COUNT(*) FROM {table} WHERE trade_date = ? AND NOT "
            "(open_raw > 0 AND high_raw > 0 AND low_raw > 0 AND close_raw > 0)",
            day,
        )
        if bad:
            failures.append(f"{bad} rows in {table} without positive prices")
    previous = one(
        f"SELECT COUNT(*) FROM market_data_lake WHERE symbol NOT IN ({marks}) "
        "AND trade_date = (SELECT MAX(trade_date) FROM market_data_lake "
        "WHERE trade_date < ?)",
        *names,
        day,
    )
    problems, notes = feeds.checks(parts, {"tradable": previous or None})
    failures.extend(problems)
    if failures:
        raise feeds.DayError("CHECK_FAILED", "; ".join(failures))
    return list(notes)


# ------------------------------------------------------- corporate actions

# A split found in the bars is the same as a stored one when a stored split of the
# stock (under any of its names) is within this many days and a price factor within
# this share of it.
_SAME_SPLIT_DAYS = 5
_SAME_SPLIT_FACTOR = 0.03


def _names_of(ref_dir, symbol):
    """The symbol and every name linked to it in the market's symbol_links.csv."""
    names = {symbol}
    path = Path(ref_dir) / _LINKS_FILE if ref_dir is not None else None
    if path is None or not path.is_file():
        return names
    with open(path, newline="", encoding="utf-8-sig") as file:
        pairs = [
            ((row.get("old_symbol") or "").strip().upper(), (row.get("new_symbol") or "").strip().upper())
            for row in csv.DictReader(file)
        ]
    grown = True
    while grown:
        grown = False
        for old, new in pairs:
            if (old in names) != (new in names):
                names.update((old, new))
                grown = True
    return names


def _same_split_stored(conn, names, ex_date, factor):
    """Whether a split like this one is stored already: one of a name of the stock,
    within a few days of ex_date and of about the same price factor."""
    near = f"{_SAME_SPLIT_DAYS} days"
    names = sorted(names)
    rows = conn.execute(
        "SELECT ratio_numerator, ratio_denominator FROM corporate_actions_log "
        "WHERE action_type = 'SPLIT' AND ex_date BETWEEN date(?, ?) AND date(?, ?) "
        "AND ratio_numerator > 0 AND ratio_denominator > 0 "
        f"AND symbol IN ({', '.join('?' * len(names))})",
        (ex_date, "-" + near, ex_date, "+" + near, *names),
    ).fetchall()
    return any(abs(num / den / factor - 1) <= _SAME_SPLIT_FACTOR for num, den in rows)


def load_actions(conn, wanted, the_market, ref_dir=None):
    """Insert the actions the feed returned that are not stored yet.

    wanted is the feed's list of action rows (symbol, ex_date, action_type,
    numerator, denominator, note; optionally evidence_tier and evidence). A row with
    an evidence_tier is left out when the same split is stored already (see
    _same_split_stored; ref_dir is the market's reference folder, for the
    stock's older names). Returns (new, differing): the rows inserted, and the stored actions whose
    ratios or note differ from the list (left unchanged).
    """
    new = differing = 0
    stamp = _now_text(the_market)
    conn.execute("BEGIN IMMEDIATE")
    try:
        for action in wanted:
            symbol, ex_date, kind = action["symbol"], action["ex_date"], action["action_type"]
            numerator, denominator, note = (
                action["numerator"], action["denominator"], action["note"]
            )
            stored = conn.execute(
                "SELECT ratio_numerator, ratio_denominator, notes FROM corporate_actions_log "
                "WHERE symbol = ? AND ex_date = ? AND action_type = ?",
                (symbol, ex_date, kind),
            ).fetchone()
            if stored is not None:
                if tuple(stored) != (numerator, denominator, note):
                    differing += 1
                continue
            tier = action.get("evidence_tier")
            if tier and _same_split_stored(
                conn, _names_of(ref_dir, symbol), ex_date, numerator / denominator
            ):
                continue
            conn.execute(
                "INSERT INTO corporate_actions_log (symbol, ex_date, action_type, "
                "ratio_numerator, ratio_denominator, notes, source, loaded_at, "
                "evidence_tier, evidence) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (symbol, ex_date, kind, numerator, denominator, note,
                 the_market.feeds.ACTIONS_SOURCE, stamp, tier, action.get("evidence")),
            )
            new += 1
        conn.execute("COMMIT")
    except BaseException:
        _rollback(conn)
        raise
    return new, differing


# ----------------------------------------------------------- symbol links

_LINKS_FILE = "symbol_links.csv"


def _overlap(conn, old, new):
    """Whether the two names have a bar on the same date."""
    return conn.execute(
        "SELECT 1 FROM market_data_lake a JOIN market_data_lake b "
        "ON b.trade_date = a.trade_date WHERE a.symbol = ? AND b.symbol = ? LIMIT 1",
        (old, new),
    ).fetchone() is not None


def drop_overlapping_links(ref_dir, conn):
    """Remove from the market's symbol_links.csv every link whose two names have a
    bar on the same date (the old ticker is another stock; the newest name holds
    the history). Other lines stay as they are. Returns the removed (old, new) pairs."""
    path = Path(ref_dir) / _LINKS_FILE
    if not path.is_file():
        return []
    with open(path, "rb") as file:
        text = file.read().decode("utf-8")
    lines = text.splitlines(keepends=True)
    kept, removed = [], []
    for number, line in enumerate(lines):
        fields = [part.strip().upper() for part in line.split(",")]
        if number and len(fields) >= 2 and fields[0] and fields[1] and _overlap(conn, fields[0], fields[1]):
            removed.append((fields[0], fields[1]))
        else:
            kept.append(line)
    if removed:
        with open(path, "wb") as file:
            file.write("".join(kept).encode("utf-8"))
    return removed


def add_symbol_links(ref_dir, wanted, conn=None):
    """Add the feed's renames to the market's reference/symbol_links.csv.

    wanted is the feed's list of renames (old_symbol, new_symbol, date). A pair
    already in the file is not added again. A pair that cannot join the file's
    chains is skipped with a note, never an error: its old name already leads to
    another name, its new name was renamed on before (a re-used symbol, so another
    company), or it would close a loop. With conn (the market database), a pair
    whose two names already have a bar on the same date is skipped with a note
    too: the old ticker is another stock. Pairs are taken in date order. Returns
    (the number added, the notes).
    """
    path = Path(ref_dir) / _LINKS_FILE
    if not path.is_file():
        path.write_text("old_symbol,new_symbol\n", encoding="utf-8")
    with open(path, newline="", encoding="utf-8-sig") as file:
        successor = {}
        for row in csv.DictReader(file):
            old, new = (row.get("old_symbol") or "").strip().upper(), (row.get("new_symbol") or "").strip().upper()
            if old and new:
                successor.setdefault(old, new)
    added, notes = [], []
    for link in sorted(wanted, key=lambda r: (r["date"], r["old_symbol"], r["new_symbol"])):
        old, new = link["old_symbol"].strip().upper(), link["new_symbol"].strip().upper()
        if not old or not new or old == new or successor.get(old) == new:
            continue
        if conn is not None and _overlap(conn, old, new):
            notes.append(f"rename {old} to {new} ({link['date']}) skipped: both names have a bar on the same date ({old} is another stock)")
            continue
        if old in successor:
            notes.append(f"rename {old} to {new} ({link['date']}) skipped: {old} already leads to {successor[old]}")
            continue
        if new in successor:
            notes.append(f"rename {old} to {new} ({link['date']}) skipped: {new} was renamed on to {successor[new]} (a symbol re-used by another company)")
            continue
        end = new
        while end in successor and end != old:
            end = successor[end]
        if end == old:
            notes.append(f"rename {old} to {new} ({link['date']}) skipped: it would close a loop")
            continue
        successor[old] = new
        added.append((old, new))
    if added:
        with open(path, "rb") as file:
            text = file.read()
        lead = b"" if not text or text.endswith(b"\n") else b"\r\n" if b"\r\n" in text else b"\n"
        with open(path, "ab") as file:
            file.write(lead + "".join(f"{o},{n}\r\n" if b"\r\n" in text else f"{o},{n}\n" for o, n in added).encode("utf-8"))
    return len(added), notes


# --------------------------------------------------------------------- main


def the_market_schedule(name):
    """The market's today_from (HH:MM), as the ingestor's setting of that name."""
    return {"today_from": markets.today_from(markets.market(name))}


def due_dates(sealed, today, clock, today_from):
    """Mondays to Fridays after the seal up to today (today only from today_from).

    clock and today_from are HH:MM texts.
    """
    last = date.fromisoformat(today)
    if clock < today_from:
        last -= timedelta(days=1)
    day = date.fromisoformat(sealed) + timedelta(days=1)
    found = []
    while day <= last:
        if day.weekday() < 5:
            found.append(day.isoformat())
        day += timedelta(days=1)
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.daily_ingestor")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--market", default=markets.HOME)
    parser.add_argument("--config")
    parser.add_argument("--date")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")
    try:
        full = loader.load(config_path)
        cfg = {**full["ingestor"], **the_market_schedule(args.market)}
        the_market = markets.market(args.market)
        costs = dict(the_market.settings["costs"])  # only used to upgrade the accounts layout
        requested = None
        if args.date is not None:
            requested = date.fromisoformat(args.date).isoformat()
    except (loader.ConfigError, ValueError) as exc:
        log(f"cannot start: {exc}")
        return 2
    market_path = data_dir / the_market.folder / "market.db"
    if not market_path.is_file():
        log(f"cannot start: there is no market database at {market_path}")
        return 2

    with closing(
        store.open_store(data_dir / "accounts.db", layout=store.LAYOUT_MARKETS, costs=costs)
    ) as accounts:
        busy = store.job_runs(accounts, status="IN_PROGRESS", market=the_market.name)
        if busy:
            log(f"already a run in progress for day {busy[0].run_date}")
            return 7
        market = sqlite3.connect(str(market_path), isolation_level=None, timeout=60)
        with closing(market):
            return _run(accounts, market, cfg, requested, the_market, market_path.parent / "reference")


def _seal(market):
    """The market_data_lake seal date, or None when there is no seal row."""
    row = market.execute(
        "SELECT sealed_through FROM _guard_seal WHERE tbl = 'market_data_lake'"
    ).fetchone()
    return None if row is None else row[0]


def _run(accounts, market, cfg, requested, the_market, ref_dir):
    try:
        sealed = _seal(market)
    except sqlite3.Error as exc:
        log(f"cannot start: the market database cannot be read: {exc}")
        return 2
    if sealed is None:
        log("cannot start: market_data_lake has no seal row")
        return 2
    if requested is not None and requested <= sealed:
        log(f"cannot load {requested}: the seal is at {sealed}")
        return 2

    cleaned = _cleaned_line(market, the_market, ref_dir)
    fetcher = the_market.feeds.Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
    loaded = []  # [date, job_runs row id, message] of each day loaded
    code = _load_days(accounts, market, cfg, requested, sealed, fetcher, loaded, the_market)
    _corporate_actions(accounts, market, fetcher, loaded, the_market, ref_dir, cleaned)
    return code


def _load_days(accounts, market, cfg, requested, sealed, fetcher, loaded, the_market):
    """Load each due day (or the requested one); returns the exit code.

    Appends [date, job_runs row id, message] to loaded for each day loaded.
    """
    if requested is not None:
        dates = [requested]
    else:
        stamp = now(the_market)
        dates = due_dates(
            sealed, stamp.date().isoformat(), stamp.strftime("%H:%M"), cfg["today_from"]
        )
    if not dates:
        log(f"nothing due (sealed through {sealed})")
        return 0

    holidays = 0
    for day in dates:
        if requested is None:  # --date ignores the calendar tables
            if store.job_runs(
                accounts, status="HOLIDAY", run_date=day, market=the_market.name
            ):
                holidays += 1
                continue
            name = date_validator.holiday(market, day)
            if name is not None:
                stamp = _now_text(the_market)
                store.save_job_run(
                    accounts,
                    {"market": the_market.name, "run_date": day, "started": stamp,
                     "finished": stamp, "status": "HOLIDAY", "retries": 0,
                     "message": name},
                )
                log(f"{day}: holiday ({name})")
                holidays += 1
                continue
        row_id = store.save_job_run(
            accounts,
            {"market": the_market.name, "run_date": day, "started": _now_text(the_market),
             "status": "IN_PROGRESS", "retries": 0},
        )
        failure = None
        for attempt in range(cfg["max_retries"] + 1):
            if attempt:
                log(f"{day}: retry {attempt} of {cfg['max_retries']} after: {failure}")
                time.sleep(cfg["retry_wait_minutes"] * 60)
                store.update_job_run(accounts, row_id, retries=attempt)
            try:
                parts, notes = load_one_day(market, fetcher, day, the_market)
                failure = None
                break
            except the_market.feeds.DayError as exc:
                failure = exc
                if getattr(exc, "final", False):
                    log(f"{day}: not retried now: {exc}")
                    break
            except Exception as exc:  # anything unexpected fails the day, not the pass
                failure = the_market.feeds.DayError(
                    "INGEST_FAILED", f"{type(exc).__name__}: {exc}"
                )
        if failure is not None:
            store.update_job_run(
                accounts,
                row_id,
                status="FAILED",
                finished=_now_text(the_market),
                outcome=failure.cause,
                message=str(failure),
            )
            log(f"{day}: FAILED ({failure.cause}): {failure}")
            return 1
        message = (
            f"loaded {len(parts.tradable)} tradable and {len(parts.restricted)} restricted rows "
            f"from {parts.source}"
        )
        if notes:
            message += "; " + "; ".join(notes)
        store.update_job_run(
            accounts, row_id, status="SUCCESS", finished=_now_text(the_market), message=message
        )
        loaded.append([day, row_id, message])
        log(f"{day}: {message}")

    if not loaded:
        return 6 if holidays == len(dates) else 0
    return 0


def _links_line(ref_dir, fetcher, first, last, the_market, market):
    """Add the span's renames to the market's symbol_links.csv; the text for the
    run's line (empty when the feed has none). A failure is only that text."""
    try:
        wanted = the_market.feeds.symbol_links(fetcher, first, last)
        if not wanted:
            return ""
        added, notes = add_symbol_links(ref_dir, wanted, market)
        return f"; symbol links: {added} new" + "".join(f"; {note}" for note in notes)
    except Exception as exc:
        return f"; symbol links unavailable: {exc}"


def _cleaned_line(market, the_market, ref_dir):
    """When the market's settings say so, remove the overlapping rename links; the
    text for the run's line (empty when none were removed). A failure is only that text."""
    if not the_market.settings["data"]["drop_overlapping_links"]:
        return ""
    try:
        removed = drop_overlapping_links(ref_dir, market)
    except Exception as exc:
        return f"; overlapping symbol links could not be removed: {exc}"
    if not removed:
        return ""
    return f"; {len(removed)} overlapping symbol links removed: " + ", ".join(f"{o} to {n}" for o, n in removed)


def _corporate_actions(accounts, market, fetcher, loaded, the_market, ref_dir, cleaned=""):
    """Load the corporate actions of the 7 days up to the seal, once per run.

    The result line goes on the row of the last day loaded, or only to the log
    when no day was loaded. A failure is only that line.
    """
    try:
        last = _seal(market)
        if last is None:
            raise ValueError("market_data_lake has no seal row")
        first = (
            date.fromisoformat(last) - timedelta(days=_ACTION_WINDOW_DAYS - 1)
        ).isoformat()
        new, differing = load_actions(
            market, the_market.feeds.corporate_actions(fetcher, first, last), the_market, ref_dir
        )
        line = f"corporate actions {first} to {last}: {new} new"
        if differing:
            line += f", {differing} already stored with other values (unchanged)"
        line += _links_line(ref_dir, fetcher, first, last, the_market, market)
    except Exception as exc:  # the loaded days stay loaded whatever happens here
        line = f"corporate actions unavailable: {exc}"
    line += cleaned
    if not loaded:
        log(line)
        return
    loaded[-1][2] += "; " + line
    try:
        store.update_job_run(accounts, loaded[-1][1], message=loaded[-1][2])
    except Exception as exc:  # the exit code stays as it is
        log(f"{loaded[-1][0]}: the corporate actions line could not be saved: {exc}")
    log(f"{loaded[-1][0]}: {line}")


if __name__ == "__main__":
    sys.exit(main())
