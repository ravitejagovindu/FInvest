"""The US data feed (Alpaca): where the replies are, how they are read.

Everything Alpaca-specific is here: daily bars (raw prices, the consolidated SIP
feed), the assets and calendar lists, the corporate actions and the filters that
keep only stocks listed on NYSE, Nasdaq or NYSE American. Only read-only data,
assets, calendar and corporate-action addresses are used: never an order, a
position or an account address. The scripts call the door (core.markets.api); the
functions here return plain rows and know nothing of the databases.

The key (two lines: the key ID, then the secret) is in the file whose path is in
the environment variable FINVEST_ALPACA_KEY_FILE. Its text is never printed,
logged or put in an error.

Names. A company's whole history is stored under its newest name: each symbol is
asked for as Alpaca knows it today (the as-of date is today), so Alpaca gives the
company's bars under every older name, keyed by the symbol asked for. A symbol
re-used by another company has the other company's bars on its own dates.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from fractions import Fraction

from ..feeds_contract import DayParts
from . import benchmark as _benchmark
from . import clock

# The exchange and the source text stored with the price rows.
EXCHANGE = "US"
PRICE_SOURCE = "alpaca_sip_daily_raw"
ACTIONS_SOURCE = "Alpaca corporate actions API"
HOLIDAY_SOURCE = "alpaca_calendar"

KEY_FILE_VARIABLE = "FINVEST_ALPACA_KEY_FILE"
_TRADING_HOST = "https://paper-api.alpaca.markets"
_DATA_HOST = "https://data.alpaca.markets"

# Waits between the attempts at one address, in seconds.
_BACKOFF = (2, 4, 8, 16)
# Alpaca allows 200 requests a minute, so the pause between requests is at most this.
_MAX_PAUSE = 0.35
# Symbols per bars request; days of bars loaded at once; months of corporate
# actions that name the stocks of a window (symbols missing from the assets lists).
_CHUNK = 300
_WINDOW_DAYS = 31
_LOOKBACK_MONTHS = 12
# A day with fewer stocks than this share of the session before fails.
_FAR_FEWER = 0.5
# A symbol in no assets list is looked up (to tell a stock from a fund) only when it
# traded at a price and a daily value as big as these in the month it is named; the
# list holds every stock trading now, so the recent months are not looked at.
_LOOKUP_MIN_CLOSE = 3.0
_LOOKUP_MIN_VALUE = 3_000_000
_RECENT_DAYS = 60

# Splits found in the bars: the days before the span read so that its first day has a
# session before it; the daily move (a share of the close) that makes a stock worth
# comparing its raw and split-adjusted bars; the step in the adjustment that counts
# as a split; the smallest close (raw or adjusted) a step is trusted on, because the
# adjusted closes are rounded to cents; the days around a listed split in which a
# split found in the bars is the same split.
_STEP_LOOKBACK_DAYS = 14
_JUMP = 0.10
_STEP = 0.10
_STEP_MIN_CLOSE = 0.5
_SAME_SPLIT_DAYS = 5
EVIDENCE_TIER = "adjusted bars"

_LISTED = ("NYSE", "NASDAQ", "AMEX")
_BAR_FIELDS = ("o", "h", "l", "c")


class DayError(Exception):
    """A day could not be loaded. cause is the job_runs outcome. final is True when
    trying again now cannot help (Alpaca refused the request): the run ends the
    day's attempt at once and the next run tries the day again."""

    def __init__(self, cause, message, final=False):
        super().__init__(message)
        self.cause = cause
        self.final = final


class NotFound(Exception):
    """The address answered 404."""


class FetchError(Exception):
    """The address could not be read after its attempts, or the key is not usable."""


class FeedRefused(Exception):
    """A reply is not usable; nothing is written."""


class Refused(FetchError):
    """Alpaca answered HTTP 401 or 403; the message is Alpaca's own text."""


class NoSession(Exception):
    """The day is not in Alpaca's market calendar."""


# ------------------------------------------------------------------ the filter
#
# Which assets are stocks that may be bought: listed on NYSE, Nasdaq or NYSE
# American, and not an ETF, ETN, fund, warrant, unit, right, preferred share,
# note or bond. Best effort, by exchange, symbol form and name. The rules are
# tried in order and the first that fits is the reason (see drop_rule).

