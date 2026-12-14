"""US trading costs: no brokerage, and on sells the SEC fee and the FINRA fee."""

COST_KEYS = (
    "brokerage_per_order_usd",
    "sec_fee_pct",
    "finra_taf_per_share_usd",
    "finra_taf_max_per_sell_usd",
)


def buy_cost(value, costs, shares=None):
    """The charges on a buy order, in dollars: the brokerage only."""
    return costs["brokerage_per_order_usd"]


def sell_cost(value, costs, shares=None):
    """The charges on a sell order of the given value and share count, in dollars:
    the SEC fee on the sale value, the FINRA trading activity fee per share (at
    most the cap per sell) and the brokerage."""
    if shares is None:
        raise ValueError("the US sell cost needs the number of shares")
    return (
        value * costs["sec_fee_pct"] / 100
        + min(shares * costs["finra_taf_per_share_usd"], costs["finra_taf_max_per_sell_usd"])
        + costs["brokerage_per_order_usd"]
    )
