import logging
import sys


def configure_logging(debug: bool = False) -> logging.Logger:
    """Configure structured standard-output logging for the backend service."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
    return logging.getLogger("ai_detective")
