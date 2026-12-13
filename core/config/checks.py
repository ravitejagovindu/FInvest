"""The one checker behind the shared config and each market's own settings file.

A schema is {section: {key: rule}}; a rule is (type, allowed range in words,
range test). The checker refuses anything that is not exactly the schema, with
the error class the caller gives, and returns the values as read-only mappings.
"""

import math
import tomllib
from types import MappingProxyType

# Each rule is (type, allowed range in words, range test).
PCT = (float, "from 0 to 100 inclusive", lambda v: 0 <= v <= 100)
PCT_ABOVE_ZERO = (float, "above 0 and at most 100", lambda v: 0 < v <= 100)
NOT_NEGATIVE = (float, "0 or more", lambda v: v >= 0)
ABOVE_ZERO = (float, "above 0", lambda v: v > 0)
COUNT = (int, "a whole number of 1 or more", lambda v: v >= 1)
COUNT_OR_ZERO = (int, "a whole number of 0 or more", lambda v: v >= 0)
NUMBER = (float, "any number", lambda v: True)
BOOL = (bool, "true or false", lambda v: True)


def load(error, path, schema):
    """The file at path as a read-only mapping of read-only sections.

    Raises `error` (a ValueError subclass) if the file is missing, is not valid
    TOML, or does not hold exactly the sections and keys of schema with allowed
    values.
    """
    try:
        with open(path, "rb") as file:
            data = tomllib.load(file)
    except OSError as exc:
        raise error(f"{path}: cannot read the file: {exc}") from exc
    except ValueError as exc:  # bad TOML or bad UTF-8
        raise error(f"{path}: not valid TOML: {exc}") from exc

    check_names(error, path, data, schema, "section", "")

    sections = {}
    for section, rules in schema.items():
        table = data[section]
        if not isinstance(table, dict):
            raise error(f"{path}: {section} must be a section, got {table!r}")
        check_names(error, path, table, rules, "key", f"{section}.")
        sections[section] = MappingProxyType(
            {
                key: check_value(error, path, f"{section}.{key}", table[key], rule)
                for key, rule in rules.items()
            }
        )
    return MappingProxyType(sections)


def check_names(error, path, found, expected, kind, prefix):
    """Require `found` to have exactly the names in `expected`."""
    # Unknown names go first, so that a typo is reported as it was written.
    for name in found:
        if name not in expected:
            raise error(f"{path}: unknown {kind} {prefix}{name}")
    for name in expected:
        if name not in found:
            raise error(f"{path}: missing {kind} {prefix}{name}")


def check_value(error, path, name, value, rule):
    """Return `value` as the rule's type, or raise `error`."""
    kind, allowed, in_range = rule
    if kind is bool:
        if not isinstance(value, bool):
            raise error(f"{path}: {name} must be {allowed}, got {value!r}")
        return value
    if kind in (str, list):
        if not isinstance(value, kind) or not in_range(value):
            raise error(f"{path}: {name} must be {allowed}, got {value!r}")
        return tuple(value) if kind is list else value
    accepted = (int,) if kind is int else (int, float)
    # bool is a subclass of int, so it has to be refused by name.
    if isinstance(value, bool) or not isinstance(value, accepted):
        needed = "a whole number" if kind is int else "a number"
        raise error(f"{path}: {name} must be {needed}, got {value!r}")
    try:
        number = kind(value)
        valid = math.isfinite(number) and in_range(number)
    except OverflowError:  # a whole number too large to become a decimal
        valid = False
    if not valid:
        raise error(f"{path}: {name} is out of range: {value!r}, allowed {allowed}")
    return number
