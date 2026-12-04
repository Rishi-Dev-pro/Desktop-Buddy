"""Logging package for Desktop Buddy."""

from desktop_buddy.logging.logger import (
    ROOT_LOGGER_NAME,
    configure_logging,
    log_shutdown,
    log_startup,
    shutdown_logging,
)

__all__ = [
    "ROOT_LOGGER_NAME",
    "configure_logging",
    "log_shutdown",
    "log_startup",
    "shutdown_logging",
]
