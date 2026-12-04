"""Tests for centralized rotating application logging."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from desktop_buddy.core.constants import LOG_BACKUP_COUNT, LOG_MAX_BYTES
from desktop_buddy.logging.logger import (
    configure_logging,
    log_shutdown,
    log_startup,
    shutdown_logging,
)


def test_logging_initialization_creates_log_file_with_rotation(tmp_path: Path) -> None:
    """configure_logging creates desktop_buddy.log with a RotatingFileHandler."""
    app_logger = configure_logging(app_data_dir=tmp_path, level="INFO")
    log_file = tmp_path / "logs" / "desktop_buddy.log"

    assert log_file.is_file()
    rotating_handlers = [
        handler for handler in app_logger.handlers if isinstance(handler, RotatingFileHandler)
    ]
    assert len(rotating_handlers) == 1
    assert rotating_handlers[0].maxBytes == LOG_MAX_BYTES
    assert rotating_handlers[0].backupCount == LOG_BACKUP_COUNT


def test_startup_warning_error_and_shutdown_are_logged(tmp_path: Path) -> None:
    """Startup, warnings, errors, and shutdown events are persisted to the log file."""
    app_logger = configure_logging(app_data_dir=tmp_path, level="INFO")
    log_startup(app_logger)
    app_logger.warning("sample warning message")
    app_logger.error("sample error message")
    log_shutdown(exit_code=0, app_logger=app_logger)
    shutdown_logging()

    log_file = tmp_path / "logs" / "desktop_buddy.log"
    content = log_file.read_text(encoding="utf-8")

    assert "INFO | desktop_buddy | Starting Desktop Buddy" in content
    assert "WARNING | desktop_buddy | sample warning message" in content
    assert "ERROR | desktop_buddy | sample error message" in content
    assert "INFO | desktop_buddy | Shutting down Desktop Buddy" in content


def test_log_rotation_creates_backup_files_and_caps_count(tmp_path: Path) -> None:
    """RotatingFileHandler rotates logs when exceeding max_bytes."""
    app_logger = configure_logging(
        app_data_dir=tmp_path,
        level="INFO",
        max_bytes=120,
        backup_count=2,
    )
    for idx in range(25):
        app_logger.info("log rotation test entry number %03d padding", idx)
    shutdown_logging()

    logs_dir = tmp_path / "logs"
    assert (logs_dir / "desktop_buddy.log").is_file()
    assert (logs_dir / "desktop_buddy.log.1").is_file()
    assert (logs_dir / "desktop_buddy.log.2").is_file()
    assert not (logs_dir / "desktop_buddy.log.3").exists()


def test_invalid_log_level_falls_back_to_info_without_duplicate_handlers(tmp_path: Path) -> None:
    """Invalid log levels fall back to INFO and repeated configuration deduplicates handlers."""
    first = configure_logging(app_data_dir=tmp_path, level="NOT_A_LEVEL")
    assert first.level == logging.INFO

    second = configure_logging(app_data_dir=tmp_path, level="DEBUG")
    assert second.level == logging.DEBUG
    assert len(second.handlers) == 1
