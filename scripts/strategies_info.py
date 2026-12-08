"""Strategy descriptions: name, text, frequency and a fingerprint of the settings."""

import hashlib
import json

from core.strategies.momentum_calm import api as momentum_calm

# Every strategy the runner knows.
_MODULES = (momentum_calm,)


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
    """describe() for every strategy the runner knows, by strategy_id."""
    return [describe(module) for module in sorted(_MODULES, key=lambda m: m.ID)]
