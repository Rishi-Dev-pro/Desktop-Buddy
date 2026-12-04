"""Platform-aware user-data, configuration, and log path resolution."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from desktop_buddy.core.constants import (
    APP_DATA_DIR_NAME,
    CONFIG_FILENAME,
    LOG_DIR_NAME,
    LOG_FILENAME,
)


def get_app_data_dir(app_data_dir: Path | str | None = None) -> Path:
    """Return the per-user Desktop Buddy application data directory.

    On Windows this resolves to ``%LOCALAPPDATA%/DesktopBuddy`` so user config
    and logs never live inside the application installation directory.
    """
    if app_data_dir is not None:
        return Path(app_data_dir)

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base_dir = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return base_dir / APP_DATA_DIR_NAME

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DATA_DIR_NAME

    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    base_dir = Path(xdg_data_home) if xdg_data_home else Path.home() / ".local" / "share"
    return base_dir / APP_DATA_DIR_NAME


def get_config_file_path(app_data_dir: Path | str | None = None) -> Path:
    """Return the path to the JSON user settings file."""
    return get_app_data_dir(app_data_dir) / CONFIG_FILENAME


def get_logs_dir(app_data_dir: Path | str | None = None) -> Path:
    """Return the directory where rotating application log files are stored."""
    return get_app_data_dir(app_data_dir) / LOG_DIR_NAME


def get_log_file_path(app_data_dir: Path | str | None = None) -> Path:
    """Return the path to the primary rotating log file."""
    return get_logs_dir(app_data_dir) / LOG_FILENAME
