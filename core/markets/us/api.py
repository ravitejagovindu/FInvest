"""The US market's contract with the door (core/markets/api.py): every piece the door needs."""

from types import MappingProxyType

from . import benchmark as _benchmark
from . import clock
from . import costs as _costs
from . import feeds
from . import restricted as _restricted
from . import settings as _settings
from . import surveillance as _surveillance
from . import units as _units

NAME = "us"
LABEL = "US"
FOLDER = "us"

settings = _settings.load()

benchmark = MappingProxyType({"symbol": _benchmark.SYMBOL, "name": _benchmark.NAME})

buy_cost = _costs.buy_cost
sell_cost = _costs.sell_cost

# The cost values of an account, in the order of the [costs] section: key, label,
# unit (pct for a percentage, money for an amount in the market's currency).
_LABELS = {
    "brokerage_per_order_usd": ("Brokerage per order", "money"),
    "sec_fee_pct": ("SEC fee on sells", "pct"),
    "finra_taf_per_share_usd": ("FINRA fee per share sold", "money"),
    "finra_taf_max_per_sell_usd": ("FINRA fee, most per sell", "money"),
}
COST_FIELDS = tuple(
    MappingProxyType({"key": key, "label": _LABELS[key][0], "unit": _LABELS[key][1]})
    for key in _costs.COST_KEYS
)

RESTRICTED_SERIES = _restricted.SERIES
SURVEILLANCE_LISTS = _surveillance.LISTS
RESTRICTION_LABEL = "Restricted"

TIME_ZONE = clock.ZONE_NAME

CURRENCY = MappingProxyType(
    {
        "code": _units.CURRENCY_CODE,
        "symbol": _units.CURRENCY_SYMBOL,
        "grouping": "western",
        "decimals": 2,
    }
)
TURNOVER_UNIT = _units.TURNOVER_UNIT
