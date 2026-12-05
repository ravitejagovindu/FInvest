"""The calm cut, the order and the top names."""

import statistics

from .config import PARAMS


def calm_cut(sigmas):
    """The median sigma and the symbols at or below it.

    sigmas is {symbol: sigma} and must not be empty.
    """
    median = statistics.median(sigmas.values())
    return median, [symbol for symbol, value in sigmas.items() if value <= median]


def top_ranked(entries):
    """The best top_n entries, best first, each as (rank, entry).

    Each entry has score, adtv and symbol. Highest score first; ties by higher
    traded value, then symbol. The first has rank top_n, the next one less.
    """
    top_n = PARAMS["top_n"]
    ordered = sorted(entries, key=lambda e: (-e.score, -e.adtv, e.symbol))
    return [(top_n - place, entry) for place, entry in enumerate(ordered[:top_n])]
