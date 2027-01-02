"""The strategy's own numbers."""

ID = "step_down"
NAME = "Step-Down"
FREQUENCY = "Weekly"
DESCRIPTION = ("Once a month, on the first trading day of the month, "
               "it looks at the stocks ranked 101 to 250 by average traded value (a band of "
               "less-traded stocks just below the 100 most traded; the ranking is by traded "
               "value, not by company size) and ranks them by the strongest, steadiest gains "
               "over the past year (leaving out the last month). It proposes a few more stocks "
               "than it holds, so a pick that cannot be bought is replaced by the next one, and "
               "buys from that month's list whenever there is cash, 5% of the account at a time. "
               "A stock is not sold all at once. On the first trading day of each week it counts "
               "warning signs for every stock held: its close is below its 50-session average; "
               "its return over the last 63 sessions is lower than Nifty 50's; it is not in the "
               "latest monthly list; and (the fourth, counted by the exit rule) its close is 15% "
               "or more below its highest close since the buy. With 1, 2 or 3 signs the holding "
               "is sold down to three quarters, a half or a quarter of what was bought (rounded "
               "up to a whole share); with 4 signs all of it is sold. Fewer signs later change "
               "nothing, and nothing is bought back. An emergency stop, 10 times the stock's "
               "average daily range below the signal-day close, guards the position in between "
               "and never moves.")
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
# that average; hold: the slots of the sizing rule (each stock is 100 / hold percent
# of the account); spare: stocks proposed beyond hold, so a pick that cannot be bought
# is replaced by the next one; fill_daily: true buys from the last review's list on any
# day a slot is free, false buys only at the review; review_every_months: months
# between reviews (1, 3, 6 or 12; the review is on the first session of each month whose
# number minus 1 divides by it); average_sessions: the sessions in the average the close
# is compared with (first sign); compare_sessions: the sessions of the return compared
# with Nifty 50's (second sign).
PARAMS = {"ret_long": 252, "ret_skip": 21, "min_closes": 240, "rank_from": 101,
          "rank_to": 250, "traded_sessions": 60, "hold": 20, "spare": 10,
          "fill_daily": True, "review_every_months": 1,
          "average_sessions": 50, "compare_sessions": 63}
if PARAMS["review_every_months"] not in (1, 3, 6, 12):
    raise ValueError(
        f"{ID}: review_every_months must be 1, 3, 6 or 12, not {PARAMS['review_every_months']!r}"
    )
# The sizing rule: each stock gets 100 / slots percent of the account's equity (see
# core.util.risks); a buy that the cash cuts below min_fill_pct percent of that is refused.
SIZING = {"rule": "equal_weight", "params": {"slots": PARAMS["hold"], "min_fill_pct": 90}}
# step_down: a wide emergency stop that never moves, and the sale in parts by warning signs.
EXIT = {"rule": "step_down",
        "params": {"atr_mult": 10.0, "atr_period": 14, "peak_fall_pct": 15.0, "steps": 4}}
