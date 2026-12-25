"""Floating, non-activating speech bubble component anchored cleanly near BuddyWindow."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QCloseEvent, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from desktop_buddy.ui.positioning import (
    ScreenBounds,
    find_non_overlapping_popup_position,
    get_qt_screen_bounds,
)
from desktop_buddy.ui.theme import FONT_STACK, WinterPalette

_TAIL_HEIGHT = 8
_CARD_RADIUS = 14


def build_speech_bubble_flags(*, always_on_top: bool = True) -> Qt.WindowType:
    """Build non-activating, translucent floating window flags matching BuddyWindow."""
    flags = (
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Tool
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


class SpeechBubble(QWidget):
    """Single-instance floating speech bubble anchored near the desktop buddy."""

    dismissed = Signal(str)
    expired = Signal()
    cleared = Signal()

    def __init__(
        self,
        *,
        always_on_top: bool = True,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        avoid_rects_provider: Callable[[], Sequence[QRect]] | None = None,
        enable_animations: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._always_on_top = bool(always_on_top)
        self._screens_provider = screens_provider or get_qt_screen_bounds
        self._avoid_rects_provider = avoid_rects_provider
        self._enable_animations = bool(enable_animations)
        self._active_category: str = ""
        self._placement: str = "above"
        self._anchor_rect: QRect | None = None
        self._fade_animation: QPropertyAnimation | None = None
        self._hidden_for_overlap: bool = False
        self._has_active_message: bool = False
        self._last_fits_without_overlap: bool = True

        self.setObjectName("speechBubble")
        self.setWindowFlags(build_speech_bubble_flags(always_on_top=self._always_on_top))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.message_label = QLabel("", self)
        self.message_label.setObjectName("speechBubbleText")
        self.message_label.setWordWrap(True)
        self.message_label.setMaximumWidth(228)
        P = WinterPalette
        self.message_label.setStyleSheet(
            f"color: {P.SNOW_WHITE}; font-family: {FONT_STACK}; "
            "font-size: 13px; font-weight: 500; background: transparent;"
        )

        self.dismiss_button = QPushButton("×", self)
        self.dismiss_button.setObjectName("bubbleDismissButton")
        self.dismiss_button.setAccessibleName("Dismiss speech bubble")
        self.dismiss_button.setFixedSize(20, 20)
        self.dismiss_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dismiss_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.dismiss_button.setStyleSheet(
            f"QPushButton {{ color: {P.FROSTED_BLUE}; background: transparent; border: none; "
            "font-size: 14px; font-weight: 700; border-radius: 10px; } "
            f"QPushButton:hover {{ color: {P.SNOW_WHITE}; background: {P.FROST_HOVER}; }}"
        )
        self.dismiss_button.clicked.connect(self.dismiss)

        self._content_layout = QHBoxLayout(self)
        self._content_layout.setContentsMargins(14, 10, 10, 10 + _TAIL_HEIGHT)
        self._content_layout.setSpacing(6)
        self._content_layout.addWidget(self.message_label, 1)
        self._content_layout.addWidget(self.dismiss_button, 0, Qt.AlignmentFlag.AlignTop)

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self._on_auto_hide_timeout)

    @property
    def always_on_top(self) -> bool:
        """Return whether WindowStaysOnTopHint is active on the bubble."""
        return self._always_on_top

    @property
    def active_category(self) -> str:
        """Return the interaction category associated with the currently visible message."""
        return self._active_category

    @property
    def placement(self) -> str:
        """Return current bubble placement relative to buddy anchor ('above'/'below'/'left'/'right')."""
        return self._placement

    @property
    def auto_hide_active(self) -> bool:
        """Return True while an auto-hide timer is running."""
        return self._auto_hide_timer.isActive()

    @property
    def animations_enabled(self) -> bool:
        """Return True when speech bubble fade animations are enabled."""
        return self._enable_animations

    def set_animations_enabled(self, enabled: bool) -> None:
        """Enable or disable fade animations safely for reduced-visual-effects mode."""
        self._enable_animations = bool(enabled)
        if not self._enable_animations and self._fade_animation is not None:
            self._fade_animation.stop()
            self.setWindowOpacity(1.0)

    def set_always_on_top(self, enabled: bool) -> None:
        """Match BuddyWindow always-on-top state cleanly."""
        desired = bool(enabled)
        if desired == self._always_on_top:
            return
        was_visible = self.isVisible()
        self._always_on_top = desired
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, desired)
        if was_visible:
            self.show()

    @property
    def hidden_for_overlap(self) -> bool:
        """Return True when temporarily hidden while an active menu occupies every safe slot."""
        return self._hidden_for_overlap

    def set_avoid_rects_provider(self, provider: Callable[[], Sequence[QRect]] | None) -> None:
        """Set a dynamic provider returning popup rects (e.g. open menu) to avoid."""
        self._avoid_rects_provider = provider

    def show_message(
        self,
        text: str,
        anchor_rect: QRect,
        *,
        duration_ms: int = 3600,
        category: str = "",
    ) -> None:
        """Replace any active message and display near ``anchor_rect`` cleanly."""
        clean_text = str(text or "").strip()
        if not clean_text:
            self.hide_bubble(animated=False)
            return

        self._auto_hide_timer.stop()
        if self._fade_animation is not None:
            self._fade_animation.stop()

        self._active_category = str(category)
        self._anchor_rect = QRect(anchor_rect)
        self._has_active_message = True
        self.message_label.setText(clean_text)

        fits = self._recalculate_layout_and_position()
        if not fits:
            self._hidden_for_overlap = True
            self.hide()
            if duration_ms > 0:
                self._auto_hide_timer.start(int(duration_ms))
            return

        self._hidden_for_overlap = False
        if self._enable_animations:
            self.setWindowOpacity(0.0)
            self.show()
            self.raise_()
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(140)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._fade_animation = anim
            anim.start()
        else:
            self.setWindowOpacity(1.0)
            self.show()
            self.raise_()

        if duration_ms > 0:
            self._auto_hide_timer.start(int(duration_ms))

    def reposition_for_anchor(self, anchor_rect: QRect) -> None:
        """Keep the visible bubble tethered cleanly without overlapping open menus."""
        self._anchor_rect = QRect(anchor_rect)
        if not self._has_active_message:
            return
        if not self.isVisible() and not self._hidden_for_overlap:
            return
        fits = self._recalculate_layout_and_position()
        if not fits:
            if self.isVisible():
                self._hidden_for_overlap = True
                self.hide()
            return
        if self._hidden_for_overlap:
            self._hidden_for_overlap = False
            self.setWindowOpacity(1.0)
            self.show()

    def restore_after_overlap_or_reposition(self, anchor_rect: QRect) -> None:
        """Restore or re-center a deferred/shifted bubble cleanly once a blocking popup closes."""
        self.reposition_for_anchor(anchor_rect)

    def dismiss(self) -> None:
        """Dismiss the active speech bubble on user click or button press."""
        dismissed_cat = self._active_category
        self.hide_bubble(animated=False)
        self.dismissed.emit(dismissed_cat)

    def hide_bubble(self, *, animated: bool = False) -> None:
        """Stop timers and hide the bubble smoothly without touching BuddyWindow."""
        self._auto_hide_timer.stop()
        self._has_active_message = False
        self._hidden_for_overlap = False
        if self._fade_animation is not None:
            self._fade_animation.stop()

        if not animated or not self._enable_animations or not self.isVisible():
            self.hide()
            self.setWindowOpacity(1.0)
            self._active_category = ""
            self.cleared.emit()
            return

        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(150)
        anim.setStartValue(self.windowOpacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.finished.connect(self._finish_animated_hide)
        self._fade_animation = anim
        anim.start()

    def _finish_animated_hide(self) -> None:
        self.hide()
        self.setWindowOpacity(1.0)
        self._active_category = ""
        self.cleared.emit()

    def _on_auto_hide_timeout(self) -> None:
        self.hide_bubble(animated=True)
        self.expired.emit()

    def _recalculate_layout_and_position(self) -> bool:
        self.message_label.updateGeometry()
        # Size with symmetric padding first, then reserve tail clearance on the anchor edge.
        self._content_layout.setContentsMargins(14, 10, 10, 10 + _TAIL_HEIGHT)
        hint = self._content_layout.sizeHint()
        target_size = QSize(max(110, min(276, hint.width())), max(44, hint.height()))

        screens = list(self._screens_provider())
        anchor = self._anchor_rect or QRect(0, 0, 160, 160)
        avoid_rects = list(self._avoid_rects_provider()) if self._avoid_rects_provider is not None else []
        pref_sides = ("right", "left", "below", "above") if avoid_rects else None

        x, y, placement, _ = find_non_overlapping_popup_position(
            anchor,
            target_size,
            screens,
            avoid_rects=avoid_rects,
            prefer_above=True,
            preferred_sides=pref_sides,
            gap=6,
            margin=8,
        )
        self._apply_tail_margins(placement)

        final_hint = self._content_layout.sizeHint()
        final_size = QSize(max(110, min(284, final_hint.width())), max(44, final_hint.height()))
        x, y, final_placement, fits = find_non_overlapping_popup_position(
            anchor,
            final_size,
            screens,
            avoid_rects=avoid_rects,
            prefer_above=True,
            preferred_sides=pref_sides,
            gap=6,
            margin=8,
        )
        if final_placement != placement:
            self._apply_tail_margins(final_placement)
            recheck_hint = self._content_layout.sizeHint()
            final_size = QSize(max(110, min(284, recheck_hint.width())), max(44, recheck_hint.height()))
            x, y, final_placement, fits = find_non_overlapping_popup_position(
                anchor,
                final_size,
                screens,
                avoid_rects=avoid_rects,
                prefer_above=True,
                preferred_sides=pref_sides,
                gap=6,
                margin=8,
            )

        self._placement = final_placement
        self._last_fits_without_overlap = fits
        self.resize(final_size)
        self.move(x, y)
        self.update()
        return fits

    def _apply_tail_margins(self, placement: str) -> None:
        if placement == "below":
            self._content_layout.setContentsMargins(14, 10 + _TAIL_HEIGHT, 10, 10)
        elif placement == "left":
            self._content_layout.setContentsMargins(14, 10, 10 + _TAIL_HEIGHT, 10)
        elif placement == "right":
            self._content_layout.setContentsMargins(14 + _TAIL_HEIGHT, 10, 10, 10)
        else:
            self._content_layout.setContentsMargins(14, 10, 10, 10 + _TAIL_HEIGHT)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        """Render warm cream rounded bubble surface with subtle border and anchor tail."""
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        if self._placement == "below":
            card_rect = QRectF(1.5, _TAIL_HEIGHT + 1.5, w - 3.0, h - _TAIL_HEIGHT - 3.0)
        elif self._placement == "left":
            card_rect = QRectF(1.5, 1.5, w - _TAIL_HEIGHT - 3.0, h - 3.0)
        elif self._placement == "right":
            card_rect = QRectF(_TAIL_HEIGHT + 1.5, 1.5, w - _TAIL_HEIGHT - 3.0, h - 3.0)
        else:
            card_rect = QRectF(1.5, 1.5, w - 3.0, h - _TAIL_HEIGHT - 3.0)

        card_path = QPainterPath()
        card_path.addRoundedRect(card_rect, _CARD_RADIUS, _CARD_RADIUS)

        tail_x = max(card_rect.left() + 20.0, min(card_rect.right() - 20.0, w / 2.0))
        if self._anchor_rect is not None:
            local_anchor_cx = float(self._anchor_rect.center().x() - self.x())
            tail_x = max(card_rect.left() + 18.0, min(card_rect.right() - 18.0, local_anchor_cx))

        tail_poly = QPolygonF()
        if self._placement == "below":
            base_y = card_rect.top()
            tail_poly << QPointF(tail_x - 7.0, base_y) << QPointF(tail_x, base_y - _TAIL_HEIGHT + 1.0) << QPointF(tail_x + 7.0, base_y)
        elif self._placement == "left":
            base_x = card_rect.right()
            mid_y = card_rect.center().y()
            tail_poly << QPointF(base_x, mid_y - 6.0) << QPointF(base_x + _TAIL_HEIGHT - 1.0, mid_y) << QPointF(base_x, mid_y + 6.0)
        elif self._placement == "right":
            base_x = card_rect.left()
            mid_y = card_rect.center().y()
            tail_poly << QPointF(base_x, mid_y - 6.0) << QPointF(base_x - _TAIL_HEIGHT + 1.0, mid_y) << QPointF(base_x, mid_y + 6.0)
        else:
            base_y = card_rect.bottom()
            tail_poly << QPointF(tail_x - 7.0, base_y) << QPointF(tail_x, base_y + _TAIL_HEIGHT - 1.0) << QPointF(tail_x + 7.0, base_y)

        tail_path = QPainterPath()
        tail_path.addPolygon(tail_poly)
        bubble_shape = card_path.united(tail_path)

        painter.setPen(QPen(QColor(WinterPalette.BORDER_BRIGHT), 1.5))
        painter.setBrush(QColor(WinterPalette.DEEP_WINTER_BLUE))
        painter.drawPath(bubble_shape)
        painter.end()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop fade and auto-hide timers cleanly on close."""
        self._auto_hide_timer.stop()
        if self._fade_animation is not None:
            self._fade_animation.stop()
        super().closeEvent(event)
