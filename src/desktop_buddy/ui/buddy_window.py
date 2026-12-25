"""Frameless, transparent, always-on-top floating desktop buddy window."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QHideEvent,
    QMouseEvent,
    QMoveEvent,
    QPixmap,
    QShowEvent,
)
from PySide6.QtWidgets import QVBoxLayout, QWidget

from desktop_buddy.core.constants import (
    APP_NAME,
    BUDDY_DEFAULT_HEIGHT,
    BUDDY_DEFAULT_WIDTH,
    BUDDY_DRAG_THRESHOLD,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
)
from desktop_buddy.interaction.motion_tracker import DesktopMotionTracker
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    clamp_drag_position,
    find_nearest_screen,
    get_qt_screen_bounds,
    resolve_window_position,
)

if TYPE_CHECKING:
    from desktop_buddy.animation.animation_controller import AnimationController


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
    clicked = Signal(object)
    drag_state_changed = Signal(bool)
    motion_event_detected = Signal(object)
    moved = Signal(int, int)
    close_to_tray_requested = Signal()
    closed = Signal()

    def __init__(
        self,
        *,
        always_on_top: bool = True,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        animation_controller: AnimationController | None = None,
        motion_enabled: bool = True,
        character_id: str = DEFAULT_CHARACTER_ID,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._always_on_top = bool(always_on_top)
        self._close_to_tray = False
        self._force_closing = False
        self._screens_provider = screens_provider or get_qt_screen_bounds
        self._animation_controller: AnimationController | None = None

        self._press_global_pos: QPoint | None = None
        self._drag_offset: QPoint | None = None
        self._dragging: bool = False
        self._display_name: str = DEFAULT_BUDDY_DISPLAY_NAME
        self._buddy_opacity: float = 1.0
        self._motion_tracker = DesktopMotionTracker(character_id=character_id)
        self._motion_tracker.set_enabled(motion_enabled)

        self.setObjectName("buddyWindow")
        self.setWindowTitle(APP_NAME)
        self.set_display_name(DEFAULT_BUDDY_DISPLAY_NAME)
        self.setWindowFlags(build_buddy_window_flags(always_on_top=self._always_on_top))

        # True per-pixel transparency and non-focus-stealing appearance on Windows.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        # Qt defaults Tool windows to WA_QuitOnClose=False; keep True so closing exits cleanly.
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.setMinimumSize(64, 64)
        self.resize(BUDDY_DEFAULT_WIDTH, BUDDY_DEFAULT_HEIGHT)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.surface = BuddySurface(self)
        layout.addWidget(self.surface)
        layout.activate()

        if animation_controller is not None:
            self.bind_animation_controller(animation_controller)

    @property
    def always_on_top(self) -> bool:
        """Return whether WindowStaysOnTopHint is currently enabled."""
        return self._always_on_top

    @property
    def buddy_display_name(self) -> str:
        """Return the personalized display name used in tooltips and accessibility."""
        return self._display_name

    @property
    def buddy_opacity(self) -> float:
        """Return validated floating window opacity in [0.60, 1.00]."""
        return self._buddy_opacity

    def set_buddy_opacity(self, opacity: float) -> None:
        """Apply a safe floating opacity without risking an invisible buddy window."""
        if isinstance(opacity, bool) or not isinstance(opacity, (int, float)):
            return
        clamped = max(0.60, min(1.00, float(opacity)))
        self._buddy_opacity = clamped
        self.setWindowOpacity(clamped)

    def set_display_name(self, name: str) -> None:
        """Set the buddy's display name while preserving the internal window title."""
        cleaned = str(name).strip() if isinstance(name, str) else ""
        self._display_name = cleaned or DEFAULT_BUDDY_DISPLAY_NAME
        self.setToolTip(self._display_name)
        self.setAccessibleName(self._display_name)

    @property
    def is_dragging(self) -> bool:
        """Return whether a pointer drag gesture is actively in progress."""
        return self._dragging

    @property
    def animation_controller(self) -> AnimationController | None:
        """Return the currently bound animation controller, if any."""
        return self._animation_controller

    def bind_animation_controller(self, controller: AnimationController) -> None:
        """Connect an AnimationController's frame, 2.5D rig, and seasonal effect streams to BuddySurface."""
        if self._animation_controller is controller:
            return
        if self._animation_controller is not None:
            for sig, slot in (
                (self._animation_controller.frame_ready, self.set_character_frame),
                (self._animation_controller.rig_bundle_changed, self.surface.set_rig_bundle),
                (self._animation_controller.pose_ready, self.surface.set_rig_pose),
                (self._animation_controller.seasonal_effect_changed, self.surface.set_seasonal_effect_config),
            ):
                try:
                    sig.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        self._animation_controller = controller
        controller.frame_ready.connect(self.set_character_frame)
        controller.rig_bundle_changed.connect(self.surface.set_rig_bundle)
        controller.pose_ready.connect(self.surface.set_rig_pose)
        controller.seasonal_effect_changed.connect(self.surface.set_seasonal_effect_config)
        self.surface.set_rig_bundle(controller.active_rig_bundle())
        self.surface.set_rig_pose(controller.active_rig_pose())
        self.surface.set_seasonal_effect_config(controller.seasonal_state.effect_config)
        self.set_character_frame(controller.current_pixmap())

    def set_character_frame(self, pixmap: QPixmap | None) -> None:
        """Forward a character frame to the rendering surface."""
        self.surface.set_frame(pixmap)

    def play_visual_feedback(self, kind: str, *, duration_ms: int = 1650) -> None:
        """Play a brief interaction micro-effect overlay on the buddy surface."""
        self.surface.play_feedback(kind, duration_ms=duration_ms)

    def set_visual_effects_enabled(self, enabled: bool) -> None:
        """Enable or disable interaction bounce and particle overlays."""
        self.surface.set_effects_enabled(enabled)

    def apply_character_scale(self, scale: float) -> None:
        """Resize the floating buddy window proportionally using a valid positive scale."""
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or scale <= 0:
            return
        width = max(64, round(BUDDY_DEFAULT_WIDTH * float(scale)))
        height = max(64, round(BUDDY_DEFAULT_HEIGHT * float(scale)))
        self.resize(width, height)

    def ensure_within_screens(self) -> None:
        """Keep current window bounds safely inside active monitor coordinates after resizing."""
        screens = list(self._screens_provider())
        if not screens:
            return
        cx, cy = clamp_drag_position(self.x(), self.y(), self.size(), screens)
        if cx != self.x() or cy != self.y():
            self.move(cx, cy)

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
        self._motion_tracker.cancel()

    @property
    def motion_tracker(self) -> DesktopMotionTracker:
        """Return bounded event-driven desktop drag motion tracker."""
        return self._motion_tracker

    def set_motion_detection_enabled(self, enabled: bool) -> None:
        """Enable or disable drag motion event classification dynamically."""
        self._motion_tracker.set_enabled(enabled)

    def set_motion_character_id(self, character_id: str) -> None:
        """Update active character scope on the drag motion tracker cleanly."""
        self._motion_tracker.set_character(character_id)

    def cancel_motion_tracking(self) -> None:
        """Abort any active drag tracking buffer immediately."""
        self._motion_tracker.cancel()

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
            self.drag_state_changed.emit(True)
            start_evt = self._motion_tracker.start_drag(global_pos.x(), global_pos.y())
            if start_evt is not None:
                self.motion_event_detected.emit(start_evt)

        desired = global_pos - self._drag_offset
        screens = list(self._screens_provider())
        clamped_x, clamped_y = clamp_drag_position(desired.x(), desired.y(), self.size(), screens)
        self.move(clamped_x, clamped_y)
        for motion_evt in self._motion_tracker.record_sample(global_pos.x(), global_pos.y()):
            self.motion_event_detected.emit(motion_evt)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Finish dragging or emit click when released below drag threshold."""
        if event.button() == Qt.MouseButton.LeftButton and self._press_global_pos is not None:
            was_dragging = self._dragging
            release_global = event.globalPosition().toPoint()
            end_events = (
                self._motion_tracker.end_drag(release_global.x(), release_global.y())
                if was_dragging
                else ()
            )
            self._reset_drag_state()
            if was_dragging:
                for motion_evt in end_events:
                    self.motion_event_detected.emit(motion_evt)
                self.drag_state_changed.emit(False)
                pos = self.pos()
                self.position_changed.emit(pos.x(), pos.y(), self.current_screen_name())
            else:
                self.clicked.emit(release_global)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def moveEvent(self, event: QMoveEvent) -> None:
        """Notify anchored companions (speech bubbles/menus) when BuddyWindow moves."""
        super().moveEvent(event)
        pos = event.pos()
        self.moved.emit(pos.x(), pos.y())

    def showEvent(self, event: QShowEvent) -> None:
        """Emit visibility change when the buddy window becomes visible."""
        super().showEvent(event)
        self.visibility_changed.emit(True)

    def hideEvent(self, event: QHideEvent) -> None:
        """Emit visibility change when the buddy window is hidden."""
        super().hideEvent(event)
        self.visibility_changed.emit(False)

    def set_close_to_tray(self, enabled: bool) -> None:
        """Configure whether window-close events minimize to tray instead of exiting."""
        self._close_to_tray = bool(enabled)

    def force_close(self) -> bool:
        """Bypass close-to-tray behavior during explicit full application shutdown."""
        self._force_closing = True
        try:
            return self.close()
        finally:
            self._force_closing = False

    def closeEvent(self, event: QCloseEvent) -> None:
        """Hide to tray when configured, or clean up drag/animation state on real close."""
        self._reset_drag_state()
        if self._close_to_tray and not self._force_closing:
            event.ignore()
            self.close_to_tray_requested.emit()
            return
        self.surface.clear_feedback()
        if self._animation_controller is not None:
            self._animation_controller.shutdown()
        self.closed.emit()
        super().closeEvent(event)
