"""Lightweight, privacy-preserving activity monitor and keyboard signal coordinator."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from desktop_buddy.activity.keyboard_input import RawInputKeyboardDetector
from desktop_buddy.activity.platform_idle import get_os_idle_seconds

logger = logging.getLogger("desktop_buddy.activity.monitor")

DEFAULT_POLL_INTERVAL_MS = 2000
MIN_POLL_INTERVAL_MS = 250
MAX_POLL_INTERVAL_MS = 60_000
DEFAULT_ACTIVE_IDLE_CUTOFF_SECONDS = 3.0


class ActivityMonitor(QObject):
    """Detects coarse user activity vs inactivity and listens for keyboard-only cadence signals.

    Stores only the latest scalar monotonic activity timestamp and elapsed idle
    duration. Raw keystrokes, key codes, mouse positions, window titles, and
    screen contents are never inspected or stored.
    """

    activity_sampled = Signal(float, float)  # (idle_seconds, last_activity_monotonic)
    activity_resumed = Signal(float)  # (last_activity_monotonic)
    keyboard_activity_detected = Signal(float)  # (last_activity_monotonic)

    def __init__(
        self,
        *,
        poll_interval_ms: int = DEFAULT_POLL_INTERVAL_MS,
        idle_seconds_provider: Callable[[], float | None] | None = None,
        monotonic_fn: Callable[[], float] | None = None,
        active_cutoff_seconds: float = DEFAULT_ACTIVE_IDLE_CUTOFF_SECONDS,
        cap_stale_startup_idle: bool | None = None,
        enable_native_input: bool | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._poll_interval_ms = self._clamp_poll_interval(poll_interval_ms)
        self._uses_custom_provider = idle_seconds_provider is not None
        self._idle_provider = idle_seconds_provider or get_os_idle_seconds
        self._monotonic = monotonic_fn or time.monotonic
        self._active_cutoff_seconds = max(0.5, float(active_cutoff_seconds))
        self._cap_stale_startup_idle = (
            (not self._uses_custom_provider)
            if cap_stale_startup_idle is None
            else bool(cap_stale_startup_idle)
        )

        self._enabled: bool = True
        self._running: bool = False
        now = self._monotonic()
        self._startup_idle_offset: float | None = None
        self._last_activity_monotonic: float = now
        self._last_idle_seconds: float = 0.0
        self._is_active: bool = True

        self._poll_timer = QTimer(self)
        self._poll_timer.setSingleShot(False)
        self._poll_timer.timeout.connect(self.poll_once)

        use_native = (not self._uses_custom_provider) if enable_native_input is None else bool(enable_native_input)
        self._native_detector = RawInputKeyboardDetector(
            monotonic_fn=self._monotonic,
            enable_native=use_native,
            parent=self,
        )
        self._native_detector.activity_observed.connect(self._on_raw_input_timestamp)

    @staticmethod
    def _clamp_poll_interval(value: int) -> int:
        return max(MIN_POLL_INTERVAL_MS, min(MAX_POLL_INTERVAL_MS, int(value)))

    @property
    def enabled(self) -> bool:
        """Return whether activity monitoring is enabled."""
        return self._enabled

    @property
    def is_running(self) -> bool:
        """Return True while the polling timer is active."""
        return self._running and self._poll_timer.isActive()

    @property
    def poll_interval_ms(self) -> int:
        """Return the configured polling interval in milliseconds."""
        return self._poll_interval_ms

    @property
    def last_activity_timestamp(self) -> float:
        """Return monotonic timestamp of latest detected activity."""
        return self._last_activity_monotonic

    @property
    def current_idle_seconds(self) -> float:
        """Return the most recently observed idle duration in seconds."""
        return self._last_idle_seconds

    @property
    def is_user_active(self) -> bool:
        """Return True when latest sample indicates active computer use."""
        return self._is_active

    @property
    def is_raw_input_active(self) -> bool:
        """Return True when Win32 Raw Input keyboard listener is live."""
        return self._native_detector.raw_input_active

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable activity polling safely without recreating timers."""
        desired = bool(enabled)
        self._enabled = desired
        if not desired:
            self.stop()

    def set_poll_interval_ms(self, interval_ms: int) -> None:
        """Update polling interval cleanly."""
        self._poll_interval_ms = self._clamp_poll_interval(interval_ms)
        if self._poll_timer.isActive():
            self._poll_timer.setInterval(self._poll_interval_ms)

    def start(self) -> bool:
        """Start lightweight polling + Raw Input keyboard detector cleanly."""
        if not self._enabled:
            self.stop()
            return False
        now = self._monotonic()
        if not self._running:
            self._startup_idle_offset = None
            self._last_activity_monotonic = now
            self._last_idle_seconds = 0.0
            self._is_active = True
        self._running = True
        if not self._poll_timer.isActive():
            self._poll_timer.start(self._poll_interval_ms)
        else:
            self._poll_timer.setInterval(self._poll_interval_ms)
        self._native_detector.start()
        self.poll_once()
        return True

    def stop(self) -> None:
        """Stop polling and Raw Input hook while preserving object state for safe restart."""
        self._running = False
        self._poll_timer.stop()
        self._native_detector.stop()

    def shutdown(self) -> None:
        """Release timer and Raw Input resources completely on application close."""
        self._running = False
        self._poll_timer.stop()
        self._native_detector.shutdown()

    def mark_manual_activity(self) -> None:
        """Record a direct local pointer interaction as fresh idle reset (NOT keyboard typing)."""
        now = self._monotonic()
        if self._cap_stale_startup_idle:
            raw = self._idle_provider()
            self._startup_idle_offset = max(0.0, float(raw)) if raw is not None else 0.0
        self._last_activity_monotonic = now
        self._last_idle_seconds = 0.0
        was_active = self._is_active
        self._is_active = True
        if not was_active:
            self.activity_resumed.emit(now)
        self.activity_sampled.emit(0.0, now)

    def _on_raw_input_timestamp(self, ts: float) -> None:
        if not self._enabled:
            return
        now = float(ts)
        if self._cap_stale_startup_idle:
            self._startup_idle_offset = 0.0
        self._last_activity_monotonic = now
        self._last_idle_seconds = 0.0
        was_active = self._is_active
        self._is_active = True
        if not was_active:
            self.activity_resumed.emit(now)
        self.keyboard_activity_detected.emit(now)

    def notify_keyboard_activity(self, timestamp: float | None = None) -> None:
        """Record a privacy-safe keyboard timestamp signal without inspecting key content."""
        if not self._enabled:
            return
        now = float(self._monotonic() if timestamp is None else timestamp)
        self._on_raw_input_timestamp(now)

    def poll_once(self) -> float | None:
        """Sample OS idle duration once cleanly for sleep/wake tracking only (never fakes typing)."""
        if not self._enabled:
            return None

        now = self._monotonic()
        raw_idle = self._idle_provider()
        if raw_idle is None:
            # Unavailable on current platform/session: estimate passively from last manual activity.
            elapsed = max(0.0, now - self._last_activity_monotonic)
            self._last_idle_seconds = elapsed
            self._is_active = elapsed < self._active_cutoff_seconds
            self.activity_sampled.emit(elapsed, self._last_activity_monotonic)
            return elapsed

        idle_seconds = max(0.0, float(raw_idle))
        if self._cap_stale_startup_idle:
            if self._startup_idle_offset is None:
                # Re-anchor pre-existing desktop idle time at session start without masking active input.
                self._startup_idle_offset = idle_seconds if idle_seconds >= self._active_cutoff_seconds else 0.0
            elif idle_seconds + 0.1 < self._startup_idle_offset:
                # Real HID input reset OS idle below startup baseline -> drop offset permanently.
                self._startup_idle_offset = 0.0
            effective_idle = max(0.0, idle_seconds - self._startup_idle_offset)
        else:
            effective_idle = idle_seconds

        previous_idle = self._last_idle_seconds
        was_active = self._is_active

        # New user input occurred if adjusted idle dropped noticeably or lies inside active cutoff.
        input_observed = (effective_idle + 0.1 < previous_idle) or (
            effective_idle < self._active_cutoff_seconds
        )
        if input_observed:
            self._last_activity_monotonic = max(0.0, now - effective_idle)
            self._is_active = True
        else:
            self._is_active = False

        self._last_idle_seconds = effective_idle
        if input_observed and not was_active:
            self.activity_resumed.emit(self._last_activity_monotonic)
        self.activity_sampled.emit(effective_idle, self._last_activity_monotonic)
        return effective_idle
