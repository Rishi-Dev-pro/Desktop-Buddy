"""Centralized rotating application logging for Desktop Buddy."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from desktop_buddy.core.constants import (
    APP_NAME,
    APP_VERSION,
    LOG_BACKUP_COUNT,
    LOG_MAX_BYTES,
    get_platform_info,
)
from desktop_buddy.utils.paths import get_log_file_path

ROOT_LOGGER_NAME = "desktop_buddy"
LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _resolve_log_level(level: int | str) -> tuple[int, str | None]:
    """Normalize a configured log level, falling back to INFO if invalid."""
    if isinstance(level, bool):
        return logging.INFO, f"Invalid boolean log level {level!r}; defaulting to INFO."

    if isinstance(level, int):
        if level in (
            logging.CRITICAL,
            logging.ERROR,
            logging.WARNING,
            logging.INFO,
            logging.DEBUG,
            logging.NOTSET,
        ):
            return level, None
        return logging.INFO, f"Unsupported numeric log level {level}; defaulting to INFO."

    if isinstance(level, str):
        candidate = level.strip().upper()
        mapping = logging.getLevelNamesMapping()
        if candidate in mapping:
            return mapping[candidate], None
        return logging.INFO, f"Unknown log level {level!r}; defaulting to INFO."

    return logging.INFO, f"Unsupported log level type {type(level).__name__}; defaulting to INFO."


def shutdown_logging() -> None:
    """Flush and close all handlers attached to the Desktop Buddy logger."""
    app_logger = logging.getLogger(ROOT_LOGGER_NAME)
    for handler in list(app_logger.handlers):
        app_logger.removeHandler(handler)
        try:
            handler.flush()
        except (OSError, ValueError):
            # Logger handlers are being torn down during shutdown; avoid recursive logging.
            pass
        try:
            handler.close()
        except (OSError, ValueError):
            pass


def configure_logging(
    log_file: Path | str | None = None,
    *,
    app_data_dir: Path | str | None = None,
    level: int | str = "INFO",
    max_bytes: int = LOG_MAX_BYTES,
    backup_count: int = LOG_BACKUP_COUNT,
    enable_console: bool = False,
) -> logging.Logger:
    """Configure rotating file logging inside the user application-data directory."""
    resolved_log_file = Path(log_file) if log_file is not None else get_log_file_path(app_data_dir)
    resolved_log_file.parent.mkdir(parents=True, exist_ok=True)

    resolved_level, warning_message = _resolve_log_level(level)

    shutdown_logging()

    app_logger = logging.getLogger(ROOT_LOGGER_NAME)
    app_logger.setLevel(resolved_level)
    app_logger.propagate = True

    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

    file_handler = RotatingFileHandler(
        resolved_log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(resolved_level)
    file_handler.setFormatter(formatter)
    app_logger.addHandler(file_handler)

    if enable_console and sys.stderr is not None:
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(resolved_level)
        console_handler.setFormatter(formatter)
        app_logger.addHandler(console_handler)

    if warning_message is not None:
        app_logger.warning(warning_message)

    return app_logger


def log_startup(app_logger: logging.Logger | None = None) -> None:
    """Log non-sensitive application startup metadata."""
    target = app_logger or logging.getLogger(ROOT_LOGGER_NAME)
    info = get_platform_info()
    runtime = "frozen" if info.get("frozen") else "source"
    target.info(
        "Starting %s v%s (platform=%s, python=%s, runtime=%s)",
        APP_NAME,
        APP_VERSION,
        info["current_platform"],
        info["python_version"],
        runtime,
    )


def log_shutdown(exit_code: int = 0, app_logger: logging.Logger | None = None) -> None:
    """Log application shutdown status."""
    target = app_logger or logging.getLogger(ROOT_LOGGER_NAME)
    target.info("Shutting down %s v%s (exit_code=%s)", APP_NAME, APP_VERSION, exit_code)
