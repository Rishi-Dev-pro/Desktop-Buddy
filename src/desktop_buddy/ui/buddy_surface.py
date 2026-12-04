"""Static temporary companion placeholder surface for Phase 02."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from desktop_buddy.core.constants import BUDDY_DEFAULT_HEIGHT, BUDDY_DEFAULT_WIDTH


class BuddySurface(QWidget):
    """Draws a lightweight centered static placeholder inside the floating window.

    Kept isolated from window management so Phase 03 can swap in a character
    renderer without modifying window positioning or drag mechanics.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("buddySurface")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        self.setFixedSize(BUDDY_DEFAULT_WIDTH, BUDDY_DEFAULT_HEIGHT)

    def placeholder_rect(self) -> QRect:
        """Return the centered bounding rectangle of the static placeholder shape."""
        diameter = min(self.width(), self.height()) - 36
        x = (self.width() - diameter) // 2
        y = (self.height() - diameter) // 2
        return QRect(x, y, diameter, diameter)

    def paintEvent(self, event: QPaintEvent) -> None:
        """Render a clean, static geometric companion placeholder on transparent alpha."""
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        body_rect = self.placeholder_rect()

        # Subtle crisp outer border keeps the placeholder readable on both light and dark wallpapers.
        outer_pen = QPen(QColor(248, 250, 252, 230), 3.0)
        painter.setPen(outer_pen)
        painter.setBrush(QColor(37, 99, 235, 235))
        painter.drawEllipse(body_rect)

        # Inner highlight ring for intentional companion silhouette depth (static, no animation).
        inner_rect = body_rect.adjusted(10, 10, -10, -10)
        painter.setPen(QPen(QColor(191, 219, 254, 160), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(inner_rect)

        # Minimal static companion eyes so the placeholder reads clearly as a desktop buddy.
        cx = body_rect.center().x()
        cy = body_rect.center().y()
        eye_y = cy - 8
        eye_offset_x = 16
        eye_radius = 6

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 245))
        painter.drawEllipse(cx - eye_offset_x - eye_radius, eye_y - eye_radius, eye_radius * 2, eye_radius * 2)
        painter.drawEllipse(cx + eye_offset_x - eye_radius, eye_y - eye_radius, eye_radius * 2, eye_radius * 2)

        # Subtle static mouth arc.
        smile_pen = QPen(QColor(255, 255, 255, 235), 3.0)
        smile_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(smile_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        smile_rect = QRect(cx - 16, cy + 2, 32, 20)
        painter.drawArc(smile_rect, 200 * 16, 140 * 16)
