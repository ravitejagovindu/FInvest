"""Daily ingestor: loads the NSE files of each due trading day into market.db.

python -m scripts.daily_ingestor --data-dir <live folder> [--config <file>]
    [--date YYYY-MM-DD]

The only writer of the market database. Each day it loads is one job_runs row,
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
import http.cookiejar
import io
import json
import math
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import zipfile
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.config import loader
from core.markets import api as markets
from core.data.accounts import store

from scripts import date_validator

INDIA = timezone(timedelta(hours=5, minutes=30))

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_REFERER = "https://www.nseindia.com/all-reports"
_UDIFF_FROM = "2024-07-01"
# Waits between the attempts at one address, in seconds.
_BACKOFF = (2, 4, 8)
_ACTION_WAITS = (2, 4, 6, 8)
# The corporate actions window: this many calendar days up to the seal date.
_ACTION_WINDOW_DAYS = 7

_INDEX_URL = "https://archives.nseindia.com/content/indices/ind_close_all_{dmy}.csv"
_INDEX_NAMES = {"nifty 50": "NIFTY50_INDEX", "india vix": "INDIA_VIX"}
_ACTIONS_URL = (
    "https://www.nseindia.com/api/corporates-corporateActions"
    "?index=equities&from_date={start}&to_date={end}"
)
_ACTIONS_SOURCE = "NSE corporates-corporateActions API (daily ingestor)"
_NON_EQ = ("BE", "BZ", "BL")
_DATE_FORMATS = ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d-%b-%y")

_FIELDS = {
    "symbol": ("SYMBOL", "TckrSymb"),
    "series": ("SERIES", "SctySrs"),
    "open": ("OPEN", "OPEN_PRICE", "OpnPric"),
    "high": ("HIGH", "HIGH_PRICE", "HghPric"),
    "low": ("LOW", "LOW_PRICE", "LwPric"),
    "close": ("CLOSE", "CLOSE_PRICE", "ClsPric"),
    "prev_close": ("PREVCLOSE", "PREV_CLOSE", "PrvsClsgPric"),
    "volume": ("TOTTRDQTY", "TTL_TRD_QNTY", "TtlTradgVol"),
    "trades": ("TOTALTRADES", "NO_OF_TRADES", "TtlNbOfTxsExctd"),
    "isin": ("ISIN",),
    "traded_value": ("TOTTRDVAL", "TtlTrfVal"),
    "lakhs": ("TURNOVER_LACS",),
    "date": ("TRADDT", "TIMESTAMP", "DATE1"),
}
_REQUIRED = ("symbol", "series", "open", "high", "low", "close", "volume", "date")


class DayError(Exception):
    """A day could not be loaded. cause is the job_runs outcome."""

    def __init__(self, cause, message):
        super().__init__(message)
        self.cause = cause


class ParseError(ValueError):
    """A file is refused."""


class WrongDate(ParseError):
    """A file holds another date than the one asked for."""


class NotFound(Exception):
    """The address answered 404."""


class FetchError(Exception):
    """The address could not be read after its attempts."""


def now():
    """The India time now, without microseconds or zone."""
    return datetime.now(INDIA).replace(microsecond=0, tzinfo=None)


def log(text):
    print(text, flush=True)


# ---------------------------------------------------------------- downloads


class Fetcher:
    """Downloads with a cookie jar, the browser headers and a pause between requests."""

    def __init__(self, pause_seconds, tries):
        self.pause = pause_seconds
        self.tries = tries
        self._last = None
        jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar)
        )

    def fetch(self, url, accept=None):
        """The bytes at url. NotFound on 404, FetchError after the attempts."""
        headers = {"User-Agent": _USER_AGENT, "Referer": _REFERER}
        if accept:
            headers["Accept"] = accept
        error = "no attempt"
        for attempt in range(self.tries):
            self._pause()
            request = urllib.request.Request(url, headers=headers)
            try:
                with self._opener.open(request, timeout=60) as reply:
                    return reply.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    raise NotFound(url) from None
                error = f"HTTP {exc.code}"
                if exc.code not in (403, 429) and exc.code < 500:
                    break
            except (urllib.error.URLError, OSError, ValueError) as exc:
                error = f"{type(exc).__name__}: {exc}"
            if attempt + 1 < self.tries:
                time.sleep(_BACKOFF[min(attempt, len(_BACKOFF) - 1)])
        raise FetchError(f"{url}: {error}")

    def _pause(self):
        if self._last is not None:
            wait = self.pause - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
        self._last = time.monotonic()


def price_urls(day):
    """The price file addresses for a date, in the order they are tried."""
    d = date.fromisoformat(day)
    month = d.strftime("%b").upper()
    udiff = (
        "https://nsearchives.nseindia.com/content/cm/"
        f"BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
    )
    full = (
        "https://nsearchives.nseindia.com/products/content/"
        f"sec_bhavdata_full_{d:%d%m%Y}.csv"
    )
    legacy = (
        "https://archives.nseindia.com/content/historical/EQUITIES/"
        f"{d:%Y}/{month}/cm{d:%d}{month}{d:%Y}bhav.csv.zip"
    )
    return [udiff, full, legacy] if day >= _UDIFF_FROM else [legacy, full, udiff]


def download_day(fetcher, day):
    """The parsed price file, the index rows and the index file address of a day.

    Raises DayError(FILE_NOT_PUBLISHED) when every address had no file for the
    date, DayError(INGEST_FAILED) on a network error or a refused file.
    """
    errors = []
    prices = None
    for url in price_urls(day):
        try:
            data = fetcher.fetch(url)
        except NotFound:
            continue
        except FetchError as exc:
            errors.append(str(exc))
            continue
        if len(data) <= 200:
            continue
        try:
            prices = parse_prices(data, url.rsplit("/", 1)[1], day)
        except WrongDate:
            continue
        except ParseError as exc:
            raise DayError("INGEST_FAILED", f"{url}: {exc}") from None
        break
    if prices is None:
        if errors:
            raise DayError("INGEST_FAILED", "download failed: " + "; ".join(errors))
        raise DayError("FILE_NOT_PUBLISHED", f"no price file for {day}")

    url = _INDEX_URL.format(dmy=f"{date.fromisoformat(day):%d%m%Y}")
    try:
        data = fetcher.fetch(url)
    except NotFound:
        raise DayError("FILE_NOT_PUBLISHED", f"no index file for {day}") from None
    except FetchError as exc:
        raise DayError("INGEST_FAILED", f"download failed: {exc}") from None
    try:
        indexes = parse_indexes(data, day)
    except WrongDate:
        raise DayError("FILE_NOT_PUBLISHED", f"the index file is not for {day}") from None
    except ParseError as exc:
        raise DayError("INGEST_FAILED", f"{url}: {exc}") from None
    return prices, indexes, url


# ------------------------------------------------------------------ parsing


def _read_csv(data, name):
    """The header and rows of a csv, or of the one csv in a zip, all stripped."""
    if name.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                members = [n for n in archive.namelist() if n.lower().endswith(".csv")]
                if len(members) != 1:
                    raise ParseError(f"the zip holds {len(members)} csv files, not one")
                data = archive.read(members[0])
        except zipfile.BadZipFile:
            raise ParseError("not a zip file") from None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))]
    rows = [row for row in rows if any(row)]
    if not rows:
        raise ParseError("the file is empty")
    return rows[0], rows[1:]


def _columns(header, wanted):
    """The index of each wanted field in the header (first name present wins), or None.

    Names are compared without regard to case: the UDIFF file writes TradDt where
    the design lists TRADDT.
    """
    names = {}
    for i, name in enumerate(header):
        if name:
            names.setdefault(name.casefold(), i)
    return {
        field: next((names[c.casefold()] for c in candidates if c.casefold() in names), None)
        for field, candidates in wanted.items()
    }


def _day_of(text):
    for form in _DATE_FORMATS:
        try:
            return datetime.strptime(text, form).date().isoformat()
        except ValueError:
            pass
    raise ParseError(f"unreadable date {text!r}")


def _number(text, label):
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        raise ParseError(f"{label} is not a number: {text!r}") from None
    if not math.isfinite(value):
        raise ParseError(f"{label} is not a number: {text!r}")
    return value


def _optional(text):
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _whole(text, label):
    value = _number(text, label)
    if value != int(value) or value < 0:
        raise ParseError(f"{label} is not a whole number: {text!r}")
    return int(value)


def parse_prices(data, name, day):
    """The price file as {"eq": [...], "non_eq": [...], "file": name}.

    Raises WrongDate if the dates inside are not exactly day, and ParseError for
    any other problem. Nothing is filled in.
    """
    header, rows = _read_csv(data, name)
    col = _columns(header, _FIELDS)
    missing = [f for f in _REQUIRED if col[f] is None]
    if missing:
        raise ParseError(f"missing columns: {', '.join(missing)}")
    needed = max(col[f] for f in _REQUIRED) + 1

    def cell(row, field):
        i = col[field]
        return row[i] if i is not None and i < len(row) else ""

    for number, row in enumerate(rows, start=2):
        if len(row) < needed:
            raise ParseError(f"row {number} is short")
    dates = {_day_of(cell(row, "date")) for row in rows}
    if dates != {day}:
        raise WrongDate(f"dates in the file: {sorted(dates)}, wanted {day}")

    eq, non_eq = {}, {}
    for number, row in enumerate(rows, start=2):
        series = cell(row, "series")
        if series != "EQ" and series not in _NON_EQ:
            continue
        symbol = cell(row, "symbol")
        if not symbol:
            raise ParseError(f"row {number} has no symbol")
        label = f"{symbol} {series}"
        item = {
            "symbol": symbol,
            "series": series,
            "open": _number(cell(row, "open"), f"{label} open"),
            "high": _number(cell(row, "high"), f"{label} high"),
            "low": _number(cell(row, "low"), f"{label} low"),
            "close": _number(cell(row, "close"), f"{label} close"),
            "volume": _whole(cell(row, "volume"), f"{label} volume"),
        }
        if series == "EQ":
            if symbol in eq:
                raise ParseError(f"EQ symbol {symbol} repeats")
            eq[symbol] = item
            continue
        if (symbol, series) in non_eq:
            raise ParseError(f"{symbol} {series} repeats")
        isin = cell(row, "isin")
        value = _optional(cell(row, "traded_value"))
        if value is None:
            lakhs = _optional(cell(row, "lakhs"))
            value = None if lakhs is None else lakhs * 100000
        trades = _optional(cell(row, "trades"))
        item.update(
            isin=isin if len(isin) == 12 else None,
            prev_close=_optional(cell(row, "prev_close")),
            trades=None if trades is None else int(trades),
            traded_value=value,
        )
        non_eq[(symbol, series)] = item
    if not eq:
        raise ParseError("the file has no EQ rows")

    # The same counts a second way: a plain count of the series column.
    plain = [cell(row, "series") for row in rows]
    counted = (plain.count("EQ"), sum(plain.count(s) for s in _NON_EQ))
    if counted != (len(eq), len(non_eq)):
        raise ParseError(
            f"parsed {len(eq)} EQ and {len(non_eq)} non-EQ rows, "
            f"the series column holds {counted[0]} and {counted[1]}"
        )
    return {"eq": list(eq.values()), "non_eq": list(non_eq.values()), "file": name}


def parse_indexes(data, day):
    """{symbol: (open, high, low, close)} for Nifty 50 and India VIX."""
    header, rows = _read_csv(data, "index.csv")
    col = _columns(
        header,
        {
            "name": ("Index Name",),
            "date": ("Index Date",),
            "open": ("Open Index Value",),
            "high": ("High Index Value",),
            "low": ("Low Index Value",),
            "close": ("Closing Index Value",),
        },
    )
    missing = [f for f, i in col.items() if i is None]
    if missing:
        raise ParseError(f"missing index columns: {', '.join(missing)}")
    needed = max(col.values()) + 1
    if any(len(row) < needed for row in rows):
        raise ParseError("a row of the index file is short")
    dates = {_day_of(row[col["date"]]) for row in rows}
    if dates != {day}:
        raise WrongDate(f"dates in the index file: {sorted(dates)}, wanted {day}")
    found = {}
    for row in rows:
        symbol = _INDEX_NAMES.get(row[col["name"]].casefold())
        if symbol is None:
            continue
        if symbol in found:
            raise ParseError(f"{row[col['name']]} repeats in the index file")
        found[symbol] = tuple(
            _number(row[col[f]], f"{symbol} {f}")
            for f in ("open", "high", "low", "close")
        )
    absent = sorted(set(_INDEX_NAMES.values()) - set(found))
    if absent:
        raise ParseError(f"the index file has no row for {', '.join(absent)}")
    return found


# ------------------------------------------------------------ write and seal


def _now_text():
    return now().isoformat(timespec="seconds")


def write_day(conn, day, prices, indexes, index_url):
    """Write one day in one transaction, check it, move the seal, commit.

    On any failure nothing is written and DayError is raised. Returns the notes
    for the job_runs message.
    """
    stamp = now()
    loaded_at = stamp.strftime("%Y-%m-%d %H:%M:%S")
    try:
        conn.execute("BEGIN IMMEDIATE")
    except sqlite3.Error as exc:
        raise DayError("INGEST_FAILED", f"cannot write the market database: {exc}") from None
    try:
        sealed = conn.execute(
            "SELECT sealed_through FROM _guard_seal WHERE tbl = 'market_data_lake'"
        ).fetchone()
        if sealed is None:
            raise DayError("INGEST_FAILED", "market_data_lake has no seal row")
        if day <= sealed[0]:
            raise DayError("INGEST_FAILED", f"{day} is at or before the seal {sealed[0]}")
        conn.executemany(
            "INSERT INTO market_data_lake (symbol, trade_date, open_raw, high_raw, "
            "low_raw, close_raw, volume_raw, exchange, source, loaded_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'NSE', 'nse_bhavcopy_raw', ?)",
            [
                (r["symbol"], day, r["open"], r["high"], r["low"], r["close"],
                 r["volume"], loaded_at)
                for r in prices["eq"]
            ],
        )
        conn.executemany(
            "INSERT INTO market_data_lake (symbol, trade_date, open_raw, high_raw, "
            "low_raw, close_raw, volume_raw, exchange, source, loaded_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'NSE', ?, ?)",
            [(s, day, *values, 0, index_url, loaded_at) for s, values in indexes.items()],
        )
        conn.executemany(
            "INSERT INTO market_data_non_eq (symbol, trade_date, series, isin, open_raw, "
            "high_raw, low_raw, close_raw, prev_close, volume_raw, trades, traded_value, "
            "source_file) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (r["symbol"], day, r["series"], r["isin"], r["open"], r["high"],
                 r["low"], r["close"], r["prev_close"], r["volume"], r["trades"],
                 r["traded_value"], prices["file"])
                for r in prices["non_eq"]
            ],
        )
        notes = _check_day(conn, day, prices)
        conn.execute(
            "UPDATE _guard_seal SET sealed_through = ?, sealed_at = ? "
            "WHERE tbl IN ('market_data_lake', 'market_data_non_eq')",
            (day, stamp.isoformat(timespec="seconds")),
        )
        conn.execute("COMMIT")
        return notes
    except sqlite3.Error as exc:
        _rollback(conn)
        raise DayError("INGEST_FAILED", f"database error: {exc}") from None
    except BaseException:
        _rollback(conn)
        raise


def _rollback(conn):
    if conn.in_transaction:
        conn.execute("ROLLBACK")


def _check_day(conn, day, prices):
    """The 5.4 checks on the rows just written. Returns the non-blocking notes."""
    names = tuple(_INDEX_NAMES.values())
    marks = ",".join("?" for _ in names)

    def one(sql, *args):
        return conn.execute(sql, args).fetchone()[0]

    failures = []
    eq = one(
        "SELECT COUNT(*) FROM market_data_lake WHERE trade_date = ? "
        f"AND symbol NOT IN ({marks})",
        day,
        *names,
    )
    if eq != len(prices["eq"]):
        failures.append(f"EQ rows {eq}, file {len(prices['eq'])}")
    if eq == 0:
        failures.append("no EQ rows")
    for series in _NON_EQ:
        wanted = sum(1 for r in prices["non_eq"] if r["series"] == series)
        stored = one(
            "SELECT COUNT(*) FROM market_data_non_eq WHERE trade_date = ? AND series = ?",
            day,
            series,
        )
        if stored != wanted:
            failures.append(f"{series} rows {stored}, file {wanted}")
    total = one("SELECT COUNT(*) FROM market_data_non_eq WHERE trade_date = ?", day)
    if total != len(prices["non_eq"]):
        failures.append(f"non-EQ rows {total}, file {len(prices['non_eq'])}")
    for symbol in names:
        close = conn.execute(
            "SELECT close_raw FROM market_data_lake WHERE symbol = ? AND trade_date = ?",
            (symbol, day),
        ).fetchone()
        if close is None or not close[0] > 0:
            failures.append(f"{symbol} has no positive close")
    both = one(
        "SELECT COUNT(*) FROM market_data_lake l JOIN market_data_non_eq n "
        "ON n.symbol = l.symbol AND n.trade_date = l.trade_date "
        "WHERE l.trade_date = ? AND n.series IN ('BE', 'BZ')",
        day,
    )
    if both:
        failures.append(f"{both} symbols are both EQ and BE/BZ")
    for table in ("market_data_lake", "market_data_non_eq"):
        bad = one(
            f"SELECT COUNT(*) FROM {table} WHERE trade_date = ? AND NOT "
            "(open_raw > 0 AND high_raw > 0 AND low_raw > 0 AND close_raw > 0)",
            day,
        )
        if bad:
            failures.append(f"{bad} rows in {table} without positive prices")
    if failures:
        raise DayError("CHECK_FAILED", "; ".join(failures))
    notes = []
    previous = one(
        f"SELECT COUNT(*) FROM market_data_lake WHERE symbol NOT IN ({marks}) "
        "AND trade_date = (SELECT MAX(trade_date) FROM market_data_lake "
        "WHERE trade_date < ?)",
        *names,
        day,
    )
    if previous and not 0.80 <= eq / previous <= 1.25:
        notes.append(f"EQ count {eq} against {previous} the session before")
    return notes


# ------------------------------------------------------- corporate actions

_NUMBER = r"(\d+(?:\.\d+)?)"
_SPLIT = re.compile(
    r"(?:split|splt|\bspl(?=[\s.\-\d])|sub-?\s*division)[^\d]*?(?:from\s*|frm\s*)?"
    r"(?:rs\.?|re\.?|inr)?\s*([\d]+(?:\.[\d]+)?)[^\d]*?to\s*(?:face\s*value\s*)?"
    r"(?:rs\.?|re\.?|inr)?\s*([\d]+(?:\.[\d]+)?)",
    re.IGNORECASE,
)
_BONUS = re.compile(
    rf"\b(?:bonus|bon)\b[^\d]{{0,12}}{_NUMBER}\s*:\s*{_NUMBER}", re.IGNORECASE
)
_RIGHTS = re.compile(
    rf"rights?(?:\s+issue)?[^\d]{{0,12}}{_NUMBER}\s*:\s*{_NUMBER}", re.IGNORECASE
)


def parse_subject(subject):
    """The actions a corporate-action subject text means.

    A list of (action_type, numerator, denominator, note).
    """
    text = subject.lower()
    note = subject[:500]
    if re.search(r"debenture|preference share|ncrps|redeemable|non-convertible", text) and (
        "bonus" in text or "arrangement" in text
    ):
        return [("OTHER", None, None, f"NON_PRICE: {subject}"[:500])]
    found = []
    match = _SPLIT.search(subject)
    if match:
        old, new = float(match.group(1)), float(match.group(2))
        if old > 0 and new > 0 and old != new:
            found.append(("SPLIT", new, old, note))
    match = _BONUS.search(subject)
    if match:
        first, second = float(match.group(1)), float(match.group(2))
        if first > 0 and second > 0:
            found.append(("BONUS", first, second, note))
    match = _RIGHTS.search(subject)
    if match:
        first, second = float(match.group(1)), float(match.group(2))
        if first > 0 and second > 0:
            found.append(("RIGHTS", first, second, note))
    if "demerger" in text:
        found.append(("DEMERGER", None, None, note))
    elif re.search(r"amalgamation|merger|scheme of arrangement|arrangement", text):
        found.append(("MERGER", None, None, note))
    if not found and ("dividend" in text or re.search(r"\bdiv\b", text)):
        found.append(("DIVIDEND", None, None, note))
    if not found:
        if re.search(
            r"split|splt|sub-division|bonus|rights|consolidation|capital reduction", text
        ):
            found.append(("OTHER", None, None, f"UNPARSED: {subject}"[:500]))
        elif re.search(r"buy-?\s?back", text):
            found.append(("OTHER", None, None, note))
    return found


def fetch_actions(fetcher, first, last):
    """NSE's corporate-action list from first to last, both included (ISO dates)."""
    start = date.fromisoformat(first)
    end = date.fromisoformat(last)
    url = _ACTIONS_URL.format(start=f"{start:%d-%m-%Y}", end=f"{end:%d-%m-%Y}")
    error = "no attempt"
    for wait in _ACTION_WAITS:
        try:
            reply = json.loads(fetcher.fetch(url, accept="application/json"))
            if isinstance(reply, list):
                return reply
            error = "the reply is not a list"
        except (NotFound, FetchError, ValueError) as exc:
            error = str(exc)
        time.sleep(wait)
    raise FetchError(error)


