"""Tests for the Phase 02 floating buddy window and placeholder surface."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from desktop_buddy.core.constants import (
    APP_NAME,
    BUDDY_DEFAULT_HEIGHT,
    BUDDY_DEFAULT_WIDTH,
)
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.buddy_window import BuddyWindow
from desktop_buddy.ui.positioning import ScreenBounds


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _make_mouse_event(
    event_type: QEvent.Type,
    local_pos: QPoint,
    global_pos: QPoint,
    button: Qt.MouseButton,
    buttons: Qt.MouseButton,
) -> QMouseEvent:
    local_f = QPointF(local_pos)
    global_f = QPointF(global_pos)
    return QMouseEvent(
        event_type,
        local_f,
        local_f,
        global_f,
        button,
        buttons,
        Qt.KeyboardModifier.NoModifier,
    )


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

        # Verify QPainter paintEvent executes cleanly with transparent background margins.
        pixmap = window.surface.grab()
        assert not pixmap.isNull()
        assert pixmap.width() == BUDDY_DEFAULT_WIDTH
        assert pixmap.height() == BUDDY_DEFAULT_HEIGHT
        image = pixmap.toImage()
        assert image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(BUDDY_DEFAULT_WIDTH // 2, BUDDY_DEFAULT_HEIGHT // 2).alpha() > 0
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


def test_buddy_window_drag_preserves_cursor_offset_and_finishes_on_release() -> None:
    """Dragging follows pointer offset without jumping and emits position on release."""
    _ensure_qt_app()
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]
    window = BuddyWindow(screens_provider=lambda: screens)
    emitted_positions: list[tuple[int, int, str]] = []
    window.position_changed.connect(lambda x, y, name: emitted_positions.append((x, y, name)))

    try:
        window.move(100, 100)
        window.show_buddy()

        # Press inside window at offset (45, 65) -> global (145, 165).
        press_local = QPoint(45, 65)
        press_global = QPoint(145, 165)
        window.mousePressEvent(
            _make_mouse_event(
                QEvent.Type.MouseButtonPress,
                press_local,
                press_global,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
            )
        )

        # Tiny jitter below threshold must NOT move the window.
        window.mouseMoveEvent(
            _make_mouse_event(
                QEvent.Type.MouseMove,
                QPoint(46, 66),
                QPoint(146, 166),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
            )
        )
        assert window.pos() == QPoint(100, 100)
        assert window.is_dragging is False

        # Move past threshold to global (345, 315) -> window should move to (300, 250), preserving (45, 65) offset.
        window.mouseMoveEvent(
            _make_mouse_event(
                QEvent.Type.MouseMove,
                press_local,
                QPoint(345, 315),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
            )
        )
        assert window.is_dragging is True
        assert window.pos() == QPoint(300, 250)

        # Release finishes dragging and emits final position.
        window.mouseReleaseEvent(
            _make_mouse_event(
                QEvent.Type.MouseButtonRelease,
                press_local,
                QPoint(345, 315),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
            )
        )
        assert window.is_dragging is False
        assert emitted_positions == [(300, 250, "DISPLAY1")]

        # Further mouse move without holding LeftButton does not move window.
        window.mouseMoveEvent(
            _make_mouse_event(
                QEvent.Type.MouseMove,
                press_local,
                QPoint(500, 500),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton,
            )
        )
        assert window.pos() == QPoint(300, 250)
    finally:
        window.close()


def test_simple_click_without_drag_does_not_emit_position_changed() -> None:
    """Clicking and releasing without dragging leaves position unchanged and avoids writes."""
    _ensure_qt_app()
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]
    window = BuddyWindow(screens_provider=lambda: screens)
    emitted_positions: list[tuple[int, int, str]] = []
    window.position_changed.connect(lambda x, y, name: emitted_positions.append((x, y, name)))

    try:
        window.move(200, 200)
        window.mousePressEvent(
            _make_mouse_event(
                QEvent.Type.MouseButtonPress,
                QPoint(50, 50),
                QPoint(250, 250),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
            )
        )
        window.mouseReleaseEvent(
            _make_mouse_event(
                QEvent.Type.MouseButtonRelease,
                QPoint(50, 50),
                QPoint(250, 250),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
            )
        )
        assert window.pos() == QPoint(200, 200)
        assert emitted_positions == []
    finally:
        window.close()


def test_buddy_window_drag_clamps_within_screens_and_ignores_right_click() -> None:
    """Dragging cannot leave available screens and non-left clicks do not drag."""
    _ensure_qt_app()
    screens = [
        ScreenBounds(
            name="LEFT",
            geometry=QRect(-1280, 0, 1280, 720),
            available_geometry=QRect(-1280, 0, 1280, 680),
            is_primary=False,
        ),
        ScreenBounds(
            name="PRIMARY",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        ),
    ]
    window = BuddyWindow(screens_provider=lambda: screens)
    try:
        window.move(100, 100)
        window.show_buddy()

        # Right-click press + move must not initiate dragging.
        window.mousePressEvent(
            _make_mouse_event(
                QEvent.Type.MouseButtonPress,
                QPoint(40, 40),
                QPoint(140, 140),
                Qt.MouseButton.RightButton,
                Qt.MouseButton.RightButton,
            )
        )
        window.mouseMoveEvent(
            _make_mouse_event(
                QEvent.Type.MouseMove,
                QPoint(40, 40),
                QPoint(300, 300),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.RightButton,
            )
        )
        assert window.is_dragging is False
        assert window.pos() == QPoint(100, 100)

        # Left-click drag far past the negative left monitor edge clamps cleanly to -1280.
        window.mousePressEvent(
            _make_mouse_event(
                QEvent.Type.MouseButtonPress,
                QPoint(40, 40),
                QPoint(140, 140),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
            )
        )
        window.mouseMoveEvent(
            _make_mouse_event(
                QEvent.Type.MouseMove,
                QPoint(40, 40),
                QPoint(-1900, 140),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
            )
        )
        assert window.pos() == QPoint(-1280, 100)

        window.mouseReleaseEvent(
            _make_mouse_event(
                QEvent.Type.MouseButtonRelease,
                QPoint(40, 40),
                QPoint(-1900, 140),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
            )
        )
        assert window.current_screen_name() == "LEFT"
    finally:
        window.close()
