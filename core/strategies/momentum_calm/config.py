"""The strategy's own numbers."""

ID = "momentum_calm"
PARAMS = {"ret_long": 252, "ret_skip": 21, "min_closes": 240, "top_n": 25,
          "tie_adtv_sessions": 20, "calm_window": 252}
EXIT = {"rule": "trailing_atr_floor",
        "params": {"atr_mult": 3.0, "floor_pct": 8.0, "atr_period": 14}}
