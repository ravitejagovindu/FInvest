"""Backend settings: two environment variables, never written in code."""

import os
from typing import NamedTuple


class Settings(NamedTuple):
    data_dir: str
    api_key: str


def load():
    """Read the settings; raise RuntimeError naming each missing variable."""
    data_dir = os.environ.get("FINVEST_DATA_DIR", "")
    api_key = os.environ.get("FINVEST_API_KEY", "")
    missing = [
        name
        for name, value in (("FINVEST_DATA_DIR", data_dir), ("FINVEST_API_KEY", api_key))
        if not value
    ]
    if missing:
        raise RuntimeError("missing environment variable: " + ", ".join(missing))
    return Settings(data_dir, api_key)
