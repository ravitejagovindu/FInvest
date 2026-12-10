"""Backend settings: environment variables, never written in code."""

import os
from typing import NamedTuple, Optional


class Settings(NamedTuple):
    data_dir: str
    # The backtest data folder a validation runs on (FINVEST_BACKTEST_DIR); None
    # when it is not set, and then a validation cannot be started.
    backtest_dir: Optional[str] = None


def load():
    """Read the settings; raise RuntimeError when the backend must not start."""
    data_dir = os.environ.get("FINVEST_DATA_DIR", "")
    if not data_dir:
        raise RuntimeError("missing environment variable: FINVEST_DATA_DIR")
    backtest_dir = os.environ.get("FINVEST_BACKTEST_DIR", "") or None
    return Settings(data_dir, backtest_dir)
