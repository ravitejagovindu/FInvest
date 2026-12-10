"""Backend settings: environment variables, never written in code."""

import os
from typing import NamedTuple


class Settings(NamedTuple):
    data_dir: str


def load():
    """Read the settings; raise RuntimeError when the backend must not start."""
    data_dir = os.environ.get("FINVEST_DATA_DIR", "")
    if not data_dir:
        raise RuntimeError("missing environment variable: FINVEST_DATA_DIR")
    return Settings(data_dir)