def load_actions(conn, items):
    """Insert the actions of a fetched list that are not stored yet.

    Returns (new, differing): the rows inserted, and the stored actions whose
    ratios or note differ from the list (left unchanged).
    """
    wanted = {}
    for item in items:
        symbol = (item.get("symbol") or "").strip() if isinstance(item, dict) else ""
        if not symbol:
            continue
        try:
            ex_date = datetime.strptime(str(item.get("exDate", "")).strip(), "%d-%b-%Y")
        except ValueError:
            continue
        for kind, numerator, denominator, note in parse_subject(
            str(item.get("subject") or "")
        ):
            wanted.setdefault(
                (symbol, ex_date.date().isoformat(), kind), (numerator, denominator, note)
            )
    new = differing = 0
    stamp = _now_text()
    conn.execute("BEGIN IMMEDIATE")
    try:
        for (symbol, ex_date, kind), (numerator, denominator, note) in wanted.items():
            stored = conn.execute(
                "SELECT ratio_numerator, ratio_denominator, notes FROM corporate_actions_log "
                "WHERE symbol = ? AND ex_date = ? AND action_type = ?",
                (symbol, ex_date, kind),
            ).fetchone()
            if stored is not None:
                if tuple(stored) != (numerator, denominator, note):
                    differing += 1
                continue
            conn.execute(
                "INSERT INTO corporate_actions_log (symbol, ex_date, action_type, "
                "ratio_numerator, ratio_denominator, notes, source, loaded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (symbol, ex_date, kind, numerator, denominator, note, _ACTIONS_SOURCE, stamp),
            )
            new += 1
        conn.execute("COMMIT")
    except BaseException:
        _rollback(conn)
        raise
    return new, differing


