"""Read and strictly validate India's market.toml."""

from pathlib import Path

from core.config import checks


class ConfigError(ValueError):
    """The market file cannot be read or holds something that is not allowed."""


def _is_time(value):
    """True for an HH:MM text such as 19:30."""
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        return False
    hours, minutes = value[:2], value[3:]
    return (
        hours.isdigit()
        and minutes.isdigit()
        and int(hours) < 24
        and int(minutes) < 60
    )


_TIME = (str, "a time written HH:MM from 00:00 to 23:59", _is_time)
_TIMES = (
    list,
    "a non-empty list of times written HH:MM, each different",
    lambda v: len(v) > 0 and all(_is_time(t) for t in v) and len(set(v)) == len(v),
)

_SCHEMA = {
    "costs": {
        "stt_buy_pct": checks.PCT,
        "stt_sell_pct": checks.PCT,
        "stamp_duty_buy_pct": checks.PCT,
        "exchange_txn_pct": checks.PCT,
        "sebi_fee_pct": checks.PCT,
        "gst_pct": checks.PCT,
        "dp_charge_per_sell_inr": checks.NOT_NEGATIVE,
        "brokerage_per_order_inr": checks.NOT_NEGATIVE,
    },
    "universe": {
        "adtv_window_days": checks.COUNT,
        "min_adtv": checks.ABOVE_ZERO,
        "min_listing_age_trading_days": checks.COUNT,
        "exclude_surveillance": checks.BOOL,
        "min_price": checks.NOT_NEGATIVE,
        "max_gap_sessions": checks.COUNT_OR_ZERO,
    },
    "schedule": {
        "slots": _TIMES,
        "same_day": checks.BOOL,
        "today_from": _TIME,
    },
    "backtest": {
        "start_capital": checks.ABOVE_ZERO,
    },
    "validation": {
        "min_expectancy": checks.NUMBER,
    },
    "data": {
        "drop_overlapping_links": checks.BOOL,
    },
}

PATH = Path(__file__).with_name("market.toml")


def load(path=PATH):
    """The settings as a read-only mapping of read-only sections.

    Raises ConfigError if the file is missing, is not valid TOML, or does not
    hold exactly the expected sections and keys with allowed values.
    """
    return checks.load(ConfigError, path, _SCHEMA)
