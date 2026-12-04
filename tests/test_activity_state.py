"""Tests for ActivitySettings validation and ActivityStateManager transitions."""

from __future__ import annotations

from desktop_buddy.activity import (
    ActivitySettings,
    ActivityStateManager,
    UserActivityState,
    parse_activity_settings,
)


class FakeClock:
    def __init__(self, start: float = 50.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_parse_activity_settings_validates_clamps_and_handles_corrupt_values() -> None:
    """Missing, out-of-range, or wrong-typed settings degrade cleanly to valid defaults."""
    valid = parse_activity_settings(
        {
            "activity_awareness_enabled": False,
            "activity_poll_interval_ms": 1200,
            "inactivity_threshold_seconds": 45,
            "extended_inactivity_threshold_seconds": 120,
            "activity_return_greeting_enabled": True,
            "activity_return_greeting_cooldown_seconds": 90,
        }
    )
    assert valid.enabled is False
    assert valid.poll_interval_ms == 1200
    assert valid.inactivity_threshold_seconds == 45.0
    assert valid.extended_inactivity_threshold_seconds == 120.0
    assert valid.return_greeting_cooldown_seconds == 90.0

    corrupt = parse_activity_settings(
        {
            "activity_awareness_enabled": "yes-string",
            "activity_poll_interval_ms": -50,
            "inactivity_threshold_seconds": 200.0,
            "extended_inactivity_threshold_seconds": 40.0,  # less than short threshold
            "activity_return_greeting_enabled": 1,
            "activity_return_greeting_cooldown_seconds": float("nan"),
        }
    )
    assert corrupt.enabled is True
    assert corrupt.poll_interval_ms == 250
    assert corrupt.inactivity_threshold_seconds == 200.0
    assert corrupt.extended_inactivity_threshold_seconds == 400.0
    assert corrupt.return_greeting_enabled is True
    assert corrupt.return_greeting_cooldown_seconds == 180.0


def test_state_manager_thresholds_hysteresis_and_busy_deferral() -> None:
    """Short inactivity avoids premature sleep, busy defers sleep, and wake differentiates duration."""
    clock = FakeClock()
    busy = False
    settings = ActivitySettings(
        enabled=True,
        inactivity_threshold_seconds=30.0,
        extended_inactivity_threshold_seconds=120.0,
    )
    manager = ActivityStateManager(
        settings,
        is_interaction_busy_fn=lambda: busy,
        monotonic_fn=clock,
    )

    states: list[str] = []
    sleeps: list[bool] = []
    wakes: list[bool] = []
    manager.activity_state_changed.connect(states.append)
    manager.sleep_requested.connect(lambda: sleeps.append(True))
    manager.wake_requested.connect(wakes.append)

    # Repeated active samples never flicker state.
    assert manager.process_idle_sample(0.5) == UserActivityState.ACTIVE_WORKING
    assert manager.process_idle_sample(5.0) == UserActivityState.ACTIVE_WORKING
    assert states == []

    # Short inactivity transitions cleanly without sleeping.
    clock.advance(35.0)
    assert manager.process_idle_sample(35.0) == UserActivityState.SHORT_INACTIVE
    assert sleeps == []

    # Busy interaction defers sleep even past extended threshold.
    busy = True
    clock.advance(95.0)
    assert manager.process_idle_sample(130.0) == UserActivityState.SHORT_INACTIVE
    assert sleeps == []

    # Once interaction ends and user remains inactive, sleep triggers cleanly.
    busy = False
    assert manager.process_idle_sample(132.0) == UserActivityState.EXTENDED_INACTIVE
    assert sleeps == [True]

    # Resuming from extended inactivity emits wake(was_extended=True).
    clock.advance(2.0)
    assert manager.process_idle_sample(0.2) == UserActivityState.ACTIVE_WORKING
    assert wakes == [True]

    # Short inactivity followed by resume emits wake(was_extended=False).
    assert manager.process_idle_sample(35.0) == UserActivityState.SHORT_INACTIVE
    assert manager.process_idle_sample(0.1) == UserActivityState.ACTIVE_WORKING
    assert wakes == [True, False]
