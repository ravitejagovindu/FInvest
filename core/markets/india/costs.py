"""India's trading costs."""

COST_KEYS = (
    "stt_buy_pct",
    "stt_sell_pct",
    "stamp_duty_buy_pct",
    "exchange_txn_pct",
    "sebi_fee_pct",
    "gst_pct",
    "dp_charge_per_sell_inr",
    "brokerage_per_order_inr",
)


def buy_cost(value, costs, shares=None):
    """The charges on a buy order of the given value, in rupees (the share count is not used)."""
    return value * (
        costs["stt_buy_pct"] + costs["stamp_duty_buy_pct"]
    ) / 100 + _brokerage_and_fees(value, costs)


def sell_cost(value, costs, shares=None):
    """The charges on a sell order of the given value, in rupees (the share count is not used)."""
    return (
        value * costs["stt_sell_pct"] / 100
        + costs["dp_charge_per_sell_inr"]
        + _brokerage_and_fees(value, costs)
    )


def _brokerage_and_fees(value, costs):
    """Brokerage and exchange and SEBI fees, with GST on them."""
    fees = value * (costs["exchange_txn_pct"] + costs["sebi_fee_pct"]) / 100
    return (costs["brokerage_per_order_inr"] + fees) * (1 + costs["gst_pct"] / 100)
