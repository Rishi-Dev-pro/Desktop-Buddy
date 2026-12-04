"""Coarse user activity state machine with hysteresis, real-time typing cadence, and sleep/wake signals."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from enum import StrEnum

from PySide6.QtCore import QObject, QTimer, Signal

from desktop_buddy.activity.config import ActivitySettings
from desktop_buddy.activity.typing_cadence import (
    DEFAULT_STOP_CUTOFF_SECONDS,
    TypingCadenceConfig,
    TypingCadenceEvaluator,
)

logger = logging.getLogger("desktop_buddy.activity.state")


class UserActivityState(StrEnum):
    """Coarse desktop activity state derived purely from elapsed idle time."""

    DISABLED = "disabled"
    ACTIVE_WORKING = "active_working"
    SHORT_INACTIVE = "short_inactive"
    EXTENDED_INACTIVE = "extended_inactive"


class ActivityStateManager(QObject):
    """Translates scalar idle samples and keyboard timestamps into fluid companion states."""

    activity_state_changed = Signal(str)
    sleep_requested = Signal()
    wake_requested = Signal(bool)  # True when returning from extended inactivity
    typing_started = Signal()
    typing_stopped = Signal()

    def __init__(
        self,
        settings: ActivitySettings | None = None,
        *,
        is_interaction_busy_fn: Callable[[], bool] | None = None,
        monotonic_fn: Callable[[], float] | None = None,
        active_resume_cutoff_seconds: float = 3.0,
        typing_timeout_seconds: float = DEFAULT_STOP_CUTOFF_SECONDS,
        typing_cadence: TypingCadenceConfig | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings or ActivitySettings()
        self._is_busy = is_interaction_busy_fn or (lambda: False)
        self._monotonic = monotonic_fn or time.monotonic
        self._active_resume_cutoff = max(0.5, float(active_resume_cutoff_seconds))
        self._typing_timeout_seconds = max(0.25, float(typing_timeout_seconds))

        os_cfg = typing_cadence or TypingCadenceConfig(stop_cutoff_seconds=self._typing_timeout_seconds)
        self._os_cadence = TypingCadenceEvaluator(os_cfg, monotonic_fn=self._monotonic)
        self._chat_cadence = TypingCadenceEvaluator(
            TypingCadenceConfig(
                min_burst_events=2,
                burst_window_seconds=os_cfg.burst_window_seconds,
                activation_delay_seconds=min(0.12, os_cfg.activation_delay_seconds),
                short_pause_tolerance_seconds=os_cfg.short_pause_tolerance_seconds,
                stop_cutoff_seconds=os_cfg.stop_cutoff_seconds,
            ),
            monotonic_fn=self._monotonic,
        )

        self._state: UserActivityState = (
            UserActivityState.ACTIVE_WORKING
            if self._settings.enabled
            else UserActivityState.DISABLED
        )
        self._last_sample_idle: float = 0.0
        self._sleep_entered_at: float | None = None
        self._last_state_change_at: float = self._monotonic()
        self._is_typing: bool = False

        # Single lightweight on-demand timer active strictly during typing cadence evaluation.
        self._typing_timer = QTimer(self)
        self._typing_timer.setSingleShot(True)
        self._typing_timer.timeout.connect(self.check_typing_timeout)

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

    @property
    def is_typing(self) -> bool:
        """Return True while sustained typing/input burst is considered active."""
        return self._is_typing

    def apply_settings(self, settings: ActivitySettings) -> None:
        """Update thresholds and handle dynamic enable/disable safely."""
        was_enabled = self._settings.enabled
        self._settings = settings
        if not settings.enabled and self._state != UserActivityState.DISABLED:
            was_sleeping = self._state == UserActivityState.EXTENDED_INACTIVE
            self._reset_typing_state()
            self._transition_to(UserActivityState.DISABLED)
            if was_sleeping:
                self.wake_requested.emit(False)
        elif settings.enabled and not was_enabled:
            self._sleep_entered_at = None
            self._last_sample_idle = 0.0
            self._transition_to(UserActivityState.ACTIVE_WORKING)

    def notify_direct_buddy_interaction(self) -> None:
        """Notify manager that the user directly clicked/petted/interacted with companion."""
        if not self._settings.enabled:
            return
        self._last_sample_idle = 0.0
        self._sleep_entered_at = None
        self._reset_typing_state()
        if self._state != UserActivityState.ACTIVE_WORKING:
            # User explicitly clicked companion directly; return to active without extra popup.
            self._transition_to(UserActivityState.ACTIVE_WORKING)

    def notify_keyboard_activity(self, timestamp: float = 0.0) -> bool:
        """Record one OS keyboard timestamp into the cadence evaluator; returns typing status."""
        if not self._settings.enabled:
            return False
        now = float(self._monotonic() if timestamp <= 0.0 else timestamp)
        self._last_sample_idle = 0.0
        active = self._os_cadence.record_event(now)
        if active:
            if self._state == UserActivityState.EXTENDED_INACTIVE:
                self._sleep_entered_at = None
                self._transition_to(UserActivityState.ACTIVE_WORKING)
                self.wake_requested.emit(True)
            elif self._state != UserActivityState.ACTIVE_WORKING:
                self._transition_to(UserActivityState.ACTIVE_WORKING)
                self.wake_requested.emit(False)
        self._sync_typing_flag(now)
        return self._is_typing

    def notify_chat_text_edited(self, timestamp: float = 0.0) -> bool:
        """Record an interactive Qt chat-box keystroke cleanly without needing OS hooks."""
        if not self._settings.enabled:
            return False
        now = float(self._monotonic() if timestamp <= 0.0 else timestamp)
        self._last_sample_idle = 0.0
        active = self._chat_cadence.record_event(now)
        if active and self._state == UserActivityState.EXTENDED_INACTIVE:
            self._sleep_entered_at = None
            self._transition_to(UserActivityState.ACTIVE_WORKING)
            self.wake_requested.emit(True)
        self._sync_typing_flag(now)
        return self._is_typing

    def notify_chat_typing_stopped(self) -> bool:
        """Immediately stop in-chat typing cadence when message is sent or chat dismissed."""
        self._chat_cadence.reset()
        now = self._monotonic()
        self._sync_typing_flag(now)
        return self._is_typing

    def check_typing_timeout(self, timestamp: float | None = None) -> bool:
        """Evaluate deferred burst activation and cutoff timeouts cleanly."""
        if not self._settings.enabled:
            self._reset_typing_state()
            return False
        now = float(self._monotonic() if timestamp is None else timestamp)
        self._os_cadence.evaluate(now)
        self._chat_cadence.evaluate(now)
        self._sync_typing_flag(now)
        return self._is_typing

    def shutdown(self) -> None:
        """Stop typing timer cleanly on exit."""
        self._reset_typing_state()

    def process_idle_sample(self, idle_seconds: float, _last_activity_ts: float = 0.0) -> UserActivityState:
        """Evaluate one non-negative idle duration sample (away/sleep tracking only)."""
        if not self._settings.enabled:
            self._reset_typing_state()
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
                self._reset_typing_state()
                self._transition_to(UserActivityState.EXTENDED_INACTIVE)
                self._sleep_entered_at = self._monotonic()
                self.sleep_requested.emit()
            elif idle >= short_threshold:
                self._reset_typing_state()
                self._transition_to(UserActivityState.SHORT_INACTIVE)
            else:
                self.check_typing_timeout()
            return self._state

        if self._state == UserActivityState.SHORT_INACTIVE:
            self._reset_typing_state()
            if fresh_input_resumed:
                self._transition_to(UserActivityState.ACTIVE_WORKING)
                self.wake_requested.emit(False)
            elif idle >= extended_threshold and not self._is_busy():
                self._transition_to(UserActivityState.EXTENDED_INACTIVE)
                self._sleep_entered_at = self._monotonic()
                self.sleep_requested.emit()
            return self._state

        if self._state == UserActivityState.EXTENDED_INACTIVE:
            self._reset_typing_state()
            if fresh_input_resumed:
                self._sleep_entered_at = None
                self._transition_to(UserActivityState.ACTIVE_WORKING)
                self.wake_requested.emit(True)
            return self._state

        return self._state

    def _reset_typing_state(self) -> None:
        self._typing_timer.stop()
        self._os_cadence.reset()
        self._chat_cadence.reset()
        self._set_typing(False)

    def _sync_typing_flag(self, now: float) -> None:
        desired = self._os_cadence.is_typing or self._chat_cadence.is_typing
        self._set_typing(desired)
        delays = [
            d
            for d in (
                self._os_cadence.next_check_delay_ms(now),
                self._chat_cadence.next_check_delay_ms(now),
            )
            if d is not None
        ]
        if delays:
            self._typing_timer.start(min(delays))
        else:
            self._typing_timer.stop()

    def _set_typing(self, active: bool) -> None:
        desired = bool(active)
        if desired == self._is_typing:
            return
        self._is_typing = desired
        if not desired:
            logger.debug("Typing activity stopped.")
            self.typing_stopped.emit()
        else:
            logger.debug("Typing activity started.")
            self.typing_started.emit()

    def _transition_to(self, new_state: UserActivityState) -> None:
        if new_state == self._state:
            return
        old_state = self._state
        self._state = new_state
        self._last_state_change_at = self._monotonic()
        logger.debug("Activity state transition: %s -> %s", old_state.value, new_state.value)
        self.activity_state_changed.emit(new_state.value)
