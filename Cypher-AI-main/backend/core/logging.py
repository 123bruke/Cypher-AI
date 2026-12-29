"""Centralized logging configuration for Cypher-AI backend."""
import logging
import sys
from typing import Optional

from backend.core.request_context import get_request_id
from backend.core.settings import get_settings


class RequestIdFilter(logging.Filter):
    """Add the current request id to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


def setup_logging(log_level_override: Optional[str] = None) -> None:
    """Configure root logger with JSON-style formatting.

    Reads log level from settings, or uses override for testing.
    """
    settings = get_settings()
    level_name = log_level_override or settings.log_level
    level = getattr(logging, level_name.upper(), logging.INFO)

    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(request_id)s | %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(fmt=fmt, datefmt=datefmt))
    handler.addFilter(RequestIdFilter())

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers = [handler]

    # Suppress noisy third-party logs unless debugging
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "starlette"):
        lg = logging.getLogger(name)
        lg.setLevel(logging.WARNING if level == logging.INFO else logging.DEBUG)


def get_logger(name: str) -> logging.Logger:
    """Return a logger for the given module name."""
    return logging.getLogger(name)
