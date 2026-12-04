"""Companion utilities: shared deadline timer, alarms, focus sessions, break reminders, and tasks."""

from desktop_buddy.utilities.break_reminder import (
    BreakReminderManager,
    BreakReminderPayload,
    is_in_quiet_hours,
)
from desktop_buddy.utilities.focus_session import FocusSessionManager, resolve_focus_preset
from desktop_buddy.utilities.models import (
    DEFAULT_FOCUS_PRESETS,
    TIMER_PRESET_MINUTES,
    AlarmEntry,
    FocusPhase,
    FocusPreset,
    TaskItem,
    TaskPriority,
    TimerState,
    UtilitySettings,
    normalize_hhmm,
    normalize_task_priority,
    parse_utility_settings,
)
from desktop_buddy.utilities.task_manager import (
    MAX_TASK_TITLE_LENGTH,
    TASKS_FILENAME,
    TaskManager,
    TaskValidationError,
)
from desktop_buddy.utilities.timer import (
    MAX_TIMER_SECONDS,
    AlarmScheduler,
    CountdownTimer,
    TimerValidationError,
    format_duration,
)

__all__ = [
    "AlarmEntry",
    "AlarmScheduler",
    "BreakReminderManager",
    "BreakReminderPayload",
    "CountdownTimer",
    "DEFAULT_FOCUS_PRESETS",
    "FocusPhase",
    "FocusPreset",
    "FocusSessionManager",
    "MAX_TASK_TITLE_LENGTH",
    "MAX_TIMER_SECONDS",
    "TASKS_FILENAME",
    "TIMER_PRESET_MINUTES",
    "TaskItem",
    "TaskManager",
    "TaskPriority",
    "TaskValidationError",
    "TimerState",
    "TimerValidationError",
    "UtilitySettings",
    "format_duration",
    "is_in_quiet_hours",
    "normalize_hhmm",
    "normalize_task_priority",
    "parse_utility_settings",
    "resolve_focus_preset",
]
