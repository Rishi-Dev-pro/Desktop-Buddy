"""Platform-aware user-data, configuration, resource, and log path resolution."""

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


def is_frozen() -> bool:
    """Return True when executing from a frozen PyInstaller / compiled bundle."""
    return bool(getattr(sys, "frozen", False))


def get_bundle_root() -> Path:
    """Return the read-only root directory holding bundled Desktop Buddy assets.

    Distinguishes PyInstaller extraction/internal roots (``sys._MEIPASS`` /
    executable folder) cleanly from development repository checkouts so
    writable user data is never placed inside installation directories.
    """
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        exe_dir = Path(sys.executable).resolve().parent
        internal_dir = exe_dir / "_internal"
        if internal_dir.is_dir():
            return internal_dir
        return exe_dir

    resolved = Path(__file__).resolve()
    for idx in (3, 2, 1):
        if idx < len(resolved.parents):
            candidate = resolved.parents[idx]
            if (candidate / "assets").is_dir():
                return candidate
    if 3 < len(resolved.parents):
        return resolved.parents[3]
    return resolved.parent


def get_resource_path(*relative_parts: str) -> Path:
    """Resolve a bundled read-only resource relative path safely across source & frozen runs."""
    candidates: list[Path] = []
    bundle_root = get_bundle_root()
    candidates.append(bundle_root.joinpath(*relative_parts))

    if is_frozen():
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir.joinpath(*relative_parts))
        candidates.append((exe_dir / "_internal").joinpath(*relative_parts))

    resolved = Path(__file__).resolve()
    for idx in (3, 2):
        if idx < len(resolved.parents):
            candidates.append(resolved.parents[idx].joinpath(*relative_parts))

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def get_assets_dir() -> Path:
    """Return the read-only bundled ``assets`` directory."""
    return get_resource_path("assets")


def get_app_icon_path() -> Path | None:
    """Return existing application icon path (preferring ``.ico`` on Windows) if bundled."""
    names = ("desktop_buddy.ico", "desktop_buddy.png") if sys.platform == "win32" else ("desktop_buddy.png", "desktop_buddy.ico")
    for filename in names:
        candidate = get_resource_path("assets", "icons", filename)
        if candidate.is_file():
            return candidate
    return None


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
