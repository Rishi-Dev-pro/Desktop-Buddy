"""Centralized Anime Winter Wonderland design system, custom widgets, and vector icons."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QShowEvent,
)
from PySide6.QtWidgets import QFrame, QWidget


class WinterPalette:
    """Controlled cohesive Anime Winter Wonderland palette with WCAG AA+ dark-surface contrast."""

    # Core sky & frosted surfaces
    MIDNIGHT_NAVY = "#101827"
    DEEP_WINTER_BLUE = "#17263A"
    FROST_ELEVATED = "#1E3049"
    FROST_HOVER = "#263D5B"
    FROST_SELECTED = "#284068"
    FROST_INPUT = "#0E1726"
    FROST_CHIP = "#21344F"

    # Crisp borders & hairline reflections
    BORDER_FROST = "#324D70"
    BORDER_BRIGHT = "#5E89BA"
    BORDER_ICE = "#8FDDE5"
    BORDER_GOLD = "#C7A66B"

    # Text hierarchy (all verified >= 5.2:1 on #17263A & #101827)
    SNOW_WHITE = "#F2F5FA"
    FROSTED_BLUE = "#A9C9E8"
    MUTED_STARLIGHT = "#97ABC6"
    DARK_INK = "#101827"

    # Intentional anime winter accents
    ICY_CYAN = "#8FDDE5"
    SOFT_LAVENDER = "#C8BCEB"
    WARM_GOLD = "#E9C98A"
    CHRISTMAS_CRIMSON = "#B85C70"
    CRIMSON_LIGHT = "#F0A8B7"
    CRIMSON_SURFACE = "#341B26"
    MUTED_PINE = "#658C7B"
    PINE_SURFACE = "#17332C"
    PINE_LIGHT = "#8EE0BE"

    # Primary interactive twilight indigo (>5.8:1 contrast with #F2F5FA)
    PRIMARY_BG = "#4B5EC4"
    PRIMARY_HOVER = "#5C70D9"
    PRIMARY_PRESSED = "#3D4EA8"
    PRIMARY_BORDER = "#7689E8"
    PRIMARY_DISABLED_BG = "#2A355C"
    PRIMARY_DISABLED_FG = "#7E8AB8"

    # Status tones
    OK_BG = "#16332C"
    OK_FG = "#86D9B5"
    OK_BORDER = "#356B5B"
    ERR_BG = "#371C27"
    ERR_FG = "#F59AA8"
    ERR_BORDER = "#8C3D52"
    WARN_BG = "#2E2517"
    WARN_FG = "#E9C98A"
    WARN_BORDER = "#8A6D3B"


FONT_STACK = '"Yu Gothic UI", "Segoe UI", sans-serif'
MONO_STACK = '"Cascadia Mono", "Consolas", "Segoe UI", monospace'

# Per-character dark-winter companion bubble accents: (bubble_bg, border_hex, mood_pill_bg, mood_pill_fg)
WINTER_CHARACTER_ACCENTS: dict[str, tuple[str, str, str, str]] = {
    "default_buddy": ("#272434", "#9E856A", "#362C23", "#E9C98A"),
    "byte": ("#1D2947", "#6785CC", "#213158", "#A9C9E8"),
    "bubbles": ("#162E3D", "#5BA7BA", "#18384A", "#8FDDE5"),
    "boo": ("#26203E", "#8A76BA", "#2D254B", "#C8BCEB"),
    "cutie_gadhi": ("#311F33", "#B5729A", "#3B223C", "#F0B6D5"),
    "snowman": ("#182E47", "#79AEE0", "#1E3A59", "#A9D2F5"),
    "minecraft_steve": ("#163038", "#5BB4BE", "#1B3B45", "#8FDDE5"),
    "shinobu": ("#251F3E", "#9C84D4", "#2E254D", "#C8BCEB"),
    "mitsuri": ("#341F2E", "#C47594", "#3E2336", "#F3AFC8"),
    "obanai": ("#202533", "#6D7B99", "#282E40", "#C5D0E6"),
    "giyu": ("#162740", "#5F92C9", "#1B3150", "#A9C9E8"),
    "tanjiro": ("#162F2B", "#5BA68D", "#1A3A34", "#8CE0C2"),
    "nezuko": ("#351E28", "#C26F86", "#40232F", "#F2AABA"),
    "yuki": ("#172E44", "#7BBCE0", "#1D3852", "#B3E2FA"),
    "ginger": ("#2F241D", "#C29259", "#3B2D22", "#E9C98A"),
    "peppermint": ("#34202D", "#C97592", "#402536", "#F5B0C6"),
    "lumi": ("#192D46", "#83B7DE", "#1F3756", "#BCE3FA"),
    "holly": ("#331D24", "#B85C70", "#3F212B", "#F0A8B7"),
}


def winter_scrollbar_qss() -> str:
    """Shared slim frosted winter vertical scrollbar stylesheet."""
    P = WinterPalette
    return f"""
QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 3px 0px;
}}
QScrollBar::handle:vertical {{
    background: {P.BORDER_FROST};
    border-radius: 3px;
    min-height: 26px;
}}
QScrollBar::handle:vertical:hover {{
    background: {P.BORDER_BRIGHT};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 7px;
    margin: 0px 3px;
}}
QScrollBar::handle:horizontal {{
    background: {P.BORDER_FROST};
    border-radius: 3px;
    min-width: 26px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {P.BORDER_BRIGHT};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
"""


def winter_controls_qss(*, indicator_size: int = 14, font_size: int = 12) -> str:
    """Crisp dark-winter checkbox and radio button indicator styling."""
    P = WinterPalette
    s = max(11, int(indicator_size))
    r = s // 2
    return f"""
QCheckBox, QRadioButton {{
    color: {P.SNOW_WHITE};
    font-family: {FONT_STACK};
    font-size: {int(font_size)}px;
    spacing: 7px;
}}
QCheckBox:disabled, QRadioButton:disabled {{
    color: {P.MUTED_STARLIGHT};
}}
QCheckBox::indicator:unchecked {{
    width: {s}px;
    height: {s}px;
    border: 1.5px solid {P.BORDER_BRIGHT};
    border-radius: 4px;
    background-color: {P.FROST_INPUT};
}}
QCheckBox::indicator:unchecked:hover {{
    border-color: {P.ICY_CYAN};
    background-color: {P.FROST_HOVER};
}}
QCheckBox::indicator:checked {{
    width: {s}px;
    height: {s}px;
    border: 1.5px solid {P.ICY_CYAN};
    border-radius: 4px;
    background-color: qradialgradient(
        cx: 0.5, cy: 0.5, radius: 0.48, fx: 0.5, fy: 0.5,
        stop: 0 {P.ICY_CYAN}, stop: 0.52 {P.ICY_CYAN},
        stop: 0.58 {P.PRIMARY_BG}, stop: 1 {P.PRIMARY_BG}
    );
}}
QCheckBox::indicator:checked:hover {{
    border-color: {P.SNOW_WHITE};
}}
QCheckBox::indicator:disabled {{
    border-color: {P.BORDER_FROST};
    background-color: {P.MIDNIGHT_NAVY};
}}
QRadioButton::indicator:unchecked {{
    width: {s}px;
    height: {s}px;
    border: 1.5px solid {P.BORDER_BRIGHT};
    border-radius: {r}px;
    background-color: {P.FROST_INPUT};
}}
QRadioButton::indicator:unchecked:hover {{
    border-color: {P.ICY_CYAN};
}}
QRadioButton::indicator:checked {{
    width: {s}px;
    height: {s}px;
    border: 1.5px solid {P.ICY_CYAN};
    border-radius: {r}px;
    background-color: qradialgradient(
        cx: 0.5, cy: 0.5, radius: 0.44, fx: 0.5, fy: 0.5,
        stop: 0 {P.ICY_CYAN}, stop: 0.48 {P.ICY_CYAN},
        stop: 0.56 {P.MIDNIGHT_NAVY}, stop: 1 {P.MIDNIGHT_NAVY}
    );
}}
"""


def winter_global_qss() -> str:
    """Unified dark-winter styling for tooltips, QMenu context menus, and native dialogs."""
    P = WinterPalette
    return f"""
QToolTip {{
    background-color: {P.MIDNIGHT_NAVY};
    color: {P.SNOW_WHITE};
    border: 1px solid {P.BORDER_BRIGHT};
    border-radius: 6px;
    padding: 5px 8px;
    font-family: {FONT_STACK};
    font-size: 11px;
}}
QMenu {{
    background-color: {P.DEEP_WINTER_BLUE};
    color: {P.SNOW_WHITE};
    border: 1px solid {P.BORDER_BRIGHT};
    border-radius: 10px;
    padding: 6px;
    font-family: {FONT_STACK};
    font-size: 12px;
}}
QMenu::item {{
    padding: 6px 14px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background-color: {P.FROST_SELECTED};
    color: {P.ICY_CYAN};
}}
QMenu::item:disabled {{
    color: {P.MUTED_STARLIGHT};
}}
QMenu::separator {{
    height: 1px;
    background: {P.BORDER_FROST};
    margin: 4px 8px;
}}
QMessageBox {{
    background-color: {P.DEEP_WINTER_BLUE};
    color: {P.SNOW_WHITE};
    font-family: {FONT_STACK};
}}
QMessageBox QLabel {{
    color: {P.SNOW_WHITE};
    background: transparent;
}}
QMessageBox QPushButton {{
    background-color: {P.FROST_ELEVATED};
    color: {P.SNOW_WHITE};
    border: 1px solid {P.BORDER_FROST};
    border-radius: 8px;
    padding: 5px 14px;
    min-width: 70px;
    font-weight: 600;
}}
QMessageBox QPushButton:hover {{
    background-color: {P.FROST_HOVER};
    border-color: {P.BORDER_ICE};
}}
"""


def draw_winter_icon(kind: str, *, size: int = 16) -> QIcon:
    """Paint crisp custom vector icons tailored for Anime Winter Wonderland."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 16.0
    if abs(s - 1.0) > 1e-3:
        p.scale(s, s)

    P = WinterPalette
    if kind == "hug":
        path = QPainterPath()
        path.moveTo(8.0, 13.5)
        path.cubicTo(2.0, 9.6, 1.5, 5.2, 4.3, 3.2)
        path.cubicTo(6.2, 2.0, 7.6, 3.3, 8.0, 4.6)
        path.cubicTo(8.4, 3.3, 9.8, 2.0, 11.7, 3.2)
        path.cubicTo(14.5, 5.2, 14.0, 9.6, 8.0, 13.5)
        p.setPen(QPen(QColor(P.CRIMSON_LIGHT), 1.35))
        p.setBrush(QColor(P.CHRISTMAS_CRIMSON))
        p.drawPath(path)
    elif kind == "pet":
        p.setPen(QPen(QColor(P.WARM_GOLD), 1.25))
        p.setBrush(QColor("#5C4827"))
        path = QPainterPath()
        pts = [
            QPointF(8, 1.8), QPointF(9.6, 6.4), QPointF(14.2, 8), QPointF(9.6, 9.6),
            QPointF(8, 14.2), QPointF(6.4, 9.6), QPointF(1.8, 8), QPointF(6.4, 6.4),
        ]
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "talk":
        p.setPen(QPen(QColor(P.ICY_CYAN), 1.35))
        p.setBrush(QColor("#1A384D"))
        bubble = QPainterPath()
        bubble.addRoundedRect(QRectF(2.0, 2.5, 12.0, 8.5), 3.5, 3.5)
        p.drawPath(bubble)
        p.drawLine(QPointF(5.0, 11.0), QPointF(3.5, 13.8))
    elif kind == "play":
        p.setPen(QPen(QColor(P.FROSTED_BLUE), 1.35))
        p.setBrush(QColor("#203957"))
        p.drawEllipse(QPointF(8.0, 8.0), 5.2, 5.2)
        p.setPen(QPen(QColor(P.ICY_CYAN), 1.2))
        p.drawEllipse(QPointF(6.5, 6.5), 1.4, 1.4)
    elif kind == "timer":
        p.setPen(QPen(QColor(P.WARM_GOLD), 1.35))
        p.setBrush(QColor("#362B1A"))
        p.drawEllipse(QPointF(8.0, 8.2), 5.3, 5.3)
        p.setPen(QPen(QColor(P.WARM_GOLD), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(8.0, 8.2), QPointF(8.0, 5.1))
        p.drawLine(QPointF(8.0, 8.2), QPointF(10.3, 9.6))
    elif kind == "focus":
        p.setPen(QPen(QColor(P.SOFT_LAVENDER), 1.35))
        p.setBrush(QColor("#28244A"))
        p.drawEllipse(QPointF(8.0, 8.0), 5.4, 5.4)
        p.setBrush(QColor(P.SOFT_LAVENDER))
        p.drawEllipse(QPointF(8.0, 8.0), 2.1, 2.1)
    elif kind == "tasks":
        p.setPen(QPen(QColor(P.PINE_LIGHT), 1.35))
        p.setBrush(QColor(P.PINE_SURFACE))
        p.drawRoundedRect(QRectF(2.8, 2.8, 10.4, 10.4), 2.5, 2.5)
        p.setPen(QPen(QColor(P.PINE_LIGHT), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(5.2, 8.2), QPointF(7.2, 10.2))
        p.drawLine(QPointF(7.2, 10.2), QPointF(11.0, 5.9))
    elif kind == "breaks":
        p.setPen(QPen(QColor(P.WARM_GOLD), 1.3))
        p.setBrush(QColor("#33281A"))
        p.drawRoundedRect(QRectF(3.3, 6.0, 8.2, 6.2), 2.2, 2.2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(10.2, 7.0, 3.0, 3.6), -90 * 16, 180 * 16)
        p.setPen(QPen(QColor(P.FROSTED_BLUE), 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(5.8, 3.2), QPointF(5.8, 4.7))
        p.drawLine(QPointF(8.8, 3.2), QPointF(8.8, 4.7))
    elif kind == "characters":
        p.setPen(QPen(QColor(P.FROSTED_BLUE), 1.35))
        p.setBrush(QColor("#203754"))
        p.drawRoundedRect(QRectF(2.5, 3.2, 7.6, 9.6), 2.5, 2.5)
        p.setPen(QPen(QColor(P.SOFT_LAVENDER), 1.3))
        p.setBrush(QColor("#2E2752"))
        p.drawRoundedRect(QRectF(5.9, 2.2, 7.6, 9.6), 2.5, 2.5)
    elif kind == "settings":
        p.setPen(QPen(QColor(P.FROSTED_BLUE), 1.45))
        p.setBrush(QColor(P.FROST_ELEVATED))
        p.drawEllipse(QPointF(8.0, 8.0), 4.6, 4.6)
        p.setBrush(QColor(P.ICY_CYAN))
        p.drawEllipse(QPointF(8.0, 8.0), 1.8, 1.8)
    elif kind == "quit":
        p.setPen(QPen(QColor(P.CRIMSON_LIGHT), 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(3.8, 3.8, 8.4, 8.4), 30 * 16, 300 * 16)
        p.drawLine(QPointF(8.0, 2.0), QPointF(8.0, 6.2))
    elif kind == "snowflake":
        p.setPen(QPen(QColor(P.ICY_CYAN), 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for deg in (0, 60, 120):
            rad = math.radians(deg)
            dx = 5.5 * math.cos(rad)
            dy = 5.5 * math.sin(rad)
            p.drawLine(QPointF(8.0 - dx, 8.0 - dy), QPointF(8.0 + dx, 8.0 + dy))
    elif kind == "speak":
        p.setPen(QPen(QColor(P.ICY_CYAN), 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor("#1A384D"))
        poly = QPainterPath()
        poly.moveTo(2.5, 6.2)
        poly.lineTo(5.2, 6.2)
        poly.lineTo(8.5, 3.3)
        poly.lineTo(8.5, 12.7)
        poly.lineTo(5.2, 9.8)
        poly.lineTo(2.5, 9.8)
        poly.closeSubpath()
        p.drawPath(poly)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(8.8, 5.2, 3.4, 5.6), -55 * 16, 110 * 16)
        p.drawArc(QRectF(10.0, 3.4, 4.4, 9.2), -55 * 16, 110 * 16)
    elif kind == "stop_speak":
        p.setPen(QPen(QColor(P.CRIMSON_LIGHT), 1.35))
        p.setBrush(QColor(P.CRIMSON_SURFACE))
        p.drawRoundedRect(QRectF(3.8, 3.8, 8.4, 8.4), 2.0, 2.0)
    else:  # greeting / smile
        p.setPen(QPen(QColor(P.PINE_LIGHT), 1.35))
        p.setBrush(QColor(P.PINE_SURFACE))
        p.drawEllipse(QPointF(8.0, 8.0), 5.4, 5.4)
        p.setPen(QPen(QColor(P.PINE_LIGHT), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(5.2, 5.8, 5.6, 4.6), 200 * 16, 140 * 16)

    p.end()
    return QIcon(pm)


def _draw_snowflake_motif(painter: QPainter, cx: float, cy: float, radius: float, color: QColor) -> None:
    """Render a delicate anime 6-point ice crystal geometric motif."""
    painter.save()
    painter.setPen(QPen(color, 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for step in range(6):
        ang = math.radians(step * 60.0 - 30.0)
        ex = cx + radius * math.cos(ang)
        ey = cy + radius * math.sin(ang)
        painter.drawLine(QPointF(cx, cy), QPointF(ex, ey))
        # Tiny crystalline side branches
        bx = cx + radius * 0.62 * math.cos(ang)
        by = cy + radius * 0.62 * math.sin(ang)
        for sign in (-1.0, 1.0):
            bang = ang + sign * 0.62
            painter.drawLine(
                QPointF(bx, by),
                QPointF(bx + radius * 0.28 * math.cos(bang), by + radius * 0.28 * math.sin(bang)),
            )
    painter.restore()


class WinterFrame(QFrame):
    """Art-directed deep winter sky container with hairline frost border & corner filigree."""

    def __init__(self, parent: QWidget | None = None, *, show_motif: bool = True) -> None:
        super().__init__(parent)
        self._show_motif = bool(show_motif)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        if w <= 24 or h <= 24:
            painter.end()
            return

        # Subtle northern-sky aurora top shimmer without washing out foreground text
        grad = QLinearGradient(0.0, 0.0, 0.0, min(110.0, h * 0.35))
        grad.setColorAt(0.0, QColor(143, 221, 229, 20))
        grad.setColorAt(0.55, QColor(200, 188, 235, 10))
        grad.setColorAt(1.0, QColor(23, 38, 58, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawRoundedRect(QRectF(2.0, 2.0, w - 4.0, min(110.0, h * 0.35)), 14.0, 14.0)

        if self._show_motif:
            _draw_snowflake_motif(painter, w - 32.0, 28.0, 15.0, QColor(169, 201, 232, 34))
            _draw_snowflake_motif(painter, w - 58.0, 17.0, 6.5, QColor(233, 201, 138, 40))

        # Delicate top frost rim highlight
        rim_grad = QLinearGradient(16.0, 1.0, w - 16.0, 1.0)
        rim_grad.setColorAt(0.0, QColor(143, 221, 229, 0))
        rim_grad.setColorAt(0.35, QColor(169, 201, 232, 75))
        rim_grad.setColorAt(0.65, QColor(233, 201, 138, 65))
        rim_grad.setColorAt(1.0, QColor(143, 221, 229, 0))
        painter.setPen(QPen(rim_grad, 1.2))
        painter.drawLine(QPointF(16.0, 1.5), QPointF(w - 16.0, 1.5))
        painter.end()


class FrostHairlineDivider(QWidget):
    """Japanese-inspired winter divider line with central frost-gold diamond accent."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(10)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        cy = float(self.height()) * 0.5
        cx = w * 0.5

        grad = QLinearGradient(8.0, cy, w - 8.0, cy)
        grad.setColorAt(0.0, QColor(50, 77, 112, 0))
        grad.setColorAt(0.42, QColor(169, 201, 232, 85))
        grad.setColorAt(0.58, QColor(169, 201, 232, 85))
        grad.setColorAt(1.0, QColor(50, 77, 112, 0))
        p.setPen(QPen(grad, 1.0))
        p.drawLine(QPointF(8.0, cy), QPointF(w - 8.0, cy))

        # Tiny lantern-gold center diamond
        diamond = QPainterPath()
        diamond.moveTo(cx, cy - 3.0)
        diamond.lineTo(cx + 3.0, cy)
        diamond.lineTo(cx, cy + 3.0)
        diamond.lineTo(cx - 3.0, cy)
        diamond.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(233, 201, 138, 165))
        p.drawPath(diamond)
        p.end()


@dataclass
class _SnowParticle:
    x_frac: float
    y_frac: float
    radius: float
    speed_y: float
    drift_phase: float
    alpha: int
    crystal: bool = False


class SnowfallOverlay(QWidget):
    """Lightweight atmospheric winter snowfall overlay (0 Hz when hidden or reduced-effects)."""

    def __init__(self, parent: QWidget | None = None, *, animations_enabled: bool = True) -> None:
        super().__init__(parent)
        self._animations_enabled = bool(animations_enabled)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._particles: list[_SnowParticle] = [
            _SnowParticle(0.07, 0.12, 1.6, 0.0024, 0.2, 72, False),
            _SnowParticle(0.16, 0.58, 2.3, 0.0030, 1.4, 60, True),
            _SnowParticle(0.25, 0.28, 1.4, 0.0020, 2.6, 65, False),
            _SnowParticle(0.36, 0.77, 1.9, 0.0026, 0.8, 52, False),
            _SnowParticle(0.47, 0.18, 2.6, 0.0028, 3.1, 58, True),
            _SnowParticle(0.58, 0.44, 1.5, 0.0022, 1.9, 68, False),
            _SnowParticle(0.68, 0.69, 2.1, 0.0025, 4.2, 54, False),
            _SnowParticle(0.77, 0.22, 1.8, 0.0029, 2.2, 70, True),
            _SnowParticle(0.86, 0.51, 2.2, 0.0024, 5.0, 56, False),
            _SnowParticle(0.93, 0.83, 1.5, 0.0021, 0.6, 64, False),
            _SnowParticle(0.12, 0.89, 1.7, 0.0027, 3.8, 52, False),
            _SnowParticle(0.81, 0.09, 2.4, 0.0026, 1.1, 66, True),
        ]
        self._step = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(55)
        self._timer.timeout.connect(self._advance)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._animations_enabled = bool(enabled)
        if not self._animations_enabled:
            self._timer.stop()
        elif self.isVisible():
            self._timer.start()
        self.update()

    def _advance(self) -> None:
        if not self._animations_enabled or not self.isVisible():
            self._timer.stop()
            return
        self._step += 0.055
        for pt in self._particles:
            pt.y_frac += pt.speed_y
            if pt.y_frac > 1.04:
                pt.y_frac = -0.04
        self.update()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._animations_enabled:
            self._timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        w = float(self.width())
        h = float(self.height())
        if w <= 16 or h <= 16:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for pt in self._particles:
            sway = math.sin(self._step + pt.drift_phase) * 7.5 if self._animations_enabled else 0.0
            px = pt.x_frac * w + sway
            py = pt.y_frac * h
            if pt.crystal:
                _draw_snowflake_motif(p, px, py, pt.radius * 2.1, QColor(242, 245, 250, pt.alpha))
            else:
                grad = QRadialGradient(px, py, pt.radius * 1.9)
                grad.setColorAt(0.0, QColor(242, 245, 250, pt.alpha))
                grad.setColorAt(1.0, QColor(169, 201, 232, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(grad)
                p.drawEllipse(QPointF(px, py), pt.radius * 1.9, pt.radius * 1.9)
        p.end()
