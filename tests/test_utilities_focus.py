"""Tests for Pomodoro-style FocusSessionManager presets, transitions, and composition."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from desktop_buddy.utilities import (
    DEFAULT_FOCUS_PRESETS,
    CountdownTimer,
    FocusPhase,
    FocusSessionManager,
    TimerValidationError,
    resolve_focus_preset,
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


def test_focus_presets_custom_validation_and_timer_composition() -> None:
    """All required presets exist, custom bounds validate safely, and Focus composes CountdownTimer."""
    assert set(DEFAULT_FOCUS_PRESETS.keys()) == {"classic", "long_focus", "short_focus", "custom"}
    assert (DEFAULT_FOCUS_PRESETS["classic"].focus_minutes, DEFAULT_FOCUS_PRESETS["classic"].break_minutes) == (25, 5)
    assert (DEFAULT_FOCUS_PRESETS["long_focus"].focus_minutes, DEFAULT_FOCUS_PRESETS["long_focus"].break_minutes) == (50, 10)
    assert (DEFAULT_FOCUS_PRESETS["short_focus"].focus_minutes, DEFAULT_FOCUS_PRESETS["short_focus"].break_minutes) == (15, 3)

    custom = resolve_focus_preset("custom", custom_focus_minutes=40, custom_break_minutes=8)
    assert custom.focus_minutes == 40 and custom.break_minutes == 8

    with pytest.raises(TimerValidationError):
        resolve_focus_preset("invalid_preset")
    with pytest.raises(TimerValidationError):
        resolve_focus_preset("custom", custom_focus_minutes=0, custom_break_minutes=5)
    with pytest.raises(TimerValidationError):
        resolve_focus_preset("custom", custom_focus_minutes=25, custom_break_minutes=999)


def test_focus_break_focus_cycle_pause_skip_end_and_restart() -> None:
    """Covers focus->break->focus transitions, midpoint encouragement, pause/resume, skip, end, and count."""
    _ensure_qt_app()
    mono = FakeClock(500.0)
    wall = FakeClock(2_000_000.0)
    shared_timer = CountdownTimer(monotonic_fn=mono, wall_time_fn=wall)
    focus = FocusSessionManager(timer=shared_timer)

    events: list[str] = []
    focus.focus_started.connect(lambda p: events.append(f"focus:{p.preset_id}"))
    focus.focus_encouragement_due.connect(lambda: events.append("encourage"))
    focus.focus_completed.connect(lambda c: events.append(f"focus_done:{c}"))
    focus.break_started.connect(lambda m: events.append(f"break:{m}"))
    focus.break_completed.connect(lambda: events.append("break_done"))
    focus.session_ended.connect(lambda: events.append("ended"))

    try:
        # Start Short Focus (15m / 3m), auto_continue_cycles=True tests seamless break -> focus.
        focus.start_session("short_focus", auto_continue_cycles=True)
        assert focus.phase == FocusPhase.FOCUS
        assert focus.timer is shared_timer
        assert focus.remaining_seconds() == pytest.approx(15 * 60.0)

        # Pause halfway through -> preserves exact time.
        mono.advance(8 * 60.0)
        wall.advance(8 * 60.0)
        focus.check()
        assert "encourage" in events  # triggered once past 50%
        assert focus.pause() is True
        assert focus.phase == FocusPhase.PAUSED
        assert focus.is_in_focus_work is True

        mono.advance(600.0)
        wall.advance(600.0)
        assert focus.remaining_seconds() == pytest.approx(7 * 60.0)

        # Resume -> completes focus -> transitions automatically into Break (3m).
        assert focus.resume() is True
        assert focus.phase == FocusPhase.FOCUS
        mono.advance(7 * 60.0 + 1.0)
        wall.advance(7 * 60.0 + 1.0)
        focus.check()
        assert focus.completed_sessions == 1
        assert focus.phase == FocusPhase.BREAK
        assert focus.remaining_seconds() == pytest.approx(3 * 60.0)

        # Break completion automatically starts round 2 when auto_continue_cycles=True.
        mono.advance(3 * 60.0 + 1.0)
        wall.advance(3 * 60.0 + 1.0)
        focus.check()
        assert "break_done" in events
        assert focus.phase == FocusPhase.FOCUS
        assert events.count("focus:short_focus") == 2

        # Complete round 2, then test skip_break + early end + restart.
        mono.advance(15 * 60.0 + 1.0)
        wall.advance(15 * 60.0 + 1.0)
        focus.check()
        assert focus.completed_sessions == 2
        assert focus.phase == FocusPhase.BREAK

        assert focus.skip_break(start_next_focus=True) is True
        assert focus.phase == FocusPhase.FOCUS

        assert focus.end_early() is True
        assert focus.phase == FocusPhase.IDLE
        assert "ended" in events
        assert focus.completed_sessions == 2  # earned sessions preserved

        assert focus.restart_session() is True
        assert focus.phase == FocusPhase.FOCUS
    finally:
        focus.shutdown()
        assert shared_timer.timer_active is False