_SYMBOL = re.compile(r"[A-Z]{1,5}(?:\.[A-Z])?")
_NOT_COMMON_SUFFIX = ("U", "W", "R")  # NYSE writes units, warrants and rights as SYMBOL.U, .W, .R
_NAME_RULES = (
    ("warrant or right", re.compile(r"\b(?:warrants?|rights?)\b", re.I)),
    ("unit", re.compile(r"\bunits?\b", re.I)),
    ("preferred share", re.compile(
        r"\b(?:preferred|pfd|cumulative|perpetual)\b|(?<!american )\bdepos[ie]tary (?:shares|interests)\b", re.I)),
    ("note or bond", re.compile(r"\b(?:notes?|debentures?|subordinated|bonds?)\b|%", re.I)),
    ("ETF, ETN or fund", re.compile(
        r"\b(?:etfs?|etns?|funds?|index|portfolio)\b|exchange[- ]traded"
        r"|\b(?:gold|silver|platinum|palladium|bitcoin|ether|ethereum|commodity|currency|treasury)\b.*\b(?:trust|shares)\b",
        re.I)),
    ("fund trust", re.compile(
        r"\b(?:income|municipal|term|floating[- ]rate|multi-sector|small-cap|micro-cap|strategic)\b.*\btrust\b"
        r"|\btrust\b[, ]+series\b|\b[a-z]*shares trust\b", re.I)),
)
_UNIT_KEEP = re.compile(r"\b(?:partner|partners|partnership|common units|interests?|trust)\b", re.I)

DROP_RULES = ("exchange", "symbol form") + tuple(name for name, _ in _NAME_RULES)


def _stock_symbol(symbol):
    """Whether the symbol is written like a stock's: letters, and one class letter after a dot."""
    return bool(_SYMBOL.fullmatch(symbol)) and symbol.partition(".")[2] not in _NOT_COMMON_SUFFIX


def drop_rule(asset):
    """Why the asset is not a stock that may be bought: the name of the first
    rule that fits (one of DROP_RULES), or None when it is one."""
    if asset.get("exchange") not in _LISTED:
        return "exchange"
    symbol = asset.get("symbol") or ""
    if not _stock_symbol(symbol):
        return "symbol form"
    name = asset.get("name") or ""
    for rule, pattern in _NAME_RULES:
        if pattern.search(name):
            if rule == "unit" and _UNIT_KEEP.search(name):
                continue
            return rule
    return None


# ------------------------------------------------------------------ downloads


def _alpaca_message(exc):
    """Alpaca's own message text of an error reply (its "message" field, else the
    reply's text), on one line and cut short."""
    try:
        text = exc.read().decode("utf-8", "replace").strip()
    except Exception:
        text = ""
    try:
        body = json.loads(text)
        if isinstance(body, dict) and body.get("message"):
            text = str(body["message"])
    except ValueError:
        pass
    text = " ".join(text.split())
    return text[:300] if text else str(exc.reason or "no message")


