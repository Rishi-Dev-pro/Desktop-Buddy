"""Centralized application metadata, defaults, and platform constants."""

from __future__ import annotations

import platform
import sys
from typing import Any

APP_NAME: str = "Desktop Buddy"
APP_VERSION: str = "0.1.0"
APP_IDENTIFIER: str = "com.desktopbuddy.desktop"
APP_ORG_NAME: str = "DesktopBuddy"
APP_ORG_DOMAIN: str = "desktopbuddy.local"
APP_DATA_DIR_NAME: str = "DesktopBuddy"

PRIMARY_PLATFORM: str = "Windows"
SUPPORTED_PLATFORMS: tuple[str, ...] = ("win32",)
MIN_PYTHON_VERSION: tuple[int, int] = (3, 12)

CONFIG_FILENAME: str = "settings.json"
LOG_DIR_NAME: str = "logs"
LOG_FILENAME: str = "desktop_buddy.log"
LOG_MAX_BYTES: int = 1_048_576  # 1 MiB per log file
LOG_BACKUP_COUNT: int = 5

BUDDY_DEFAULT_WIDTH: int = 160
BUDDY_DEFAULT_HEIGHT: int = 160
BUDDY_EDGE_MARGIN: int = 24
BUDDY_DRAG_THRESHOLD: int = 4
DEFAULT_CHARACTER_ID: str = "default_buddy"

USER_NAME_MAX_LENGTH: int = 32
BUDDY_NAME_MAX_LENGTH: int = 32
DEFAULT_BUDDY_DISPLAY_NAME: str = "Mochi"
INTERACTION_PREFERENCES: tuple[str, ...] = ("quiet", "balanced", "very_interactive")
DEFAULT_INTERACTION_PREFERENCE: str = "balanced"

DEFAULT_SETTINGS: dict[str, Any] = {
    "schema_version": 1,
    "log_level": "INFO",
    "window_width": 480,
    "window_height": 320,
    "always_on_top": True,
    "buddy_visible": True,
    "buddy_position": None,
    "onboarding_completed": False,
    "user_name": "",
    "character_id": DEFAULT_CHARACTER_ID,
    "character_display_name": DEFAULT_BUDDY_DISPLAY_NAME,
    "start_with_windows": False,
    "interaction_preference": DEFAULT_INTERACTION_PREFERENCE,
}


def get_platform_info() -> dict[str, Any]:
    """Return non-sensitive runtime and platform support metadata."""
    return {
        "current_platform": sys.platform,
        "system": platform.system(),
        "primary_platform": PRIMARY_PLATFORM,
        "supported_platforms": SUPPORTED_PLATFORMS,
        "is_primary_platform": sys.platform in SUPPORTED_PLATFORMS,
        "python_version": platform.python_version(),
    }
