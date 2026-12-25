"""Event-driven software desktop motion detection and classification foundation (Phase 16A).

Collects position samples strictly during active pointer drags (zero polling timers),
smooths short jitter/noise windows using monotonic timestamps, validates all numerical
values, and publishes immutable MotionEvent snapshots to the separate reaction layer.
"""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from desktop_buddy.characters.catalog import normalize_character_id


class MotionEventType(StrEnum):
    """Classified desktop companion drag and movement event categories."""

    DRAG_STARTED = "drag_started"
    GENTLE_MOVEMENT = "gentle_movement"
    NORMAL_MOVEMENT = "normal_movement"
    FAST_MOVEMENT = "fast_movement"
    SUDDEN_ACCELERATION = "sudden_acceleration"
    UPWARD_MOVEMENT = "upward_movement"
    DOWNWARD_MOVEMENT = "downward_movement"
    HORIZONTAL_MOVEMENT = "horizontal_movement"
    MOVEMENT_STOPPED = "movement_stopped"
    DRAG_ENDED = "drag_ended"
    STATIONARY_AFTER_DRAG = "stationary_after_drag"


class MotionDirection(StrEnum):
    """Coarse desktop movement direction computed from pointer displacement."""

    NONE = "none"
    LEFT = "left"
    RIGHT = "right"
    UP = "up"
    DOWN = "down"
    UP_LEFT = "up_left"
    UP_RIGHT = "up_right"
    DOWN_LEFT = "down_left"
    DOWN_RIGHT = "down_right"


def _require_finite(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"MotionEvent.{name} must be numeric, got {type(value).__name__}")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"MotionEvent.{name} must be finite, got {num!r}")
    return num


@dataclass(frozen=True)
class MotionEvent:
    """Immutable, strictly validated snapshot of a classified desktop drag event."""

    character_id: str
    event_type: MotionEventType
    direction: MotionDirection
    dx: float
    dy: float
    velocity: float
    acceleration: float
    duration_s: float
    position: tuple[float, float]
    previous_position: tuple[float, float]
    timestamp: float

    def __post_init__(self) -> None:
        clean_cid = normalize_character_id(self.character_id)
        if not clean_cid:
            raise ValueError("MotionEvent.character_id must not be empty")
        object.__setattr__(self, "character_id", clean_cid)

        if not isinstance(self.event_type, MotionEventType):
            object.__setattr__(self, "event_type", MotionEventType(str(self.event_type)))
        if not isinstance(self.direction, MotionDirection):
            object.__setattr__(self, "direction", MotionDirection(str(self.direction)))

        dx = _require_finite(self.dx, "dx")
        dy = _require_finite(self.dy, "dy")
        vel = _require_finite(self.velocity, "velocity")
        acc = _require_finite(self.acceleration, "acceleration")
        dur = _require_finite(self.duration_s, "duration_s")
        ts = _require_finite(self.timestamp, "timestamp")
        if vel < 0.0:
            raise ValueError(f"MotionEvent.velocity must be >= 0, got {vel}")
        if dur < 0.0:
            raise ValueError(f"MotionEvent.duration_s must be >= 0, got {dur}")
        if ts < 0.0:
            raise ValueError(f"MotionEvent.timestamp must be >= 0, got {ts}")

        px = _require_finite(self.position[0], "position.x")
        py = _require_finite(self.position[1], "position.y")
        ox = _require_finite(self.previous_position[0], "previous_position.x")
        oy = _require_finite(self.previous_position[1], "previous_position.y")

        object.__setattr__(self, "dx", dx)
        object.__setattr__(self, "dy", dy)
        object.__setattr__(self, "velocity", vel)
        object.__setattr__(self, "acceleration", acc)
        object.__setattr__(self, "duration_s", dur)
        object.__setattr__(self, "timestamp", ts)
        object.__setattr__(self, "position", (px, py))
        object.__setattr__(self, "previous_position", (ox, oy))


@dataclass(frozen=True)
class MotionClassifierConfig:
    """Configurable thresholds and rolling window parameters for noise-resilient classification."""

    window_size: int = 5
    jitter_deadzone_px: float = 4.0
    gentle_max_velocity: float = 160.0
    fast_min_velocity: float = 650.0
    sudden_accel_threshold: float = 1800.0
    spike_clamp_step_px: float = 450.0
    min_dt_s: float = 0.008
    stopped_pause_s: float = 0.14
    directional_ratio: float = 1.4