# --------------------------------------------------------------------- main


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
    parser.add_argument("--config")
    parser.add_argument("--date")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")
    try:
        full = loader.load(config_path)
        cfg = full["ingestor"]
        costs = dict(markets.market("india").settings["costs"])  # only used to upgrade the accounts layout
        requested = None
        if args.date is not None:
            requested = date.fromisoformat(args.date).isoformat()
    except (loader.ConfigError, ValueError) as exc:
        log(f"cannot start: {exc}")
        return 2
    market_path = data_dir / "market.db"
    if not market_path.is_file():
        log(f"cannot start: there is no market database at {market_path}")
        return 2

    with closing(
        store.open_store(data_dir / "accounts.db", layout=6, costs=costs)
    ) as accounts:
        busy = store.job_runs(accounts, status="IN_PROGRESS")
        if busy:
            log(f"already a run in progress for day {busy[0].run_date}")
            return 7
        market = sqlite3.connect(str(market_path), isolation_level=None, timeout=60)
        with closing(market):
            return _run(accounts, market, cfg, requested)


def _seal(market):
    """The market_data_lake seal date, or None when there is no seal row."""
    row = market.execute(
        "SELECT sealed_through FROM _guard_seal WHERE tbl = 'market_data_lake'"
    ).fetchone()
    return None if row is None else row[0]


