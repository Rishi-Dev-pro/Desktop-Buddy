"""Coarse user activity state machine with hysteresis and non-intrusive sleep/wake signals."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from enum import StrEnum

from PySide6.QtCore import QObject, Signal

from desktop_buddy.activity.config import ActivitySettings

logger = logging.getLogger("desktop_buddy.activity.state")


class UserActivityState(StrEnum):
    """Coarse desktop activity state derived purely from elapsed idle time."""

    DISABLED = "disabled"
    ACTIVE_WORKING = "active_working"
    SHORT_INACTIVE = "short_inactive"
    EXTENDED_INACTIVE = "extended_inactive"


class ActivityStateManager(QObject):
    """Translates scalar idle samples into non-flickering companion workflow states."""

    activity_state_changed = Signal(str)
    sleep_requested = Signal()
    wake_requested = Signal(bool)  # True when returning from extended inactivity

    def __init__(
        self,
        settings: ActivitySettings | None = None,
        *,
        is_interaction_busy_fn: Callable[[], bool] | None = None,
        monotonic_fn: Callable[[], float] | None = None,
        active_resume_cutoff_seconds: float = 3.0,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings or ActivitySettings()
        self._is_busy = is_interaction_busy_fn or (lambda: False)
        self._monotonic = monotonic_fn or time.monotonic
        self._active_resume_cutoff = max(0.5, float(active_resume_cutoff_seconds))

        self._state: UserActivityState = (
            UserActivityState.ACTIVE_WORKING
            if self._settings.enabled
            else UserActivityState.DISABLED
        )
        self._last_sample_idle: float = 0.0
        self._sleep_entered_at: float | None = None
        self._last_state_change_at: float = self._monotonic()

    @property
    def settings(self) -> ActivitySettings:
        """Return active validated activity settings."""
        return self._settings

    @property
    def current_state(self) -> UserActivityState:
        """Return current coarse user activity state."""
        return self._state

    @property
    def last_state_change_timestamp(self) -> float:
        """Return monotonic timestamp of latest activity state transition."""
        return self._last_state_change_at

    def apply_settings(self, settings: ActivitySettings) -> None:
        """Update thresholds and handle dynamic enable/disable safely."""
        was_enabled = self._settings.enabled
        self._settings = settings
        if not settings.enabled and self._state != UserActivityState.DISABLED:
            was_sleeping = self._state == UserActivityState.EXTENDED_INACTIVE
            self._transition_to(UserActivityState.DISABLED)
            if was_sleeping:
                self.wake_requested.emit(False)
        elif settings.enabled and not was_enabled:
            self._sleep_entered_at = None
            self._last_sample_idle = 0.0
            self._transition_to(UserActivityState.ACTIVE_WORKING)

    def notify_direct_buddy_interaction(self) -> None:
        """Notify manager that the user directly clicked/petted/interacted with Mochi."""
        if not self._settings.enabled:
            return
        self._last_sample_idle = 0.0
        self._sleep_entered_at = None
        if self._state != UserActivityState.ACTIVE_WORKING:
            # User explicitly clicked Mochi directly; transition back to active without extra popup greeting.
            self._transition_to(UserActivityState.ACTIVE_WORKING)

    def process_idle_sample(self, idle_seconds: float, _last_activity_ts: float = 0.0) -> UserActivityState:
        """Evaluate one non-negative idle duration sample and emit transitions cleanly."""
        if not self._settings.enabled:
            if self._state != UserActivityState.DISABLED:
                self._transition_to(UserActivityState.DISABLED)
            return self._state

        idle = max(0.0, float(idle_seconds))
        prev_idle = self._last_sample_idle
        self._last_sample_idle = idle

        short_threshold = self._settings.inactivity_threshold_seconds
        extended_threshold = self._settings.extended_inactivity_threshold_seconds
        resume_limit = min(self._active_resume_cutoff, short_threshold * 0.4)

        fresh_input_resumed = (idle <= resume_limit) or (idle + 0.25 < prev_idle)

        if self._state == UserActivityState.DISABLED:
            self._transition_to(UserActivityState.ACTIVE_WORKING)
            return self._state

        if self._state == UserActivityState.ACTIVE_WORKING:
            if idle >= extended_threshold and not self._is_busy():
                self._transition_to(UserActivityState.EXTENDED_INACTIVE)
                self._sleep_entered_at = self._monotonic()
                self.sleep_requested.emit()
            elif idle >= short_threshold:
                self._transition_to(UserActivityState.SHORT_INACTIVE)
            return self._state

        if self._state == UserActivityState.SHORT_INACTIVE:
            if fresh_input_resumed:
                self._transition_to(UserActivityState.ACTIVE_WORKING)
                self.wake_requested.emit(False)
            elif idle >= extended_threshold and not self._is_busy():
                self._transition_to(UserActivityState.EXTENDED_INACTIVE)
                self._sleep_entered_at = self._monotonic()
                self.sleep_requested.emit()
            return self._state

        if self._state == UserActivityState.EXTENDED_INACTIVE:
            if fresh_input_resumed:
                self._sleep_entered_at = None
                self._transition_to(UserActivityState.ACTIVE_WORKING)
                self.wake_requested.emit(True)
            return self._state

        return self._state

    def _transition_to(self, new_state: UserActivityState) -> None:
        if new_state == self._state:
            return
        old_state = self._state
        self._state = new_state
        self._last_state_change_at = self._monotonic()
        logger.debug("Activity state transition: %s -> %s", old_state.value, new_state.value)
        self.activity_state_changed.emit(new_state.value)
