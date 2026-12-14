"""Trading costs: each market's own formula, asked through the door."""

from core.markets import api as markets


def buy_cost(value, costs, market_name, shares=None):
    """The charges on a buy order of the given value (and share count), in the
    market's currency."""
    return markets.market(market_name).buy_cost(value, costs, shares)


def sell_cost(value, costs, market_name, shares=None):
    """The charges on a sell order of the given value (and share count), in the
    market's currency."""
    return markets.market(market_name).sell_cost(value, costs, shares)
