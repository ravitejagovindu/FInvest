"""The strategy's own numbers."""

ID = "breakout"
NAME = "Breakout"
FREQUENCY = "Daily"
DESCRIPTION = ("On any session it looks for stocks whose adjusted close is above the "
               "highest close of the 252 sessions before it, and that had no such "
               "breakout in the 20 sessions before today. It ranks them by how much "
               "today's traded value exceeds the average of the 20 sessions before "
               "(the biggest jump first) and proposes the top 30. Each stock bought "
               "gets an equal share of the account (100 divided by the number held). "
               "The stop is 20% below the highest close since the buy; it follows "
               "the highest close upward and never moves down. A position is sold "
               "on the day its price touches the stop. Nothing is sold at any review.")
# The last date the settings were tuned on. Never moved; not part of the
# settings fingerprint.
TUNED_THROUGH = "2026-12-03"
# How far back each stock's bars are read, in calendar days. Not in PARAMS: it is
# not part of the settings fingerprint.
HISTORY_DAYS = 430
# The ATR period of the figure shown in a proposal's details. Not in PARAMS and not
# the exit rule's setting: the stop here is a percentage only.
DETAILS_ATR_PERIOD = 14
# high_sessions: a breakout is a close above the highest of this many closes before it;
# fresh_sessions: the sessions before today that must have had no breakout;
# value_sessions: the sessions in the traded-value average (the ratio's base and the tie-break);
# min_closes: of the stock's closes, at least this many must fall in the last
# high_sessions + fresh_sessions + 1 sessions of the market calendar;
# hold: stocks held at most; spare: stocks proposed beyond hold.
PARAMS = {"high_sessions": 252, "fresh_sessions": 20, "value_sessions": 20,
          "min_closes": 260, "hold": 20, "spare": 10}
# The sizing rule: each stock gets 100 / slots percent of the account's equity (see core.util.risks).
SIZING = {"rule": "equal_weight", "params": {"slots": PARAMS["hold"]}}
# The stop is floor_pct below the highest close since the buy; atr_mult 0 leaves the ATR out of it.
EXIT = {"rule": "trailing_atr_floor",
        "params": {"atr_mult": 0.0, "floor_pct": 20.0, "atr_period": 14}}
