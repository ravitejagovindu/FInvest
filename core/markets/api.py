"""The door to the markets: everything that differs per market is asked here."""

from functools import lru_cache
from types import MappingProxyType, SimpleNamespace

from .india import benchmark as _india_benchmark
from .india import clock as _india_clock
from .india import costs as _india_costs
from .india import feeds as _india_feeds
from .india import restricted as _india_restricted
from .india import settings as _india_settings
from .india import surveillance as _india_surveillance
from .india import units as _india_units

# The owner's market: its clock stamps records.
HOME = "india"

# A market file that cannot be read or holds something not allowed.
MarketConfigError = _india_settings.ConfigError


def names():
    """The markets there are."""
    return (HOME,)


def market(name):
    """The market's pieces, read-only. An unknown name raises ValueError."""
    if name != "india":
        raise ValueError(f"unknown market {name}")
    return _india()


@lru_cache(maxsize=None)
def _india():
    return _Market(
        name="india",
        folder="india",
        feeds=_india_feeds,
        settings=_india_settings.load(),
        clock=_india_clock,
        benchmark=MappingProxyType(
            {"symbol": _india_benchmark.SYMBOL, "name": _india_benchmark.NAME}
        ),
        buy_cost=_india_costs.buy_cost,
        sell_cost=_india_costs.sell_cost,
        cost_keys=_india_costs.COST_KEYS,
        restricted_series=_india_restricted.SERIES,
        surveillance_lists=_india_surveillance.LISTS,
        currency=MappingProxyType(
            {"code": _india_units.CURRENCY_CODE, "symbol": _india_units.CURRENCY_SYMBOL}
        ),
        turnover_unit=_india_units.TURNOVER_UNIT,
    )


class _Market(SimpleNamespace):
    """A market's pieces; its attributes cannot be changed."""

    def __setattr__(self, name, value):
        raise AttributeError("a market is read-only")

    def __delattr__(self, name):
        raise AttributeError("a market is read-only")

    def __init__(self, **pieces):
        for key, value in pieces.items():
            object.__setattr__(self, key, value)
