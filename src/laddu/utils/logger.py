"""Console logging with no log files or background workers."""

import logging


def configure_logging(level: str, debug: bool) -> None:
    """Send diagnostics to stderr and keep replies on stdout."""
    logging.basicConfig(
        level="DEBUG" if debug else level,
        format="%(levelname)s %(name)s - %(message)s",
    )