class Fetcher:
    """Reads Alpaca's data, assets and calendar replies with the key from the key
    file, a pause between requests, and what it has read kept for the run."""

    def __init__(self, pause_seconds, tries):
        self.pause = min(pause_seconds, _MAX_PAUSE)
        self.tries = tries
        self._last = None
        self._headers = None
        self._assets = None        # symbol -> (rank, passes); rank 2 active, 1 inactive, 0 looked up
        self._months = {}          # (year, month) -> {"actions": [...], "links": [...]}
        self._days = {}            # ISO day -> (tradable rows, SPY row or None)
        self._sessions = {}        # ISO day -> True, the market calendar days read
        self._asof = None

    # -- the key and the requests

    def _auth(self):
        if self._headers is None:
            path = os.environ.get(KEY_FILE_VARIABLE)
            if not path:
                raise FetchError(
                    f"the Alpaca key file is not set: give alpaca_key_file in the start settings "
                    f"or the environment variable {KEY_FILE_VARIABLE}"
                )
            try:
                with open(path, encoding="utf-8-sig") as file:
                    lines = [line.strip() for line in file.read().splitlines() if line.strip()]
            except OSError as exc:
                raise FetchError(f"the Alpaca key file cannot be read: {type(exc).__name__}") from None
            if len(lines) < 2:
                raise FetchError("the Alpaca key file must hold the key ID on line 1 and the secret on line 2")
            self._headers = {
                "APCA-API-KEY-ID": lines[0],
                "APCA-API-SECRET-KEY": lines[1],
                "Accept": "application/json",
            }
        return self._headers

    def _pause(self):
        if self._last is not None:
            wait = self.pause - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
        self._last = time.monotonic()

    def get(self, host, path, params=None):
        """The JSON reply at the address. NotFound on 404, FetchError after the attempts."""
        headers = self._auth()
        url = host + path + ("?" + urllib.parse.urlencode(params) if params else "")
        shown = path
        error = "no attempt"
        for attempt in range(self.tries):
            self._pause()
            try:
                request = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(request, timeout=90) as reply:
                    return json.loads(reply.read())
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    raise NotFound(shown) from None
                error = f"HTTP {exc.code}"
                if exc.code in (401, 403):
                    raise Refused(f"{shown}: {error}: {_alpaca_message(exc)}") from None
                if exc.code not in (429,) and exc.code < 500:
                    raise FetchError(f"{shown}: {error}") from None
            except (urllib.error.URLError, OSError, ValueError) as exc:
                error = type(exc).__name__
            if attempt + 1 < self.tries:
                time.sleep(_BACKOFF[min(attempt, len(_BACKOFF) - 1)])
        raise FetchError(f"{shown}: {error}")

    def pages(self, host, path, params, key):
        """Every page of a list reply: key(reply) of each page, in order."""
        params = dict(params)
        found = []
        while True:
            reply = self.get(host, path, params)
            if not isinstance(reply, dict):
                raise FeedRefused(f"{path}: the reply is not an object")
            found.append(key(reply))
            token = reply.get("next_page_token")
            if not token:
                return found
            params["page_token"] = token

    # -- the assets

    def _load_assets(self):
        found = {}
        for status, rank in (("inactive", 1), ("active", 2)):
            reply = self.get(_TRADING_HOST, "/v2/assets", {"status": status, "asset_class": "us_equity"})
            if not isinstance(reply, list):
                raise FeedRefused("the assets reply is not a list")
            for asset in reply:
                symbol = asset.get("symbol")
                if not symbol:
                    continue
                passes = drop_rule(asset) is None
                old = found.get(symbol)
                # A symbol held by a stock under any asset counts as a stock's.
                if old is None or (passes, rank) > (old[1], old[0]):
                    found[symbol] = (rank, passes)
        self._assets = found

    def is_stock(self, symbol):
        """Whether the symbol is a stock that may be bought. A symbol that is in no
        assets list is looked up by itself (the asset it is now); one Alpaca does
        not know is not a stock."""
        if self._assets is None:
            self._load_assets()
        if symbol not in self._assets:
            self._assets[symbol] = self._lookup(symbol)
        return self._assets[symbol][1]

    def _lookup(self, symbol):
        try:
            asset = self.get(_TRADING_HOST, "/v2/assets/" + urllib.parse.quote(symbol, safe=""))
        except NotFound:
            return (0, False)
        return (0, isinstance(asset, dict) and drop_rule(asset) is None)

    def _resolve(self, symbols, first, last):
        """Settle the symbols that are in no assets list. Not a stock: one written
        unlike a stock's, one with no bar from first to last, one whose bars are
        small (see _LOOKUP_MIN_CLOSE), and every one in a recent month. The rest
        are looked up by themselves."""
        unknown = sorted(s for s in set(symbols) if s not in self._assets)
        if date.fromisoformat(last) >= clock.today() - timedelta(days=_RECENT_DAYS):
            wanted = []
        else:
            wanted = [s for s in unknown if _stock_symbol(s)]
        traded = self._bars(wanted, first, last) if wanted else {}
        for symbol in unknown:
            series = traded.get(symbol)
            big = bool(series) and max(bar["c"] for bar in series) >= _LOOKUP_MIN_CLOSE and (
                sum(bar["c"] * bar["v"] for bar in series) / len(series) >= _LOOKUP_MIN_VALUE)
            self._assets[symbol] = self._lookup(symbol) if big else (0, False)

    def _rank(self, symbol):
        return self._assets[symbol][0]

    # -- corporate actions, a calendar month at a time

    def _month(self, year, month):
        if (year, month) not in self._months:
            first = date(year, month, 1)
            last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
            actions, links = [], []
            for part in self.pages(
                _DATA_HOST, "/v1/corporate-actions",
                {"start": first.isoformat(), "end": last.isoformat(), "limit": 1000},
                lambda reply: reply.get("corporate_actions") or {},
            ):
                for kind, items in part.items():
                    for item in items:
                        if kind == "name_changes":
                            links.append({
                                "old_symbol": item["old_symbol"],
                                "new_symbol": item["new_symbol"],
                                "date": item.get("process_date") or item.get("effective_date"),
                            })
                        else:
                            row = _action_row(kind, item)
                            if row is not None:
                                actions.append(row)
            if self._assets is None:
                self._load_assets()
            named = {row["symbol"] for row in actions} | {
                link[side] for link in links for side in ("old_symbol", "new_symbol")}
            self._resolve(named, first.isoformat(), last.isoformat())
            self._months[year, month] = {"actions": actions, "links": links}
        return self._months[year, month]

    def months(self, first, last):
        """The cached corporate action months of the span, read when needed."""
        out = []
        day = date.fromisoformat(first).replace(day=1)
        end = date.fromisoformat(last)
        while day <= end:
            out.append(self._month(day.year, day.month))
            day = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
        return out

    # -- the days

    def asof(self):
        """The as-of date asked of Alpaca's symbol mapping: today in New York."""
        if self._asof is None:
            self._asof = clock.today().isoformat()
        return self._asof

    def candidates(self, first, last):
        """The symbols to ask bars for in the span: the stocks of the assets lists
        and the stocks named by corporate actions in the span and the months
        before it (a stock the lists lack)."""
        if self._assets is None:
            self._load_assets()
        names = {symbol for symbol, (_, passes) in self._assets.items() if passes}
        start = date.fromisoformat(first)
        back = start.replace(day=1)
        for _ in range(_LOOKBACK_MONTHS):
            back = (back - timedelta(days=1)).replace(day=1)
        for month in self.months(back.isoformat(), last):
            for row in month["actions"]:
                if row["symbol"] not in names and self.is_stock(row["symbol"]):
                    names.add(row["symbol"])
        return sorted(names)

    def _sessions_from(self, first, last):
        reply = self.get(_TRADING_HOST, "/v2/calendar", {"start": first, "end": last})
        if not isinstance(reply, list):
            raise FeedRefused("the calendar reply is not a list")
        return [entry["date"] for entry in reply]

    def _bars(self, symbols, first, last, adjustment="raw"):
        """{symbol: [bar, ...]} for the symbols from first to last (ISO dates);
        adjustment is Alpaca's: raw, or split (adjusted for splits only)."""
        found = {}
        for start in range(0, len(symbols), _CHUNK):
            chunk = symbols[start:start + _CHUNK]
            for part in self.pages(
                _DATA_HOST, "/v2/stocks/bars",
                {"symbols": ",".join(chunk), "timeframe": "1Day", "start": first, "end": last,
                 "adjustment": adjustment, "feed": "sip", "asof": self.asof(), "limit": 10000},
                lambda reply: reply.get("bars") or {},
            ):
                for symbol, bars in part.items():
                    found.setdefault(symbol, []).extend(bars)
        return found

    def _load_window(self, day):
        """Read the days from day on (a month at most, to the last finished one)
        into the cache."""
        limit = clock.today() - timedelta(days=1)  # a run never reads today's session
        end = max(date.fromisoformat(day), min(date.fromisoformat(day) + timedelta(days=_WINDOW_DAYS - 1), limit))
        sessions = self._sessions_from(day, end.isoformat())
        for session in sessions:
            self._sessions[session] = True
        if day not in sessions:
            self._days[day] = None
            return
        names = self.candidates(day, end.isoformat())
        bars = self._bars(sorted(set(names) | {_benchmark.SYMBOL}), day, end.isoformat())
        spy = bars.pop(_benchmark.SYMBOL, [])
        rows = {session: {} for session in sessions}
        for symbol, series in _one_per_company(bars, self._assets):
            for bar in series:
                session = bar["t"][:10]
                if session in rows and bar.get("v", 0) > 0 and all(bar.get(f, 0) > 0 for f in _BAR_FIELDS):
                    rows[session][symbol] = {
                        "symbol": symbol, "open": float(bar["o"]), "high": float(bar["h"]),
                        "low": float(bar["l"]), "close": float(bar["c"]), "volume": int(bar["v"]),
                    }
        index = {bar["t"][:10]: bar for bar in spy if bar.get("v", 0) > 0}
        for session in sessions:
            bar = index.get(session)
            self._days[session] = (
                sorted(rows[session].values(), key=lambda row: row["symbol"]),
                None if bar is None else {
                    "symbol": _benchmark.SYMBOL, "open": float(bar["o"]), "high": float(bar["h"]),
                    "low": float(bar["l"]), "close": float(bar["c"]),
                },
            )

    def split_steps(self, first, last):
        """The splits Alpaca's own bars show with an ex date from first to last (ISO
        dates), as action rows with the evidence tier: where a stock's split-adjusted
        close and raw close stop keeping their ratio from one session to the next, the
        ratio's step is a split on that session. Only stocks whose raw close moved
        by a big share on some day are compared (the other bars cannot hold a split).
        Rows are not checked against the listed actions: see corporate_actions."""
        start = (date.fromisoformat(first) - timedelta(days=_STEP_LOOKBACK_DAYS)).isoformat()
        raw = self._bars(self.candidates(first, last), start, last)
        kept = dict(_one_per_company(raw, self._assets))
        movers = sorted(s for s, series in kept.items() if _moved(series))
        if not movers:
            return []
        adjusted = self._bars(movers, start, last, "split")
        found = []
        for symbol in movers:
            found.extend(_steps(symbol, kept[symbol], adjusted.get(symbol, []), first, last))
        return found

    def day(self, day):
        """(tradable rows, the SPY row or None) of the day. NoSession for a day not
        in the market calendar, FetchError when Alpaca cannot be read."""
        if day not in self._days:
            self._load_window(day)
        if self._days[day] is None:
            raise NoSession(f"{day} is not a market day in Alpaca's calendar")
        return self._days[day]


