"""Activity-aware break reminder scheduler respecting DND, quiet hours, focus, and cooldowns."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time as dt_time

from PySide6.QtCore import QObject, QTimer, Signal

from desktop_buddy.utilities.models import UtilitySettings, normalize_hhmm

logger = logging.getLogger("desktop_buddy.utilities.breaks")


@dataclass(frozen=True)
class BreakReminderPayload:
    """Information delivered when a break reminder becomes due."""

    work_minutes: int
    break_duration_minutes: int
    snooze_minutes: int


def is_in_quiet_hours(now_local: datetime, start_hhmm: str, end_hhmm: str) -> bool:
    """Return True if local wall clock lies inside ``[start_hhmm, end_hhmm)``."""
    start_s = normalize_hhmm(start_hhmm, default=None)
    end_s = normalize_hhmm(end_hhmm, default=None)
    if start_s is None or end_s is None or start_s == end_s:
        return False

    sh, sm = (int(x) for x in start_s.split(":"))
    eh, em = (int(x) for x in end_s.split(":"))
    cur_t = now_local.time().replace(second=0, microsecond=0)
    start_t = dt_time(sh, sm)
    end_t = dt_time(eh, em)

    if start_t < end_t:
        return start_t <= cur_t < end_t
    return cur_t >= start_t or cur_t < end_t


class BreakReminderManager(QObject):
    """Tracks active computer work stretches and schedules gentle non-intrusive break prompts."""

    reminder_triggered = Signal(object)  # BreakReminderPayload
    reminder_cleared = Signal()
    status_changed = Signal()

    def __init__(
        self,
        settings: UtilitySettings | None = None,
        *,
        is_focus_active_fn: Callable[[], bool] | None = None,
        is_cooldown_active_fn: Callable[[], bool] | None = None,
        monotonic_fn: Callable[[], float] | None = None,
        local_now_fn: Callable[[], datetime] | None = None,
        check_interval_ms: int = 5000,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings or UtilitySettings()
        self._is_focus_active = is_focus_active_fn or (lambda: False)
        self._is_cooldown_active = is_cooldown_active_fn or (lambda: False)
        self._monotonic = monotonic_fn or time.monotonic
        self._local_now = local_now_fn or datetime.now
        self._check_interval_ms = max(200, int(check_interval_ms))

        self._running: bool = False
        self._user_activity_state: str = "active_working"
        self._last_check_monotonic: float = self._monotonic()
        self._active_work_seconds: float = 0.0
        self._inactive_since_monotonic: float | None = None
        self._snoozed_until_monotonic: float | None = None
        self._pending_reminder: bool = False

        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(False)
        self._check_timer.timeout.connect(self.check)

    @property
    def settings(self) -> UtilitySettings:
        """Return active break reminder configuration."""
        return self._settings

    @property
    def timer_active(self) -> bool:
        """Return True while reminder evaluation QTimer is running."""
        return self._check_timer.isActive()

    @property
    def active_work_seconds(self) -> float:
        """Return accumulated continuous active-work seconds toward next break."""
        return self._active_work_seconds

    @property
    def pending_reminder(self) -> bool:
        """Return True when a break reminder awaits user dismiss or snooze."""
        return self._pending_reminder

    def set_activity_state(self, state: str) -> None:
        """Update coarse user activity state from Phase 06 ActivityStateManager."""
        cleaned = str(state or "active_working").strip().lower()
        now = self._monotonic()
        self._accumulate_elapsed(now)

        if cleaned == "extended_inactive":
            if self._inactive_since_monotonic is None:
                self._inactive_since_monotonic = now
        elif cleaned == "active_working":
            if self._inactive_since_monotonic is not None:
                away_seconds = max(0.0, now - self._inactive_since_monotonic)
                if away_seconds >= (self._settings.break_duration_minutes * 60.0):
                    # Natural away rest clears work streak cleanly.
                    self._active_work_seconds = 0.0
                    self._pending_reminder = False
                self._inactive_since_monotonic = None
        else:
            if cleaned == "short_inactive" and self._inactive_since_monotonic is None:
                self._inactive_since_monotonic = now

        self._user_activity_state = cleaned

    def apply_settings(self, settings: UtilitySettings) -> None:
        """Apply validated break reminder, DND, and quiet-hours settings dynamically."""
        self._settings = settings
        if not settings.break_reminder_enabled:
            self._pending_reminder = False
            self.stop()
        elif self._running and not self._check_timer.isActive():
            self._last_check_monotonic = self._monotonic()
            self._check_timer.start(self._check_interval_ms)
        self.status_changed.emit()

    def start(self) -> bool:
        """Begin periodic break checks when enabled; avoids duplicate timers."""
        self._running = True
        self._last_check_monotonic = self._monotonic()
        if not self._settings.break_reminder_enabled:
            self._check_timer.stop()
            return False
        if not self._check_timer.isActive():
            self._check_timer.start(self._check_interval_ms)
        return True

    def stop(self) -> None:
        """Pause periodic checks cleanly while keeping object state intact."""
        self._check_timer.stop()

    def shutdown(self) -> None:
        """Stop timers cleanly during application exit."""
        self._running = False
        self._check_timer.stop()

    def snooze(self, *, minutes: int | None = None) -> None:
        """Postpone the pending break reminder cleanly for ``minutes``."""
        snooze_m = (
            self._settings.break_snooze_minutes
            if minutes is None
            else max(1, min(60, int(minutes)))
        )
        self._pending_reminder = False
        self._snoozed_until_monotonic = self._monotonic() + (snooze_m * 60.0)
        self.reminder_cleared.emit()
        self.status_changed.emit()

    def dismiss(self) -> None:
        """Dismiss the pending reminder and start a fresh active-work interval."""
        self._pending_reminder = False
        self._snoozed_until_monotonic = None
        self._active_work_seconds = 0.0
        self._last_check_monotonic = self._monotonic()
        self.reminder_cleared.emit()
        self.status_changed.emit()

    def can_deliver_reminder(self) -> tuple[bool, str]:
        """Evaluate suppression rules (DND, quiet hours, inactivity, focus, cooldown)."""
        if not self._settings.break_reminder_enabled:
            return False, "disabled"
        if self._pending_reminder:
            return False, "already_pending"
        if self._settings.dnd_enabled:
            return False, "dnd"
        if self._settings.quiet_hours_enabled and is_in_quiet_hours(
            self._local_now(),
            self._settings.quiet_hours_start,
            self._settings.quiet_hours_end,
        ):
            return False, "quiet_hours"
        if self._user_activity_state in {"short_inactive", "extended_inactive", "disabled"}:
            return False, "inactive"
        if self._is_focus_active() and not self._settings.break_allow_during_focus:
            return False, "focus_active"
        if self._is_cooldown_active():
            return False, "cooldown"
        if self._snoozed_until_monotonic is not None and self._monotonic() < self._snoozed_until_monotonic:
            return False, "snoozed"
        return True, ""

    def check(self) -> BreakReminderPayload | None:
        """Update active work accumulation and trigger at most one reminder if due."""
        now = self._monotonic()
        self._accumulate_elapsed(now)

        if not self._settings.break_reminder_enabled:
            return None

        target_seconds = self._settings.break_work_interval_minutes * 60.0
        if self._active_work_seconds < target_seconds:
            return None

        allowed, _reason = self.can_deliver_reminder()
        if not allowed:
            return None

        self._pending_reminder = True
        self._snoozed_until_monotonic = None
        payload = BreakReminderPayload(
            work_minutes=self._settings.break_work_interval_minutes,
            break_duration_minutes=self._settings.break_duration_minutes,
            snooze_minutes=self._settings.break_snooze_minutes,
        )
        self.reminder_triggered.emit(payload)
        self.status_changed.emit()
        return payload

    def _accumulate_elapsed(self, now: float) -> None:
        delta = max(0.0, now - self._last_check_monotonic)
        self._last_check_monotonic = now
        if not self._settings.break_reminder_enabled or self._pending_reminder:
            return
        if self._user_activity_state == "active_working":
            # Avoid inflating active work while user is away or inside focus pause.
            if not (self._is_focus_active() and not self._settings.break_allow_during_focus):
                self._active_work_seconds += delta
