"""Frameless, transparent, always-on-top floating desktop buddy window."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QHideEvent, QShowEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from desktop_buddy.core.constants import (
    APP_NAME,
    BUDDY_DEFAULT_HEIGHT,
    BUDDY_DEFAULT_WIDTH,
)
from desktop_buddy.ui.buddy_surface import BuddySurface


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
    """Floating desktop companion container window."""

    visibility_changed = Signal(bool)
    closed = Signal()

    def __init__(
        self,
        *,
        always_on_top: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._always_on_top = bool(always_on_top)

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

    def show_buddy(self) -> None:
        """Display or restore the floating buddy without stealing keyboard focus."""
        self.show()
        self.raise_()

    def hide_buddy(self) -> None:
        """Hide the floating buddy while keeping the application session alive."""
        self.hide()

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
        self.closed.emit()
        super().closeEvent(event)
