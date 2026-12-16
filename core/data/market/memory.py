"""The in-memory copy of one market database. Only reader.py uses this.

Each stock's bars are held column by column in arrays, sorted by date, with the
dates as day numbers, and ranges are found by bisection. The corporate actions
are copied, with their table layout, into a private in-memory database, so the
reader's own queries answer from them exactly as they do from the file.
"""

import sqlite3
from array import array
from bisect import bisect_left, bisect_right
from contextlib import closing
from datetime import date
from itertools import islice
from operator import eq, le
from pathlib import Path

_ACTIONS = "corporate_actions_log"


class _Column:
    """One column in an array, plus the rare values the array cannot hold as is.

    Such a value (an empty one, or one stored with another type) is kept aside,
    so that it comes back exactly as the database gave it.
    """

    __slots__ = ("values", "kind", "other")

    def __init__(self, typecode, kind):
        self.values = array(typecode)
        self.kind = kind
        self.other = None

    def append(self, value):
        if type(value) is self.kind:
            self.values.append(value)
            return
        if self.other is None:
            self.other = {}
        self.other[len(self.values)] = value
        self.values.append(0)

    def get(self, first, last):
        """The values at positions first up to, not including, last."""
        found = self.values[first:last].tolist()
        if self.other:
            for position, value in self.other.items():
                if first <= position < last:
                    found[position - first] = value
        return found

    def reorder(self, order):
        if self.other:
            self.other = {
                new: self.other[old]
                for new, old in enumerate(order)
                if old in self.other
            }
        self.values = array(self.values.typecode, map(self.values.__getitem__, order))


class _Stock:
    """The bars of one symbol."""

    __slots__ = ("dates", "columns", "repeated")

    def __init__(self):
        self.dates = array("i")
        # open, high, low, close, volume
        self.columns = (
            _Column("d", float),
            _Column("d", float),
            _Column("d", float),
            _Column("d", float),
            _Column("q", int),
        )
        # Whether some date has more than one bar.
        self.repeated = False

    def appenders(self):
        """The append of the dates and of each column's array, for loading.

        They hold only until finish, which may replace the arrays.
        """
        return (self.dates.append, *(column.values.append for column in self.columns))

    def has_odd_values(self):
        return any(column.other for column in self.columns)

    def finish(self):
        """Put the bars in date order and note any repeated date."""
        dates = self.dates
        if not all(map(le, dates, islice(dates, 1, None))):
            order = sorted(range(len(dates)), key=dates.__getitem__)
            for column in self.columns:
                column.reorder(order)
            self.dates = dates = array("i", map(dates.__getitem__, order))
        self.repeated = any(map(eq, dates, islice(dates, 1, None)))


