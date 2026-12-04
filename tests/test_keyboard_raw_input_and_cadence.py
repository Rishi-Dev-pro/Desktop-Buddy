"""Regression tests for Win32 Raw Input isolation, cadence timing, chat typing, and privacy."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_buddy.activity import (
    ActivityMonitor,
    ActivitySettings,
    ActivityStateManager,
    RawInputKeyboardDetector,
    TypingCadenceConfig,
    TypingCadenceEvaluator,
)
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging


class _FakeClock:
    def __init__(self, start: float = 500.0) -> None:
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_typing_cadence_single_key_vs_burst_pause_and_cutoff() -> None:
    """Single keypress stays idle; qualifying burst activates (~140ms), holds ~600ms pauses, stops at ~800ms."""
    clock = _FakeClock(start=100.0)
    ev = TypingCadenceEvaluator(TypingCadenceConfig(), monotonic_fn=clock)

    # 1. Single keypress (1 down + 1 up within 80ms) must NEVER start typing
    assert ev.record_event(clock()) is False
    clock.advance(0.08)
    assert ev.record_event(clock()) is False
    assert ev.next_check_delay_ms(clock()) is None
    clock.advance(0.90)
    assert ev.evaluate(clock()) is False

    # 2. Qualifying burst (3 events spanning >= 140ms) activates right away
    assert ev.record_event(clock()) is False
    clock.advance(0.07)
    assert ev.record_event(clock()) is False
    clock.advance(0.08)  # span = 150ms >= 140ms
    assert ev.record_event(clock()) is True
    assert ev.is_typing is True

    # 3. Short pause (550ms < 600ms pause tolerance / 800ms cutoff) does NOT flicker off
    clock.advance(0.55)
    assert ev.evaluate(clock()) is True
    assert ev.record_event(clock()) is True

    # 4. Inactivity past stop_cutoff (800ms) stops typing cleanly
    clock.advance(0.70)
    assert ev.evaluate(clock()) is True
    clock.advance(0.11)  # total 810ms >= 800ms
    assert ev.evaluate(clock()) is False


def test_mouse_activity_never_triggers_typing_and_timers_stay_single() -> None:
    """Mouse clicks/motion via GetLastInputInfo never activate typing; single timer invariants hold."""
    _ensure_qt_app()
    clock = _FakeClock(start=200.0)
    mouse_idle = 0.25

    monitor = ActivityMonitor(
        poll_interval_ms=1000,
        idle_seconds_provider=lambda: mouse_idle,
        monotonic_fn=clock,
        enable_native_input=False,
    )
    mgr = ActivityStateManager(
        ActivitySettings(),
        monotonic_fn=clock,
    )
    started_count = 0
    stopped_count = 0

    def _on_start() -> None:
        nonlocal started_count
        started_count += 1

    def _on_stop() -> None:
        nonlocal stopped_count
        stopped_count += 1

    monitor.activity_sampled.connect(mgr.process_idle_sample)
    monitor.keyboard_activity_detected.connect(mgr.notify_keyboard_activity)
    mgr.typing_started.connect(_on_start)
    mgr.typing_stopped.connect(_on_stop)

    try:
        monitor.start()
        assert len(monitor.findChildren(QTimer)) == 1
        assert len(mgr.findChildren(QTimer)) == 1

        # Simulate frantic mouse clicks/moves collapsing idle back to ~0s repeatedly
        for idx in range(10):
            clock.advance(0.15)
            mouse_idle = 0.02 if idx % 2 == 0 else 0.30
            monitor.poll_once()
        monitor.mark_manual_activity()
        assert mgr.is_typing is False
        assert started_count == 0

        # Now feed real continuous keyboard events across 1.2s -> starts ONCE (no flicker), stops cleanly
        t = clock.now
        for step_ms in (0, 70, 150, 260, 420, 780, 950):
            monitor.notify_keyboard_activity(t + step_ms / 1000.0)
        assert mgr.is_typing is True
        assert started_count == 1
        assert len(monitor.findChildren(QTimer)) == 1
        assert len(mgr.findChildren(QTimer)) == 1

        # Past 800ms stop cutoff after 950ms -> single clean typing_stopped
        mgr.check_typing_timeout(t + 1.80)
        assert mgr.is_typing is False
        assert stopped_count == 1
    finally:
        mgr.shutdown()
        monitor.shutdown()


def test_raw_input_filter_cleanup_privacy_and_native_header_isolation(monkeypatch) -> None:
    """RawInput filter isolates RIM_TYPEKEYBOARD only, cleans up safely, and never stores key content."""
    _ensure_qt_app()
    clock = _FakeClock(start=300.0)
    detector = RawInputKeyboardDetector(monotonic_fn=clock, enable_native=False)
    observed: list[float] = []
    detector.activity_observed.connect(observed.append)

    try:
        # In offscreen/disabled test mode it degrades cleanly without faking mouse-as-typing
        assert detector.start() is False
        assert detector.raw_input_active is False
        detector.stop()

        if sys.platform == "win32":
            from desktop_buddy.activity import keyboard_input as ki

            flt = ki._RawInputNativeFilter(observed.append, monotonic_fn=clock)
            flt.set_active(True)
            msg = ctypes.wintypes.MSG()
            msg.message = ki._WM_INPUT
            msg.lParam = 12345

            # Fake mouse event (dwType=0 RIM_TYPEMOUSE) -> strictly ignored
            def fake_raw_mouse(_h, _ui, p_data, _pcb, _cb_hdr):
                hdr = ctypes.cast(p_data, ctypes.POINTER(ki._RAWINPUTHEADER)).contents
                hdr.dwType = 0
                return ctypes.sizeof(ki._RAWINPUTHEADER)

            monkeypatch.setattr(ki._user32, "GetRawInputData", fake_raw_mouse)
            flt.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg))
            assert observed == []

            # Fake keyboard header event (dwType=1 RIM_TYPEKEYBOARD) -> emits timestamp ONLY
            def fake_raw_kbd(_h, _ui, p_data, _pcb, _cb_hdr):
                hdr = ctypes.cast(p_data, ctypes.POINTER(ki._RAWINPUTHEADER)).contents
                hdr.dwType = ki._RIM_TYPEKEYBOARD
                return ctypes.sizeof(ki._RAWINPUTHEADER)

            monkeypatch.setattr(ki._user32, "GetRawInputData", fake_raw_kbd)
            flt.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg))
            assert observed == [300.0]

        dump = json.dumps(
            {k: v for k, v in detector.__dict__.items() if isinstance(v, (int, float, str, bool, list, dict))}
        )
        assert "key" not in dump.lower()
        assert "scancode" not in dump.lower()
        assert "vkey" not in dump.lower()
    finally:
        detector.shutdown()


def test_chat_input_uses_qt_text_edited_signals_and_stops_on_send(tmp_path: Path, caplog) -> None:
    """In-chat typing drives animation via Qt textEdited independent of OS hooks and keeps keystrokes out of logs."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Mira",
            "character_id": "byte",
            "character_display_name": "Byte",
        }
    )
    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        ctx.show_buddy(persist=False)
        assert ctx.chat_window is not None
        assert ctx.activity_state_manager is not None
        ctx.chat_window.set_reply_delay_ms(0)
        ctx.open_chat_window()

        # Programmatic setText must NOT trigger typing animation
        ctx.chat_window.input_edit.setText("ab")
        assert ctx.activity_state_manager.is_typing is False
        ctx.chat_window.input_edit.clear()

        secret_phrase = "SecretPassword123!"
        with caplog.at_level(logging.DEBUG, logger="desktop_buddy"):
            QTest.keyClicks(ctx.chat_window.input_edit, secret_phrase, delay=25)
            QApplication.processEvents()
            assert ctx.activity_state_manager.is_typing is True
            assert ctx.current_animation_state() == "watching"

            # Submitting immediately stops typing cadence cleanly
            ctx.chat_window.send_btn.click()
            QApplication.processEvents()
            assert ctx.activity_state_manager.is_typing is False

        assert secret_phrase not in "\n".join(caplog.messages)
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()
