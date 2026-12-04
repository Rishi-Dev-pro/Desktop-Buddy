"""Configurable real-time typing cadence evaluation from monotonic timestamps."""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

DEFAULT_MIN_BURST_EVENTS: int = 3
DEFAULT_BURST_WINDOW_SECONDS: float = 0.65
DEFAULT_ACTIVATION_DELAY_SECONDS: float = 0.14
DEFAULT_SHORT_PAUSE_TOLERANCE_SECONDS: float = 0.60
DEFAULT_STOP_CUTOFF_SECONDS: float = 0.80


@dataclass(frozen=True)
class TypingCadenceConfig:
    """Validated timing thresholds translating discrete key timestamps into fluid typing state."""

    min_burst_events: int = DEFAULT_MIN_BURST_EVENTS
    burst_window_seconds: float = DEFAULT_BURST_WINDOW_SECONDS
    activation_delay_seconds: float = DEFAULT_ACTIVATION_DELAY_SECONDS
    short_pause_tolerance_seconds: float = DEFAULT_SHORT_PAUSE_TOLERANCE_SECONDS
    stop_cutoff_seconds: float = DEFAULT_STOP_CUTOFF_SECONDS

    def normalized(self) -> TypingCadenceConfig:
        min_burst = max(2, int(self.min_burst_events))
        act_delay = max(0.05, min(1.0, float(self.activation_delay_seconds)))
        pause_tol = max(0.15, min(2.0, float(self.short_pause_tolerance_seconds)))
        stop_cut = max(pause_tol, min(3.0, float(self.stop_cutoff_seconds)))
        burst_win = max(act_delay + 0.05, min(2.0, float(self.burst_window_seconds)))
        return TypingCadenceConfig(
            min_burst_events=min_burst,
            burst_window_seconds=burst_win,
            activation_delay_seconds=act_delay,
            short_pause_tolerance_seconds=pause_tol,
            stop_cutoff_seconds=stop_cut,
        )


class TypingCadenceEvaluator:
    """Privacy-safe cadence detector using only bounded monotonic timestamps.

    Ignores isolated single key presses, activates smoothly (~140 ms) once sustained
    typing cadence is observed, tolerates brief pauses (~600 ms) without flickering,
    and stops promptly (~800 ms) after keyboard activity ceases.
    """

    def __init__(
        self,
        config: TypingCadenceConfig | None = None,
        *,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        self._config = (config or TypingCadenceConfig()).normalized()
        self._monotonic = monotonic_fn or time.monotonic
        self._timestamps: deque[float] = deque(maxlen=32)
        self._active: bool = False
        self._last_qualifying_at: float | None = None

    @property
    def config(self) -> TypingCadenceConfig:
        """Return active normalized timing parameters."""
        return self._config

    @property
    def is_typing(self) -> bool:
        """Return True while cadence state considers user actively typing."""
        return self._active

    @property
    def buffered_event_count(self) -> int:
        """Return number of timestamps currently retained inside burst window."""
        return len(self._timestamps)

    def reset(self) -> None:
        """Clear cadence history and deactivate immediately."""
        self._timestamps.clear()
        self._active = False
        self._last_qualifying_at = None

    def _prune(self, now: float) -> None:
        cutoff = now - self._config.burst_window_seconds
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()

    def record_event(self, timestamp: float | None = None) -> bool:
        """Record one timestamp-only keyboard signal and return active typing status."""
        now = float(self._monotonic() if timestamp is None else timestamp)
        if self._timestamps and now < self._timestamps[-1]:
            now = self._timestamps[-1]

        self._prune(now)
        self._event_append(now)

        if self._active:
            self._last_qualifying_at = now
            return True

        if len(self._timestamps) >= self._config.min_burst_events:
            span = now - self._timestamps[0]
            if span >= self._config.activation_delay_seconds:
                self._active = True
                self._last_qualifying_at = now
        return self._active

    def _event_append(self, ts: float) -> None:
        self._timestamps.append(ts)

    def evaluate(self, timestamp: float | None = None) -> bool:
        """Advance deferred activation or expiry checks at ``timestamp`` without adding events."""
        now = float(self._monotonic() if timestamp is None else timestamp)
        self._prune(now)

        if self._active:
            if (
                self._last_qualifying_at is None
                or (now - self._last_qualifying_at) >= self._config.stop_cutoff_seconds
            ):
                self._active = False
                self._last_qualifying_at = None
                self._timestamps.clear()
            return self._active

        if len(self._timestamps) >= self._config.min_burst_events:
            first_ts = self._timestamps[0]
            last_ts = self._timestamps[-1]
            if (now - last_ts) <= self._config.short_pause_tolerance_seconds and (
                now - first_ts
            ) >= self._config.activation_delay_seconds:
                self._active = True
                self._last_qualifying_at = last_ts
        return self._active

    def next_check_delay_ms(self, timestamp: float | None = None) -> int | None:
        """Return milliseconds until next activation/cutoff deadline, or None when idle."""
        now = float(self._monotonic() if timestamp is None else timestamp)
        if self._active and self._last_qualifying_at is not None:
            remaining = (self._last_qualifying_at + self._config.stop_cutoff_seconds) - now
            return max(10, int(math.ceil(max(0.01, remaining) * 1000.0)))

        if not self._active and len(self._timestamps) >= self._config.min_burst_events:
            remaining = (self._timestamps[0] + self._config.activation_delay_seconds) - now
            return max(10, int(math.ceil(max(0.01, remaining) * 1000.0)))

        return None
