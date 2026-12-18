"""The sizing rules by name: the strategy chooses one in its SIZING setting."""

from .equal_weight import size_equal_weight
from .sizing import size_position

RISK = "risk"
EQUAL_WEIGHT = "equal_weight"

# The setting of a strategy that has no SIZING: size by risk, as always.
DEFAULT = {"rule": RISK, "params": {}}

_RULES = {
    RISK: lambda params, equity, risk_pct, entry, stop, cash: size_position(
        equity, risk_pct, entry, stop, cash
    ),
    EQUAL_WEIGHT: size_equal_weight,
}


def size(rule, params, equity, risk_pct, entry, stop, cash=None):
    """The Size of a position by the named rule (risk, or equal_weight).

    Raises ValueError for an unknown rule.
    """
    try:
        sizer = _RULES[rule]
    except KeyError:
        raise ValueError(f"unknown sizing rule {rule!r}; known: {sorted(_RULES)}") from None
    return sizer(params, equity, risk_pct, entry, stop, cash)
