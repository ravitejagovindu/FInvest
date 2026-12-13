"""Read and strictly validate the shared config file."""

from . import checks


class ConfigError(ValueError):
    """The config file cannot be read or holds something that is not allowed."""


_SCHEMA = {
    "execution": {
        "entry_slippage_pct": checks.PCT,
        "exit_slippage_pct": checks.PCT,
        "max_entry_gap_up_pct": checks.PCT_ABOVE_ZERO,
    },
    "engine": {
        "stale_exit_sessions": checks.COUNT,
    },
    "ingestor": {
        "retry_wait_minutes": checks.NOT_NEGATIVE,
        "max_retries": checks.COUNT_OR_ZERO,
        "download_pause_seconds": checks.NOT_NEGATIVE,
        "download_tries": checks.COUNT,
    },
    "validation": {
        "min_trades": checks.COUNT,
        "min_profit_factor": checks.ABOVE_ZERO,
        "max_drawdown_pct": checks.PCT_ABOVE_ZERO,
        "min_alpha_pct": checks.NUMBER,
        "min_random_beaten_pct": checks.PCT,
        "random_runs": checks.COUNT,
    },
}


def load(path):
    """Return the config at `path` as a read-only mapping of read-only sections.

    Raises ConfigError if the file is missing, is not valid TOML, or does not
    hold exactly the expected sections and keys with allowed values.
    """
    return checks.load(ConfigError, path, _SCHEMA)
