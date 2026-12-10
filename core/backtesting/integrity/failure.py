"""The record of one thing a check found wrong, and the money tolerance."""

from collections import namedtuple

# date and symbol are None where the failure is not about one.
Failure = namedtuple("Failure", "check date symbol message")

# Money comparisons allow this much, in rupees.
TOLERANCE = 0.01
