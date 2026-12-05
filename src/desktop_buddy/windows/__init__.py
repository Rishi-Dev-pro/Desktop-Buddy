"""Windows desktop OS integration helpers (startup, single-instance, notifications)."""

from __future__ import annotations

from desktop_buddy.windows.notifications import (
    DesktopNotificationManager,
    NotificationPayload,
    SoundEffectPlayer,
    build_soft_chime_wav,
)
from desktop_buddy.windows.single_instance import SingleInstanceGuard
from desktop_buddy.windows.startup import (
    LEGACY_RUN_VALUE_NAMES,
    RUN_KEY_PATH,
    RUN_VALUE_NAME,
    RegistryBackend,
    StartupOperationResult,
    StartupStatus,
    Win32HkcuRunBackend,
    WindowsStartupManager,
    build_startup_command,
    is_ephemeral_runtime_path,
)

__all__ = [
    "LEGACY_RUN_VALUE_NAMES",
    "RUN_KEY_PATH",
    "RUN_VALUE_NAME",
    "DesktopNotificationManager",
    "NotificationPayload",
    "RegistryBackend",
    "SingleInstanceGuard",
    "SoundEffectPlayer",
    "StartupOperationResult",
    "StartupStatus",
    "Win32HkcuRunBackend",
    "WindowsStartupManager",
    "build_soft_chime_wav",
    "build_startup_command",
    "is_ephemeral_runtime_path",
]
