"""Tests for BreakReminderManager scheduling, snooze, DND, quiet hours, and inactivity guards."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QApplication

from desktop_buddy.utilities import (
    BreakReminderManager,
    UtilitySettings,
    is_in_quiet_hours,
)


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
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


def test_quiet_hours_helper_handles_overnight_and_daytime_ranges() -> None:
    """Quiet-hours evaluator handles midnight wrap cleanly without crashing on edge times."""
    assert is_in_quiet_hours(datetime(2026, 12, 4, 23, 30), "22:00", "07:00") is True
    assert is_in_quiet_hours(datetime(2026, 12, 4, 6, 45), "22:00", "07:00") is True
    assert is_in_quiet_hours(datetime(2026, 12, 4, 14, 0), "22:00", "07:00") is False
    assert is_in_quiet_hours(datetime(2026, 12, 4, 13, 15), "13:00", "14:00") is True


def test_break_reminder_delivery_snooze_dnd_focus_inactivity_and_cooldowns() -> None:
    """BreakReminderManager triggers once due, snoozes cleanly, and respects every suppression rule."""
    _ensure_qt_app()
    clock = FakeClock(1000.0)
    local_time = datetime(2026, 12, 4, 15, 0)
    focus_active = False
    cooldown_active = False

    settings = UtilitySettings(
        break_reminder_enabled=True,
        break_work_interval_minutes=50,
        break_duration_minutes=5,
        break_snooze_minutes=5,
        break_allow_during_focus=False,
        dnd_enabled=False,
        quiet_hours_enabled=True,
        quiet_hours_start="22:00",
        quiet_hours_end="07:00",
    )

    mgr = BreakReminderManager(
        settings,
        is_focus_active_fn=lambda: focus_active,
        is_cooldown_active_fn=lambda: cooldown_active,
        monotonic_fn=clock,
        local_now_fn=lambda: local_time,
    )
    triggered: list[int] = []
    mgr.reminder_triggered.connect(lambda p: triggered.append(p.work_minutes))

    try:
        assert mgr.start() is True

        # Active work accumulates; quiet hours suppress delivery cleanly.
        local_time = datetime(2026, 12, 4, 22, 30)
        clock.advance(51 * 60.0)
        assert mgr.check() is None
        assert triggered == []

        # Back outside quiet hours -> DND suppresses delivery cleanly.
        local_time = datetime(2026, 12, 4, 15, 30)
        mgr.apply_settings(UtilitySettings(**{**settings.__dict__, "dnd_enabled": True}))
        assert mgr.check() is None
        mgr.apply_settings(settings)

        # Inactive/sleeping suppresses delivery cleanly.
        mgr.set_activity_state("extended_inactive")
        assert mgr.check() is None
        mgr.set_activity_state("active_working")

        # Focus session suppresses delivery cleanly.
        focus_active = True
        assert mgr.check() is None
        focus_active = False

        # Cooldown suppresses delivery cleanly.
        cooldown_active = True
        assert mgr.check() is None
        cooldown_active = False

        # All clear -> fires EXACTLY once! Calling check() repeatedly avoids duplicates.
        payload = mgr.check()
        assert payload is not None
        assert mgr.check() is None
        assert triggered == [50]

        # Snooze delays 5 minutes then fires again cleanly.
        mgr.snooze(minutes=5)
        assert mgr.pending_reminder is False
        clock.advance(120.0)
        assert mgr.check() is None
        clock.advance(190.0)
        assert mgr.check() is not None
        assert len(triggered) == 2

        # Dismiss resets streak cleanly.
        mgr.dismiss()
        assert mgr.active_work_seconds == 0.0

        # Disable stops timer completely.
        mgr.apply_settings(UtilitySettings(**{**settings.__dict__, "break_reminder_enabled": False}))
        assert mgr.timer_active is False
    finally:
        mgr.shutdown()
        assert mgr.timer_active is False
