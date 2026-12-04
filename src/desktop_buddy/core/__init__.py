"""Core application package for Desktop Buddy."""

from desktop_buddy.core.application import (
    ApplicationContext,
    initialize_application,
    run_application,
)
from desktop_buddy.core.constants import (
    APP_DATA_DIR_NAME,
    APP_IDENTIFIER,
    APP_NAME,
    APP_VERSION,
    DEFAULT_SETTINGS,
    PRIMARY_PLATFORM,
    SUPPORTED_PLATFORMS,
    get_platform_info,
)

__all__ = [
    "APP_DATA_DIR_NAME",
    "APP_IDENTIFIER",
    "APP_NAME",
    "APP_VERSION",
    "ApplicationContext",
    "DEFAULT_SETTINGS",
    "PRIMARY_PLATFORM",
    "SUPPORTED_PLATFORMS",
    "get_platform_info",
    "initialize_application",
    "run_application",
]
