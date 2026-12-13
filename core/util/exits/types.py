"""What every exit rule hands back: the flag, the step and the starting stop."""

from collections import namedtuple

ATR_UNAVAILABLE = "ATR_UNAVAILABLE"

# new_stop is None when the live stop does not change.
Step = namedtuple("Step", "new_stop state flags")

# A new position's stop price and its distance below the close.
InitialStop = namedtuple("InitialStop", "price distance")
