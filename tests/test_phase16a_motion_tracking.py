"""Unit & boundary tests for Phase 16A DesktopMotionTracker and MotionReactionInterface."""

from __future__ import annotations

import pytest

from desktop_buddy.interaction import (
    DesktopMotionTracker,
    MotionBehaviorHook,
    MotionClassifierConfig,
    MotionDirection,
    MotionEvent,
    MotionEventType,
    MotionReactionDecision,
    MotionReactionInterface,
)


class _Clock:
    def __init__(self, start: float = 10.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, delta: float) -> float:
        self.now += delta
        return self.now


def _evt(
    *,
    character_id: str = "shinobu",
    event_type: MotionEventType = MotionEventType.NORMAL_MOVEMENT,
    direction: MotionDirection = MotionDirection.RIGHT,
    dx: float = 10.0,
    dy: float = 0.0,
    velocity: float = 100.0,
    acceleration: float = 0.0,
    duration_s: float = 0.1,
    position: tuple[float, float] = (110.0, 100.0),
    previous_position: tuple[float, float] = (100.0, 100.0),
    timestamp: float = 1.0,
) -> MotionEvent:
    return MotionEvent(
        character_id=character_id,
        event_type=event_type,
        direction=direction,
        dx=dx,
        dy=dy,
        velocity=velocity,
        acceleration=acceleration,
        duration_s=duration_s,
        position=position,
        previous_position=previous_position,
        timestamp=timestamp,
    )


def test_motion_event_validation_rejects_malformed_inputs() -> None:
    """MotionEvent rejects NaN, Inf, bools, negative values, and empty character IDs."""
    with pytest.raises((ValueError, TypeError)):
        _evt(character_id="")
    with pytest.raises((ValueError, TypeError)):
        _evt(dx=float("nan"))
    with pytest.raises((ValueError, TypeError)):
        _evt(velocity=float("inf"))
    with pytest.raises(ValueError):
        _evt(timestamp=-0.5)
    with pytest.raises(ValueError):
        _evt(velocity=-10.0)
    with pytest.raises((ValueError, TypeError)):
        _evt(dx=True)  # type: ignore[arg-type]


def test_desktop_motion_tracker_classifies_all_11_event_types_cleanly() -> None:
    """Tracker covers drag start, speeds, sudden acceleration, directions, stop, drag end & stationary."""
    clock = _Clock(100.0)
    cfg = MotionClassifierConfig(
        jitter_deadzone_px=4.0,
        gentle_max_velocity=160.0,
        fast_min_velocity=650.0,
        sudden_accel_threshold=1800.0,
        stopped_pause_s=0.14,
        window_size=5,
    )
    tracker = DesktopMotionTracker(character_id="tanjiro", config=cfg, monotonic_fn=clock)
    assert tracker.is_dragging is False

    # Samples outside drag session yield nothing (zero polling).
    assert tracker.record_sample(150, 150) == ()

    start_evt = tracker.start_drag(100, 100)
    assert start_evt is not None
    assert start_evt.event_type == MotionEventType.DRAG_STARTED
    assert tracker.is_dragging is True

    # Jitter below 4px deadzone produces zero movement events.
    clock.advance(0.05)
    assert tracker.record_sample(101, 101) == ()

    # Horizontal gentle right movement (20px / 0.2s = 100 px/s <= 160 px/s).
    clock.advance(0.20)
    evts = tracker.record_sample(121, 101)
    types = {e.event_type for e in evts}
    assert MotionEventType.GENTLE_MOVEMENT in types
    assert MotionEventType.HORIZONTAL_MOVEMENT in types
    assert any(e.direction == MotionDirection.RIGHT for e in evts)

    # Normal speed horizontal movement (90px / 0.2s = 450 px/s -> smoothed ~327 px/s).
    clock.advance(0.20)
    evts = tracker.record_sample(211, 101)
    assert MotionEventType.NORMAL_MOVEMENT in {e.event_type for e in evts}

    # Upward movement (dy=-140 over 0.2s).
    clock.advance(0.20)
    up_evts = tracker.record_sample(211, -39)
    assert MotionEventType.UPWARD_MOVEMENT in {e.event_type for e in up_evts}

    # Downward + Fast + Sudden acceleration jump (dy=+260 over 0.05s).
    clock.advance(0.05)
    down_fast_evts = tracker.record_sample(211, 221)
    down_types = {e.event_type for e in down_fast_evts}
    assert MotionEventType.DOWNWARD_MOVEMENT in down_types
    assert MotionEventType.FAST_MOVEMENT in down_types
    assert MotionEventType.SUDDEN_ACCELERATION in down_types

    # Movement stopped during held drag after paused micro-motion (>0.14s).
    clock.advance(0.25)
    stop_evts = tracker.record_sample(212, 221)
    assert MotionEventType.MOVEMENT_STOPPED in {e.event_type for e in stop_evts}

    # End drag clears rolling window & emits DRAG_ENDED.
    clock.advance(0.05)
    end_evts = tracker.end_drag(212, 221)
    assert any(e.event_type == MotionEventType.DRAG_ENDED for e in end_evts)
    assert tracker.is_dragging is False
    assert tracker.sample_count == 0

    # Drag with zero meaningful travel produces DRAG_ENDED + STATIONARY_AFTER_DRAG.
    tracker.start_drag(300, 300)
    clock.advance(0.10)
    stat_evts = tracker.end_drag(301, 301)
    stat_types = {e.event_type for e in stat_evts}
    assert MotionEventType.DRAG_ENDED in stat_types
    assert MotionEventType.STATIONARY_AFTER_DRAG in stat_types


