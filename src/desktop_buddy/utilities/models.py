"""Typed models, presets, and validated settings for Phase 07 companion utilities."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

logger = logging.getLogger("desktop_buddy.utilities.models")

TIMER_PRESET_MINUTES: tuple[int, ...] = (1, 5, 10, 15, 25, 30, 45, 60)

_HHMM_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class TimerState(StrEnum):
    """Lifecycle states for the shared countdown timer."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELED = "canceled"


@dataclass(frozen=True)
class AlarmEntry:
    """Represents one scheduled countdown or clock-time companion alarm."""

    alarm_id: str
    label: str
    trigger_wall_epoch: float
    kind: str = "duration"  # "duration" | "clock"
    active: bool = True
    fired: bool = False
    dismissed: bool = False


class FocusPhase(StrEnum):
    """Lifecycle phases of a Pomodoro-style focus session."""

    IDLE = "idle"
    FOCUS = "focus"
    BREAK = "break"
    PAUSED = "paused"
    COMPLETED = "completed"


@dataclass(frozen=True)
class FocusPreset:
    """Focus and break interval preset specification."""

    preset_id: str
    display_name: str
    focus_minutes: int
    break_minutes: int


DEFAULT_FOCUS_PRESETS: dict[str, FocusPreset] = {
    "classic": FocusPreset("classic", "Classic (25 / 5)", 25, 5),
    "long_focus": FocusPreset("long_focus", "Long Focus (50 / 10)", 50, 10),
    "short_focus": FocusPreset("short_focus", "Short Focus (15 / 3)", 15, 3),
    "custom": FocusPreset("custom", "Custom", 25, 5),
}


class TaskPriority(StrEnum):
    """Supported priority levels for daily companion tasks."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


def normalize_task_priority(value: Any) -> TaskPriority:
    """Parse a task priority value safely, falling back to NORMAL."""
    cleaned = str(value).strip().lower() if value is not None else ""
    for member in TaskPriority:
        if member.value == cleaned:
            return member
    return TaskPriority.NORMAL


def normalize_hhmm(value: Any, *, default: str | None = None) -> str | None:
    """Validate 24-hour ``HH:MM`` string cleanly; return ``default`` when invalid."""
    if value is None:
        return default
    cleaned = str(value).strip()
    if not cleaned:
        return default
    if _HHMM_PATTERN.match(cleaned):
        return cleaned
    return default


@dataclass(frozen=True)
class TaskItem:
    """Privacy-preserving local daily task record."""

    task_id: str
    title: str
    created_at_utc: str
    created_date: str
    due_time: str | None = None
    completed: bool = False
    completed_at_utc: str | None = None
    priority: TaskPriority = TaskPriority.NORMAL
    archived_date: str | None = None


@dataclass(frozen=True)
class UtilitySettings:
    """Validated user preferences for timers, focus, breaks, DND, and quiet hours."""

    default_focus_preset: str = "classic"
    custom_focus_minutes: int = 25
    custom_break_minutes: int = 5
    break_reminder_enabled: bool = True
    break_work_interval_minutes: int = 50
    break_duration_minutes: int = 5
    break_snooze_minutes: int = 5
    break_allow_during_focus: bool = False
    dnd_enabled: bool = False
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "07:00"
    timer_notifications_enabled: bool = True
    focus_notifications_enabled: bool = True
    sound_enabled: bool = False


def _coerce_bool(raw: Any, *, key: str, default: bool, log: logging.Logger) -> bool:
    if isinstance(raw, bool):
        return raw
    log.warning("Invalid boolean utility setting %s (%r); using %s.", key, raw, default)
    return default


def _coerce_int(
    raw: Any,
    *,
    key: str,
    default: int,
    minimum: int,
    maximum: int,
    log: logging.Logger,
) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        log.warning("Invalid integer utility setting %s (%r); using %d.", key, raw, default)
        return default
    clamped = max(minimum, min(maximum, raw))
    if clamped != raw:
        log.warning("Out-of-range utility setting %s=%d clamped to %d.", key, raw, clamped)
    return clamped


def parse_utility_settings(
    raw_settings: Mapping[str, Any] | None,
    *,
    app_logger: logging.Logger | None = None,
) -> UtilitySettings:
    """Load and validate Phase 07 utility preferences cleanly with safe fallbacks."""
    log = app_logger or logger
    data = raw_settings or {}

    raw_preset = str(data.get("utility_default_focus_preset", "classic")).strip().lower()
    preset = raw_preset if raw_preset in DEFAULT_FOCUS_PRESETS else "classic"

    custom_focus = _coerce_int(
        data.get("utility_custom_focus_minutes", 25),
        key="utility_custom_focus_minutes",
        default=25,
        minimum=1,
        maximum=240,
        log=log,
    )
    custom_break = _coerce_int(
        data.get("utility_custom_break_minutes", 5),
        key="utility_custom_break_minutes",
        default=5,
        minimum=1,
        maximum=120,
        log=log,
    )
    break_enabled = _coerce_bool(
        data.get("break_reminder_enabled", True),
        key="break_reminder_enabled",
        default=True,
        log=log,
    )
    break_work = _coerce_int(
        data.get("break_reminder_interval_minutes", 50),
        key="break_reminder_interval_minutes",
        default=50,
        minimum=5,
        maximum=240,
        log=log,
    )
    break_dur = _coerce_int(
        data.get("break_reminder_duration_minutes", 5),
        key="break_reminder_duration_minutes",
        default=5,
        minimum=1,
        maximum=60,
        log=log,
    )
    break_snooze = _coerce_int(
        data.get("break_reminder_snooze_minutes", 5),
        key="break_reminder_snooze_minutes",
        default=5,
        minimum=1,
        maximum=60,
        log=log,
    )
    break_during_focus = _coerce_bool(
        data.get("break_reminder_allow_during_focus", False),
        key="break_reminder_allow_during_focus",
        default=False,
        log=log,
    )
    dnd = _coerce_bool(
        data.get("utility_dnd_enabled", False),
        key="utility_dnd_enabled",
        default=False,
        log=log,
    )
    qh_enabled = _coerce_bool(
        data.get("utility_quiet_hours_enabled", False),
        key="utility_quiet_hours_enabled",
        default=False,
        log=log,
    )
    qh_start = normalize_hhmm(data.get("utility_quiet_hours_start"), default="22:00") or "22:00"
    qh_end = normalize_hhmm(data.get("utility_quiet_hours_end"), default="07:00") or "07:00"
    timer_notif = _coerce_bool(
        data.get("utility_timer_notifications_enabled", True),
        key="utility_timer_notifications_enabled",
        default=True,
        log=log,
    )
    focus_notif = _coerce_bool(
        data.get("utility_focus_notifications_enabled", True),
        key="utility_focus_notifications_enabled",
        default=True,
        log=log,
    )
    sound_enabled = _coerce_bool(
        data.get("utility_sound_enabled", False),
        key="utility_sound_enabled",
        default=False,
        log=log,
    )

    return UtilitySettings(
        default_focus_preset=preset,
        custom_focus_minutes=custom_focus,
        custom_break_minutes=custom_break,
        break_reminder_enabled=break_enabled,
        break_work_interval_minutes=break_work,
        break_duration_minutes=break_dur,
        break_snooze_minutes=break_snooze,
        break_allow_during_focus=break_during_focus,
        dnd_enabled=dnd,
        quiet_hours_enabled=qh_enabled,
        quiet_hours_start=qh_start,
        quiet_hours_end=qh_end,
        timer_notifications_enabled=timer_notif,
        focus_notifications_enabled=focus_notif,
        sound_enabled=sound_enabled,
    )
