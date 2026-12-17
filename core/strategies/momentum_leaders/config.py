"""The strategy's own numbers."""

ID = "momentum_leaders"
NAME = "Momentum Leaders"
FREQUENCY = "Monthly"
DESCRIPTION = ("Once a month, on the first trading day, it looks at the 100 most-traded "
               "stocks and picks the 30 with the strongest, steadiest gains over the past "
               "year (leaving out the last month). A stock is held until a monthly review "
               "no longer picks it, and is then sold at the next open. A wide stop, 4 "
               "times the stock's average daily range below the signal-day close, guards "
               "the position in between and never moves.")
# The last date the settings were tuned on. Never moved; not part of the
# settings fingerprint.
TUNED_THROUGH = "2026-12-17"
# How far back each stock's bars are read, in calendar days. Not in PARAMS: it is
# not part of the settings fingerprint.
HISTORY_DAYS = 600
# The ATR period of the figure shown in a proposal's details. Not in PARAMS and not
# the exit rule's setting: the strategy reads no exit setting.
DETAILS_ATR_PERIOD = 14
# universe_size: the most-traded eligible stocks picked from; traded_sessions: the
# sessions in their average traded value; hold: stocks picked.
PARAMS = {"ret_long": 252, "ret_skip": 21, "min_closes": 240, "universe_size": 100,
          "traded_sessions": 60, "hold": 30}
EXIT = {"rule": "review_exit", "params": {"atr_mult": 4.0, "atr_period": 14, "trailing": False}}
