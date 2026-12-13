"""The gates' pass marks: the config's [validation] section and the market's own."""

from pathlib import Path

from core.config import loader
from core.markets import api as markets


def load(config_path=None, market_name=markets.HOME):
    """The pass marks as a plain dict: the [validation] section of the config at
    config_path (default: the shared config), with the [validation] section of
    the market's own settings added."""
    path = config_path or Path(loader.__file__).with_name("shared.toml")
    return {**loader.load(path)["validation"], **markets.market(market_name).settings["validation"]}