def test_desktop_motion_tracker_bounds_window_and_resets_on_cancel_or_switch() -> None:
    """Rolling window remains strictly bounded and resets cleanly on disable or character switch."""
    clock = _Clock(50.0)
    tracker = DesktopMotionTracker(character_id="nezuko", monotonic_fn=clock)
    tracker.start_drag(0, 0)
    for i in range(1, 25):
        clock.advance(0.05)
        tracker.record_sample(i * 15, 0)
    assert tracker.sample_count <= 5

    # Character switch drops prior drag samples safely.
    tracker.set_character("giyu")
    assert tracker.is_dragging is False
    assert tracker.sample_count == 0
    assert tracker.character_id == "giyu"

    # Disable drops active buffer and prevents start_drag.
    tracker.start_drag(10, 10)
    tracker.set_enabled(False)
    assert tracker.is_dragging is False
    assert tracker.sample_count == 0
    assert tracker.start_drag(10, 10) is None


def test_motion_reaction_interface_gates_cooldowns_dedup_and_hooks() -> None:
    """MotionReactionInterface enforces all runtime gates, cooldowns, and Phase 16B seams."""
    clock = _Clock(200.0)
    iface = MotionReactionInterface(active_character_id="shinobu", default_cooldown_seconds=2.0, monotonic_fn=clock)

    evt = _evt(
        character_id="shinobu",
        event_type=MotionEventType.FAST_MOVEMENT,
        direction=MotionDirection.RIGHT,
        dx=120.0,
        dy=0.0,
        velocity=1200.0,
        acceleration=3000.0,
        timestamp=clock.now,
    )

    # Without a registered Phase 16B hook, zero Demon Slayer lore/complaints leak.
    default_dec = iface.process_motion_event(evt)
    assert default_dec.eligible is True
    assert default_dec.handled is False
    assert default_dec.routed_to_dialogue is False
    assert default_dec.dialogue_intent == ""

    # Rapid repeat inside cooldown is rejected cleanly.
    dup_dec = iface.process_motion_event(evt)
    assert dup_dec.eligible is False
    assert dup_dec.suppression_reason == "cooldown"

    # Opposite direction immediately after cooldown expiration still respects cooldown; after cooldown it accepts.
    clock.advance(2.1)
    same_dir_sig = iface.process_motion_event(evt)
    assert same_dir_sig.eligible is False
    assert same_dir_sig.suppression_reason == "duplicate_suppressed"

    # Register an extensible hook (mocking Phase 16B integration).
    def _hook(event: MotionEvent) -> MotionReactionDecision | None:
        return MotionReactionDecision(
            eligible=True,
            handled=True,
            character_id=event.character_id,
            event_type=event.event_type.value,
            preferred_animation="happy",
            dialogue_intent="motion_fast_drag",
            routed_to_dialogue=True,
        )

    hook: MotionBehaviorHook = _hook
    iface.register_behavior_hook("shinobu", hook)
    clock.advance(3.0)
    hook_dec = iface.process_motion_event(evt)
    assert hook_dec.eligible is True
    assert hook_dec.handled is True
    assert hook_dec.preferred_animation == "happy"
    assert hook_dec.routed_to_dialogue is True

    # Gate checks: stale character, reduced effects, sleeping, disabled, hidden, shutdown.
    clock.advance(3.0)
    stale_evt = _evt(
        character_id="mitsuri",
        event_type=MotionEventType.FAST_MOVEMENT,
        direction=MotionDirection.LEFT,
        dx=-80.0,
        dy=0.0,
        velocity=950.0,
        acceleration=2500.0,
        timestamp=clock.now,
    )
    assert iface.process_motion_event(stale_evt).suppression_reason == "stale_character"

    iface.configure(reduced_visual_effects=True)
    assert iface.process_motion_event(evt).suppression_reason == "reduced_visual_effects"
    iface.configure(reduced_visual_effects=False, sleeping=True)
    assert iface.process_motion_event(evt).suppression_reason == "buddy_sleeping"
    iface.configure(sleeping=False, buddy_visible=False)
    assert iface.process_motion_event(evt).suppression_reason == "buddy_hidden"
    iface.configure(buddy_visible=True, motion_enabled=False)
    assert iface.process_motion_event(evt).suppression_reason == "disabled_by_setting"
    iface.configure(motion_enabled=True, interactive_reactions_enabled=False)
    assert iface.process_motion_event(evt).suppression_reason == "disabled_by_setting"

    iface.configure(interactive_reactions_enabled=True)
    iface.shutdown()
    assert iface.process_motion_event(evt).suppression_reason == "shutting_down"
