"""The strategy's own numbers."""

ID = "momentum_calm"
NAME = "Momentum Calm"
FREQUENCY = "Monthly"
DESCRIPTION = ("Once a month, on the first trading day, it picks stocks with strong, "
               "steady gains over recent months, as many as the account's limits "
               "allow. Each buy gets a stop at least 8% below the price. The stop "
               "follows the highest close upward and never moves down. A position "
               "is sold on the day its price touches the stop.")
PARAMS = {"ret_long": 252, "ret_skip": 21, "min_closes": 240, "top_n": 25,
          "tie_adtv_sessions": 20, "calm_window": 252}
EXIT = {"rule": "trailing_atr_floor",
        "params": {"atr_mult": 3.0, "floor_pct": 8.0, "atr_period": 14}}
