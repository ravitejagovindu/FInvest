"""The feeds contract: what every market's feed (core/markets/<name>/feeds.py) must give.

A feed turns a market's own files and replies into the plain records below. The
daily ingestor knows only these records, never a market's file names, series or
index names. The door (core/markets/api.py) refuses a market whose feed lacks
any piece named here.

The day, as DayParts:
  tradable    rows of the stocks that may be bought: dicts with symbol, open, high,
              low, close, volume (whole), and any market extras (such as isin),
              which the ingestor does not store
  restricted  rows of the stocks that trade but are restricted (empty when the
              market has none): dicts with symbol, label, open, high, low, close,
              volume; optional isin, prev_close, trades, traded_value (None when
              the file has none). label is the market's name for the restriction
              (for India, the series)
  indexes     rows of the benchmark and any other index the market keeps: dicts
              with symbol, open, high, low, close
  source      the name of the price file the day came from
  index_source  where the index rows came from

Corporate actions come as a list of dicts: symbol, ex_date (ISO text),
action_type, numerator, denominator (None when the action has no ratio), note;
optionally evidence_tier and evidence (texts stored with the row; a row that has an
evidence_tier is skipped by the loader when the same split is already stored).

Symbol links come as a list of dicts: old_symbol, new_symbol, date (ISO text):
the renames of a stock in a span. A market whose feed stores each company's whole
history under its newest name, or that has no renames, returns none.

What the feed module holds:
  names       EXCHANGE, PRICE_SOURCE, ACTIONS_SOURCE, HOLIDAY_SOURCE (texts stored
              with the rows), Fetcher (the class that downloads), DayError (the
              error of a day that cannot be loaded, with .cause)
  functions   download_day(fetcher, day) -> DayParts, or raises DayError
              corporate_actions(fetcher, first, last) -> the list above
              symbol_links(fetcher, first, last) -> the list of renames above
              holidays(fetcher) -> ({YYYY-MM-DD: description}, last date in the reply)
              checks(day_parts, previous) -> (problems, notes)

checks gives the market's own verdict on a day: problems are texts that make the
day fail, notes are texts kept with the run without failing it. previous is
{"tradable": the stocks' row count of the session before, or None}.
"""

from collections import namedtuple

DayParts = namedtuple("DayParts", "tradable restricted indexes source index_source")

TRADABLE_FIELDS = ("symbol", "open", "high", "low", "close", "volume")
RESTRICTED_FIELDS = ("symbol", "label", "open", "high", "low", "close", "volume")
INDEX_FIELDS = ("symbol", "open", "high", "low", "close")
ACTION_FIELDS = ("symbol", "ex_date", "action_type", "numerator", "denominator", "note")
LINK_FIELDS = ("old_symbol", "new_symbol", "date")

NAMES = ("EXCHANGE", "PRICE_SOURCE", "ACTIONS_SOURCE", "HOLIDAY_SOURCE", "Fetcher", "DayError")
FUNCTIONS = ("download_day", "corporate_actions", "symbol_links", "holidays", "checks")


def missing(feed):
    """The pieces of the contract the feed module lacks, as names."""
    return [name for name in NAMES + FUNCTIONS if not hasattr(feed, name)]


def refusal(parts):
    """Why the day's parts are not in the contract's shape, or None.

    A general look only: the rows have their fields and numbers, and no symbol
    repeats among the tradable rows.
    """
    if not isinstance(parts, DayParts):
        return "the feed did not return DayParts"
    for name, rows, fields in (
        ("tradable", parts.tradable, TRADABLE_FIELDS),
        ("restricted", parts.restricted, RESTRICTED_FIELDS),
        ("indexes", parts.indexes, INDEX_FIELDS),
    ):
        for row in rows:
            absent = [field for field in fields if row.get(field) is None]
            if absent:
                return f"a {name} row lacks {', '.join(absent)}"
    symbols = [row["symbol"] for row in parts.tradable]
    if len(set(symbols)) != len(symbols):
        return "a symbol repeats among the tradable rows"
    return None