def _run(accounts, market, cfg, requested):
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

    fetcher = Fetcher(cfg["download_pause_seconds"], cfg["download_tries"])
    loaded = []  # [date, job_runs row id, message] of each day loaded
    code = _load_days(accounts, market, cfg, requested, sealed, fetcher, loaded)
    _corporate_actions(accounts, market, fetcher, loaded)
    return code


def _load_days(accounts, market, cfg, requested, sealed, fetcher, loaded):
    """Load each due day (or the requested one); returns the exit code.

    Appends [date, job_runs row id, message] to loaded for each day loaded.
    """
    if requested is not None:
        dates = [requested]
    else:
        stamp = now()
        dates = due_dates(
            sealed, stamp.date().isoformat(), stamp.strftime("%H:%M"), cfg["today_from"]
        )
    if not dates:
        log(f"nothing due (sealed through {sealed})")
        return 0

    holidays = 0
    for day in dates:
        if requested is None:  # --date ignores the calendar tables
            if store.job_runs(accounts, status="HOLIDAY", run_date=day):
                holidays += 1
                continue
            name = date_validator.holiday(market, day)
            if name is not None:
                stamp = _now_text()
                store.save_job_run(
                    accounts,
                    {"run_date": day, "started": stamp, "finished": stamp,
                     "status": "HOLIDAY", "retries": 0, "message": name},
                )
                log(f"{day}: holiday ({name})")
                holidays += 1
                continue
        row_id = store.save_job_run(
            accounts,
            {"run_date": day, "started": _now_text(), "status": "IN_PROGRESS", "retries": 0},
        )
        failure = None
        for attempt in range(cfg["max_retries"] + 1):
            if attempt:
                log(f"{day}: retry {attempt} of {cfg['max_retries']} after: {failure}")
                time.sleep(cfg["retry_wait_minutes"] * 60)
                store.update_job_run(accounts, row_id, retries=attempt)
            try:
                prices, indexes, index_url = download_day(fetcher, day)
                notes = write_day(market, day, prices, indexes, index_url)
                failure = None
                break
            except DayError as exc:
                failure = exc
            except Exception as exc:  # anything unexpected fails the day, not the pass
                failure = DayError("INGEST_FAILED", f"{type(exc).__name__}: {exc}")
        if failure is not None:
            store.update_job_run(
                accounts,
                row_id,
                status="FAILED",
                finished=_now_text(),
                outcome=failure.cause,
                message=str(failure),
            )
            log(f"{day}: FAILED ({failure.cause}): {failure}")
            return 1
        message = (
            f"loaded {len(prices['eq'])} EQ and {len(prices['non_eq'])} non-EQ rows "
            f"from {prices['file']}"
        )
        if notes:
            message += "; " + "; ".join(notes)
        store.update_job_run(
            accounts, row_id, status="SUCCESS", finished=_now_text(), message=message
        )
        loaded.append([day, row_id, message])
        log(f"{day}: {message}")

    if not loaded:
        return 6 if holidays == len(dates) else 0
    return 0


def _corporate_actions(accounts, market, fetcher, loaded):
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
        new, differing = load_actions(market, fetch_actions(fetcher, first, last))
        line = f"corporate actions {first} to {last}: {new} new"
        if differing:
            line += f", {differing} already stored with other values (unchanged)"
    except Exception as exc:  # the loaded days stay loaded whatever happens here
        line = f"corporate actions unavailable: {exc}"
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