def _one_per_company(bars, assets):
    """The (symbol, bars) pairs with a company that came back under two symbols
    (an old name asked for as well as the newest) kept once: the same first bar
    means the same company, and the symbol of the active asset, else of the
    inactive one, else the shorter one, is kept."""
    best = {}
    for symbol, series in bars.items():
        if not series:
            continue
        first = series[0]
        key = (first["t"][:10], first["o"], first["h"], first["l"], first["c"], first["v"])
        order = (-assets.get(symbol, (0, False))[0], len(symbol), symbol)
        if key not in best or order < best[key][0]:
            best[key] = (order, symbol, series)
    return sorted((symbol, series) for _, symbol, series in best.values())


def _closes(series):
    """{ISO day: close} of the bars that traded, in the way the days are loaded."""
    return {
        bar["t"][:10]: float(bar["c"]) for bar in series
        if bar.get("v", 0) > 0 and all(bar.get(f, 0) > 0 for f in _BAR_FIELDS)
    }


def _moved(series):
    """Whether the raw close moved by more than _JUMP between two sessions."""
    closes = [close for _, close in sorted(_closes(series).items())]
    return any(abs(now / before - 1) > _JUMP for before, now in zip(closes, closes[1:]))


def _steps(symbol, raw, adjusted, first, last):
    """The split rows of one stock: see Fetcher.split_steps."""
    raw, adjusted = _closes(raw), _closes(adjusted)
    days = sorted(set(raw) & set(adjusted))
    found = []
    for before, now in zip(days, days[1:]):
        if not first <= now <= last:
            continue
        closes = (raw[before], adjusted[before], raw[now], adjusted[now])
        if min(closes) < _STEP_MIN_CLOSE:
            continue
        # adjusted = raw times the factor of the splits after the day; the price
        # factor of a split is the factor before it over the factor after it.
        factor = (adjusted[before] / raw[before]) / (adjusted[now] / raw[now])
        if abs(factor - 1) <= _STEP:
            continue
        ratio = Fraction(factor).limit_denominator(100)
        if abs(float(ratio) / factor - 1) <= 0.03:
            numerator, denominator = float(ratio.numerator), float(ratio.denominator)
        else:
            numerator, denominator = round(factor, 4), 1.0
        kind = "forward" if numerator < denominator else "reverse"
        found.append({
            "symbol": symbol, "ex_date": now, "action_type": "SPLIT",
            "numerator": numerator, "denominator": denominator,
            "note": f"{kind} split {denominator:g} for {numerator:g} (found in the adjusted bars)",
            "evidence_tier": EVIDENCE_TIER,
            "evidence": (
                f"raw close {raw[before]:g} on {before} and {raw[now]:g} on {now}; "
                f"split-adjusted close {adjusted[before]:g} and {adjusted[now]:g}"
            ),
        })
    return found


