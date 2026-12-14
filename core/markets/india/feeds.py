"""India's data feeds (NSE): where the files and replies are, how they are read.

Everything NSE-specific is here: the price file addresses, the download and the
parsing of the day's prices (EQ and non-EQ series, the index names), the
corporate actions, the holiday feed and the ASM/GSM surveillance lists. The
scripts call the door (core.markets.api); the functions here return plain rows
and know nothing of the databases.
"""

import csv
import http.cookiejar
import io
import json
import math
import re
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta

from ..feeds_contract import DayParts
from . import restricted as _restricted

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_REFERER = "https://www.nseindia.com/all-reports"
_UDIFF_FROM = "2024-07-01"
# Waits between the attempts at one address, in seconds.
_BACKOFF = (2, 4, 8)
_ACTION_WAITS = (2, 4, 6, 8)

# The exchange and the source text stored with the price rows.
EXCHANGE = "NSE"
PRICE_SOURCE = "nse_bhavcopy_raw"

_INDEX_URL = "https://archives.nseindia.com/content/indices/ind_close_all_{dmy}.csv"
_INDEX_NAMES = {"nifty 50": "NIFTY50_INDEX", "india vix": "INDIA_VIX"}
# The index symbols a day's file must hold.
INDEX_SYMBOLS = tuple(_INDEX_NAMES.values())
_ACTIONS_URL = (
    "https://www.nseindia.com/api/corporates-corporateActions"
    "?index=equities&from_date={start}&to_date={end}"
)
ACTIONS_SOURCE = "NSE corporates-corporateActions API (daily ingestor)"
# The series other than EQ that are kept (a restricted series is among them).
NON_EQ_SERIES = ("BE", "BZ", "BL")
_NON_EQ = NON_EQ_SERIES
_DATE_FORMATS = ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d-%b-%y")
# The source text of a holiday row that came from the feed.
HOLIDAY_SOURCE = "nse_feed"
_HOLIDAY_URL = "https://www.nseindia.com/api/holiday-master?type=trading"

ASM_URL = "https://www.nseindia.com/api/reportASM"
GSM_URL = "https://www.nseindia.com/api/reportGSM"

# Each surveillance list: (name, address, how to find its entries in the reply, stage field).
LISTS = (
    ("ASM_LT", ASM_URL, ("longterm", "data"), "asmSurvIndicator"),
    ("ASM_ST", ASM_URL, ("shortterm", "data"), "asmSurvIndicator"),
    ("GSM", GSM_URL, (), "gsmStage"),
)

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


class FeedRefused(Exception):
    """The holiday reply is not usable; nothing is written."""


