"""The strategy's own numbers."""

ID = "midcap_momentum"
NAME = "Mid-cap Momentum"
FREQUENCY = "Quarterly"
DESCRIPTION = ("Once a quarter, on the first trading day of January, April, July and October, "
               "it looks at the stocks ranked 101 to 250 by average traded value (a band of "
               "less-traded stocks just below the 100 most traded; the ranking is by traded "
               "value, not by company size) and ranks them by the strongest, steadiest gains "
               "over the past year (leaving out the last month). It proposes a few more stocks "
               "than it holds, so a pick that cannot be bought is replaced by the next one. "
               "Each stock bought gets an equal share of the account (100 divided by the number "
               "held), so the account is nearly fully invested. A stock is held until a "
               "quarterly review no longer picks it, and is then sold at the next open. "
               "Between reviews it buys from that quarter's list whenever a slot is free, and "
               "sells only at the review. A stock whose traded value moves it out of the 101 to "
               "250 band is also not picked, so it is sold at the review. An emergency stop, 10 "
               "times the stock's average daily range below the signal-day close, guards the "
               "position in between and never moves.")
# The last date the settings were tuned on. Never moved; not part of the
# settings fingerprint.
TUNED_THROUGH = "2026-12-03"
# How far back each stock's bars are read, in calendar days. Not in PARAMS: it is
# not part of the settings fingerprint.
HISTORY_DAYS = 600
# The ATR period of the figure shown in a proposal's details. Not in PARAMS and not
# the exit rule's setting: the strategy reads no exit setting.
DETAILS_ATR_PERIOD = 14
# The universe settings this strategy replaces for itself (the market's are kept for
# every other setting): min_adtv, in the market's turnover unit (India: crore rupees).
UNIVERSE = {"min_adtv": 5.0}
# rank_from, rank_to: the pool is the eligible stocks ranked rank_from to rank_to
# (1 is the most traded) by average traded value; traded_sessions: the sessions in
# that average; hold: stocks held at most (the account's max positions); spare: stocks
# proposed beyond hold, so a pick that cannot be bought is replaced by the next one;
# fill_daily: true buys from the last review's list on any day a slot is free, false
# buys only at the review; review_every_months: months between reviews (1, 3, 6 or 12;
# the review is on the first session of each month whose number minus 1 divides by it).
PARAMS = {"ret_long": 252, "ret_skip": 21, "min_closes": 240, "rank_from": 101,
          "rank_to": 250, "traded_sessions": 60, "hold": 20, "spare": 10,
          "fill_daily": True, "review_every_months": 3}
if PARAMS["review_every_months"] not in (1, 3, 6, 12):
    raise ValueError(
        f"{ID}: review_every_months must be 1, 3, 6 or 12, not {PARAMS['review_every_months']!r}"
    )
# The sizing rule: each stock gets 100 / slots percent of the account's equity (see core.util.risks).
SIZING = {"rule": "equal_weight", "params": {"slots": PARAMS["hold"]}}
# review_exit with a wide emergency stop that never moves.
EXIT = {"rule": "review_exit", "params": {"atr_mult": 10.0, "atr_period": 14, "trailing": False}}