def _action_row(kind, item):
    """One corporate action as the contract's row, or None for a kind not kept."""
    symbol = next(
        (item[k] for k in ("symbol", "source_symbol", "acquiree_symbol", "old_symbol") if item.get(k)), None
    )
    ex_date = item.get("ex_date") or item.get("effective_date") or item.get("process_date")
    if not symbol or not ex_date:
        return None
    number, denominator, note = None, None, kind.replace("_", " ")
    if kind in ("forward_splits", "reverse_splits"):
        old, new = item.get("old_rate"), item.get("new_rate")
        if not (old and new and old > 0 and new > 0) or old == new:
            return None
        # The price factor is numerator / denominator: a 10 for 1 split is 1/10, a 1 for 10 reverse split 10/1.
        return {"symbol": symbol, "ex_date": ex_date, "action_type": "SPLIT", "numerator": float(old),
                "denominator": float(new), "note": f"{kind[:-1].replace('_', ' ')} {new:g} for {old:g}"}
    if kind == "stock_dividends":
        extra = item.get("additional_rate")
        if extra is None and item.get("rate"):
            extra = item["rate"] - 1
        if not extra or extra <= 0:
            return None
        return {"symbol": symbol, "ex_date": ex_date, "action_type": "BONUS", "numerator": float(extra),
                "denominator": 1.0, "note": f"stock dividend of {extra:g} new share per share"}
    if kind == "cash_dividends":
        note = f"cash dividend {item.get('rate')} per share" + (" (special)" if item.get("special") else "")
        action = "DIVIDEND"
    elif kind == "spin_offs":
        action = "DEMERGER"
    elif kind in ("cash_mergers", "stock_mergers", "stock_and_cash_mergers"):
        action = "MERGER"
    elif kind == "rights_distributions":
        action = "RIGHTS"
    else:  # unit splits, redemptions, worthless removals and any new kind
        action = "OTHER"
    return {"symbol": symbol, "ex_date": ex_date, "action_type": action, "numerator": number,
            "denominator": denominator, "note": note[:500]}


