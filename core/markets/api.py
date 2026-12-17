"""The door to the markets: everything that differs per market is asked here.

The markets there are come from markets.toml (next to this file); each is loaded
from the folder of the same name (core/markets/<name>/) through that folder's own
api.py. Nothing outside core/markets imports the files behind this one.
"""

import importlib
import re
import tomllib
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

from . import feeds_contract

# The pieces a market folder's api.py must have.
CONTRACT = (
    "NAME", "LABEL", "FOLDER", "settings", "clock", "benchmark", "buy_cost", "sell_cost",
    "COST_FIELDS", "RESTRICTED_SERIES", "SURVEILLANCE_LISTS", "RESTRICTION_LABEL",
    "CURRENCY", "TURNOVER_UNIT", "TIME_ZONE", "feeds",
)
_UNITS = ("pct", "money")
_GROUPINGS = ("indian", "western")
_NAME = re.compile(r"[a-z][a-z0-9_]*")


class MarketConfigError(ValueError):
    """The market list or a market folder cannot be loaded."""


class _Market(SimpleNamespace):
    """A market's pieces; its attributes cannot be changed."""

    def __setattr__(self, name, value):
        raise AttributeError("a market is read-only")

    def __delattr__(self, name):
        raise AttributeError("a market is read-only")

    def __init__(self, **pieces):
        for key, value in pieces.items():
            object.__setattr__(self, key, value)


def load(list_path=None, package=__package__):
    """The enabled markets from the list file: (names in order, {name: market}).

    package is the package that holds the market folders. Raises MarketConfigError
    for an unreadable list, an empty list, a duplicate or badly written name, a
    name with no folder, or a folder whose api.py lacks a piece of the contract.
    """
    path = Path(list_path) if list_path is not None else Path(__file__).with_name("markets.toml")
    try:
        with open(path, "rb") as file:
            data = tomllib.load(file)
    except OSError as error:
        raise MarketConfigError(f"{path}: cannot read the file: {error}") from error
    except ValueError as error:
        raise MarketConfigError(f"{path}: not valid TOML: {error}") from error
    if set(data) != {"enabled"}:
        raise MarketConfigError(f"{path}: the file must hold exactly one key, enabled")
    enabled = data["enabled"]
    if not isinstance(enabled, list) or not enabled:
        raise MarketConfigError(f"{path}: enabled must be a non-empty list of market names")
    names = []
    for name in enabled:
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise MarketConfigError(f"{path}: {name!r} is not a market name (lower case letters, digits, _)")
        if name in names:
            raise MarketConfigError(f"{path}: the market {name} is listed twice")
        names.append(name)
    folder_root = path.parent
    found = {}
    for name in names:
        if not (folder_root / name / "api.py").is_file():
            raise MarketConfigError(f"{path}: no market folder {folder_root / name} with an api.py")
        found[name] = _build(name, package)
    return tuple(names), found


