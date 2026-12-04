"""Frameless, transparent, always-on-top floating desktop buddy window."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QCloseEvent, QHideEvent, QMouseEvent, QShowEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from desktop_buddy.core.constants import (
    APP_NAME,
    BUDDY_DEFAULT_HEIGHT,
    BUDDY_DEFAULT_WIDTH,
    BUDDY_DRAG_THRESHOLD,
)
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    clamp_drag_position,
    find_nearest_screen,
    get_qt_screen_bounds,
    resolve_window_position,
)


def build_buddy_window_flags(*, always_on_top: bool = True) -> Qt.WindowType:
    """Build Qt window flags for a frameless, non-taskbar floating companion."""
    flags = (
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Tool
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


class BuddyWindow(QWidget):
    """Floating desktop companion container window with dragging and positioning."""

    position_changed = Signal(int, int, str)
    visibility_changed = Signal(bool)
    closed = Signal()

    def __init__(
        self,
        *,
        always_on_top: bool = True,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._always_on_top = bool(always_on_top)
        self._screens_provider = screens_provider or get_qt_screen_bounds

        self._press_global_pos: QPoint | None = None
        self._drag_offset: QPoint | None = None
        self._dragging: bool = False

        self.setObjectName("buddyWindow")
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(build_buddy_window_flags(always_on_top=self._always_on_top))

        # True per-pixel transparency and non-focus-stealing appearance on Windows.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        # Qt defaults Tool windows to WA_QuitOnClose=False; keep True so closing exits cleanly.
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.setFixedSize(BUDDY_DEFAULT_WIDTH, BUDDY_DEFAULT_HEIGHT)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.surface = BuddySurface(self)
        layout.addWidget(self.surface)

    @property
    def always_on_top(self) -> bool:
        """Return whether WindowStaysOnTopHint is currently enabled."""
        return self._always_on_top

    @property
    def is_dragging(self) -> bool:
        """Return whether a pointer drag gesture is actively in progress."""
        return self._dragging

    def set_always_on_top(self, enabled: bool) -> None:
        """Toggle always-on-top flag cleanly without unnecessary recreation."""
        desired = bool(enabled)
        if desired == self._always_on_top:
            return
        was_visible = self.isVisible()
        self._always_on_top = desired
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, desired)
        if was_visible:
            self.show()

    def apply_position(self, saved_position: Any = None) -> tuple[int, int, str]:
        """Resolve and move the window to a safe visible position across active monitors."""
        screens = list(self._screens_provider())
        x, y, screen_name = resolve_window_position(saved_position, screens, self.size())
        self.move(x, y)
        return x, y, screen_name

    def current_screen_name(self) -> str:
        """Return the name of the screen currently containing or nearest the window."""
        screens = list(self._screens_provider())
        if not screens:
            return ""
        return find_nearest_screen(self.geometry(), screens).name

    def show_buddy(self) -> None:
        """Display or restore the floating buddy without stealing keyboard focus."""
        self.show()
        self.raise_()

    def hide_buddy(self) -> None:
        """Hide the floating buddy while keeping the application session alive."""
        self._reset_drag_state()
        self.hide()

    def _reset_drag_state(self) -> None:
        self._press_global_pos = None
        self._drag_offset = None
        self._dragging = False

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Begin tracking a potential left-click drag while preserving cursor offset."""
        if event.button() == Qt.MouseButton.LeftButton:
            global_pos = event.globalPosition().toPoint()
            self._press_global_pos = global_pos
            self._drag_offset = global_pos - self.pos()
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Move the floating window smoothly once pointer movement passes threshold."""
        if (
            self._press_global_pos is None
            or self._drag_offset is None
            or not (event.buttons() & Qt.MouseButton.LeftButton)
        ):
            super().mouseMoveEvent(event)
            return

        global_pos = event.globalPosition().toPoint()
        if not self._dragging:
            if (global_pos - self._press_global_pos).manhattanLength() < BUDDY_DRAG_THRESHOLD:
                event.accept()
                return
            self._dragging = True

        desired = global_pos - self._drag_offset
        screens = list(self._screens_provider())
        clamped_x, clamped_y = clamp_drag_position(desired.x(), desired.y(), self.size(), screens)
        self.move(clamped_x, clamped_y)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Finish dragging and emit the updated position if the window was moved."""
        if event.button() == Qt.MouseButton.LeftButton and self._press_global_pos is not None:
            was_dragging = self._dragging
            self._reset_drag_state()
            if was_dragging:
                pos = self.pos()
                self.position_changed.emit(pos.x(), pos.y(), self.current_screen_name())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        """Emit visibility change when the buddy window becomes visible."""
        super().showEvent(event)
        self.visibility_changed.emit(True)

    def hideEvent(self, event: QHideEvent) -> None:
        """Emit visibility change when the buddy window is hidden."""
        super().hideEvent(event)
        self.visibility_changed.emit(False)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Notify listeners when the buddy window closes gracefully."""
        self._reset_drag_state()
        self.closed.emit()
        super().closeEvent(event)
