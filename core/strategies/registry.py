"""The one list of strategies: each strategy's api module, and its description.

Every script and the backtest take their strategies from here. A strategy is
added by coding it and listing its module in MODULES; registering it in the
live accounts file is scripts.register_strategies' job.
"""

import hashlib
import json

from core.strategies.momentum_calm import api as momentum_calm
from core.strategies.momentum_leaders import api as momentum_leaders

# Every strategy, as its api module.
MODULES = (momentum_calm, momentum_leaders)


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
    with its PARAMS and EXIT, and its SIZING when it defines one, as JSON with
    sorted keys and no spaces.
    """
    settings = {"id": module.ID, "params": module.PARAMS, "exit": module.EXIT}
    if hasattr(module, "SIZING"):
        settings["sizing"] = module.SIZING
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
