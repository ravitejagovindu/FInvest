"""The one list of strategies: each strategy's api module, and its description.

Every script and the backtest take their strategies from here. A strategy is
added by coding it and listing its module in MODULES; registering it in the
live accounts file is scripts.register_strategies' job.
"""

import hashlib
import json

from core.strategies.momentum_calm import api as momentum_calm

# Every strategy, as its api module.
MODULES = (momentum_calm,)


def modules():
    """Every strategy's api module, by strategy id."""
    return {module.ID: module for module in sorted(MODULES, key=lambda m: m.ID)}


def describe(module):
    """A strategy module's strategy_id, name, description, frequency and version.

    The version is the first 12 hex characters of the SHA-256 of the strategy id
    with its PARAMS and EXIT as JSON with sorted keys and no spaces.
    """
    settings = {"id": module.ID, "params": module.PARAMS, "exit": module.EXIT}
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
