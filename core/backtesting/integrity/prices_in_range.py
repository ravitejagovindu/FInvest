"""Every fill priced within its day's bar, allowing for slippage."""

from core.data.market import reader

from .failure import TOLERANCE, Failure

CHECK = "prices_in_range"


def check(history, market, slippage_pct):
    """The fills priced outside their day's low and high."""
    db_path, ref_dir = market["db_path"], market["ref_dir"]
    found = []
    for fill in history["fills"]:
        bars = reader.bars(
            db_path, ref_dir, fill.symbol, fill.date, start=fill.date,
            overlap=market["rename_overlap"],
        )
        if not bars:  # a stale exit: no bar to compare with
            continue
        low = bars[-1].low * (1 - slippage_pct / 100)
        high = bars[-1].high * (1 + slippage_pct / 100)
        if not low - TOLERANCE <= fill.price <= high + TOLERANCE:
            found.append(
                Failure(
                    CHECK,
                    fill.date,
                    fill.symbol,
                    f"{fill.side} at {fill.price:.4f} is outside "
                    f"{low:.4f} to {high:.4f}",
                )
            )
    return found
