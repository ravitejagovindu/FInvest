"""Whether a stock is eligible to be traded on a date.

Dates are ISO text (YYYY-MM-DD) or date objects.
"""

from .adtv import adtv_cr
from .listing_age import listing_age


def is_eligible(
    is_fund,
    first_bar,
    as_of,
    index_first,
    own_sessions,
    closes,
    volumes,
    min_listing_age_trading_days,
    adtv_window_days,
    min_adtv_cr,
    symbol=None,
    surveillance=None,
    exclude_surveillance=True,
):
    """Whether the stock is not a fund, is not under surveillance, is seasoned
    and trades enough value.

    is_fund must say whether it is a fund under any of its names. surveillance
    is the session's set of symbols on any NSE surveillance list (ASM or GSM),
    or None when the session has no complete snapshot; with exclude_surveillance
    true, a symbol in the set is not eligible. None excludes nothing.
    """
    if is_fund:
        return False
    if exclude_surveillance and surveillance is not None and symbol in surveillance:
        return False
    age = listing_age(first_bar, as_of, index_first, own_sessions)
    if age < min_listing_age_trading_days:
        return False
    traded = adtv_cr(closes, volumes, adtv_window_days)
    return traded is not None and traded > min_adtv_cr
