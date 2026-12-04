"""Tests for privacy-safe ActivityMonitor polling, disable switch, and cleanup."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from desktop_buddy.activity import ActivityMonitor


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


def test_activity_monitor_detects_active_idle_resume_and_cleans_up() -> None:
    """ActivityMonitor tracks active timestamps cleanly, keeps single timer, and cleans up."""
    _ensure_qt_app()
    clock = FakeClock(start=200.0)
    simulated_idle = 0.2

    monitor = ActivityMonitor(
        poll_interval_ms=1500,
        idle_seconds_provider=lambda: simulated_idle,
        monotonic_fn=clock,
    )
    resumed_events: list[float] = []
    monitor.activity_resumed.connect(resumed_events.append)

    try:
        assert monitor.start() is True
        assert monitor.is_running is True
        assert monitor.is_user_active is True
        assert len(monitor.findChildren(QTimer)) == 1

        # Calling start again must NOT allocate duplicate QTimers.
        monitor.start()
        assert len(monitor.findChildren(QTimer)) == 1

        # Move past active cutoff -> inactive without false resumed events.
        clock.advance(20.0)
        simulated_idle = 20.0
        monitor.poll_once()
        assert monitor.is_user_active is False
        assert monitor.current_idle_seconds == 20.0
        assert resumed_events == []

        # New user activity drops OS idle back down -> emits single resumed event.
        clock.advance(1.0)
        simulated_idle = 0.3
        monitor.poll_once()
        assert monitor.is_user_active is True
        assert len(resumed_events) == 1
        assert monitor.last_activity_timestamp > 219.0

        # Disabling stops monitoring completely.
        monitor.set_enabled(False)
        assert monitor.is_running is False
        assert monitor.poll_once() is None
        assert monitor.start() is False
    finally:
        monitor.shutdown()
        assert monitor.is_running is False