@dataclass(frozen=True)
class _MotionSample:
    x: float
    y: float
    timestamp: float
    velocity: float


def _classify_direction(dx: float, dy: float, deadzone: float) -> MotionDirection:
    if abs(dx) < deadzone and abs(dy) < deadzone:
        return MotionDirection.NONE
    horiz = abs(dx) >= deadzone * 0.5
    vert = abs(dy) >= deadzone * 0.5
    if horiz and vert:
        ratio = max(abs(dx), abs(dy)) / max(1e-6, min(abs(dx), abs(dy)))
        if ratio < 1.8:
            if dy < 0:
                return MotionDirection.UP_RIGHT if dx > 0 else MotionDirection.UP_LEFT
            return MotionDirection.DOWN_RIGHT if dx > 0 else MotionDirection.DOWN_LEFT
    if abs(dy) > abs(dx):
        return MotionDirection.UP if dy < 0 else MotionDirection.DOWN
    return MotionDirection.RIGHT if dx > 0 else MotionDirection.LEFT


class DesktopMotionTracker:
    """Passive, event-driven tracker active strictly while dragging the companion window.

    Does not spawn background timers or poll the cursor outside explicit drag gestures.
    """

    def __init__(
        self,
        *,
        character_id: str = "default_buddy",
        config: MotionClassifierConfig | None = None,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        self._character_id = normalize_character_id(character_id) or "default_buddy"
        self._config = config or MotionClassifierConfig()
        self._monotonic = monotonic_fn or time.monotonic

        self._active: bool = False
        self._enabled: bool = True
        self._drag_started_at: float | None = None
        self._last_sample: _MotionSample | None = None
        self._smoothed_velocity: float = 0.0
        self._had_meaningful_motion: bool = False
        self._last_emitted_type: MotionEventType | None = None
        self._window: deque[_MotionSample] = deque(maxlen=max(2, int(self._config.window_size)))

    @property
    def is_dragging(self) -> bool:
        """Return True strictly while an active drag session is open."""
        return self._active

    @property
    def enabled(self) -> bool:
        """Return whether motion collection is enabled."""
        return self._enabled

    @property
    def character_id(self) -> str:
        """Return currently bound character_id."""
        return self._character_id

    @property
    def sample_count(self) -> int:
        """Return count of currently retained rolling samples (0 when inactive)."""
        return len(self._window)

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable tracking cleanly; disables cancel any active drag buffer."""
        self._enabled = bool(enabled)
        if not self._enabled:
            self.cancel()

    def set_character(self, character_id: str) -> None:
        """Switch tracked character safely and clear any prior stale drag samples."""
        clean = normalize_character_id(character_id) or "default_buddy"
        self._character_id = clean
        self.cancel()

    def cancel(self) -> None:
        """Immediately stop sample collection and drop all buffered drag samples."""
        self._active = False
        self._drag_started_at = None
        self._last_sample = None
        self._smoothed_velocity = 0.0
        self._had_meaningful_motion = False
        self._last_emitted_type = None
        self._window.clear()

    def start_drag(
        self,
        x: float,
        y: float,
        *,
        character_id: str | None = None,
        timestamp: float | None = None,
    ) -> MotionEvent | None:
        """Begin tracking an active desktop drag session and emit DRAG_STARTED."""
        if character_id is not None:
            clean = normalize_character_id(character_id)
            if clean:
                self._character_id = clean
        self.cancel()
        if not self._enabled:
            return None

        ts = self._monotonic() if timestamp is None else float(timestamp)
        if not (self._valid_coord(x) and self._valid_coord(y) and self._valid_timestamp(ts)):
            return None

        fx, fy = float(x), float(y)
        self._active = True
        self._drag_started_at = ts
        initial = _MotionSample(x=fx, y=fy, timestamp=ts, velocity=0.0)
        self._last_sample = initial
        self._window.append(initial)
        self._last_emitted_type = MotionEventType.DRAG_STARTED

        return MotionEvent(
            character_id=self._character_id,
            event_type=MotionEventType.DRAG_STARTED,
            direction=MotionDirection.NONE,
            dx=0.0,
            dy=0.0,
            velocity=0.0,
            acceleration=0.0,
            duration_s=0.0,
            position=(fx, fy),
            previous_position=(fx, fy),
            timestamp=ts,
        )

    def record_sample(
        self,
        x: float,
        y: float,
        *,
        timestamp: float | None = None,
    ) -> tuple[MotionEvent, ...]:
        """Ingest one drag move sample and return zero or more classified MotionEvents."""
        if not (self._enabled and self._active and self._last_sample is not None and self._drag_started_at is not None):
            return ()

        ts = self._monotonic() if timestamp is None else float(timestamp)
        if not (self._valid_coord(x) and self._valid_coord(y) and self._valid_timestamp(ts)):
            return ()

        prev = self._last_sample
        raw_dt = ts - prev.timestamp
        if raw_dt < 0.0:
            # Reject backwards/corrupted monotonic clock sample safely without losing session.
            return ()
        if raw_dt < self._config.min_dt_s:
            # Sub-8ms bursts risk artificial infinity velocity spikes; hold previous baseline until dt >= min_dt_s.
            return ()

        fx, fy = float(x), float(y)
        dx = fx - prev.x
        dy = fy - prev.y
        dist = math.hypot(dx, dy)
        duration_s = max(0.0, ts - self._drag_started_at)

        # Jitter deadzone rejection
        if dist < self._config.jitter_deadzone_px:
            if self._had_meaningful_motion and raw_dt >= self._config.stopped_pause_s and self._last_emitted_type != MotionEventType.MOVEMENT_STOPPED:
                stop_evt = MotionEvent(
                    character_id=self._character_id,
                    event_type=MotionEventType.MOVEMENT_STOPPED,
                    direction=MotionDirection.NONE,
                    dx=0.0,
                    dy=0.0,
                    velocity=0.0,
                    acceleration=-self._smoothed_velocity / raw_dt,
                    duration_s=duration_s,
                    position=(fx, fy),
                    previous_position=(prev.x, prev.y),
                    timestamp=ts,
                )
                self._smoothed_velocity = 0.0
                self._last_sample = _MotionSample(x=fx, y=fy, timestamp=ts, velocity=0.0)
                self._window.append(self._last_sample)
                self._last_emitted_type = MotionEventType.MOVEMENT_STOPPED
                return (stop_evt,)
            return ()

        # Single-sample abnormal spike clamping to prevent overreacting to OS jump glitches
        if dist > self._config.spike_clamp_step_px and len(self._window) >= 2:
            scale = self._config.spike_clamp_step_px / dist
            eff_dx = dx * scale
            eff_dy = dy * scale
            eff_dist = self._config.spike_clamp_step_px
        else:
            eff_dx = dx
            eff_dy = dy
            eff_dist = dist

        inst_velocity = eff_dist / raw_dt
        # Rolling average across short window + current sample reduces noise smoothly
        recent_vels = [s.velocity for s in self._window if s.velocity > 0.0]
        if recent_vels:
            avg_prior = sum(recent_vels) / len(recent_vels)
            smoothed_velocity = (0.65 * inst_velocity) + (0.35 * avg_prior)
        else:
            smoothed_velocity = inst_velocity

        acceleration = (smoothed_velocity - self._smoothed_velocity) / raw_dt
        self._smoothed_velocity = smoothed_velocity
        self._had_meaningful_motion = True

        sample = _MotionSample(x=fx, y=fy, timestamp=ts, velocity=smoothed_velocity)
        self._window.append(sample)
        self._last_sample = sample

        direction = _classify_direction(eff_dx, eff_dy, self._config.jitter_deadzone_px)
        events: list[MotionEvent] = []

        # Speed classification
        if smoothed_velocity >= self._config.fast_min_velocity:
            speed_type = MotionEventType.FAST_MOVEMENT
        elif smoothed_velocity <= self._config.gentle_max_velocity:
            speed_type = MotionEventType.GENTLE_MOVEMENT
        else:
            speed_type = MotionEventType.NORMAL_MOVEMENT

        events.append(
            MotionEvent(
                character_id=self._character_id,
                event_type=speed_type,
                direction=direction,
                dx=dx,
                dy=dy,
                velocity=smoothed_velocity,
                acceleration=acceleration,
                duration_s=duration_s,
                position=(fx, fy),
                previous_position=(prev.x, prev.y),
                timestamp=ts,
            )
        )

        # Sudden acceleration requires genuine multi-sample trend OR clear sustained jump
        if acceleration >= self._config.sudden_accel_threshold and smoothed_velocity >= self._config.gentle_max_velocity * 1.5:
            events.append(
                MotionEvent(
                    character_id=self._character_id,
                    event_type=MotionEventType.SUDDEN_ACCELERATION,
                    direction=direction,
                    dx=dx,
                    dy=dy,
                    velocity=smoothed_velocity,
                    acceleration=acceleration,
                    duration_s=duration_s,
                    position=(fx, fy),
                    previous_position=(prev.x, prev.y),
                    timestamp=ts,
                )
            )

        # Directional axis classification (upward, downward, horizontal)
        axis_type: MotionEventType | None = None
        if abs(eff_dy) >= max(self._config.jitter_deadzone_px, abs(eff_dx) * self._config.directional_ratio):
            axis_type = MotionEventType.UPWARD_MOVEMENT if eff_dy < 0 else MotionEventType.DOWNWARD_MOVEMENT
        elif abs(eff_dx) >= max(self._config.jitter_deadzone_px, abs(eff_dy) * self._config.directional_ratio):
            axis_type = MotionEventType.HORIZONTAL_MOVEMENT

        if axis_type is not None:
            events.append(
                MotionEvent(
                    character_id=self._character_id,
                    event_type=axis_type,
                    direction=direction,
                    dx=dx,
                    dy=dy,
                    velocity=smoothed_velocity,
                    acceleration=acceleration,
                    duration_s=duration_s,
                    position=(fx, fy),
                    previous_position=(prev.x, prev.y),
                    timestamp=ts,
                )
            )

        self._last_emitted_type = events[-1].event_type
        return tuple(events)

    def end_drag(
        self,
        x: float | None = None,
        y: float | None = None,
        *,
        timestamp: float | None = None,
    ) -> tuple[MotionEvent, ...]:
        """Finish active drag session, emit DRAG_ENDED + STATIONARY_AFTER_DRAG, and stop collecting."""
        if not (self._active and self._last_sample is not None and self._drag_started_at is not None):
            self.cancel()
            return ()

        prev = self._last_sample
        ts = self._monotonic() if timestamp is None else float(timestamp)
        if not self._valid_timestamp(ts) or ts < prev.timestamp:
            ts = prev.timestamp

        fx = float(x) if (x is not None and self._valid_coord(x)) else prev.x
        fy = float(y) if (y is not None and self._valid_coord(y)) else prev.y
        duration_s = max(0.0, ts - self._drag_started_at)
        dx = fx - prev.x
        dy = fy - prev.y
        direction = _classify_direction(dx, dy, self._config.jitter_deadzone_px)

        ended_evt = MotionEvent(
            character_id=self._character_id,
            event_type=MotionEventType.DRAG_ENDED,
            direction=direction,
            dx=dx,
            dy=dy,
            velocity=0.0,
            acceleration=0.0,
            duration_s=duration_s,
            position=(fx, fy),
            previous_position=(prev.x, prev.y),
            timestamp=ts,
        )
        stationary_evt = MotionEvent(
            character_id=self._character_id,
            event_type=MotionEventType.STATIONARY_AFTER_DRAG,
            direction=MotionDirection.NONE,
            dx=0.0,
            dy=0.0,
            velocity=0.0,
            acceleration=0.0,
            duration_s=duration_s,
            position=(fx, fy),
            previous_position=(fx, fy),
            timestamp=ts,
        )

        self.cancel()
        return (ended_evt, stationary_evt)

    @staticmethod
    def _valid_coord(val: float) -> bool:
        return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val)) and abs(float(val)) <= 1_000_000.0

    @staticmethod
    def _valid_timestamp(ts: float) -> bool:
        return not isinstance(ts, bool) and isinstance(ts, (int, float)) and math.isfinite(float(ts)) and float(ts) >= 0.0