def _build(name, package):
    try:
        module = importlib.import_module(f"{package}.{name}.api")
    except ValueError as error:  # a folder's own settings refused
        raise MarketConfigError(f"market {name}: {error}") from error
    except ImportError as error:
        raise MarketConfigError(f"market {name}: its api.py cannot be loaded: {error}") from error
    missing = [piece for piece in CONTRACT if not hasattr(module, piece)]
    if missing:
        raise MarketConfigError(f"market {name}: api.py lacks {', '.join(missing)}")
    if module.NAME != name or module.FOLDER != name:
        raise MarketConfigError(f"market {name}: NAME and FOLDER must both be {name!r}")
    fields = tuple(module.COST_FIELDS)
    keys = tuple(field["key"] for field in fields)
    if (
        not fields
        or len(set(keys)) != len(keys)
        or any(f["unit"] not in _UNITS or not f["label"] for f in fields)
    ):
        raise MarketConfigError(
            f"market {name}: COST_FIELDS must be a list of different keys, each with a label and unit pct or money"
        )
    currency = module.CURRENCY
    if (
        not all(currency.get(k) not in (None, "") for k in ("code", "symbol"))
        or currency.get("grouping") not in _GROUPINGS
        or not isinstance(currency.get("decimals"), int)
    ):
        raise MarketConfigError(
            f"market {name}: CURRENCY needs code, symbol, grouping (indian or western) and decimals"
        )
    unit = module.TURNOVER_UNIT
    if (
        not isinstance(unit, dict)
        or set(unit) != {"name", "size"}
        or not isinstance(unit["name"], str)
        or not unit["name"]
        or isinstance(unit["size"], bool)
        or not isinstance(unit["size"], int)
        or unit["size"] < 1
    ):
        raise MarketConfigError(
            f"market {name}: TURNOVER_UNIT must be {{'name': a text, 'size': a whole number of 1 or more}}"
        )
    if not isinstance(module.TIME_ZONE, str) or not module.TIME_ZONE:
        raise MarketConfigError(f"market {name}: TIME_ZONE must be a zone name such as Asia/Kolkata")
    unfit = feeds_contract.missing(module.feeds)
    if unfit:
        raise MarketConfigError(f"market {name}: its feed lacks {', '.join(unfit)}")
    lists = tuple(module.SURVEILLANCE_LISTS)
    return _Market(
        name=name,
        label=module.LABEL,
        folder=module.FOLDER,
        feeds=module.feeds,
        settings=module.settings,
        clock=module.clock,
        time_zone=module.TIME_ZONE,
        benchmark=MappingProxyType(dict(module.benchmark)),
        buy_cost=module.buy_cost,
        sell_cost=module.sell_cost,
        cost_fields=fields,
        cost_keys=keys,
        restricted_series=module.RESTRICTED_SERIES,
        surveillance_lists=lists,
        has_lists=bool(lists),
        restriction_label=module.RESTRICTION_LABEL,
        currency=MappingProxyType(dict(currency)),
        turnover_unit=MappingProxyType(dict(unit)),
    )


_NAMES, _MARKETS = load()

# The owner's market: the first one enabled; its clock stamps records.
HOME = _NAMES[0]


def names():
    """The markets there are, in the order of markets.toml."""
    return _NAMES


def market(name):
    """The market's pieces, read-only. An unknown name raises ValueError."""
    try:
        return _MARKETS[name]
    except (KeyError, TypeError):
        raise ValueError(f"unknown market {name}") from None


def today_from(the_market):
    """The market's time (HH:MM) from which today's session counts as due: its
    [schedule] today_from when its same_day is true, else "24:00" (never)."""
    schedule = the_market.settings["schedule"]
    return schedule["today_from"] if schedule["same_day"] else "24:00"


# Round 5b: a market can be set up by typing its name, before it is enabled.
# A typed name: a lower case letter first, then lower case letters, digits or _,
# 2 to 31 characters. A name Windows keeps for devices cannot be a folder.
_TYPED = re.compile(r"[a-z][a-z0-9_]{1,30}")
_DEVICES = frozenset({"con", "prn", "aux", "nul"}
                     | {f"com{n}" for n in range(1, 10)} | {f"lpt{n}" for n in range(1, 10)})
_ROOT = Path(__file__).parent


def valid_name(name):
    """Whether name can be typed as a market name."""
    return isinstance(name, str) and _TYPED.fullmatch(name) is not None and name not in _DEVICES


def _own_folder(name):
    return valid_name(name) and (_ROOT / name / "api.py").is_file()


def sources():
    """The names whose folder (core/markets/<name>/) meets the contract, enabled
    or not, in alphabetical order. A folder that fails the contract is left out;
    that is an error only for an enabled market (see load)."""
    importlib.invalidate_caches()
    found = []
    for entry in sorted(_ROOT.iterdir()):
        if entry.is_dir() and _own_folder(entry.name):
            try:
                _build(entry.name, __package__)
            except Exception:
                continue
            found.append(entry.name)
    return tuple(found)


def has_source(name):
    """Whether name is a market with a source (see sources)."""
    return name in _MARKETS or name in sources()


def source(name):
    """The market's pieces, read-only, whether it is enabled or not (the market
    must have a source). A name with none raises ValueError."""
    if isinstance(name, str) and name in _MARKETS:
        return _MARKETS[name]
    if not _own_folder(name):
        raise ValueError(f"market {name} has no source")
    importlib.invalidate_caches()
    try:
        return _build(name, __package__)
    except Exception as error:
        raise ValueError(f"market {name} has no source: {error}") from error
