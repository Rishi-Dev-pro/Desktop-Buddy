"""Shared deadline-based countdown timer and sleep-resilient alarm scheduler."""

from __future__ import annotations

import logging
import math
import time
import uuid
from collections.abc import Callable
from datetime import datetime, time as dt_time, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

from desktop_buddy.utilities.models import AlarmEntry, TimerState

logger = logging.getLogger("desktop_buddy.utilities.timer")

MAX_TIMER_SECONDS = 86_400 * 7  # Up to 7 days cleanly


class TimerValidationError(ValueError):
    """Raised when an invalid countdown duration or alarm schedule is supplied."""


def format_duration(seconds: float) -> str:
    """Format remaining duration as ``MM:SS`` or ``HH:MM:SS`` safely."""
    total_sec = max(0, int(math.ceil(seconds)))
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class CountdownTimer(QObject):
    """Reusable deadline-based timer engine resilient to sleep/wake and UI pause jitter."""

    state_changed = Signal(str)
    tick = Signal(float)
    completed = Signal(str)  # label
    notification_dismissed = Signal()

    def __init__(
        self,
        *,
        monotonic_fn: Callable[[], float] | None = None,
        wall_time_fn: Callable[[], float] | None = None,
        refresh_interval_ms: int = 500,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._monotonic = monotonic_fn or time.monotonic
        self._wall_time = wall_time_fn or time.time
        self._refresh_ms = max(50, int(refresh_interval_ms))

        self._state: TimerState = TimerState.IDLE
        self._label: str = "Timer"
        self._total_duration_seconds: float = 0.0
        self._remaining_at_anchor: float = 0.0
        self._anchor_monotonic: float = 0.0
        self._anchor_wall: float = 0.0
        self._paused_remaining: float = 0.0
        self._completion_emitted: bool = False
        self._notification_pending: bool = False

        self._ui_timer = QTimer(self)
        self._ui_timer.setSingleShot(False)
        self._ui_timer.timeout.connect(self.check)

    @property
    def state(self) -> TimerState:
        """Return current lifecycle state."""
        return self._state

    @property
    def label(self) -> str:
        """Return current timer label."""
        return self._label

    @property
    def total_duration_seconds(self) -> float:
        """Return the configured initial duration in seconds."""
        return self._total_duration_seconds

    @property
    def is_running(self) -> bool:
        """Return True while timer countdown is actively advancing."""
        return self._state == TimerState.RUNNING

    @property
    def is_paused(self) -> bool:
        """Return True when countdown is paused."""
        return self._state == TimerState.PAUSED

    @property
    def notification_pending(self) -> bool:
        """Return True when completion notification has not yet been dismissed."""
        return self._notification_pending

    @property
    def timer_active(self) -> bool:
        """Return True while the internal Qt refresh QTimer is spinning."""
        return self._ui_timer.isActive()

    def remaining_seconds(self) -> float:
        """Compute exact remaining time from clock anchors (never accumulating ticks)."""
        if self._state == TimerState.RUNNING:
            mono_elapsed = max(0.0, self._monotonic() - self._anchor_monotonic)
            wall_elapsed = max(0.0, self._wall_time() - self._anchor_wall)
            elapsed = max(mono_elapsed, wall_elapsed)
            return max(0.0, self._remaining_at_anchor - elapsed)
        if self._state == TimerState.PAUSED:
            return max(0.0, self._paused_remaining)
        return 0.0

    def start(self, duration_seconds: float, *, label: str = "Timer") -> None:
        """Validate duration and start a fresh deadline-anchored countdown."""
        val = self._validate_duration(duration_seconds)
        self._ui_timer.stop()
        self._label = str(label or "Timer").strip() or "Timer"
        self._total_duration_seconds = val
        self._remaining_at_anchor = val
        self._paused_remaining = val
        self._anchor_monotonic = self._monotonic()
        self._anchor_wall = self._wall_time()
        self._completion_emitted = False
        self._notification_pending = False

        self._set_state(TimerState.RUNNING)
        self._arm_refresh_timer(val)
        self.tick.emit(val)

    def pause(self) -> bool:
        """Pause a running countdown while preserving sub-second remaining accuracy."""
        if self._state != TimerState.RUNNING:
            return False
        rem = self.remaining_seconds()
        if rem <= 0.0:
            self.check()
            return False
        self._ui_timer.stop()
        self._paused_remaining = rem
        self._set_state(TimerState.PAUSED)
        self.tick.emit(rem)
        return True

    def resume(self) -> bool:
        """Resume a paused countdown from exact saved remaining duration."""
        if self._state != TimerState.PAUSED:
            return False
        if self._paused_remaining <= 0.0:
            self._finish_completion()
            return True
        self._remaining_at_anchor = self._paused_remaining
        self._anchor_monotonic = self._monotonic()
        self._anchor_wall = self._wall_time()
        self._set_state(TimerState.RUNNING)
        self._arm_refresh_timer(self._remaining_at_anchor)
        self.tick.emit(self._remaining_at_anchor)
        return True

    def cancel(self) -> bool:
        """Cancel an active or paused countdown cleanly without firing completion."""
        if self._state not in {TimerState.RUNNING, TimerState.PAUSED}:
            return False
        self._ui_timer.stop()
        self._remaining_at_anchor = 0.0
        self._paused_remaining = 0.0
        self._completion_emitted = False
        self._notification_pending = False
        self._set_state(TimerState.CANCELED)
        self.tick.emit(0.0)
        return True

    def restart(self) -> bool:
        """Restart the most recent countdown duration cleanly."""
        if self._total_duration_seconds <= 0.0:
            return False
        self.start(self._total_duration_seconds, label=self._label)
        return True

    def dismiss_notification(self) -> None:
        """Clear pending completion notification state cleanly."""
        if self._notification_pending:
            self._notification_pending = False
            self.notification_dismissed.emit()

    def check(self) -> None:
        """Recompute remaining seconds from anchors and emit tick or single completion."""
        if self._state != TimerState.RUNNING:
            self._ui_timer.stop()
            return
        rem = self.remaining_seconds()
        if rem <= 0.0:
            self._finish_completion()
            return
        self._arm_refresh_timer(rem)
        self.tick.emit(rem)

    def shutdown(self) -> None:
        """Stop Qt timer immediately on close without resetting completion state unfairly."""
        self._ui_timer.stop()

    def _finish_completion(self) -> None:
        self._ui_timer.stop()
        if self._completion_emitted:
            return
        self._completion_emitted = True
        self._remaining_at_anchor = 0.0
        self._paused_remaining = 0.0
        self._notification_pending = True
        self._set_state(TimerState.COMPLETED)
        self.tick.emit(0.0)
        self.completed.emit(self._label)

    def _arm_refresh_timer(self, remaining_seconds: float) -> None:
        next_ms = max(25, min(self._refresh_ms, int(math.ceil(remaining_seconds * 1000.0))))
        if self._ui_timer.isActive():
            if self._ui_timer.interval() != next_ms:
                self._ui_timer.setInterval(next_ms)
        else:
            self._ui_timer.start(next_ms)

    def _set_state(self, new_state: TimerState) -> None:
        if new_state != self._state:
            self._state = new_state
            self.state_changed.emit(new_state.value)

    @staticmethod
    def _validate_duration(seconds: float) -> float:
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise TimerValidationError("Timer duration must be a positive number of seconds.")
        val = float(seconds)
        if not math.isfinite(val) or val <= 0.0:
            raise TimerValidationError("Timer duration must be greater than zero seconds.")
        if val > MAX_TIMER_SECONDS:
            raise TimerValidationError(f"Timer duration cannot exceed {MAX_TIMER_SECONDS} seconds.")
        return val


class AlarmScheduler(QObject):
    """Sleep-resilient local alarm scheduler supporting duration and clock-time alarms.

    Note: Alarms are active only while Desktop Buddy is running; shutdown stops checks cleanly.
    """

    alarm_triggered = Signal(object)  # AlarmEntry
    alarms_changed = Signal()

    def __init__(
        self,
        *,
        wall_time_fn: Callable[[], float] | None = None,
        local_now_fn: Callable[[], datetime] | None = None,
        check_interval_ms: int = 1000,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._wall_time = wall_time_fn or time.time
        self._local_now = local_now_fn or datetime.now
        self._check_interval_ms = max(100, int(check_interval_ms))
        self._alarms: dict[str, AlarmEntry] = {}

        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(False)
        self._check_timer.timeout.connect(self.check_alarms)

    @property
    def timer_active(self) -> bool:
        """Return True while active alarms require periodic checking."""
        return self._check_timer.isActive()

    def active_alarms(self) -> tuple[AlarmEntry, ...]:
        """Return currently scheduled un-fired alarms ordered soonest first."""
        items = [a for a in self._alarms.values() if a.active and not a.fired]
        return tuple(sorted(items, key=lambda a: a.trigger_wall_epoch))

    def pending_alarms(self) -> tuple[AlarmEntry, ...]:
        """Return fired alarms awaiting user dismissal ordered by trigger time."""
        items = [a for a in self._alarms.values() if a.fired and not a.dismissed]
        return tuple(sorted(items, key=lambda a: a.trigger_wall_epoch))

    def schedule_duration_alarm(
        self,
        duration_seconds: float,
        *,
        label: str = "Alarm",
    ) -> AlarmEntry:
        """Schedule an alarm ``duration_seconds`` from now on the wall clock."""
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)):
            raise TimerValidationError("Alarm duration must be positive.")
        dur = float(duration_seconds)
        if not math.isfinite(dur) or dur <= 0.0 or dur > MAX_TIMER_SECONDS:
            raise TimerValidationError("Alarm duration out of valid range.")

        now_w = self._wall_time()
        entry = AlarmEntry(
            alarm_id=uuid.uuid4().hex[:10],
            label=str(label or "Alarm").strip() or "Alarm",
            trigger_wall_epoch=now_w + dur,
            kind="duration",
        )
        self._alarms[entry.alarm_id] = entry
        self._sync_timer_state()
        self.alarms_changed.emit()
        return entry

    def schedule_clock_alarm(self, target_time: dt_time, *, label: str = "Alarm") -> AlarmEntry:
        """Schedule an alarm for the next upcoming local occurrence of ``target_time``."""
        now_dt = self._local_now()
        target_dt = now_dt.replace(
            hour=target_time.hour,
            minute=target_time.minute,
            second=target_time.second,
            microsecond=0,
        )
        if target_dt <= now_dt:
            target_dt += timedelta(days=1)

        delta_s = (target_dt - now_dt).total_seconds()
        entry = AlarmEntry(
            alarm_id=uuid.uuid4().hex[:10],
            label=str(label or f"Alarm ({target_time.strftime('%H:%M')})").strip() or "Alarm",
            trigger_wall_epoch=self._wall_time() + delta_s,
            kind="clock",
        )
        self._alarms[entry.alarm_id] = entry
        self._sync_timer_state()
        self.alarms_changed.emit()
        return entry

    def cancel_alarm(self, alarm_id: str) -> bool:
        """Cancel a scheduled alarm cleanly before it fires."""
        existing = self._alarms.get(alarm_id)
        if existing is None or not existing.active:
            return False
        self._alarms[alarm_id] = AlarmEntry(
            alarm_id=existing.alarm_id,
            label=existing.label,
            trigger_wall_epoch=existing.trigger_wall_epoch,
            kind=existing.kind,
            active=False,
            fired=existing.fired,
            dismissed=True,
        )
        self._sync_timer_state()
        self.alarms_changed.emit()
        return True

    def dismiss_alarm(self, alarm_id: str) -> bool:
        """Mark a triggered alarm dismissed."""
        existing = self._alarms.get(alarm_id)
        if existing is None:
            return False
        self._alarms[alarm_id] = AlarmEntry(
            alarm_id=existing.alarm_id,
            label=existing.label,
            trigger_wall_epoch=existing.trigger_wall_epoch,
            kind=existing.kind,
            active=False,
            fired=existing.fired,
            dismissed=True,
        )
        self.alarms_changed.emit()
        return True

    def check_alarms(self) -> list[AlarmEntry]:
        """Evaluate all active alarms against current wall epoch, firing each at most once."""
        now_w = self._wall_time()
        fired_now: list[AlarmEntry] = []
        for aid, entry in list(self._alarms.items()):
            if entry.active and not entry.fired and now_w >= entry.trigger_wall_epoch:
                updated = AlarmEntry(
                    alarm_id=entry.alarm_id,
                    label=entry.label,
                    trigger_wall_epoch=entry.trigger_wall_epoch,
                    kind=entry.kind,
                    active=False,
                    fired=True,
                    dismissed=False,
                )
                self._alarms[aid] = updated
                fired_now.append(updated)
        if fired_now:
            self._sync_timer_state()
            self.alarms_changed.emit()
            for item in fired_now:
                self.alarm_triggered.emit(item)
        else:
            self._sync_timer_state()
        return fired_now

    def shutdown(self) -> None:
        """Stop alarm check timer immediately during application shutdown."""
        self._check_timer.stop()

    def _sync_timer_state(self) -> None:
        if any(a.active and not a.fired for a in self._alarms.values()):
            if not self._check_timer.isActive():
                self._check_timer.start(self._check_interval_ms)
        else:
            self._check_timer.stop()
