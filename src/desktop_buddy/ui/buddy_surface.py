"""Aspect-ratio-preserving transparent character frame renderer for BuddyWindow."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from desktop_buddy.core.constants import BUDDY_DEFAULT_HEIGHT, BUDDY_DEFAULT_WIDTH


def compute_centered_aspect_rect(container_size: QSize, content_size: QSize) -> QRect:
    """Compute a centered target QRect preserving aspect ratio within ``container_size``."""
    if (
        container_size.width() <= 0
        or container_size.height() <= 0
        or content_size.width() <= 0
        or content_size.height() <= 0
    ):
        return QRect(0, 0, 0, 0)

    scaled_size = content_size.scaled(container_size, Qt.AspectRatioMode.KeepAspectRatio)
    x = (container_size.width() - scaled_size.width()) // 2
    y = (container_size.height() - scaled_size.height()) // 2
    return QRect(x, y, scaled_size.width(), scaled_size.height())


class BuddySurface(QWidget):
    """Renders animated character QPixmap frames cleanly with transparent margins.

    Falls back to a lightweight static vector silhouette only when no valid frame
    is loaded, keeping rendering isolated from window dragging and positioning.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("buddySurface")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        self.setMinimumSize(64, 64)
        self.resize(BUDDY_DEFAULT_WIDTH, BUDDY_DEFAULT_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._current_pixmap: QPixmap | None = None
        self._scaled_cache_key: tuple[int, int, int, float] | None = None
        self._scaled_pixmap: QPixmap | None = None
        self._repaint_count: int = 0

    def sizeHint(self) -> QSize:
        """Return default surface dimensions."""
        return QSize(BUDDY_DEFAULT_WIDTH, BUDDY_DEFAULT_HEIGHT)

    @property
    def current_pixmap(self) -> QPixmap | None:
        """Return the unscaled frame QPixmap currently held by the surface."""
        return self._current_pixmap

    @property
    def repaint_count(self) -> int:
        """Return how many paintEvent passes have executed (useful for tests/profiling)."""
        return self._repaint_count

    def has_character_frame(self) -> bool:
        """Return True if a valid non-null character frame is active."""
        return self._current_pixmap is not None and not self._current_pixmap.isNull()

    def set_frame(self, pixmap: QPixmap | None) -> None:
        """Update the displayed character frame and schedule a repaint only when changed."""
        if pixmap is None or pixmap.isNull():
            if self._current_pixmap is None:
                return
            self._current_pixmap = None
            self._scaled_cache_key = None
            self._scaled_pixmap = None
            self.update()
            return

        if self._current_pixmap is not None and self._current_pixmap.cacheKey() == pixmap.cacheKey():
            return

        self._current_pixmap = pixmap
        self._scaled_cache_key = None
        self._scaled_pixmap = None
        self.update()

    def render_rect(self) -> QRect:
        """Return the centered destination rectangle for the active frame or fallback."""
        if self.has_character_frame() and self._current_pixmap is not None:
            return compute_centered_aspect_rect(self.size(), self._current_pixmap.size())
        return self.placeholder_rect()

    def placeholder_rect(self) -> QRect:
        """Return the centered bounding rectangle used when rendering the static fallback."""
        side = max(0, min(self.width(), self.height()) - 36)
        x = (self.width() - side) // 2
        y = (self.height() - side) // 2
        return QRect(x, y, side, side)

    def _get_scaled_pixmap(self, target_size: QSize) -> QPixmap | None:
        """Return a DPR-aware smoothly scaled QPixmap cached for the current widget size."""
        if self._current_pixmap is None or self._current_pixmap.isNull():
            return None
        if target_size.width() <= 0 or target_size.height() <= 0:
            return None

        dpr = self.devicePixelRatioF()
        cache_key = (
            self._current_pixmap.cacheKey(),
            target_size.width(),
            target_size.height(),
            dpr,
        )
        if self._scaled_cache_key == cache_key and self._scaled_pixmap is not None:
            return self._scaled_pixmap

        physical_w = max(1, round(target_size.width() * dpr))
        physical_h = max(1, round(target_size.height() * dpr))
        scaled = self._current_pixmap.scaled(
            physical_w,
            physical_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self._scaled_cache_key = cache_key
        self._scaled_pixmap = scaled
        return scaled

    def _paint_fallback(self, painter: QPainter) -> None:
        """Render a clean static companion badge if character frames are unavailable."""
        body_rect = self.placeholder_rect()
        if body_rect.width() <= 0 or body_rect.height() <= 0:
            return

        painter.setPen(QPen(QColor(248, 250, 252, 230), 3.0))
        painter.setBrush(QColor(37, 99, 235, 235))
        painter.drawEllipse(body_rect)

        cx = body_rect.center().x()
        cy = body_rect.center().y()
        eye_y = cy - max(4, body_rect.height() // 14)
        eye_dx = max(8, body_rect.width() // 7)
        eye_r = max(3, body_rect.width() // 20)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 245))
        painter.drawEllipse(cx - eye_dx - eye_r, eye_y - eye_r, eye_r * 2, eye_r * 2)
        painter.drawEllipse(cx + eye_dx - eye_r, eye_y - eye_r, eye_r * 2, eye_r * 2)

        smile_pen = QPen(QColor(255, 255, 255, 235), 3.0)
        smile_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(smile_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        smile_w = max(14, body_rect.width() // 4)
        smile_h = max(10, body_rect.height() // 6)
        painter.drawArc(QRect(cx - smile_w // 2, cy + 2, smile_w, smile_h), 200 * 16, 140 * 16)

    def paintEvent(self, event: QPaintEvent) -> None:
        """Draw the active scaled character frame centered on a transparent canvas."""
        del event
        self._repaint_count += 1
        if self.width() <= 0 or self.height() <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self.has_character_frame():
            target = self.render_rect()
            scaled = self._get_scaled_pixmap(target.size())
            if scaled is not None:
                painter.drawPixmap(target.topLeft(), scaled)
                return

        self._paint_fallback(painter)
