"""Tests for SpeechBubble rendering, wrapping, dismissal, timeouts, and edge positioning."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication

from desktop_buddy.ui.positioning import ScreenBounds, calculate_anchored_popup_position
from desktop_buddy.ui.speech_bubble import SpeechBubble


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_speech_bubble_display_wrapping_single_instance_and_dismissal() -> None:
    """SpeechBubble displays non-activating wrapped messages, never stacks, and dismisses cleanly."""
    _ensure_qt_app()
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]
    bubble = SpeechBubble(screens_provider=lambda: screens, enable_animations=False)
    dismissed: list[str] = []
    bubble.dismissed.connect(dismissed.append)

    try:
        anchor = QRect(1080, 490, 160, 160)
        long_msg = "You've got this! Take things one little step at a time, and remember to stretch."
        bubble.show_message(long_msg, anchor, duration_ms=5000, category="encouragement")

        assert bubble.isVisible() is True
        assert bubble.active_category == "encouragement"
        assert bubble.auto_hide_active is True
        assert bubble.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating) is True
        assert bubble.width() <= 284
        assert screens[0].available_geometry.contains(bubble.geometry())
        # Never covers BuddyWindow hit area.
        assert not bubble.geometry().intersects(anchor)

        # Updating message replaces content in place without creating another window.
        bubble.show_message("Hehe, that tickles!", anchor, duration_ms=4000, category="pet")
        assert bubble.message_label.text() == "Hehe, that tickles!"
        assert bubble.active_category == "pet"

        # Clicking dismiss hides immediately and emits active category.
        bubble.dismiss_button.click()
        assert bubble.isVisible() is False
        assert bubble.auto_hide_active is False
        assert dismissed == ["pet"]
    finally:
        bubble.close()
        bubble.deleteLater()


def test_speech_bubble_auto_hides_on_timeout_and_flips_at_top_screen_edge() -> None:
    """SpeechBubble auto-hides after duration and flips below BuddyWindow near top edge."""
    _ensure_qt_app()
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1000, 700),
            available_geometry=QRect(0, 0, 1000, 660),
            is_primary=True,
        )
    ]
    bubble = SpeechBubble(screens_provider=lambda: screens, enable_animations=False)
    expired_spy = QSignalSpy(bubble.expired)
    assert expired_spy.isValid()
    expired: list[bool] = []
    bubble.expired.connect(lambda: expired.append(True))

    try:
        top_anchor = QRect(420, 4, 160, 160)
        bubble.show_message("Hiiii!", top_anchor, duration_ms=40, category="greeting")
        assert bubble.placement == "below"
        assert bubble.y() >= top_anchor.bottom()
        assert screens[0].available_geometry.contains(bubble.geometry())

        # Wait deterministically on the Qt expired signal rather than an open-loop sleep.
        if expired_spy.count() == 0:
            assert expired_spy.wait(1000) is True
        assert bubble.isVisible() is False
        assert bubble.auto_hide_active is False
        assert expired == [True]
    finally:
        bubble.close()
        bubble.deleteLater()


def test_calculate_anchored_popup_position_clamps_near_corners() -> None:
    """Pure popup positioning helper never clips past bottom-right or left edges."""
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]
    x, y, placement = calculate_anchored_popup_position(
        QRect(1110, 510, 160, 160),
        QSize(260, 80),
        screens,
    )
    rect = QRect(x, y, 260, 80)
    assert placement == "above"
    assert screens[0].available_geometry.contains(rect)
