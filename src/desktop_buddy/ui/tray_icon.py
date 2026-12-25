"""System Tray icon controller and context menu for Windows Desktop Buddy."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from desktop_buddy.core.constants import APP_NAME, DEFAULT_BUDDY_DISPLAY_NAME
from desktop_buddy.ui.theme import winter_global_qss

logger = logging.getLogger("desktop_buddy.ui.tray_icon")


def build_tray_icon(avatar_pixmap: QPixmap | None = None, *, size: int = 64) -> QIcon:
    """Create a crisp tray QIcon from the active companion sprite or fallback emblem."""
    canvas = QPixmap(size, size)
    canvas.fill(Qt.GlobalColor.transparent)

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    if avatar_pixmap is not None and not avatar_pixmap.isNull():
        margin = max(2, size // 12)
        target_side = max(8, size - (margin * 2))
        scaled = avatar_pixmap.scaled(
            target_side,
            target_side,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        draw_x = (size - scaled.width()) // 2
        draw_y = (size - scaled.height()) // 2
        painter.drawPixmap(draw_x, draw_y, scaled)
    else:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F48FB1"))
        painter.drawEllipse(6, 8, size - 12, size - 14)
        painter.setBrush(QColor("#2F2521"))
        eye_r = max(3, size // 11)
        painter.drawEllipse(int(size * 0.34), int(size * 0.42), eye_r, eye_r)
        painter.drawEllipse(int(size * 0.56), int(size * 0.42), eye_r, eye_r)

    painter.end()
    return QIcon(canvas)


def _default_tray_host_available() -> bool:
    """Safely probe QSystemTrayIcon availability without aborting in headless CI.

    Qt's tray-availability statics can crash the interpreter when there is no real
    desktop session (e.g. the offscreen platform used in CI), so treat those
    environments as "no tray" without calling into Qt.
    """
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return False
    try:
        platform_name = str(app.platformName())
    except RuntimeError:
        return False
    if platform_name in {"offscreen", "minimal", "minimalegl"}:
        return False
    try:
        return bool(QSystemTrayIcon.isSystemTrayAvailable())
    except (OSError, RuntimeError):
        return False


class BuddyTrayController(QObject):
    """Manages Qt QSystemTrayIcon, companion menu actions, and click behavior safely."""

    show_requested = Signal()
    hide_requested = Signal()
    utilities_requested = Signal()
    settings_requested = Signal()
    toggle_activity_paused_requested = Signal()
    exit_requested = Signal()
    message_clicked = Signal()

    def __init__(
        self,
        *,
        buddy_display_name: str = DEFAULT_BUDDY_DISPLAY_NAME,
        system_tray_available_fn: Callable[[], bool] | None = None,
        tray_factory: Callable[[QObject | None], Any] | None = None,
        parent: QObject | None = None,
        app_logger: logging.Logger | None = None,
    ) -> None:
        super().__init__(parent)
        self._logger = app_logger or logger
        self._display_name = str(buddy_display_name).strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self._tray_available_fn = system_tray_available_fn or _default_tray_host_available
        self._tray_factory = tray_factory or (lambda p: QSystemTrayIcon(p))

        self._tray: Any = None
        self._menu: QMenu | None = None
        self._status_action: QAction | None = None
        self._show_action: QAction | None = None
        self._hide_action: QAction | None = None
        self._pause_action: QAction | None = None
        self._utilities_action: QAction | None = None
        self._settings_action: QAction | None = None
        self._exit_action: QAction | None = None

        self._buddy_visible: bool = True
        self._activity_paused: bool = False
        self._busy_active: bool = False
        self._active_pixmap: QPixmap | None = None
        self._available: bool = False
        self._started: bool = False

    @property
    def is_available(self) -> bool:
        return self._available

    @property
    def is_active(self) -> bool:
        return self._started and self._available and self._tray is not None

    def supportsMessages(self) -> bool:
        """Return whether the active tray host supports balloon/toast messages."""
        if not self.is_active or self._tray is None:
            return False
        supports_msgs = getattr(self._tray, "supportsMessages", None)
        if callable(supports_msgs):
            try:
                return bool(supports_msgs())
            except (OSError, RuntimeError, AttributeError):
                return False
        return True

    @property
    def menu(self) -> QMenu | None:
        return self._menu

    @property
    def exit_action(self) -> QAction | None:
        """Return the tray Exit action so callers and tests can verify it is present."""
        return self._exit_action

    @property
    def tray_icon(self) -> Any:
        return self._tray

    def start(self) -> bool:
        """Create and show QSystemTrayIcon when supported by the OS tray host."""
        if self._tray is not None:
            return self.is_active

        try:
            self._available = bool(self._tray_available_fn())
        except (OSError, RuntimeError):
            self._available = False

        if not self._available:
            # Do not latch the controller into a permanently tray-less state: Windows may
            # not have registered its notification area yet at sign-in/autostart, and a
            # later retry must be able to create the icon and its menu.
            self._logger.info("System Tray host is unavailable in this environment; deferring tray icon.")
            return False

        tray = self._tray_factory(self)
        menu = QMenu()
        menu.setStyleSheet(winter_global_qss())

        status_action = menu.addAction(self._format_status_line())
        status_action.setEnabled(False)
        menu.addSeparator()

        show_action = menu.addAction("Show Buddy")
        show_action.triggered.connect(lambda: self.show_requested.emit())
        hide_action = menu.addAction("Hide Buddy")
        hide_action.triggered.connect(lambda: self.hide_requested.emit())
        menu.addSeparator()

        utilities_action = menu.addAction("Open Utilities")
        utilities_action.triggered.connect(lambda: self.utilities_requested.emit())
        settings_action = menu.addAction("Open Settings")
        settings_action.triggered.connect(lambda: self.settings_requested.emit())
        menu.addSeparator()

        pause_action = menu.addAction("Pause Companion Activity")
        pause_action.triggered.connect(lambda: self.toggle_activity_paused_requested.emit())
        menu.addSeparator()

        exit_action = menu.addAction("Exit Desktop Buddy")
        exit_action.setObjectName("trayExitAction")
        exit_action.triggered.connect(lambda: self.exit_requested.emit())

        self._menu = menu
        self._status_action = status_action
        self._show_action = show_action
        self._hide_action = hide_action
        self._utilities_action = utilities_action
        self._settings_action = settings_action
        self._pause_action = pause_action
        self._exit_action = exit_action

        tray.setIcon(build_tray_icon(self._active_pixmap))
        tray.setToolTip(self._format_tooltip())
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        if hasattr(tray, "messageClicked"):
            tray.messageClicked.connect(lambda: self.message_clicked.emit())
        tray.show()

        self._tray = tray
        self._started = True
        self._refresh_menu_state()
        self._logger.info("System Tray icon initialized and shown.")
        return True

    def update_state(
        self,
        *,
        buddy_visible: bool | None = None,
        activity_paused: bool | None = None,
        busy_active: bool | None = None,
        display_name: str | None = None,
        avatar_pixmap: QPixmap | None = None,
    ) -> None:
        """Keep tray icon, tooltip, and menu actions cleanly synchronized with companion state."""
        if buddy_visible is not None:
            self._buddy_visible = bool(buddy_visible)
        if activity_paused is not None:
            self._activity_paused = bool(activity_paused)
        if busy_active is not None:
            self._busy_active = bool(busy_active)
        if display_name is not None:
            cleaned = str(display_name).strip()
            if cleaned:
                self._display_name = cleaned
        if avatar_pixmap is not None and not avatar_pixmap.isNull():
            self._active_pixmap = QPixmap(avatar_pixmap)
            if self._tray is not None:
                self._tray.setIcon(build_tray_icon(self._active_pixmap))

        if self._tray is not None:
            self._tray.setToolTip(self._format_tooltip())
        self._refresh_menu_state()

    def show_notification(
        self,
        title: str,
        message: str,
        *,
        icon: QSystemTrayIcon.MessageIcon = QSystemTrayIcon.MessageIcon.Information,
        timeout_ms: int = 5000,
    ) -> bool:
        """Show a desktop tray notification when the tray host supports messages."""
        if not self.is_active or self._tray is None:
            return False
        supports_msgs = getattr(self._tray, "supportsMessages", None)
        if callable(supports_msgs) and not bool(supports_msgs()):
            return False
        self._tray.showMessage(title, message, icon, max(1500, int(timeout_ms)))
        return True

    def cleanup(self) -> None:
        """Hide and dispose the system tray icon cleanly so no ghost icon lingers."""
        if self._tray is not None:
            try:
                self._tray.hide()
            except RuntimeError:
                pass
            try:
                self._tray.setContextMenu(None)
            except RuntimeError:
                pass
            if hasattr(self._tray, "deleteLater"):
                self._tray.deleteLater()
            self._tray = None
        if self._menu is not None:
            try:
                self._menu.close()
                self._menu.deleteLater()
            except RuntimeError:
                pass
            self._menu = None
        self._status_action = None
        self._show_action = None
        self._hide_action = None
        self._utilities_action = None
        self._settings_action = None
        self._pause_action = None
        self._exit_action = None
        self._started = False

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # Left click / double click brings buddy cleanly to the desktop.
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_requested.emit()

    def _format_status_line(self) -> str:
        states: list[str] = []
        states.append("Visible" if self._buddy_visible else "Hidden in Tray")
        if self._activity_paused:
            states.append("Activity Paused")
        elif self._busy_active:
            states.append("Quietly Waiting")
        return f"{self._display_name} • {', '.join(states)}"

    def _format_tooltip(self) -> str:
        return f"{APP_NAME} — {self._format_status_line()}"

    def _ensure_exit_action(self) -> None:
        """Guarantee the tray menu always exposes an enabled, visible Exit action."""
        if self._menu is None:
            return
        if self._exit_action is None or self._exit_action not in self._menu.actions():
            action = self._menu.addAction("Exit Desktop Buddy")
            action.setObjectName("trayExitAction")
            action.triggered.connect(lambda: self.exit_requested.emit())
            self._exit_action = action
        self._exit_action.setEnabled(True)
        self._exit_action.setVisible(True)

    def _refresh_menu_state(self) -> None:
        self._ensure_exit_action()
        if self._status_action is not None:
            self._status_action.setText(self._format_status_line())
        if self._show_action is not None:
            self._show_action.setEnabled(True)
            self._show_action.setText("Show / Bring Buddy Forward" if self._buddy_visible else "Show Buddy")
        if self._hide_action is not None:
            self._hide_action.setEnabled(self._buddy_visible)
        if self._pause_action is not None:
            self._pause_action.setText(
                "Resume Companion Activity" if self._activity_paused else "Pause Companion Activity"
            )
