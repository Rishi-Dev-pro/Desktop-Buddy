"""Tests for shared deadline-based CountdownTimer and sleep-resilient AlarmScheduler."""

from __future__ import annotations

from datetime import datetime, time as dt_time

import pytest
from PySide6.QtWidgets import QApplication

from desktop_buddy.utilities import (
    TIMER_PRESET_MINUTES,
    AlarmScheduler,
    CountdownTimer,
    TimerState,
    TimerValidationError,
    format_duration,
)


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_countdown_timer_start_pause_resume_cancel_and_single_completion() -> None:
    """Timer tracks exact deadlines across pause/resume, cancels safely, and emits completion once."""
    _ensure_qt_app()
    mono = FakeClock(100.0)
    wall = FakeClock(1_700_000_000.0)
    timer = CountdownTimer(monotonic_fn=mono, wall_time_fn=wall)
    completions: list[str] = []
    timer.completed.connect(completions.append)

    try:
        assert timer.state == TimerState.IDLE
        assert TIMER_PRESET_MINUTES == (1, 5, 10, 15, 25, 30, 45, 60)

        timer.start(120.0, label="Tea")
        assert timer.is_running is True
        assert timer.remaining_seconds() == pytest.approx(120.0)
        assert format_duration(120.0) == "02:00"

        mono.advance(45.0)
        wall.advance(45.0)
        timer.check()
        assert timer.remaining_seconds() == pytest.approx(75.0)

        # Pause preserves remaining seconds accurately while clocks continue advancing.
        assert timer.pause() is True
        assert timer.state == TimerState.PAUSED
        assert timer.timer_active is False
        mono.advance(300.0)
        wall.advance(300.0)
        assert timer.remaining_seconds() == pytest.approx(75.0)

        # Resume continues cleanly from 75.0s -> completes once cleanly.
        assert timer.resume() is True
        mono.advance(76.0)
        wall.advance(76.0)
        timer.check()
        timer.check()
        assert timer.state == TimerState.COMPLETED
        assert timer.notification_pending is True
        assert completions == ["Tea"]

        timer.dismiss_notification()
        assert timer.notification_pending is False

        # Restart and cancel works without firing completion.
        assert timer.restart() is True
        assert timer.is_running is True
        assert timer.cancel() is True
        assert timer.state == TimerState.CANCELED
        assert completions == ["Tea"]
    finally:
        timer.shutdown()
        assert timer.timer_active is False


def test_countdown_timer_validation_large_duration_and_sleep_wake_resilience() -> None:
    """Rejects non-positive/too-large durations and uses wall-clock recovery after OS sleep."""
    _ensure_qt_app()
    mono = FakeClock(50.0)
    wall = FakeClock(2_000_000.0)
    timer = CountdownTimer(monotonic_fn=mono, wall_time_fn=wall)
    completions: list[str] = []
    timer.completed.connect(completions.append)

    try:
        for bad in (0, -10, float("nan"), float("inf"), True, 86400 * 10):
            with pytest.raises(TimerValidationError):
                timer.start(bad)  # type: ignore[arg-type]

        # Supports multi-hour large duration cleanly.
        timer.start(3 * 3600.0, label="Long Study")
        assert format_duration(timer.remaining_seconds()) == "3:00:00"
        timer.cancel()

        # Simulate OS sleep where monotonic pauses/barely ticks (+1s) while wall clock jumps +125s.
        timer.start(120.0, label="Sleep Test")
        mono.advance(1.0)
        wall.advance(125.0)
        timer.check()
        assert timer.state == TimerState.COMPLETED
        assert completions == ["Sleep Test"]
    finally:
        timer.shutdown()


def test_alarm_scheduler_duration_and_clock_alarms_no_duplicates() -> None:
    """AlarmScheduler handles duration and local clock-time alarms without duplicate firing."""
    _ensure_qt_app()
    wall = FakeClock(10_000.0)
    local_now = datetime(2026, 12, 4, 16, 0, 0)
    scheduler = AlarmScheduler(wall_time_fn=wall, local_now_fn=lambda: local_now)
    fired: list[str] = []
    scheduler.alarm_triggered.connect(lambda a: fired.append(a.label))

    try:
        a1 = scheduler.schedule_duration_alarm(300.0, label="Stretch")
        a2 = scheduler.schedule_clock_alarm(dt_time(16, 30), label="Call")
        a3 = scheduler.schedule_clock_alarm(dt_time(15, 0), label="Tomorrow")
        assert len(scheduler.active_alarms()) == 3
        assert scheduler.timer_active is True

        # Cancel a2 cleanly.
        assert scheduler.cancel_alarm(a2.alarm_id) is True
        assert scheduler.cancel_alarm(a2.alarm_id) is False
        assert len(scheduler.active_alarms()) == 2

        # Advance past 300s -> Stretch fires once only.
        wall.advance(305.0)
        scheduler.check_alarms()
        scheduler.check_alarms()
        assert fired == ["Stretch"]

        # Tomorrow's 15:00 alarm should be 23h later (~82800s), not yet fired.
        assert len(scheduler.active_alarms()) == 1
        assert scheduler.active_alarms()[0].alarm_id == a3.alarm_id

        wall.advance(83_000.0)
        scheduler.check_alarms()
        assert fired == ["Stretch", "Tomorrow"]
        assert scheduler.timer_active is False
        assert a1.label == "Stretch"
    finally:
        scheduler.shutdown()
        assert scheduler.timer_active is False
