"""What every exit rule is given and hands back."""

from collections import namedtuple

ATR_UNAVAILABLE = "ATR_UNAVAILABLE"

# What a rule hands back for one day.
#   stop   the rule's standing stop price after today; the live stop itself
#          when the rule has none of its own to give. The engine never lowers
#          the live stop, so a lower price changes nothing.
#   sell   None, or the rule's reason code (a non-empty text): sell at the next
#          session's open.
#   state  the rule's state after today.
#   flags  a tuple of flag codes.
#   keep   with sell set: None sells the whole position; a number between 0 and
#          1 (neither included) keeps that fraction of the initial shares
#          (rounded up to a whole share) and sells the rest.
Step = namedtuple("Step", "stop sell state flags keep", defaults=(None,))

# A new position's stop price and its distance below the close.
InitialStop = namedtuple("InitialStop", "price distance")

# One day's bar, adjusted for splits and bonuses; volume is raw.
Bar = namedtuple("Bar", "date open high low close volume")

# The position as the rule sees it. days_held counts today. state is the
# rule's own state, as it stood before today.
Held = namedtuple("Held", "entry_date entry_price days_held live_stop state")

# The strategy's latest note for the stock: the date it was given and its value,
# which only the strategy and the rule understand.
Note = namedtuple("Note", "date value")

# Everything a rule is given each day. bars are the stock's recent bars, oldest
# first, the last one today's; today is the session's ISO date; note is a Note,
# or None when the strategy has given none for the stock.
Context = namedtuple("Context", "position bars today note")
