"""Read and strictly validate the shared config file."""

import math
import tomllib
from types import MappingProxyType


class ConfigError(ValueError):
    """The config file cannot be read or holds something that is not allowed."""


# Each rule is (type, allowed range in words, range test).
_PCT = (float, "from 0 to 100 inclusive", lambda v: 0 <= v <= 100)
_PCT_ABOVE_ZERO = (float, "above 0 and at most 100", lambda v: 0 < v <= 100)
_INR = (float, "0 or more", lambda v: v >= 0)
_ABOVE_ZERO = (float, "above 0", lambda v: v > 0)
_COUNT = (int, "a whole number of 1 or more", lambda v: v >= 1)
_COUNT_OR_ZERO = (int, "a whole number of 0 or more", lambda v: v >= 0)
_NUMBER = (float, "any number", lambda v: True)
_BOOL = (bool, "true or false", lambda v: True)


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
        "stt_buy_pct": _PCT,
        "stt_sell_pct": _PCT,
        "stamp_duty_buy_pct": _PCT,
        "exchange_txn_pct": _PCT,
        "sebi_fee_pct": _PCT,
        "gst_pct": _PCT,
        "dp_charge_per_sell_inr": _INR,
        "brokerage_per_order_inr": _INR,
    },
    "execution": {
        "entry_slippage_pct": _PCT,
        "exit_slippage_pct": _PCT,
        "max_entry_gap_up_pct": _PCT_ABOVE_ZERO,
    },
    "universe": {
        "adtv_window_days": _COUNT,
        "min_adtv_cr": _ABOVE_ZERO,
        "min_listing_age_trading_days": _COUNT,
        "exclude_surveillance": _BOOL,
    },
    "engine": {
        "stale_exit_sessions": _COUNT,
    },
    "scheduler": {
        "slots": _TIMES,
    },
    "ingestor": {
        "retry_wait_minutes": _INR,
        "max_retries": _COUNT_OR_ZERO,
        "today_from": _TIME,
        "download_pause_seconds": _INR,
        "download_tries": _COUNT,
    },
    "validation": {
        "min_trades": _COUNT,
        "min_expectancy_inr": _NUMBER,
        "min_profit_factor": _ABOVE_ZERO,
        "max_drawdown_pct": _PCT_ABOVE_ZERO,
        "min_alpha_pct": _NUMBER,
        "min_random_beaten_pct": _PCT,
        "random_runs": _COUNT,
    },
}


def load(path):
    """Return the config at `path` as a read-only mapping of read-only sections.

    Raises ConfigError if the file is missing, is not valid TOML, or does not
    hold exactly the expected sections and keys with allowed values.
    """
    try:
        with open(path, "rb") as file:
            data = tomllib.load(file)
    except OSError as error:
        raise ConfigError(f"{path}: cannot read the file: {error}") from error
    except ValueError as error:  # bad TOML or bad UTF-8
        raise ConfigError(f"{path}: not valid TOML: {error}") from error

    _check_names(path, data, _SCHEMA, "section", "")

    sections = {}
    for section, rules in _SCHEMA.items():
        table = data[section]
        if not isinstance(table, dict):
            raise ConfigError(f"{path}: {section} must be a section, got {table!r}")
        _check_names(path, table, rules, "key", f"{section}.")
        sections[section] = MappingProxyType(
            {
                key: _check_value(path, f"{section}.{key}", table[key], rule)
                for key, rule in rules.items()
            }
        )
    return MappingProxyType(sections)


def _check_names(path, found, expected, kind, prefix):
    """Require `found` to have exactly the names in `expected`."""
    # Unknown names go first, so that a typo is reported as it was written.
    for name in found:
        if name not in expected:
            raise ConfigError(f"{path}: unknown {kind} {prefix}{name}")
    for name in expected:
        if name not in found:
            raise ConfigError(f"{path}: missing {kind} {prefix}{name}")


def _check_value(path, name, value, rule):
    """Return `value` as the rule's type, or raise ConfigError."""
    kind, allowed, in_range = rule
    if kind is bool:
        if not isinstance(value, bool):
            raise ConfigError(f"{path}: {name} must be {allowed}, got {value!r}")
        return value
    if kind in (str, list):
        if not isinstance(value, kind) or not in_range(value):
            raise ConfigError(
                f"{path}: {name} must be {allowed}, got {value!r}"
            )
        return tuple(value) if kind is list else value
    accepted = (int,) if kind is int else (int, float)
    # bool is a subclass of int, so it has to be refused by name.
    if isinstance(value, bool) or not isinstance(value, accepted):
        needed = "a whole number" if kind is int else "a number"
        raise ConfigError(f"{path}: {name} must be {needed}, got {value!r}")
    try:
        number = kind(value)
        valid = math.isfinite(number) and in_range(number)
    except OverflowError:  # a whole number too large to become a decimal
        valid = False
    if not valid:
        raise ConfigError(f"{path}: {name} is out of range: {value!r}, allowed {allowed}")
    return number
