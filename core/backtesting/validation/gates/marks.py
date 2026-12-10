"""The gates' pass marks, read from the config's [validation] section."""

from pathlib import Path

from core.config import loader


def load(config_path=None):
    """The [validation] section of the config at config_path (default: the
    shared config) as a plain dict."""
    path = config_path or Path(loader.__file__).with_name("shared.toml")
    return dict(loader.load(path)["validation"])
