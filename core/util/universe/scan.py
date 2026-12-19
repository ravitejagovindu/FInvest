"""The shared pass over all stocks: the ones eligible on a session."""

from datetime import date, timedelta

from core.data.market import reader

from .eligibility import is_eligible


def eligible_stocks(as_of, market, universe, history_days):
    """The stocks eligible on as_of, as [(symbol, bars)] in the reader's order.

    market is {"db_path", "ref_dir", "index_symbol"}; universe is {"adtv_window_days",
    "min_adtv", "turnover_unit_size", "min_listing_age_trading_days", "exclude_surveillance",
    "min_price", "max_gap_sessions", "surveillance"}. Each stock's bars run from history_days calendar days
    before as_of to as_of. A stock counts when it has bars, the last dated
    as_of, and passes is_eligible. Nothing is written.
    """
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    symbols = reader.symbols(db_path, ref_dir, as_of, market["index_symbol"])
    return _eligible(symbols, as_of, market, universe, history_days)


def eligible_among(symbols, as_of, market, universe, history_days):
    """As eligible_stocks, but only for the given symbols (in the order given).

    A symbol with no bar dated as_of, or that fails the eligibility check, is left out.
    """
    return _eligible(symbols, as_of, market, universe, history_days)


def _eligible(symbols, as_of, market, universe, history_days):
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    index_symbol, max_gap = market["index_symbol"], universe["max_gap_sessions"]
    index_first = reader.sessions(db_path, as_of, index_symbol=index_symbol)[0]
    start = date.fromisoformat(as_of) - timedelta(days=history_days)
    found = []
    for symbol in symbols:
        bars = reader.bars(
            db_path, ref_dir, symbol, as_of, start=start,
            max_gap=max_gap, index_symbol=index_symbol,
        )
        if not bars or bars[-1].trade_date != as_of:
            continue
        if not is_eligible(
            is_fund=reader.is_fund(ref_dir, symbol),
            first_bar=reader.first_bar_date(
                db_path, ref_dir, symbol, as_of, max_gap, index_symbol
            ),
            as_of=as_of,
            index_first=index_first,
            own_sessions=len(bars),
            closes=[bar.close_raw for bar in bars],
            volumes=[bar.volume_raw for bar in bars],
            min_listing_age_trading_days=universe["min_listing_age_trading_days"],
            adtv_window_days=universe["adtv_window_days"],
            min_adtv=universe["min_adtv"],
            turnover_unit_size=universe["turnover_unit_size"],
            symbol=symbol,
            surveillance=universe["surveillance"],
            exclude_surveillance=universe["exclude_surveillance"],
            min_price=universe["min_price"],
        ):
            continue
        found.append((symbol, bars))
    return found