# --------------------------------------------------------------------- the day


def download_day(fetcher, day):
    """The day's feeds-contract parts: the stocks' rows, the SPY row as the index.

    Raises DayError(FILE_NOT_PUBLISHED) for a day that is not a market day or has
    no bars yet, DayError(INGEST_FAILED) when Alpaca cannot be read or has no SPY bar.
    """
    try:
        tradable, spy = fetcher.day(day)
    except NoSession as exc:
        raise DayError("FILE_NOT_PUBLISHED", str(exc)) from None
    except Refused as exc:
        raise DayError("INGEST_FAILED", str(exc), final=True) from None
    except (FetchError, NotFound, FeedRefused) as exc:
        raise DayError("INGEST_FAILED", str(exc)) from None
    if not tradable and spy is None:
        raise DayError("FILE_NOT_PUBLISHED", f"Alpaca has no bars for {day} yet")
    if spy is None:
        raise DayError("INGEST_FAILED", f"Alpaca has no {_benchmark.SYMBOL} bar for {day}")
    return DayParts(
        tradable=tradable,
        restricted=[],
        indexes=[spy],
        source=PRICE_SOURCE,
        index_source=f"{PRICE_SOURCE} ({_benchmark.SYMBOL})",
    )


def checks(parts, previous):
    """The US feed's own verdict on a day: (problems, notes).

    A problem: no benchmark row, or fewer than half the stocks of the session
    before. A note: the count is not within 0.80 to 1.25 of the session before.
    previous is {"tradable": the stocks' row count of the session before, or None}.
    """
    problems, notes = [], []
    if not any(row["symbol"] == _benchmark.SYMBOL for row in parts.indexes):
        problems.append(f"no {_benchmark.SYMBOL} row")
    count, before = len(parts.tradable), previous.get("tradable")
    if before and count < _FAR_FEWER * before:
        problems.append(f"{count} stocks against {before} the session before")
    elif before and not 0.80 <= count / before <= 1.25:
        notes.append(f"stock count {count} against {before} the session before")
    return problems, notes


