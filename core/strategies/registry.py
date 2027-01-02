"""The one list of strategies: each strategy's api module, and its description.

Every script and the backtest take their strategies from here. A strategy is
added by coding it and listing its module in MODULES; registering it in the
live accounts file is scripts.register_strategies' job.
"""

import hashlib
import json
import math

from core.strategies.midcap_momentum import api as midcap_momentum
from core.strategies.momentum_calm import api as momentum_calm
from core.strategies.momentum_leaders import api as momentum_leaders
from core.strategies.step_down import api as step_down

# Every strategy, as its api module.
MODULES = (momentum_calm, momentum_leaders, midcap_momentum, step_down)


def modules():
    """Every strategy's api module, by strategy id."""
    return {module.ID: module for module in sorted(MODULES, key=lambda m: m.ID)}


def given_notes(module, as_of, market, universe, proposals, held=()):
    """The notes a strategy gives for a session, as {symbol: value}.

    A strategy may define notes(as_of, market, universe, proposals, held),
    called after propose with what propose returned and the symbols the
    accounts running it hold; it returns {symbol: value} for the
    stocks it has a note on (a value is anything json can write). A strategy
    without it gives none. The Engine carries a note to the stock's exit rule and
    reads none.
    """
    give = getattr(module, "notes", None)
    return {} if give is None else dict(give(as_of, market, universe, proposals, held))


def describe(module):
    """A strategy module's strategy_id, name, description, frequency and version.

    The version is the first 12 hex characters of the SHA-256 of the strategy id
    with its PARAMS and EXIT, and its SIZING and UNIVERSE when it defines them, as
    JSON with sorted keys and no spaces. A bad UNIVERSE raises ValueError.
    """
    universe(module, {})
    settings = {"id": module.ID, "params": module.PARAMS, "exit": module.EXIT}
    if hasattr(module, "SIZING"):
        settings["sizing"] = module.SIZING
    if hasattr(module, "UNIVERSE"):
        settings["universe"] = module.UNIVERSE
    text = json.dumps(settings, sort_keys=True, separators=(",", ":"))
    return {
        "strategy_id": module.ID,
        "name": module.NAME,
        "description": module.DESCRIPTION,
        "frequency": module.FREQUENCY,
        "version": hashlib.sha256(text.encode("utf-8")).hexdigest()[:12],
    }


def registry():
    """describe() for every strategy, by strategy_id."""
    return [describe(module) for module in modules().values()]


def sizing(module):
    """The sizing setting {"rule", "params"} of a strategy module: its SIZING, or
    sizing by risk when it has none."""
    return getattr(module, "SIZING", None) or {"rule": "risk", "params": {}}


# The universe settings a strategy may replace, each with its check.
_UNIVERSE_KEYS = {
    "min_adtv": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    and math.isfinite(v) and v > 0,
}


def universe(module, universe):
    """The market's universe settings with a strategy's own UNIVERSE over them.

    A strategy may define UNIVERSE, a dict of values that replace the market's
    values of the same name for that strategy only. Allowed: min_adtv, a number
    above 0 (in the market's turnover unit). Any other name or a bad value raises
    ValueError. A strategy without UNIVERSE gets the market's settings, unchanged.
    """
    own = getattr(module, "UNIVERSE", None)
    if own is None:
        return dict(universe)
    if not isinstance(own, dict):
        raise ValueError(f"{module.ID}: UNIVERSE must be a dict of universe settings")
    for key, value in own.items():
        if key not in _UNIVERSE_KEYS:
            allowed = ", ".join(sorted(_UNIVERSE_KEYS))
            raise ValueError(
                f"{module.ID}: UNIVERSE has {key!r}, which a strategy cannot set "
                f"(allowed: {allowed})"
            )
        if not _UNIVERSE_KEYS[key](value):
            raise ValueError(f"{module.ID}: UNIVERSE {key} must be a number above 0, not {value!r}")
    return {**universe, **own}