class Snapshot:
    """Everything the reader answers from one database, up to last_date.

    Dates passed in are ISO date text.
    """

    def __init__(self, db_path, last_date, series):
        self.last_date = last_date
        # The series whose trading days are kept (the market's restricted ones).
        self.series = tuple(series)
        self._stocks = {}
        # {symbol: the other names recorded in its source_symbol column}
        self._sources = {}
        # {symbol: day numbers on which it traded in one of the series}
        self._non_eq = {}
        # Day number to date text, one string shared by every bar of the day.
        self._text = {}
        # {(names, index symbol, max gap): day numbers of the bars that follow a gap}
        self._gaps = {}
        self._actions = sqlite3.connect(":memory:")
        try:
            uri = f"{Path(db_path).resolve().as_uri()}?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as conn:
                # One read transaction, so that all of it is of the same moment.
                conn.execute("BEGIN")
                self._load_bars(conn)
                self._load_non_eq(conn)
                self._load_actions(conn)
        except BaseException:
            self.close()
            raise

    def close(self):
        self._actions.close()
        self._stocks, self._sources, self._non_eq, self._text = {}, {}, {}, {}

    def check(self, as_of):
        """Refuse a date the copy does not reach."""
        if as_of > self.last_date:
            raise ValueError(
                f"{as_of} is after {self.last_date}, the last date loaded into memory"
            )

    def dates(self, symbol, first, last):
        """The dates of the symbol's bars from first (or "") to last."""
        stock = self._stocks.get(symbol)
        if stock is None:
            return []
        low = bisect_left(stock.dates, _number(first)) if first else 0
        high = bisect_right(stock.dates, _number(last))
        return [self._text[day] for day in stock.dates[low:high]]

    def symbols(self, as_of):
        """The symbols with at least one bar on or before as_of."""
        last = _number(as_of)
        return [name for name, stock in self._stocks.items() if stock.dates[0] <= last]

    def first_date(self, names, as_of):
        """The date of the earliest bar under any of the names, or None."""
        last = _number(as_of)
        found = [
            self._stocks[name].dates[0]
            for name in names
            if name in self._stocks and self._stocks[name].dates[0] <= last
        ]
        return self._text[min(found)] if found else None

    def gap_end(self, names, as_of, index_symbol, max_gap):
        """The date of the first bar after the last gap up to as_of, or None.

        A gap is two bars under the names with more than max_gap of the index's
        sessions between them. Found once per stock, for the whole copy.
        """
        key = (names, index_symbol, max_gap)
        ends = self._gaps.get(key)
        if ends is None:
            ends = self._gaps[key] = self._find_gaps(names, index_symbol, max_gap)
        position = bisect_right(ends, _number(as_of))
        return self._text[ends[position - 1]] if position else None

    def _find_gaps(self, names, index_symbol, max_gap):
        if len(names) == 1:
            stock = self._stocks.get(names[0])
            days = stock.dates if stock is not None else ()
        else:
            days = sorted({d for n in names if n in self._stocks for d in self._stocks[n].dates})
        index = self._stocks.get(index_symbol)
        sessions = index.dates if index is not None else ()
        ends = array("i")
        for before, after in zip(days, islice(days, 1, None)):
            # A gap of more sessions than max_gap is longer than that in days.
            if after - before > max_gap and (
                bisect_left(sessions, after) - bisect_right(sessions, before) > max_gap
            ):
                ends.append(after)
        return ends

    def may_repeat(self, names):
        """Whether these names together could have two bars on one date."""
        if len(names) > 1:
            return True
        return any(self._stocks[n].repeated for n in names if n in self._stocks)

    def dated_symbols(self, names, as_of):
        """(trade_date, symbol) of every bar up to as_of, by date, then symbol."""
        last = _number(as_of)
        found = []
        for name in names:
            stock = self._stocks.get(name)
            if stock is not None:
                high = bisect_right(stock.dates, last)
                found.extend((day, name) for day in stock.dates[:high])
        found.sort()
        return [(self._text[day], name) for day, name in found]

    def rows(self, names, first, as_of):
        """The bars under the names from first (or "") to as_of.

        Each is (trade_date, open, high, low, close, volume, symbol), ordered by
        date, then symbol. Where a stock holds an empty or oddly typed value,
        all its bars are given, so that such a value is met as it is on the file.
        """
        last = _number(as_of)
        if any(n in self._stocks and self._stocks[n].has_odd_values() for n in names):
            first = ""
        found = []
        for name in names:
            stock = self._stocks.get(name)
            if stock is None:
                continue
            low = bisect_left(stock.dates, _number(first)) if first else 0
            high = bisect_right(stock.dates, last)
            if low >= high:
                continue
            found.extend(
                zip(
                    [self._text[day] for day in stock.dates[low:high]],
                    *(column.get(low, high) for column in stock.columns),
                    [name] * (high - low),
                )
            )
        if len(names) > 1:
            found.sort(key=lambda row: (row[0], row[6]))
        return found

    def source_symbols(self, names):
        """The older names recorded for these symbols, whatever their date."""
        return [source for name in names for source in self._sources.get(name, ())]

    def traded_in_series(self, names, trade_date):
        """Whether any of the names traded in one of the series on the date."""
        day = _number(trade_date)
        for name in names:
            days = self._non_eq.get(name)
            if days is not None:
                position = bisect_left(days, day)
                if position < len(days) and days[position] == day:
                    return True
        return False

    def query_actions(self, sql, values):
        """The rows of a query on the corporate actions table."""
        return self._actions.execute(sql, values).fetchall()

    def _load_bars(self, conn):
        numbers = {}
        # {symbol: its appenders}, so that the usual bar costs no method lookups.
        adders = {}
        last = self.last_date
        # Every date is read: the recorded older names count whatever their date.
        for symbol, trade_date, source, open_, high, low, close, volume in conn.execute(
            "SELECT symbol, trade_date, source_symbol, open_raw, high_raw, low_raw, "
            "close_raw, volume_raw FROM market_data_lake"
        ):
            if source is not None and source != symbol:
                self._sources.setdefault(symbol, set()).add(source)
            if trade_date is None or trade_date > last:
                continue
            day = numbers.get(trade_date)
            if day is None:
                day = numbers[trade_date] = _stored_number(symbol, trade_date)
                self._text[day] = trade_date
            found = adders.get(symbol)
            if found is None:
                stock = self._stocks[symbol] = _Stock()
                found = adders[symbol] = stock.appenders()
            add_day, add_open, add_high, add_low, add_close, add_volume = found
            if (
                type(open_) is type(high) is type(low) is type(close) is float
                and type(volume) is int
            ):
                add_open(open_)
                add_high(high)
                add_low(low)
                add_close(close)
                add_volume(volume)
            else:
                # An empty or oddly typed value: each column sorts out its own.
                values = (open_, high, low, close, volume)
                for column, value in zip(self._stocks[symbol].columns, values):
                    column.append(value)
            add_day(day)
        # The appenders hold the arrays, which finish may replace: let them go.
        adders = found = None
        add_day = add_open = add_high = add_low = add_close = add_volume = None
        for stock in self._stocks.values():
            stock.finish()

    def _load_non_eq(self, conn):
        found = {}
        for symbol, trade_date in conn.execute(
            "SELECT symbol, trade_date FROM market_data_non_eq "
            f"WHERE series IN ({', '.join('?' * len(self.series))}) AND trade_date <= ?",
            (*self.series, self.last_date),
        ):
            try:
                day = _number(trade_date)
            except (TypeError, ValueError):
                continue
            # A date written any other way never equals a date asked for.
            if date.fromordinal(day).isoformat() == trade_date:
                found.setdefault(symbol, set()).add(day)
        self._non_eq = {name: array("i", sorted(days)) for name, days in found.items()}

    def _load_actions(self, conn):
        # The table first, then its indexes, so the queries run as on the file.
        layout = conn.execute(
            "SELECT sql FROM sqlite_master WHERE tbl_name = ? "
            "AND type IN ('table', 'index') AND sql IS NOT NULL "
            "ORDER BY type DESC",
            (_ACTIONS,),
        ).fetchall()
        for (statement,) in layout:
            self._actions.execute(statement)
        rows = conn.execute(
            f"SELECT * FROM {_ACTIONS} WHERE ex_date <= ?", (self.last_date,)
        )
        marks = ", ".join("?" * len(rows.description))
        self._actions.executemany(f"INSERT INTO {_ACTIONS} VALUES ({marks})", rows)
        self._actions.commit()


def _number(text):
    return date.fromisoformat(text).toordinal()


def _stored_number(symbol, trade_date):
    """The day number of a bar's date, which must be written as YYYY-MM-DD."""
    try:
        day = date.fromisoformat(trade_date)
    except (TypeError, ValueError):
        day = None
    if day is None or day.isoformat() != trade_date:
        raise ValueError(f"{symbol}: bar date {trade_date!r} is not YYYY-MM-DD")
    return day.toordinal()