# ------------------------------------------------------- corporate actions


def corporate_actions(fetcher, first, last):
    """The corporate actions of stocks with an ex date from first to last (ISO
    dates, both included) as the contract's rows. Raises FetchError when Alpaca
    cannot be read.

    Then the splits Alpaca's own bars show that its list lacks (evidence tier
    "adjusted bars"): a split of the same stock within a few days of one the list
    holds is that split, not a new one."""
    wanted = {}
    for month in fetcher.months(first, last):
        for row in month["actions"]:
            if first <= row["ex_date"] <= last and fetcher.is_stock(row["symbol"]):
                wanted.setdefault((row["symbol"], row["ex_date"], row["action_type"]), row)
    found = fetcher.split_steps(first, last)
    if found:
        # The list as it stands a few days either side of the span.
        around = timedelta(days=_SAME_SPLIT_DAYS)
        near_first = (date.fromisoformat(first) - around).isoformat()
        near_last = (date.fromisoformat(last) + around).isoformat()
        listed = [
            (row["symbol"], date.fromisoformat(row["ex_date"]))
            for month in fetcher.months(near_first, near_last)
            for row in month["actions"] if row["action_type"] == "SPLIT"
        ]
        for row in found:
            ex_date = date.fromisoformat(row["ex_date"])
            if not any(
                symbol == row["symbol"] and abs((day - ex_date).days) <= _SAME_SPLIT_DAYS
                for symbol, day in listed
            ):
                wanted.setdefault((row["symbol"], row["ex_date"], "SPLIT"), row)
    return list(wanted.values())


def symbol_links(fetcher, first, last):
    """The renames from first to last (ISO dates) of stocks, as rows of old_symbol,
    new_symbol and date. A rename whose old name is not a stock now (another
    company, or a fund, has the symbol) is left out: its history needs no link."""
    found = {}
    for month in fetcher.months(first, last):
        for link in month["links"]:
            if (
                first <= (link["date"] or "") <= last
                and fetcher.is_stock(link["new_symbol"])
                and fetcher.is_stock(link["old_symbol"])
            ):
                found.setdefault((link["old_symbol"], link["new_symbol"]), link)
    return sorted(found.values(), key=lambda row: (row["date"], row["old_symbol"]))


# -------------------------------------------------------------- holidays


def holidays(fetcher):
    """Alpaca's market calendar as holidays: ({YYYY-MM-DD: description} of the
    Monday to Friday dates missing from it, the last date in the calendar).
    Raises FeedRefused or FetchError."""
    today = clock.today()
    first = date(today.year - 12, 1, 1)
    sessions = fetcher._sessions_from(first.isoformat(), date(today.year + 1, 12, 31).isoformat())
    if not sessions:
        raise FeedRefused("the calendar is empty")
    last = max(sessions)
    open_days = set(sessions)
    days = {}
    day = first
    while day.isoformat() <= last:
        if day.weekday() < 5 and day.isoformat() not in open_days:
            days[day.isoformat()] = "Market closed"
        day += timedelta(days=1)
    return days, last
