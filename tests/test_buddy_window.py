"""Tests for the Phase 02 floating buddy window and placeholder surface."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from desktop_buddy.core.constants import (
    APP_NAME,
    BUDDY_DEFAULT_HEIGHT,
    BUDDY_DEFAULT_WIDTH,
)
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.buddy_window import BuddyWindow


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_buddy_window_initializes_frameless_transparent_and_topmost() -> None:
    """BuddyWindow configures frameless, transparent, always-on-top, non-activating flags."""
    _ensure_qt_app()
    window = BuddyWindow()
    try:
        flags = window.windowFlags()
        assert window.windowTitle() == APP_NAME
        assert flags & Qt.WindowType.FramelessWindowHint
        assert flags & Qt.WindowType.Tool
        assert flags & Qt.WindowType.NoDropShadowWindowHint
        assert flags & Qt.WindowType.WindowStaysOnTopHint
        assert window.always_on_top is True
        assert window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        assert window.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        assert window.testAttribute(Qt.WidgetAttribute.WA_QuitOnClose)
        assert not window.autoFillBackground()
        assert window.width() == BUDDY_DEFAULT_WIDTH
        assert window.height() == BUDDY_DEFAULT_HEIGHT
    finally:
        window.close()


def test_buddy_surface_placeholder_is_centered_and_renders() -> None:
    """BuddySurface renders a centered static placeholder inside BuddyWindow."""
    _ensure_qt_app()
    window = BuddyWindow()
    try:
        assert isinstance(window.surface, BuddySurface)
        assert window.surface.width() == BUDDY_DEFAULT_WIDTH
        assert window.surface.height() == BUDDY_DEFAULT_HEIGHT

        rect = window.surface.placeholder_rect()
        assert rect.width() > 0
        assert rect.width() == rect.height()
        assert rect.center() == window.surface.rect().center()

        # Verify QPainter paintEvent executes cleanly by grabbing to a pixmap offscreen.
        pixmap = window.surface.grab()
        assert not pixmap.isNull()
        assert pixmap.width() == BUDDY_DEFAULT_WIDTH
        assert pixmap.height() == BUDDY_DEFAULT_HEIGHT
    finally:
        window.close()


def test_buddy_window_show_hide_and_always_on_top_toggle() -> None:
    """BuddyWindow supports showing, hiding, restoring, and toggling always-on-top."""
    _ensure_qt_app()
    window = BuddyWindow(always_on_top=True)
    visibility_events: list[bool] = []
    window.visibility_changed.connect(visibility_events.append)

    try:
        window.show_buddy()
        assert window.isVisible() is True

        window.hide_buddy()
        assert window.isVisible() is False

        window.show_buddy()
        assert window.isVisible() is True

        window.set_always_on_top(False)
        assert window.always_on_top is False
        assert not (window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        assert window.isVisible() is True

        window.set_always_on_top(True)
        assert window.always_on_top is True
        assert bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        assert True in visibility_events
        assert False in visibility_events
    finally:
        window.close()