class ListRefused(Exception):
    """A reply is not usable for a surveillance list; nothing is written for it."""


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
    """The day's feeds-contract parts (tradable, restricted and index rows, and
    the price file and index file they came from).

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
    return _day_parts(prices, indexes, url)


def _day_parts(prices, indexes, index_url):
    """The day as the feeds contract's parts: the EQ rows are the tradable ones,
    the BE, BZ and BL rows the restricted ones (their series is their label), the
    index rows the Nifty 50 and India VIX."""
    return DayParts(
        tradable=[
            {key: row[key] for key in ("symbol", "open", "high", "low", "close", "volume")}
            for row in prices["eq"]
        ],
        restricted=[
            {
                "symbol": row["symbol"],
                "label": row["series"],
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "volume": row["volume"],
                "isin": row["isin"],
                "prev_close": row["prev_close"],
                "trades": row["trades"],
                "traded_value": row["traded_value"],
            }
            for row in prices["non_eq"]
        ],
        indexes=[
            {"symbol": symbol, "open": o, "high": h, "low": l, "close": c}
            for symbol, (o, h, l, c) in indexes.items()
        ],
        source=prices["file"],
        index_source=index_url,
    )


def checks(parts, previous):
    """India's own verdict on a day: (problems, notes).

    A problem: a symbol that is both an EQ stock and in a restricted series
    (BE or BZ). A note: the EQ count is not within 0.80 to 1.25 of the session
    before. previous is {"tradable": the EQ row count of the session before, or None}.
    """
    problems, notes = [], []
    traded = {row["symbol"] for row in parts.tradable}
    both = sum(
        1
        for row in parts.restricted
        if row["label"] in _restricted.SERIES and row["symbol"] in traded
    )
    if both:
        problems.append(f"{both} symbols are both EQ and {'/'.join(_restricted.SERIES)}")
    count, before = len(parts.tradable), previous.get("tradable")
    if before and not 0.80 <= count / before <= 1.25:
        notes.append(f"EQ count {count} against {before} the session before")
    return problems, notes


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


def _fetch_actions(fetcher, first, last):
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


def corporate_actions(fetcher, first, last):
    """The corporate actions from first to last (ISO dates, both included) as
    the contract's rows: dicts with symbol, ex_date, action_type, numerator,
    denominator and note.

    Raises FetchError when the list cannot be read.
    """
    wanted = {}
    for item in _fetch_actions(fetcher, first, last):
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
    return [
        {
            "symbol": symbol,
            "ex_date": ex_date,
            "action_type": kind,
            "numerator": numerator,
            "denominator": denominator,
            "note": note,
        }
        for (symbol, ex_date, kind), (numerator, denominator, note) in wanted.items()
    ]


def symbol_links(fetcher, first, last):
    """The renames from first to last: none (India's feed gives no renames)."""
    return []


# -------------------------------------------------------------- holidays


def parse_feed(data):
    """The Monday to Friday entries of the CM list as {YYYY-MM-DD: description},
    and the last date in the reply. Raises FeedRefused for any bad reply."""
    try:
        reply = json.loads(data)
    except ValueError:
        raise FeedRefused("the reply is not JSON") from None
    if not isinstance(reply, dict):
        raise FeedRefused("the reply is not a JSON object")
    entries = reply.get("CM")
    if not isinstance(entries, list):
        raise FeedRefused("the reply has no CM list")
    if not entries:
        raise FeedRefused("the CM list is empty")
    days, last = {}, ""
    for entry in entries:
        if not isinstance(entry, dict):
            raise FeedRefused("an entry is not an object")
        try:
            day = datetime.strptime(str(entry.get("tradingDate", "")).strip(), "%d-%b-%Y").date()
        except ValueError:
            raise FeedRefused(f"unreadable date {entry.get('tradingDate')!r}") from None
        name = entry.get("description")
        if not isinstance(name, str) or not name.strip():
            raise FeedRefused(f"empty description on {day}")
        last = max(last, day.isoformat())
        if day.weekday() < 5:
            days[day.isoformat()] = name.strip()
    return days, last


def holidays(fetcher):
    """The NSE holiday feed: ({YYYY-MM-DD: description} of the Monday to Friday
    entries, the last date in the reply). Raises FeedRefused or FetchError."""
    try:
        data = fetcher.fetch(_HOLIDAY_URL, accept="application/json")
    except NotFound as exc:
        raise FetchError(f"{exc}: 404") from None
    return parse_feed(data)


# ------------------------------------------------------------ surveillance


def _text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_list(data, path, stage_field):
    """The entries of one list in a reply, as row tuples (symbol, isin, company,
    stage, surv_code, surv_desc), one per symbol. Raises ListRefused."""
    try:
        reply = json.loads(data)
    except ValueError:
        raise ListRefused("the reply is not JSON") from None
    entries = reply
    for key in path:
        if not isinstance(entries, dict) or key not in entries:
            raise ListRefused(f"the reply has no {'.'.join(path)}")
        entries = entries[key]
    if not isinstance(entries, list):
        raise ListRefused(f"{'.'.join(path) or 'the reply'} is not a list")
    rows = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ListRefused("an entry is not an object")
        symbol = _text(entry.get("symbol"))
        if symbol is None:
            raise ListRefused("an entry has no symbol")
        symbol = symbol.upper()
        rows[symbol] = (
            symbol,
            _text(entry.get("isin")),
            _text(entry.get("companyName")),
            _text(entry.get(stage_field)),
            _text(entry.get("survCode")),
            _text(entry.get("survDesc")),
        )
    return [rows[symbol] for symbol in sorted(rows)]


class SurveillanceReader:
    """The surveillance lists of one run: each address is fetched once."""

    def __init__(self, fetcher):
        self._fetcher = fetcher
        self._replies = {}  # address -> bytes, or the error

    def rows(self, name):
        """The rows of the list (symbol, isin, company, stage, surv_code,
        surv_desc). Raises FetchError or ListRefused."""
        for list_name, url, path, stage_field in LISTS:
            if list_name == name:
                break
        else:
            raise ValueError(f"unknown surveillance list {name}")
        if url not in self._replies:
            try:
                self._replies[url] = self._fetcher.fetch(url, accept="application/json")
            except NotFound as exc:
                self._replies[url] = FetchError(f"{exc}: 404")
            except FetchError as exc:
                self._replies[url] = exc
        reply = self._replies[url]
        if isinstance(reply, Exception):
            raise reply
        return parse_list(reply, path, stage_field)
