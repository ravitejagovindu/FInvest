"""The strategy's own numbers."""

ID = "momentum_calm"
NAME = "Momentum Calm"
FREQUENCY = "Monthly"
DESCRIPTION = ("Once a month, on the first trading day, it picks stocks with strong, "
               "steady gains over recent months. Through the rest of the month it buys "
               "from that list, on any day, those that closed above their price on the "
               "pick day, as many as the account's limits allow. Each buy gets a stop "
               "at least 8% below the price. The stop follows the highest close upward "
               "and never moves down. A position is sold on the day its price touches "
               "the stop.")
# The last date the settings were tuned on. Never moved; not part of the
# settings fingerprint.
TUNED_THROUGH = "2026-12-03"
# How far back each stock's bars are read, in calendar days. Not in PARAMS: it is
# not part of the settings fingerprint.
HISTORY_DAYS = 600
# The ATR period of the figure shown in a proposal's details. Not in PARAMS and not
# the exit rule's setting: the strategy reads no exit setting.
DETAILS_ATR_PERIOD = 14
# fill_daily: true also buys between reviews, from the month's review list; false buys only at the review.
PARAMS = {"ret_long": 252, "ret_skip": 21, "min_closes": 240, "top_n": 25,
          "tie_adtv_sessions": 20, "calm_window": 252,
          "fill_daily": True}
EXIT = {"rule": "trailing_atr_floor",
        "params": {"atr_mult": 3.0, "floor_pct": 8.0, "atr_period": 14}}
