"""Privacy-first desktop activity awareness and workflow synchronization."""

from desktop_buddy.activity.config import (
    DEFAULT_ACTIVITY_AWARENESS_ENABLED,
    DEFAULT_ACTIVITY_POLL_INTERVAL_MS,
    DEFAULT_EXTENDED_INACTIVITY_THRESHOLD_SECONDS,
    DEFAULT_INACTIVITY_THRESHOLD_SECONDS,
    DEFAULT_RETURN_GREETING_COOLDOWN_SECONDS,
    DEFAULT_RETURN_GREETING_ENABLED,
    ActivitySettings,
    parse_activity_settings,
)
from desktop_buddy.activity.keyboard_input import RawInputKeyboardDetector
from desktop_buddy.activity.monitor import (
    DEFAULT_ACTIVE_IDLE_CUTOFF_SECONDS,
    DEFAULT_POLL_INTERVAL_MS,
    ActivityMonitor,
)
from desktop_buddy.activity.platform_idle import get_os_idle_seconds
from desktop_buddy.activity.state_manager import ActivityStateManager, UserActivityState
from desktop_buddy.activity.typing_cadence import TypingCadenceConfig, TypingCadenceEvaluator

__all__ = [
    "ActivityMonitor",
    "ActivitySettings",
    "ActivityStateManager",
    "DEFAULT_ACTIVE_IDLE_CUTOFF_SECONDS",
    "DEFAULT_ACTIVITY_AWARENESS_ENABLED",
    "DEFAULT_ACTIVITY_POLL_INTERVAL_MS",
    "DEFAULT_EXTENDED_INACTIVITY_THRESHOLD_SECONDS",
    "DEFAULT_INACTIVITY_THRESHOLD_SECONDS",
    "DEFAULT_POLL_INTERVAL_MS",
    "DEFAULT_RETURN_GREETING_COOLDOWN_SECONDS",
    "DEFAULT_RETURN_GREETING_ENABLED",
    "RawInputKeyboardDetector",
    "TypingCadenceConfig",
    "TypingCadenceEvaluator",
    "UserActivityState",
    "get_os_idle_seconds",
    "parse_activity_settings",
]
