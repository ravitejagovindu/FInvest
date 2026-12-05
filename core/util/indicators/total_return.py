"""Return between two closes."""


def total_return(later_close, earlier_close):
    """The return from the earlier close to the later one, as a fraction."""
    return later_close / earlier_close - 1
