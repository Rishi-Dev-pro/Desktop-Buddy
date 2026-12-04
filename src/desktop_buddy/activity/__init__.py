"""Privacy-first desktop activity awareness and workflow synchronization."""

from desktop_buddy.activity.monitor import (
    DEFAULT_ACTIVE_IDLE_CUTOFF_SECONDS,
    DEFAULT_POLL_INTERVAL_MS,
    ActivityMonitor,
)
from desktop_buddy.activity.platform_idle import get_os_idle_seconds

__all__ = [
    "ActivityMonitor",
    "DEFAULT_ACTIVE_IDLE_CUTOFF_SECONDS",
    "DEFAULT_POLL_INTERVAL_MS",
    "get_os_idle_seconds",
]
