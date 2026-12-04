"""Deterministically generate distinct 256x256 RGBA PNG packs for Byte, Bubbles, and Boo."""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication

CANVAS_SIZE = 256
_OUTLINE = QColor("#2B3448")


def _new_canvas() -> tuple[QImage, QPainter]:
    img = QImage(CANVAS_SIZE, CANVAS_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    return img, p


def _draw_sparkle(painter: QPainter, cx: float, cy: float, r: float, fill: QColor, border: QColor) -> None:
    path = QPainterPath()
    inner = r * 0.34
    pts = [
        QPointF(cx, cy - r), QPointF(cx + inner, cy - inner),
        QPointF(cx + r, cy), QPointF(cx + inner, cy + inner),
        QPointF(cx, cy + r), QPointF(cx - inner, cy + inner),
        QPointF(cx - r, cy), QPointF(cx - inner, cy - inner),
    ]
    path.moveTo(pts[0])
    for pt in pts[1:]:
        path.lineTo(pt)
    path.closeSubpath()
    painter.save()
    painter.setPen(QPen(border, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(fill)
    painter.drawPath(path)
    painter.restore()


def _draw_heart(painter: QPainter, cx: float, cy: float, size: float, fill: QColor, border: QColor) -> None:
    path = QPainterPath()
    path.moveTo(cx, cy + size * 0.72)
    path.cubicTo(cx - size * 1.15, cy + size * 0.05, cx - size * 0.95, cy - size * 0.72, cx, cy - size * 0.25)
    path.cubicTo(cx + size * 0.95, cy - size * 0.72, cx + size * 1.15, cy + size * 0.05, cx, cy + size * 0.72)
    painter.save()
    painter.setPen(QPen(border, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(fill)
    painter.drawPath(path)
    painter.restore()


def _draw_zzz(painter: QPainter, phase: int, color: QColor, base_x: float = 54.0, base_y: float = -48.0) -> None:
    painter.save()
    for step in range(3):
        frac = ((phase + step) % 4) / 3.0
        zx = base_x + step * 11.0 + frac * 6.0
        zy = base_y - step * 14.0 - frac * 10.0
        sz = 8.0 + step * 2.5
        c = QColor(color)
        c.setAlphaF(max(0.28, 1.0 - frac * 0.45))
        painter.setPen(QPen(c, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawLine(QPointF(zx, zy), QPointF(zx + sz, zy))
        painter.drawLine(QPointF(zx + sz, zy), QPointF(zx, zy + sz))
        painter.drawLine(QPointF(zx, zy + sz), QPointF(zx + sz, zy + sz))
    painter.restore()


# ============================================================================
# 1. BYTE — Compact Clever Companion Robot
# ============================================================================

@dataclass(frozen=True)
class BytePose:
    offset_y: float = 0.0
    tilt_deg: float = 0.0
    arm_angle: float = 0.0
    eye_mode: str = "open"  # open | blink | happy | sleepy | star | sad | think | look_side
    look_dx: float = 0.0
    mouth_mode: str = "smile"  # smile | wave | bars | flat | o | sad
    led_phase: int = 0
    antenna_ping: bool = False
    spark_phase: int = -1
    sleep_phase: int = -1
    think_phase: int = -1


def _render_byte(pose: BytePose) -> QImage:
    img, p = _new_canvas()
    cyan = QColor("#22D3EE")
    amber = QColor("#FBBF24")
    slate_dark = QColor("#162032")

    p.translate(CANVAS_SIZE / 2.0, CANVAS_SIZE / 2.0 + 12.0 + pose.offset_y)
    p.rotate(pose.tilt_deg)

    # Soft ground shadow
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(30, 41, 59, 44))
    p.drawEllipse(QPointF(0.0, 68.0 - pose.offset_y * 0.35), 52.0, 11.0)
    p.restore()

    # Antenna + glowing tip + optional ping arcs
    p.save()
    p.setPen(QPen(_OUTLINE, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(0.0, -56.0), QPointF(0.0, -78.0))
    tip_color = amber if pose.antenna_ping else (QColor("#64748B") if pose.sleep_phase >= 0 else cyan)
    p.setBrush(tip_color)
    p.drawEllipse(QPointF(0.0, -83.0), 8.5, 8.5)
    if pose.antenna_ping:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(34, 211, 238, 190), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        r1 = 15.0 + (pose.led_phase % 2) * 5.0
        p.drawArc(QRectF(-r1, -83.0 - r1, r1 * 2, r1 * 2), 35 * 16, 110 * 16)
    p.restore()

    # Compact stubby articulated feet
    for side in (-1, 1):
        p.save()
        p.setPen(QPen(_OUTLINE, 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor("#64748B"))
        p.drawRoundedRect(QRectF(side * 24.0 - 13.0, 44.0, 26.0, 15.0), 6.0, 6.0)
        p.restore()

    # Articulated arms behind/beside chassis
    for side in (-1, 1):
        p.save()
        p.translate(side * 58.0, 10.0)
        p.rotate(side * (-22.0 - pose.arm_angle))
        p.setPen(QPen(_OUTLINE, 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor("#94A3B8"))
        p.drawRoundedRect(QRectF(-7.5, -4.0, 15.0, 30.0), 7.5, 7.5)
        p.setBrush(QColor("#38BDF8") if pose.sleep_phase < 0 else QColor("#64748B"))
        p.drawEllipse(QPointF(0.0, 24.0), 6.5, 6.5)
        p.restore()

    # Ear sensor pods
    for side in (-1, 1):
        p.save()
        p.setPen(QPen(_OUTLINE, 3.6))
        p.setBrush(QColor("#64748B"))
        p.drawRoundedRect(QRectF(side * 56.0 - 6.0, -24.0, 12.0, 24.0), 5.0, 5.0)
        p.restore()

    # Main rounded compact metallic chassis
    chassis_grad = QLinearGradient(0.0, -58.0, 0.0, 48.0)
    chassis_grad.setColorAt(0.0, QColor("#F1F6FB"))
    chassis_grad.setColorAt(0.65, QColor("#D5E2F0"))
    chassis_grad.setColorAt(1.0, QColor("#B4C6DB"))
    p.save()
    p.setPen(QPen(_OUTLINE, 4.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(chassis_grad)
    p.drawRoundedRect(QRectF(-56.0, -56.0, 112.0, 104.0), 26.0, 26.0)

    # Subtle chest plate line + chest status LED
    p.setPen(QPen(QColor("#94A3B8"), 2.0))
    p.drawLine(QPointF(-38.0, 24.0), QPointF(38.0, 24.0))
    p.setPen(QPen(_OUTLINE, 2.0))
    p.setBrush(QColor("#34D399") if pose.sleep_phase < 0 else QColor("#475569"))
    p.drawEllipse(QPointF(24.0, 35.0), 4.8, 4.8)
    p.setBrush(QColor("#CBD5E1"))
    p.drawRoundedRect(QRectF(-30.0, 32.0, 32.0, 6.0), 3.0, 3.0)
    p.restore()

    # Dark glass visor screen
    p.save()
    p.setPen(QPen(_OUTLINE, 3.4))
    p.setBrush(slate_dark)
    p.drawRoundedRect(QRectF(-44.0, -44.0, 88.0, 60.0), 16.0, 16.0)
    # Gloss sheen
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 24))
    sheen = QPainterPath()
    sheen.moveTo(-40.0, -41.0)
    sheen.lineTo(14.0, -41.0)
    sheen.lineTo(-10.0, -14.0)
    sheen.lineTo(-40.0, -14.0)
    sheen.closeSubpath()
    p.drawPath(sheen)
    p.restore()

    # Visor LED eyes
    eye_y = -21.0
    for side in (-1, 1):
        ex = side * 20.0 + pose.look_dx
        p.save()
        if pose.eye_mode == "open":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(cyan)
            p.drawEllipse(QPointF(ex, eye_y), 8.2, 9.2)
            p.setBrush(QColor("#E0F2FE"))
            p.drawEllipse(QPointF(ex - 2.2, eye_y - 2.8), 2.8, 2.8)
        elif pose.eye_mode == "look_side":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(cyan)
            p.drawRoundedRect(QRectF(ex - 7.5, eye_y - 7.5, 15.0, 15.0), 4.0, 4.0)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(ex + (pose.look_dx * 0.4), eye_y - 2.0), 2.6, 2.6)
        elif pose.eye_mode == "blink":
            p.setPen(QPen(cyan, 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(ex - 8.0, eye_y), QPointF(ex + 8.0, eye_y))
        elif pose.eye_mode == "happy":
            p.setPen(QPen(QColor("#34D399"), 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(ex - 8.5, eye_y - 5.0, 17.0, 12.0), 20 * 16, 140 * 16)
        elif pose.eye_mode == "sleepy":
            p.setPen(QPen(QColor("#38BDF8"), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(ex - 8.0, eye_y - 2.0, 16.0, 9.0), 195 * 16, 150 * 16)
        elif pose.eye_mode == "sad":
            p.setPen(QPen(QColor("#60A5FA"), 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(ex - side * 7.0, eye_y - 4.0), QPointF(ex + side * 7.0, eye_y + 3.0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#60A5FA"))
            p.drawEllipse(QPointF(ex, eye_y + 5.0), 5.0, 4.5)
        elif pose.eye_mode == "star":
            _draw_sparkle(p, ex, eye_y, 9.2, amber, QColor("#FEF3C7"))
        elif pose.eye_mode == "think":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(cyan)
            p.drawEllipse(QPointF(ex, eye_y - 2.0), 6.5, 6.5)
        p.restore()

    # Visor LED mouth
    p.save()
    my = 2.0
    if pose.mouth_mode == "smile":
        p.setPen(QPen(cyan, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-12.0, my - 6.0, 24.0, 12.0), 200 * 16, 140 * 16)
    elif pose.mouth_mode == "bars":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(cyan)
        heights = [5, 11, 8, 12, 6]
        shift = pose.led_phase
        for i in range(5):
            h = heights[(i + shift) % len(heights)]
            p.drawRoundedRect(QRectF(-18.0 + i * 8.0, my - h / 2.0, 5.0, h), 2.0, 2.0)
    elif pose.mouth_mode == "flat":
        p.setPen(QPen(QColor("#38BDF8"), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(-10.0, my), QPointF(10.0, my))
    elif pose.mouth_mode == "sad":
        p.setPen(QPen(QColor("#60A5FA"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-10.0, my, 20.0, 10.0), 20 * 16, 140 * 16)
    elif pose.mouth_mode == "o":
        p.setPen(QPen(amber, 3.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(0.0, my), 6.5, 6.5)
    p.restore()

    # Effects
    if pose.think_phase >= 0:
        p.save()
        for dot_i in range(3):
            active = dot_i == (pose.think_phase % 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(amber if active else QColor("#334155"))
            p.drawEllipse(QPointF(-12.0 + dot_i * 12.0, 2.0), 3.6 if active else 2.6, 3.6 if active else 2.6)
        p.restore()
    if pose.spark_phase >= 0:
        for idx, (sx, sy) in enumerate(((-74, -54), (74, -50), (-72, 26), (74, 24))):
            r = 6.5 + 3.0 * ((pose.spark_phase + idx) % 2)
            _draw_sparkle(p, sx, sy, r, amber if idx % 2 == 0 else cyan, _OUTLINE)
    if pose.sleep_phase >= 0:
        _draw_zzz(p, pose.sleep_phase, QColor("#38BDF8"), base_x=52.0, base_y=-54.0)

    p.end()
    return img


# ============================================================================
# 2. BUBBLES — Energetic Expressive Aqua Slime
# ============================================================================

@dataclass(frozen=True)
class BubblesPose:
    offset_y: float = 0.0
    squash_x: float = 1.0
    stretch_y: float = 1.0
    tilt_deg: float = 0.0
    eye_mode: str = "open"  # open | blink | happy | sleepy | star | sad | look_up
    mouth_mode: str = "joy"  # joy | open_big | w | o | sad | sleep
    fin_wave: float = 0.0
    bubble_phase: int = -1
    hug_hearts: int = -1
    sleep_phase: int = -1
    think_phase: int = -1


def _render_bubbles(pose: BubblesPose) -> QImage:
    img, p = _new_canvas()
    ink = QColor("#155E75")
    cheek = QColor(251, 113, 133, 150)

    p.translate(CANVAS_SIZE / 2.0, CANVAS_SIZE / 2.0 + 18.0 + pose.offset_y)
    p.rotate(pose.tilt_deg)
    p.scale(pose.squash_x, pose.stretch_y)

    # Ground shadow
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(14, 116, 144, 42))
    p.drawEllipse(QPointF(0.0, 56.0 - pose.offset_y * 0.3), 58.0, 12.0)
    p.restore()

    # Rounded side jelly fin nubs
    for side in (-1, 1):
        p.save()
        p.translate(side * 58.0, 10.0)
        p.rotate(side * (-26.0 + pose.fin_wave))
        p.setPen(QPen(ink, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor("#38BDF8"))
        p.drawEllipse(QRectF(-12.0, -9.0, 24.0, 18.0))
        p.restore()

    # Fluid teardrop/dome slime body path
    body = QPainterPath()
    body.moveTo(0.0, -62.0)
    body.cubicTo(42.0, -62.0, 66.0, -14.0, 62.0, 26.0)
    body.cubicTo(59.0, 52.0, 32.0, 54.0, 0.0, 54.0)
    body.cubicTo(-32.0, 54.0, -59.0, 52.0, -62.0, 26.0)
    body.cubicTo(-66.0, -14.0, -42.0, -62.0, 0.0, -62.0)
    body.closeSubpath()

    grad = QRadialGradient(QPointF(-16.0, -26.0), 86.0)
    grad.setColorAt(0.0, QColor("#E0F7FA"))
    grad.setColorAt(0.35, QColor("#67E8F9"))
    grad.setColorAt(0.82, QColor("#22D3EE"))
    grad.setColorAt(1.0, QColor("#0284C7"))

    p.save()
    p.setPen(QPen(ink, 4.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(grad)
    p.drawPath(body)

    # Top-left glossy jelly specular highlight + tiny suspended inner bubbles
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 195))
    p.save()
    p.translate(-22.0, -34.0)
    p.rotate(-28.0)
    p.drawEllipse(QPointF(0.0, 0.0), 13.5, 6.2)
    p.restore()
    p.setBrush(QColor(255, 255, 255, 130))
    p.drawEllipse(QPointF(-34.0, -18.0), 4.0, 4.0)
    p.drawEllipse(QPointF(32.0, 22.0), 5.0, 5.0)
    p.drawEllipse(QPointF(-38.0, 28.0), 3.2, 3.2)
    p.restore()

    # Soft coral blush ovals
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(cheek)
    for side in (-1, 1):
        p.drawEllipse(QPointF(side * 34.0, 12.0), 9.5, 5.5)
    p.restore()

    # Expressive eyes
    eye_y = -4.0
    for side in (-1, 1):
        ex = side * 22.0
        p.save()
        if pose.eye_mode in {"open", "look_up"}:
            dy = -3.0 if pose.eye_mode == "look_up" else 0.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#0F172A"))
            p.drawEllipse(QPointF(ex, eye_y + dy), 8.2, 9.6)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(ex - 2.4, eye_y + dy - 3.0), 3.1, 3.1)
            p.drawEllipse(QPointF(ex + 2.2, eye_y + dy + 2.6), 1.5, 1.5)
        elif pose.eye_mode == "blink":
            p.setPen(QPen(ink, 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(ex - 8.5, eye_y - 3.0, 17.0, 10.0), 15 * 16, 150 * 16)
        elif pose.eye_mode == "happy":
            p.setPen(QPen(ink, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(ex - 8.5, eye_y - 5.0, 17.0, 13.0), 20 * 16, 140 * 16)
        elif pose.eye_mode == "sleepy":
            p.setPen(QPen(ink, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(ex - 8.5, eye_y - 2.0, 17.0, 10.0), 195 * 16, 150 * 16)
        elif pose.eye_mode == "sad":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#0F172A"))
            p.drawEllipse(QPointF(ex, eye_y + 2.0), 7.0, 7.6)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(ex - 2.0, eye_y), 2.5, 2.5)
            p.setPen(QPen(ink, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(ex - side * 7.0, eye_y - 11.0), QPointF(ex + side * 7.0, eye_y - 6.0))
        elif pose.eye_mode == "star":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#0F172A"))
            p.drawEllipse(QPointF(ex, eye_y), 9.4, 10.2)
            _draw_sparkle(p, ex, eye_y, 5.6, QColor("#FDE047"), ink)
        p.restore()

    # Mouth
    p.save()
    my = 13.0
    p.setPen(QPen(ink, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if pose.mouth_mode == "w":
        path = QPainterPath()
        path.moveTo(-10.0, my - 1.0)
        path.quadTo(-5.0, my + 6.0, 0.0, my + 1.0)
        path.quadTo(5.0, my + 6.0, 10.0, my - 1.0)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    elif pose.mouth_mode in {"joy", "open_big"}:
        w = 13.0 if pose.mouth_mode == "open_big" else 10.0
        h = 16.0 if pose.mouth_mode == "open_big" else 12.0
        path = QPainterPath()
        path.moveTo(-w, my - 1.0)
        path.quadTo(0.0, my + h, w, my - 1.0)
        path.closeSubpath()
        p.setBrush(QColor("#FB7185"))
        p.drawPath(path)
    elif pose.mouth_mode == "o":
        p.setBrush(QColor("#FB7185"))
        p.drawEllipse(QPointF(0.0, my + 3.0), 6.0, 7.5)
    elif pose.mouth_mode == "sad":
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-9.0, my + 1.0, 18.0, 11.0), 25 * 16, 130 * 16)
    elif pose.mouth_mode == "sleep":
        p.setBrush(QColor("#FB7185"))
        p.drawEllipse(QPointF(0.0, my + 2.0), 4.0, 4.0)
    p.restore()

    # Floating external bubbles & hearts
    if pose.bubble_phase >= 0:
        for idx, (bx, by, br) in enumerate(((-64, -52, 8.0), (66, -48, 9.5), (-52, -74, 5.5), (56, -72, 6.0))):
            dy = -5.0 * ((pose.bubble_phase + idx) % 4)
            p.save()
            p.setPen(QPen(ink, 2.0))
            p.setBrush(QColor(165, 243, 252, 190))
            p.drawEllipse(QPointF(bx, by + dy), br, br)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(bx - br * 0.35, by + dy - br * 0.35), br * 0.25, br * 0.25)
            p.restore()

    if pose.hug_hearts >= 0:
        for idx, (hx, hy) in enumerate(((-64, -44), (64, -40), (0, -76))):
            dy = -4.0 * ((pose.hug_hearts + idx) % 3)
            _draw_heart(p, hx, hy + dy, 9.0, QColor("#FB7185"), ink)

    if pose.think_phase >= 0:
        p.save()
        for idx, (bx, by, br) in enumerate(((42, -58, 5.0), (58, -72, 7.5), (78, -86, 11.0))):
            active = idx == (pose.think_phase % 3)
            p.setPen(QPen(ink, 2.0))
            p.setBrush(QColor("#F0FDFA") if active else QColor(207, 250, 254, 180))
            p.drawEllipse(QPointF(bx, by), br, br)
        p.restore()

    if pose.sleep_phase >= 0:
        _draw_zzz(p, pose.sleep_phase, QColor("#0284C7"), base_x=54.0, base_y=-50.0)

    p.end()
    return img


# ============================================================================
# 3. BOO — Gentle Calm Moonlight Ghost
# ============================================================================

@dataclass(frozen=True)
class BooPose:
    offset_y: float = 0.0
    hem_shift: float = 0.0
    tilt_deg: float = 0.0
    eye_mode: str = "open"  # open | blink | happy | sleepy | star | sad | look_up
    mouth_mode: str = "smile"  # smile | u_soft | o | sleep | sad
    arm_wave: float = 0.0
    glow_phase: int = -1
    sleep_phase: int = -1
    think_phase: int = -1
    listen_ripple: int = -1


def _render_boo(pose: BooPose) -> QImage:
    img, p = _new_canvas()
    plum = QColor("#433864")

    p.translate(CANVAS_SIZE / 2.0, CANVAS_SIZE / 2.0 + 4.0 + pose.offset_y)
    p.rotate(pose.tilt_deg)

    # Subtle ethereal hover shadow
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(91, 33, 182, 26))
    p.drawEllipse(QPointF(0.0, 74.0 - pose.offset_y * 0.4), 40.0, 9.0)
    p.restore()

    # Soft moonlight glow behind ghost silhouette (always stays well inside canvas)
    p.save()
    aura = QRadialGradient(QPointF(0.0, -8.0), 88.0)
    aura.setColorAt(0.0, QColor(221, 214, 254, 105))
    aura.setColorAt(1.0, QColor(221, 214, 254, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(aura)
    p.drawEllipse(QPointF(0.0, -8.0), 86.0, 86.0)
    p.restore()

    # Flowing scalloped sheet-ghost body silhouette
    hs = pose.hem_shift
    ghost = QPainterPath()
    ghost.moveTo(0.0, -68.0)
    ghost.cubicTo(42.0, -68.0, 56.0, -30.0, 55.0, 14.0)
    ghost.cubicTo(54.0, 38.0, 58.0, 54.0, 50.0, 62.0)
    # 3 gentle trailing scalloped hem folds along bottom
    ghost.quadTo(35.0 + hs, 50.0, 22.0 + hs, 63.0)
    ghost.quadTo(6.0 + hs, 48.0, -10.0 + hs, 64.0)
    ghost.quadTo(-28.0 + hs, 50.0, -50.0, 62.0)
    ghost.cubicTo(-58.0, 54.0, -54.0, 38.0, -55.0, 14.0)
    ghost.cubicTo(-56.0, -30.0, -42.0, -68.0, 0.0, -68.0)
    ghost.closeSubpath()

    body_grad = QLinearGradient(0.0, -68.0, 0.0, 64.0)
    body_grad.setColorAt(0.0, QColor("#FFFFFF"))
    body_grad.setColorAt(0.55, QColor("#F5F3FF"))
    body_grad.setColorAt(1.0, QColor("#DDD6FE"))

    p.save()
    p.setPen(QPen(plum, 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(body_grad)
    p.drawPath(ghost)
    p.restore()

    # Little soft stubby arms
    for side in (-1, 1):
        p.save()
        p.translate(side * 46.0, 8.0)
        p.rotate(side * (24.0 + pose.arm_wave))
        p.setPen(QPen(plum, 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(QColor("#F5F3FF"))
        p.drawEllipse(QRectF(-10.0, -6.0, 20.0, 13.0))
        p.restore()

    # Lavender blush
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(216, 180, 254, 155))
    for side in (-1, 1):
        p.drawEllipse(QPointF(side * 28.0, 2.0), 8.5, 5.0)
    p.restore()

    # Soft almond eyes
    ey = -14.0
    for side in (-1, 1):
        ex = side * 19.0
        p.save()
        if pose.eye_mode in {"open", "look_up"}:
            dy = -2.5 if pose.eye_mode == "look_up" else 0.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#312E81"))
            p.drawEllipse(QPointF(ex, ey + dy), 6.2, 9.2)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(ex - 1.8, ey + dy - 3.2), 2.3, 2.8)
        elif pose.eye_mode == "blink":
            p.setPen(QPen(plum, 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(ex - 7.0, ey - 2.0, 14.0, 9.0), 190 * 16, 160 * 16)
        elif pose.eye_mode == "happy":
            p.setPen(QPen(plum, 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(ex - 7.5, ey - 4.0, 15.0, 11.0), 20 * 16, 140 * 16)
        elif pose.eye_mode == "sleepy":
            p.setPen(QPen(plum, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(ex - 7.5, ey - 2.0, 15.0, 9.0), 195 * 16, 150 * 16)
        elif pose.eye_mode == "sad":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#312E81"))
            p.drawEllipse(QPointF(ex, ey + 2.0), 5.6, 7.6)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(ex - 1.5, ey), 2.0, 2.0)
            p.setPen(QPen(plum, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(ex - side * 6.0, ey - 10.0), QPointF(ex + side * 6.0, ey - 6.0))
        elif pose.eye_mode == "star":
            _draw_sparkle(p, ex, ey, 8.2, QColor("#FDE68A"), plum)
        p.restore()

    # Soft mouth
    p.save()
    my = 2.0
    p.setPen(QPen(plum, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if pose.mouth_mode == "smile":
        p.drawArc(QRectF(-7.5, my - 3.0, 15.0, 10.0), 195 * 16, 150 * 16)
    elif pose.mouth_mode == "u_soft":
        p.drawArc(QRectF(-6.0, my - 2.0, 12.0, 11.0), 195 * 16, 150 * 16)
    elif pose.mouth_mode == "o":
        p.setBrush(QColor("#C4B5FD"))
        p.drawEllipse(QPointF(0.0, my + 2.0), 4.8, 5.8)
    elif pose.mouth_mode == "sad":
        p.drawArc(QRectF(-7.0, my + 2.0, 14.0, 9.0), 20 * 16, 140 * 16)
    elif pose.mouth_mode == "sleep":
        p.drawEllipse(QPointF(0.0, my + 1.0), 3.0, 3.0)
    p.restore()

    # Calm starlight motes & sound ripples
    if pose.glow_phase >= 0:
        for idx, (gx, gy) in enumerate(((-66, -50), (66, -48), (-62, 20), (64, 18))):
            r = 5.5 + 2.8 * ((pose.glow_phase + idx) % 2)
            _draw_sparkle(p, gx, gy, r, QColor("#E9D5FF") if idx % 2 == 0 else QColor("#FDE68A"), plum)

    if pose.think_phase >= 0:
        p.save()
        for idx, (ox, oy, rad) in enumerate(((46, -54, 4.5), (62, -68, 6.5), (80, -82, 9.5))):
            c = QColor("#EDE9FE") if idx == (pose.think_phase % 3) else QColor("#DDD6FE")
            p.setPen(QPen(plum, 1.8))
            p.setBrush(c)
            p.drawEllipse(QPointF(ox, oy), rad, rad)
        p.restore()

    if pose.listen_ripple >= 0:
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        for ring in range(2):
            alpha = 180 if (ring == pose.listen_ripple % 2) else 95
            p.setPen(QPen(QColor(139, 92, 246, alpha), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            rad = 14.0 + ring * 9.0
            p.drawArc(QRectF(56.0 - rad / 2.0, -18.0 - rad, rad, rad * 2.0), -45 * 16, 90 * 16)
        p.restore()

    if pose.sleep_phase >= 0:
        _draw_zzz(p, pose.sleep_phase, QColor("#A78BFA"), base_x=48.0, base_y=-52.0)

    p.end()
    return img


# ============================================================================
# Character Pose Specifications & Manifest Definitions
# ============================================================================

def _byte_spec() -> tuple[dict, dict[str, list[BytePose]]]:
    poses = {
        "idle": [
            BytePose(offset_y=0.0, eye_mode="open", mouth_mode="smile", led_phase=0),
            BytePose(offset_y=-2.5, eye_mode="open", mouth_mode="smile", led_phase=1),
            BytePose(offset_y=-1.0, eye_mode="blink", mouth_mode="smile", led_phase=2),
            BytePose(offset_y=1.0, eye_mode="open", mouth_mode="smile", led_phase=3),
        ],
        "happy": [
            BytePose(offset_y=0.0, tilt_deg=-2.0, arm_angle=32.0, eye_mode="happy", mouth_mode="smile", spark_phase=0),
            BytePose(offset_y=-9.0, tilt_deg=2.0, arm_angle=52.0, eye_mode="happy", mouth_mode="smile", spark_phase=1),
            BytePose(offset_y=-4.0, tilt_deg=-1.0, arm_angle=40.0, eye_mode="happy", mouth_mode="smile", spark_phase=2),
            BytePose(offset_y=1.0, tilt_deg=0.0, arm_angle=20.0, eye_mode="happy", mouth_mode="smile", spark_phase=3),
        ],
        "sad": [
            BytePose(offset_y=4.0, tilt_deg=-3.0, arm_angle=-12.0, eye_mode="sad", mouth_mode="sad"),
            BytePose(offset_y=6.0, tilt_deg=-4.0, arm_angle=-16.0, eye_mode="sad", mouth_mode="sad"),
            BytePose(offset_y=5.0, tilt_deg=-2.0, arm_angle=-14.0, eye_mode="sad", mouth_mode="sad"),
            BytePose(offset_y=4.0, tilt_deg=-3.0, arm_angle=-12.0, eye_mode="sad", mouth_mode="sad"),
        ],
        "thinking": [
            BytePose(offset_y=-1.0, tilt_deg=5.0, arm_angle=16.0, eye_mode="think", mouth_mode="flat", think_phase=0),
            BytePose(offset_y=-2.0, tilt_deg=6.0, arm_angle=18.0, eye_mode="think", mouth_mode="flat", think_phase=1),
            BytePose(offset_y=-1.0, tilt_deg=5.0, arm_angle=16.0, eye_mode="think", mouth_mode="flat", think_phase=2),
            BytePose(offset_y=0.0, tilt_deg=4.0, arm_angle=12.0, eye_mode="think", mouth_mode="flat", think_phase=3),
        ],
        "sleeping": [
            BytePose(offset_y=4.0, eye_mode="sleepy", mouth_mode="flat", sleep_phase=0),
            BytePose(offset_y=5.5, eye_mode="sleepy", mouth_mode="flat", sleep_phase=1),
            BytePose(offset_y=4.5, eye_mode="sleepy", mouth_mode="flat", sleep_phase=2),
            BytePose(offset_y=3.5, eye_mode="sleepy", mouth_mode="flat", sleep_phase=3),
        ],
        "excited": [
            BytePose(offset_y=-4.0, tilt_deg=-4.0, arm_angle=62.0, eye_mode="star", mouth_mode="o", antenna_ping=True, spark_phase=0, led_phase=0),
            BytePose(offset_y=-12.0, tilt_deg=4.0, arm_angle=74.0, eye_mode="star", mouth_mode="o", antenna_ping=True, spark_phase=1, led_phase=1),
            BytePose(offset_y=-6.0, tilt_deg=-3.0, arm_angle=65.0, eye_mode="star", mouth_mode="smile", antenna_ping=True, spark_phase=2, led_phase=2),
            BytePose(offset_y=0.0, tilt_deg=2.0, arm_angle=44.0, eye_mode="star", mouth_mode="smile", antenna_ping=True, spark_phase=3, led_phase=3),
        ],
        "talking": [
            BytePose(offset_y=-1.0, arm_angle=22.0, eye_mode="open", mouth_mode="bars", led_phase=0),
            BytePose(offset_y=-2.0, arm_angle=28.0, eye_mode="open", mouth_mode="bars", led_phase=1),
            BytePose(offset_y=-1.0, arm_angle=18.0, eye_mode="open", mouth_mode="bars", led_phase=2),
            BytePose(offset_y=0.0, arm_angle=24.0, eye_mode="open", mouth_mode="bars", led_phase=3),
        ],
        "watching": [
            BytePose(offset_y=0.0, eye_mode="look_side", look_dx=-5.0, mouth_mode="flat", antenna_ping=True, led_phase=0),
            BytePose(offset_y=-1.0, eye_mode="look_side", look_dx=5.0, mouth_mode="flat", antenna_ping=True, led_phase=1),
            BytePose(offset_y=0.0, eye_mode="look_side", look_dx=-3.0, mouth_mode="smile", led_phase=2),
            BytePose(offset_y=0.0, eye_mode="look_side", look_dx=3.0, mouth_mode="smile", led_phase=3),
        ],
    }
    meta = {
        "character_id": "byte",
        "display_name": "Byte",
        "description": "Clever, curious little desktop robot with snappy LED expressions.",
        "tagline": "Clever & witty robot companion who loves focus sprints.",
        "art_style": "retro_bot_2d",
        "default_scale": 1.0,
        "fallbacks": {
            "hugging": "excited",
            "listening": "watching",
            "typing": "watching",
            "walking": "happy",
        },
        "timings": {
            "idle": (260, True, 0, True, None),
            "happy": (130, False, 20, True, "idle"),
            "sad": (280, True, 15, True, None),
            "thinking": (230, True, 10, True, None),
            "sleeping": (360, True, 5, True, None),
            "excited": (105, False, 30, False, "idle"),
            "talking": (125, True, 10, True, None),
            "watching": (250, True, 10, True, None),
        },
    }
    return meta, poses


def _bubbles_spec() -> tuple[dict, dict[str, list[BubblesPose]]]:
    poses = {
        "idle": [
            BubblesPose(offset_y=0.0, squash_x=1.0, stretch_y=1.0, eye_mode="open", mouth_mode="w", fin_wave=0.0),
            BubblesPose(offset_y=2.0, squash_x=1.04, stretch_y=0.96, eye_mode="open", mouth_mode="w", fin_wave=10.0),
            BubblesPose(offset_y=-3.0, squash_x=0.96, stretch_y=1.04, eye_mode="blink", mouth_mode="w", fin_wave=20.0),
            BubblesPose(offset_y=0.0, squash_x=1.01, stretch_y=0.99, eye_mode="open", mouth_mode="w", fin_wave=8.0),
        ],
        "happy": [
            BubblesPose(offset_y=2.0, squash_x=1.06, stretch_y=0.94, eye_mode="happy", mouth_mode="joy", fin_wave=28.0, bubble_phase=0),
            BubblesPose(offset_y=-11.0, squash_x=0.93, stretch_y=1.07, eye_mode="happy", mouth_mode="open_big", fin_wave=44.0, bubble_phase=1),
            BubblesPose(offset_y=-5.0, squash_x=0.98, stretch_y=1.02, eye_mode="happy", mouth_mode="joy", fin_wave=32.0, bubble_phase=2),
            BubblesPose(offset_y=2.0, squash_x=1.05, stretch_y=0.95, eye_mode="happy", mouth_mode="joy", fin_wave=14.0, bubble_phase=3),
        ],
        "sad": [
            BubblesPose(offset_y=6.0, squash_x=1.07, stretch_y=0.93, tilt_deg=-2.0, eye_mode="sad", mouth_mode="sad", fin_wave=-16.0),
            BubblesPose(offset_y=8.0, squash_x=1.09, stretch_y=0.91, tilt_deg=-3.0, eye_mode="sad", mouth_mode="sad", fin_wave=-20.0),
            BubblesPose(offset_y=7.0, squash_x=1.08, stretch_y=0.92, tilt_deg=-2.0, eye_mode="sad", mouth_mode="sad", fin_wave=-16.0),
            BubblesPose(offset_y=6.0, squash_x=1.07, stretch_y=0.93, tilt_deg=-1.0, eye_mode="sad", mouth_mode="sad", fin_wave=-12.0),
        ],
        "thinking": [
            BubblesPose(offset_y=0.0, tilt_deg=5.0, eye_mode="look_up", mouth_mode="o", fin_wave=12.0, think_phase=0),
            BubblesPose(offset_y=-2.0, tilt_deg=6.0, eye_mode="look_up", mouth_mode="o", fin_wave=18.0, think_phase=1),
            BubblesPose(offset_y=-1.0, tilt_deg=5.0, eye_mode="look_up", mouth_mode="o", fin_wave=14.0, think_phase=2),
            BubblesPose(offset_y=0.0, tilt_deg=4.0, eye_mode="look_up", mouth_mode="o", fin_wave=10.0, think_phase=3),
        ],
        "sleeping": [
            BubblesPose(offset_y=8.0, squash_x=1.10, stretch_y=0.88, eye_mode="sleepy", mouth_mode="sleep", fin_wave=-10.0, sleep_phase=0),
            BubblesPose(offset_y=9.5, squash_x=1.12, stretch_y=0.86, eye_mode="sleepy", mouth_mode="sleep", fin_wave=-12.0, sleep_phase=1),
            BubblesPose(offset_y=8.5, squash_x=1.11, stretch_y=0.87, eye_mode="sleepy", mouth_mode="sleep", fin_wave=-10.0, sleep_phase=2),
            BubblesPose(offset_y=7.5, squash_x=1.09, stretch_y=0.89, eye_mode="sleepy", mouth_mode="sleep", fin_wave=-8.0, sleep_phase=3),
        ],
        "excited": [
            BubblesPose(offset_y=0.0, squash_x=1.08, stretch_y=0.92, tilt_deg=-4.0, eye_mode="star", mouth_mode="open_big", fin_wave=50.0, bubble_phase=0),
            BubblesPose(offset_y=-15.0, squash_x=0.90, stretch_y=1.10, tilt_deg=4.0, eye_mode="star", mouth_mode="open_big", fin_wave=62.0, bubble_phase=1),
            BubblesPose(offset_y=-7.0, squash_x=0.97, stretch_y=1.03, tilt_deg=-3.0, eye_mode="star", mouth_mode="joy", fin_wave=52.0, bubble_phase=2),
            BubblesPose(offset_y=1.0, squash_x=1.06, stretch_y=0.94, tilt_deg=2.0, eye_mode="star", mouth_mode="open_big", fin_wave=38.0, bubble_phase=3),
        ],
        "talking": [
            BubblesPose(offset_y=-1.0, squash_x=0.99, stretch_y=1.01, eye_mode="open", mouth_mode="w", fin_wave=14.0),
            BubblesPose(offset_y=-3.0, squash_x=0.97, stretch_y=1.03, eye_mode="open", mouth_mode="open_big", fin_wave=24.0),
            BubblesPose(offset_y=-1.0, squash_x=0.99, stretch_y=1.01, eye_mode="open", mouth_mode="o", fin_wave=16.0),
            BubblesPose(offset_y=0.0, squash_x=1.01, stretch_y=0.99, eye_mode="open", mouth_mode="joy", fin_wave=10.0),
        ],
        "hugging": [
            BubblesPose(offset_y=1.0, squash_x=1.08, stretch_y=0.94, eye_mode="happy", mouth_mode="joy", fin_wave=52.0, hug_hearts=0),
            BubblesPose(offset_y=-3.0, squash_x=1.04, stretch_y=0.98, eye_mode="happy", mouth_mode="open_big", fin_wave=60.0, hug_hearts=1),
            BubblesPose(offset_y=0.0, squash_x=1.07, stretch_y=0.95, eye_mode="happy", mouth_mode="joy", fin_wave=54.0, hug_hearts=2),
            BubblesPose(offset_y=2.0, squash_x=1.09, stretch_y=0.93, eye_mode="happy", mouth_mode="joy", fin_wave=46.0, hug_hearts=0),
        ],
    }
    meta = {
        "character_id": "bubbles",
        "display_name": "Bubbles",
        "description": "Energetic, bubbly aqua slime companion that cheers every win.",
        "tagline": "Energetic & cheerful slime who loves small wins and games.",
        "art_style": "glossy_slime_2d",
        "default_scale": 0.95,
        "fallbacks": {
            "listening": "thinking",
            "watching": "thinking",
            "typing": "thinking",
            "walking": "happy",
        },
        "timings": {
            "idle": (200, True, 0, True, None),
            "happy": (115, False, 20, True, "idle"),
            "sad": (260, True, 15, True, None),
            "thinking": (210, True, 10, True, None),
            "sleeping": (330, True, 5, True, None),
            "excited": (95, False, 30, False, "idle"),
            "talking": (115, True, 10, True, None),
            "hugging": (135, False, 28, False, "idle"),
        },
    }
    return meta, poses


def _boo_spec() -> tuple[dict, dict[str, list[BooPose]]]:
    poses = {
        "idle": [
            BooPose(offset_y=-2.0, hem_shift=-3.0, eye_mode="open", mouth_mode="smile", arm_wave=0.0),
            BooPose(offset_y=-6.0, hem_shift=2.0, eye_mode="open", mouth_mode="smile", arm_wave=6.0),
            BooPose(offset_y=-4.0, hem_shift=4.0, eye_mode="blink", mouth_mode="smile", arm_wave=2.0),
            BooPose(offset_y=0.0, hem_shift=-1.0, eye_mode="open", mouth_mode="smile", arm_wave=-4.0),
        ],
        "happy": [
            BooPose(offset_y=-3.0, hem_shift=-2.0, tilt_deg=-2.0, eye_mode="happy", mouth_mode="u_soft", arm_wave=24.0, glow_phase=0),
            BooPose(offset_y=-10.0, hem_shift=2.0, tilt_deg=2.0, eye_mode="happy", mouth_mode="u_soft", arm_wave=34.0, glow_phase=1),
            BooPose(offset_y=-6.0, hem_shift=3.0, tilt_deg=-1.0, eye_mode="happy", mouth_mode="u_soft", arm_wave=28.0, glow_phase=2),
            BooPose(offset_y=-2.0, hem_shift=-1.0, tilt_deg=0.0, eye_mode="happy", mouth_mode="smile", arm_wave=14.0, glow_phase=3),
        ],
        "sad": [
            BooPose(offset_y=3.0, hem_shift=-2.0, tilt_deg=-3.0, eye_mode="sad", mouth_mode="sad", arm_wave=-14.0),
            BooPose(offset_y=5.0, hem_shift=1.0, tilt_deg=-4.0, eye_mode="sad", mouth_mode="sad", arm_wave=-16.0),
            BooPose(offset_y=4.0, hem_shift=2.0, tilt_deg=-3.0, eye_mode="sad", mouth_mode="sad", arm_wave=-14.0),
            BooPose(offset_y=3.0, hem_shift=-1.0, tilt_deg=-2.0, eye_mode="sad", mouth_mode="sad", arm_wave=-12.0),
        ],
        "thinking": [
            BooPose(offset_y=-4.0, hem_shift=-2.0, tilt_deg=4.0, eye_mode="look_up", mouth_mode="o", think_phase=0),
            BooPose(offset_y=-7.0, hem_shift=1.0, tilt_deg=5.0, eye_mode="look_up", mouth_mode="o", think_phase=1),
            BooPose(offset_y=-5.0, hem_shift=3.0, tilt_deg=4.0, eye_mode="look_up", mouth_mode="o", think_phase=2),
            BooPose(offset_y=-3.0, hem_shift=0.0, tilt_deg=3.0, eye_mode="look_up", mouth_mode="o", think_phase=3),
        ],
        "sleeping": [
            BooPose(offset_y=3.0, hem_shift=-2.0, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=0),
            BooPose(offset_y=5.0, hem_shift=2.0, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=1),
            BooPose(offset_y=4.0, hem_shift=3.0, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=2),
            BooPose(offset_y=2.0, hem_shift=-1.0, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=3),
        ],
        "excited": [
            BooPose(offset_y=-5.0, hem_shift=-3.0, tilt_deg=-3.0, eye_mode="star", mouth_mode="u_soft", arm_wave=38.0, glow_phase=0),
            BooPose(offset_y=-12.0, hem_shift=3.0, tilt_deg=3.0, eye_mode="star", mouth_mode="o", arm_wave=46.0, glow_phase=1),
            BooPose(offset_y=-7.0, hem_shift=4.0, tilt_deg=-2.0, eye_mode="star", mouth_mode="u_soft", arm_wave=40.0, glow_phase=2),
            BooPose(offset_y=-3.0, hem_shift=-2.0, tilt_deg=1.0, eye_mode="star", mouth_mode="smile", arm_wave=24.0, glow_phase=3),
        ],
        "talking": [
            BooPose(offset_y=-3.0, hem_shift=-2.0, eye_mode="open", mouth_mode="smile", arm_wave=10.0),
            BooPose(offset_y=-6.0, hem_shift=2.0, eye_mode="open", mouth_mode="o", arm_wave=18.0),
            BooPose(offset_y=-4.0, hem_shift=3.0, eye_mode="open", mouth_mode="u_soft", arm_wave=12.0),
            BooPose(offset_y=-2.0, hem_shift=-1.0, eye_mode="open", mouth_mode="smile", arm_wave=8.0),
        ],
        "listening": [
            BooPose(offset_y=-3.0, hem_shift=-2.0, tilt_deg=4.0, eye_mode="open", mouth_mode="smile", listen_ripple=0),
            BooPose(offset_y=-5.0, hem_shift=1.0, tilt_deg=5.0, eye_mode="open", mouth_mode="smile", listen_ripple=1),
            BooPose(offset_y=-4.0, hem_shift=2.0, tilt_deg=4.0, eye_mode="blink", mouth_mode="smile", listen_ripple=0),
            BooPose(offset_y=-2.0, hem_shift=0.0, tilt_deg=3.0, eye_mode="open", mouth_mode="smile", listen_ripple=1),
        ],
    }
    meta = {
        "character_id": "boo",
        "display_name": "Boo",
        "description": "Gentle, quiet moonlight ghost offering soft encouragement.",
        "tagline": "Quiet & soothing ghost who keeps company softly.",
        "art_style": "pastel_ghost_2d",
        "default_scale": 0.95,
        "fallbacks": {
            "hugging": "happy",
            "watching": "listening",
            "typing": "listening",
            "walking": "idle",
        },
        "timings": {
            "idle": (320, True, 0, True, None),
            "happy": (160, False, 20, True, "idle"),
            "sad": (300, True, 15, True, None),
            "thinking": (270, True, 10, True, None),
            "sleeping": (400, True, 5, True, None),
            "excited": (130, False, 30, False, "idle"),
            "talking": (160, True, 10, True, None),
            "listening": (260, True, 10, True, None),
        },
    }
    return meta, poses


def _write_character_pack(
    output_base: Path,
    meta: dict,
    poses_by_state: dict[str, list],
    render_fn,
) -> None:
    char_dir = output_base / meta["character_id"]
    char_dir.mkdir(parents=True, exist_ok=True)
    animations: dict[str, dict] = {}
    supported: list[str] = []

    for state, pose_list in poses_by_state.items():
        state_dir = char_dir / state
        state_dir.mkdir(parents=True, exist_ok=True)
        frame_rel_paths: list[str] = []
        for idx, pose in enumerate(pose_list, start=1):
            filename = f"frame_{idx:03d}.png"
            out_path = state_dir / filename
            img = render_fn(pose)
            if not img.save(str(out_path), "PNG"):
                raise RuntimeError(f"Failed saving {out_path}")
            frame_rel_paths.append(f"{state}/{filename}")
        dur_ms, loop, prio, interruptible, next_st = meta["timings"][state]
        animations[state] = {
            "frames": frame_rel_paths,
            "frame_duration_ms": dur_ms,
            "loop": loop,
            "priority": prio,
            "interruptible": interruptible,
            "next_state": next_st,
        }
        supported.append(state)

    manifest = {
        "schema_version": 1,
        "character_id": meta["character_id"],
        "display_name": meta["display_name"],
        "description": meta["description"],
        "tagline": meta["tagline"],
        "author": "Desktop Buddy",
        "art_style": meta["art_style"],
        "asset_version": "0.1.0",
        "canvas_width": CANVAS_SIZE,
        "canvas_height": CANVAS_SIZE,
        "default_scale": meta["default_scale"],
        "default_animation": "idle",
        "state_fallbacks": meta["fallbacks"],
        "supported_states": supported,
        "animations": animations,
    }
    (char_dir / "character.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def generate_all(target_root: Path | None = None) -> list[Path]:
    """Generate Byte, Bubbles, and Boo character packs cleanly into assets/characters/."""
    app = QApplication.instance() or QApplication([])
    _ = app
    root = target_root or (Path(__file__).resolve().parents[1] / "assets" / "characters")
    generated: list[Path] = []
    for builder, renderer in (
        (_byte_spec, _render_byte),
        (_bubbles_spec, _render_bubbles),
        (_boo_spec, _render_boo),
    ):
        meta, poses = builder()
        _write_character_pack(root, meta, poses, renderer)
        generated.append(root / meta["character_id"])
    return generated


if __name__ == "__main__":
    paths = generate_all()
    for p in paths:
        print(f"Generated character pack: {p}")
