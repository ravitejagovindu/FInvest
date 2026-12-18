"""The strategy's own numbers."""

ID = "momentum_leaders"
NAME = "Momentum Leaders"
FREQUENCY = "Monthly"
DESCRIPTION = ("Once a month, on the first trading day, it looks at the 100 most-traded "
               "stocks and ranks them by the strongest, steadiest gains over the past "
               "year (leaving out the last month). It proposes a few more stocks than it "
               "holds, so a pick that cannot be bought is replaced by the next one. Each "
               "stock bought gets an equal share of the account (100 divided by the number "
               "held), so the account is nearly fully invested. A stock is held until a "
               "monthly review no longer picks it, and is then sold at the next "
               "open. Between reviews it buys from that month's list whenever a slot "
               "is free, and sells only at the review. An emergency stop, 10 times the stock's "
               "average daily range below the signal-day close, guards the position in between and never moves.")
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
# sessions in their average traded value; hold: stocks held at most (the account's
# max positions); spare: stocks proposed beyond hold, so a pick that cannot be bought
# is replaced by the next one; fill_daily: true buys from the last review's list on any
# day a slot is free, false buys only at the review.
PARAMS = {"ret_long": 252, "ret_skip": 21, "min_closes": 240, "universe_size": 100,
          "traded_sessions": 60, "hold": 15, "spare": 5,
          "fill_daily": False}
# The sizing rule: each stock gets 100 / slots percent of the account's equity (see core.util.risks).
SIZING = {"rule": "equal_weight", "params": {"slots": PARAMS["hold"]}}
# review_exit with a wide emergency stop that never moves (roughly 25 to 35% below the buy).
EXIT = {"rule": "review_exit", "params": {"atr_mult": 10.0, "atr_period": 14, "trailing": False}}
