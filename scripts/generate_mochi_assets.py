"""Generate original 256x256 transparent RGBA PNG frames and character.json for Mochi."""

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
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication

CANVAS_SIZE = 256

OUTLINE_COLOR = QColor("#3B3345")
BODY_LIGHT = QColor("#FFFDF9")
BODY_MID = QColor("#FFF5EB")
BODY_SHADOW = QColor("#F3E5D8")
EAR_PINK = QColor("#F9A8D4")
CHEEK_PINK = QColor(251, 146, 172, 145)
EYE_DARK = QColor("#2C2438")
SAD_BLUE = QColor(96, 165, 250, 210)
SPARKLE_GOLD = QColor("#FBBF24")
SPARKLE_PINK = QColor("#F472B6")
THOUGHT_FILL = QColor(248, 250, 252, 235)
THOUGHT_BORDER = QColor("#64748B")
SLEEP_ACCENT = QColor(167, 139, 250, 220)


@dataclass(frozen=True)
class MochiPose:
    """Pose parameters defining one distinct animation frame for Mochi."""

    offset_x: float = 0.0
    offset_y: float = 0.0
    scale_x: float = 1.0
    scale_y: float = 1.0
    tilt_deg: float = 0.0
    ear_droop: float = 0.0  # negative perks up, positive droops down
    eye_mode: str = "open"  # open | blink | happy | sad | sleepy | look_up | star
    mouth_mode: str = "smile"  # smile | open_joy | sad | small_o | wide_o | medium_e | sleep
    paw_raised: bool = False
    paw_wave: float = 0.0
    blush_boost: float = 1.0
    sparkle_phase: int = -1
    tear_progress: float = -1.0
    thought_phase: int = -1
    sleep_phase: int = -1
    starburst_phase: int = -1


def _draw_four_point_star(painter: QPainter, cx: float, cy: float, radius: float, color: QColor) -> None:
    path = QPainterPath()
    inner = radius * 0.34
    points = [
        QPointF(cx, cy - radius),
        QPointF(cx + inner, cy - inner),
        QPointF(cx + radius, cy),
        QPointF(cx + inner, cy + inner),
        QPointF(cx, cy + radius),
        QPointF(cx - inner, cy + inner),
        QPointF(cx - radius, cy),
        QPointF(cx - inner, cy - inner),
    ]
    path.moveTo(points[0])
    for pt in points[1:]:
        path.lineTo(pt)
    path.closeSubpath()
    painter.save()
    painter.setPen(QPen(OUTLINE_COLOR, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(color)
    painter.drawPath(path)
    painter.restore()


def _draw_ear(painter: QPainter, side: int, droop: float) -> None:
    """Draw left (-1) or right (+1) mochi ear anchored cleanly to head."""
    painter.save()
    anchor_x = side * 36.0
    anchor_y = -46.0
    painter.translate(anchor_x, anchor_y)
    painter.rotate(side * (14.0 + droop * 28.0))

    outer_path = QPainterPath()
    outer_path.moveTo(-19, 12)
    outer_path.cubicTo(-22, -16, -8, -32, 0, -32)
    outer_path.cubicTo(8, -32, 22, -16, 19, 12)
    outer_path.closeSubpath()

    painter.setPen(QPen(OUTLINE_COLOR, 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(BODY_LIGHT)
    painter.drawPath(outer_path)

    inner_path = QPainterPath()
    inner_path.moveTo(-10, 6)
    inner_path.cubicTo(-11, -9, -4, -19, 0, -19)
    inner_path.cubicTo(4, -19, 11, -9, 10, 6)
    inner_path.closeSubpath()

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(EAR_PINK)
    painter.drawPath(inner_path)
    painter.restore()


def _draw_eyes(painter: QPainter, pose: MochiPose) -> None:
    eye_y = -6.0
    for side in (-1, 1):
        ex = side * 26.0
        painter.save()
        if pose.eye_mode == "open":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(EYE_DARK)
            painter.drawEllipse(QPointF(ex, eye_y), 7.5, 8.8)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(QPointF(ex - 2.3, eye_y - 3.0), 2.7, 2.7)
            painter.drawEllipse(QPointF(ex + 2.2, eye_y + 2.6), 1.3, 1.3)
        elif pose.eye_mode == "look_up":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(EYE_DARK)
            painter.drawEllipse(QPointF(ex + 2.5, eye_y - 2.5), 7.2, 8.2)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(QPointF(ex + 4.0, eye_y - 5.2), 2.5, 2.5)
        elif pose.eye_mode == "blink":
            pen = QPen(OUTLINE_COLOR, 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(ex - 8, eye_y - 3, 16, 10), 15 * 16, 150 * 16)
        elif pose.eye_mode == "happy":
            pen = QPen(OUTLINE_COLOR, 4.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(ex - 8.5, eye_y - 5, 17, 13), 20 * 16, 140 * 16)
        elif pose.eye_mode == "sleepy":
            pen = QPen(OUTLINE_COLOR, 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(ex - 8.5, eye_y - 4, 17, 11), 195 * 16, 150 * 16)
        elif pose.eye_mode == "sad":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(EYE_DARK)
            painter.drawEllipse(QPointF(ex, eye_y + 2), 6.8, 7.6)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(QPointF(ex - 2.0, eye_y + 0.2), 2.4, 2.4)
            # Worried puppy eyebrows: higher near center, drooping toward outer edges
            brow_pen = QPen(OUTLINE_COLOR, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(brow_pen)
            painter.drawLine(QPointF(ex - side * 7, eye_y - 13), QPointF(ex + side * 8, eye_y - 8))
        elif pose.eye_mode == "star":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(EYE_DARK)
            painter.drawEllipse(QPointF(ex, eye_y), 9.0, 9.8)
            _draw_four_point_star(painter, ex, eye_y - 0.5, 5.2, SPARKLE_GOLD)
        painter.restore()


def _draw_mouth(painter: QPainter, mode: str) -> None:
    my = 10.0
    painter.save()
    pen = QPen(OUTLINE_COLOR, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if mode == "smile":
        path = QPainterPath()
        path.moveTo(-10, my - 1)
        path.quadTo(-5, my + 6, 0, my + 1)
        path.quadTo(5, my + 6, 10, my - 1)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
    elif mode == "open_joy":
        path = QPainterPath()
        path.moveTo(-12, my - 1)
        path.quadTo(0, my + 16, 12, my - 1)
        path.closeSubpath()
        painter.setBrush(QColor("#FB7185"))
        painter.drawPath(path)
    elif mode == "sad":
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(-9, my + 1, 18, 12), 25 * 16, 130 * 16)
    elif mode == "small_o":
        painter.setBrush(QColor("#FB7185"))
        painter.drawEllipse(QPointF(0, my + 3), 5.0, 6.0)
    elif mode == "wide_o":
        painter.setBrush(QColor("#FB7185"))
        painter.drawEllipse(QPointF(0, my + 4), 8.0, 9.5)
    elif mode == "medium_e":
        painter.setBrush(QColor("#FB7185"))
        painter.drawRoundedRect(QRectF(-8.5, my - 1, 17, 9), 4.5, 4.5)
    elif mode == "sleep":
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(-5, my, 10, 6), 195 * 16, 150 * 16)

    painter.restore()


def _draw_effects(painter: QPainter, pose: MochiPose) -> None:
    """Draw state-specific floating effects safely inside the 256x256 canvas."""
    if pose.tear_progress >= 0.0:
        painter.save()
        drop_y = 6.0 + pose.tear_progress * 18.0
        drop_x = -29.0
        tear = QPainterPath()
        tear.moveTo(drop_x, drop_y - 7)
        tear.cubicTo(drop_x + 6, drop_y + 2, drop_x + 5, drop_y + 9, drop_x, drop_y + 9)
        tear.cubicTo(drop_x - 5, drop_y + 9, drop_x - 6, drop_y + 2, drop_x, drop_y - 7)
        painter.setPen(QPen(QColor("#2563EB"), 1.6))
        painter.setBrush(SAD_BLUE)
        painter.drawPath(tear)
        painter.restore()

    if pose.sparkle_phase >= 0:
        offsets = [
            (-72, -52, 8.5, SPARKLE_GOLD),
            (72, -48, 7.5, SPARKLE_PINK),
            (-64, 34, 6.0, SPARKLE_PINK),
            (66, 30, 8.0, SPARKLE_GOLD),
        ]
        for idx, (sx, sy, base_r, color) in enumerate(offsets):
            scale = 0.65 + 0.45 * math.sin((pose.sparkle_phase + idx) * math.pi / 2.0) ** 2
            drift = -4.0 * ((pose.sparkle_phase + idx) % 4)
            _draw_four_point_star(painter, sx, sy + drift, base_r * scale, color)

    if pose.starburst_phase >= 0:
        for idx in range(6):
            angle = idx * (math.pi / 3.0) + pose.starburst_phase * 0.25
            dist = 74.0 + (pose.starburst_phase % 2) * 8.0
            sx = math.cos(angle) * dist
            sy = math.sin(angle) * dist - 6.0
            color = SPARKLE_GOLD if idx % 2 == 0 else SPARKLE_PINK
            _draw_four_point_star(painter, sx, sy, 8.5 if idx % 2 == 0 else 6.5, color)

    if pose.thought_phase >= 0:
        painter.save()
        bubbles = [
            (62.0, -54.0, 5.0),
            (76.0, -72.0, 8.0),
            (92.0, -94.0, 12.5),
        ]
        painter.setPen(QPen(THOUGHT_BORDER, 2.2))
        painter.setBrush(THOUGHT_FILL)
        for idx, (bx, by, radius) in enumerate(bubbles):
            if idx <= pose.thought_phase:
                pulse = 1.0 + (0.12 if idx == pose.thought_phase else 0.0)
                painter.drawEllipse(QPointF(bx, by), radius * pulse, radius * pulse)
        painter.restore()

    if pose.sleep_phase >= 0:
        painter.save()
        # Cute breath bubble near mouth + floating dreamy sleep orbs (strictly zero text)
        breath_r = 5.0 + (pose.sleep_phase % 3) * 2.5
        painter.setPen(QPen(QColor(147, 197, 253, 210), 2.0))
        painter.setBrush(QColor(219, 234, 254, 175))
        painter.drawEllipse(QPointF(16.0, 12.0), breath_r, breath_r)

        orb_positions = [
            (62.0, -58.0 - pose.sleep_phase * 5.0, 5.0),
            (78.0, -78.0 - pose.sleep_phase * 5.0, 7.0),
        ]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(SLEEP_ACCENT)
        for ox, oy, orad in orb_positions:
            painter.drawEllipse(QPointF(ox, oy), orad, orad)
        painter.restore()


def render_mochi_frame(pose: MochiPose) -> QImage:
    """Render one transparent 256x256 RGBA Mochi frame."""
    image = QImage(CANVAS_SIZE, CANVAS_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    painter.save()
    painter.translate(CANVAS_SIZE / 2.0 + pose.offset_x, CANVAS_SIZE / 2.0 + 12.0 + pose.offset_y)
    painter.rotate(pose.tilt_deg)
    painter.scale(pose.scale_x, pose.scale_y)

    # Ears behind head
    _draw_ear(painter, -1, pose.ear_droop)
    _draw_ear(painter, 1, pose.ear_droop)

    # Soft squishy mochi body silhouette
    body_rect = QRectF(-66, -54, 132, 110)
    body_path = QPainterPath()
    body_path.moveTo(0, -54)
    body_path.cubicTo(48, -54, 68, -22, 66, 16)
    body_path.cubicTo(64, 48, 38, 56, 0, 56)
    body_path.cubicTo(-38, 56, -64, 48, -66, 16)
    body_path.cubicTo(-68, -22, -48, -54, 0, -54)
    body_path.closeSubpath()

    gradient = QRadialGradient(QPointF(-16, -24), 95)
    gradient.setColorAt(0.0, BODY_LIGHT)
    gradient.setColorAt(0.75, BODY_MID)
    gradient.setColorAt(1.0, BODY_SHADOW)

    painter.setPen(QPen(OUTLINE_COLOR, 4.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(gradient)
    painter.drawPath(body_path)

    # Rosy cheeks
    cheek_color = QColor(CHEEK_PINK)
    cheek_color.setAlpha(min(220, int(CHEEK_PINK.alpha() * pose.blush_boost)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(cheek_color)
    painter.drawEllipse(QPointF(-40, 8), 11.5, 6.8)
    painter.drawEllipse(QPointF(40, 8), 11.5, 6.8)

    # Facial features
    _draw_eyes(painter, pose)
    _draw_mouth(painter, pose.mouth_mode)

    # Little mochi stub paws
    painter.setPen(QPen(OUTLINE_COLOR, 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(BODY_LIGHT)
    # Left paw
    painter.drawEllipse(QPointF(-34, 42 + pose.paw_wave * 4.0), 13.0, 9.5)
    # Right paw (raised near chin when thinking)
    if pose.paw_raised:
        painter.drawEllipse(QPointF(24, 24), 11.5, 10.0)
    else:
        painter.drawEllipse(QPointF(34, 42 - pose.paw_wave * 4.0), 13.0, 9.5)

    painter.restore()

    # Effects rendered in canvas-centered space (unscaled by body squish)
    painter.save()
    painter.translate(CANVAS_SIZE / 2.0 + pose.offset_x, CANVAS_SIZE / 2.0 + 12.0 + pose.offset_y)
    _draw_effects(painter, pose)
    painter.restore()

    painter.end()
    return image


def build_mochi_animations() -> dict[str, tuple[dict, list[MochiPose]]]:
    """Define all 7 required Phase 03 Mochi animations and their frames."""
    return {
        "idle": (
            {
                "frame_duration_ms": 240,
                "loop": True,
                "priority": 0,
                "interruptible": True,
                "next_state": None,
            },
            [
                MochiPose(offset_y=0.0, scale_x=1.0, scale_y=1.0, ear_droop=0.0, eye_mode="open", mouth_mode="smile"),
                MochiPose(offset_y=-3.0, scale_x=0.98, scale_y=1.03, ear_droop=-0.12, eye_mode="open", mouth_mode="smile"),
                MochiPose(offset_y=-1.0, scale_x=0.99, scale_y=1.01, ear_droop=-0.05, eye_mode="blink", mouth_mode="smile"),
                MochiPose(offset_y=2.0, scale_x=1.02, scale_y=0.98, ear_droop=0.06, eye_mode="open", mouth_mode="smile"),
            ],
        ),
        "happy": (
            {
                "frame_duration_ms": 140,
                "loop": False,
                "priority": 20,
                "interruptible": True,
                "next_state": "idle",
            },
            [
                MochiPose(offset_y=3.0, scale_x=1.05, scale_y=0.94, ear_droop=-0.1, eye_mode="happy", mouth_mode="open_joy", blush_boost=1.35, sparkle_phase=0, paw_wave=0.5),
                MochiPose(offset_y=-10.0, scale_x=0.95, scale_y=1.06, ear_droop=-0.25, eye_mode="happy", mouth_mode="open_joy", blush_boost=1.4, sparkle_phase=1, paw_wave=-0.8),
                MochiPose(offset_y=-6.0, scale_x=0.98, scale_y=1.02, ear_droop=-0.2, eye_mode="happy", mouth_mode="open_joy", blush_boost=1.4, sparkle_phase=2, paw_wave=0.8),
                MochiPose(offset_y=0.0, scale_x=1.01, scale_y=0.99, ear_droop=-0.1, eye_mode="happy", mouth_mode="smile", blush_boost=1.3, sparkle_phase=3, paw_wave=-0.3),
            ],
        ),
        "sad": (
            {
                "frame_duration_ms": 260,
                "loop": True,
                "priority": 15,
                "interruptible": True,
                "next_state": None,
            },
            [
                MochiPose(offset_y=4.0, scale_x=1.02, scale_y=0.96, tilt_deg=-2.0, ear_droop=0.55, eye_mode="sad", mouth_mode="sad", blush_boost=0.5, tear_progress=0.0),
                MochiPose(offset_y=6.0, scale_x=1.04, scale_y=0.94, tilt_deg=-3.0, ear_droop=0.65, eye_mode="sad", mouth_mode="sad", blush_boost=0.5, tear_progress=0.35),
                MochiPose(offset_y=7.0, scale_x=1.04, scale_y=0.93, tilt_deg=-2.5, ear_droop=0.70, eye_mode="sad", mouth_mode="sad", blush_boost=0.5, tear_progress=0.75),
                MochiPose(offset_y=5.0, scale_x=1.03, scale_y=0.95, tilt_deg=-1.5, ear_droop=0.60, eye_mode="sad", mouth_mode="sad", blush_boost=0.5, tear_progress=1.0),
            ],
        ),
        "thinking": (
            {
                "frame_duration_ms": 240,
                "loop": True,
                "priority": 10,
                "interruptible": True,
                "next_state": None,
            },
            [
                MochiPose(offset_y=0.0, tilt_deg=4.0, ear_droop=0.05, eye_mode="look_up", mouth_mode="small_o", paw_raised=True, thought_phase=0),
                MochiPose(offset_y=-2.0, tilt_deg=6.0, ear_droop=-0.05, eye_mode="look_up", mouth_mode="small_o", paw_raised=True, thought_phase=1),
                MochiPose(offset_y=-2.0, tilt_deg=6.0, ear_droop=-0.05, eye_mode="look_up", mouth_mode="small_o", paw_raised=True, thought_phase=2),
                MochiPose(offset_y=0.0, tilt_deg=4.5, ear_droop=0.0, eye_mode="look_up", mouth_mode="small_o", paw_raised=True, thought_phase=1),
            ],
        ),
        "sleeping": (
            {
                "frame_duration_ms": 340,
                "loop": True,
                "priority": 5,
                "interruptible": True,
                "next_state": None,
            },
            [
                MochiPose(offset_y=8.0, scale_x=1.05, scale_y=0.92, tilt_deg=-3.0, ear_droop=0.4, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=0),
                MochiPose(offset_y=9.0, scale_x=1.07, scale_y=0.89, tilt_deg=-4.0, ear_droop=0.45, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=1),
                MochiPose(offset_y=8.0, scale_x=1.06, scale_y=0.91, tilt_deg=-3.5, ear_droop=0.42, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=2),
                MochiPose(offset_y=7.0, scale_x=1.04, scale_y=0.93, tilt_deg=-2.5, ear_droop=0.38, eye_mode="sleepy", mouth_mode="sleep", sleep_phase=1),
            ],
        ),
        "excited": (
            {
                "frame_duration_ms": 110,
                "loop": False,
                "priority": 30,
                "interruptible": False,
                "next_state": "idle",
            },
            [
                MochiPose(offset_y=7.0, scale_x=1.08, scale_y=0.88, ear_droop=0.1, eye_mode="star", mouth_mode="wide_o", blush_boost=1.45, starburst_phase=0, paw_wave=0.9),
                MochiPose(offset_y=-16.0, scale_x=0.92, scale_y=1.10, ear_droop=-0.35, eye_mode="star", mouth_mode="open_joy", blush_boost=1.5, starburst_phase=1, paw_wave=-1.0),
                MochiPose(offset_y=-12.0, scale_x=0.95, scale_y=1.06, ear_droop=-0.30, eye_mode="star", mouth_mode="open_joy", blush_boost=1.5, starburst_phase=2, paw_wave=1.0),
                MochiPose(offset_y=1.0, scale_x=1.03, scale_y=0.96, ear_droop=-0.10, eye_mode="star", mouth_mode="open_joy", blush_boost=1.4, starburst_phase=3, paw_wave=-0.4),
            ],
        ),
        "talking": (
            {
                "frame_duration_ms": 130,
                "loop": True,
                "priority": 10,
                "interruptible": True,
                "next_state": None,
            },
            [
                MochiPose(offset_y=0.0, scale_x=1.0, scale_y=1.0, ear_droop=0.0, eye_mode="open", mouth_mode="smile", paw_wave=0.2),
                MochiPose(offset_y=-2.0, scale_x=0.99, scale_y=1.02, ear_droop=-0.08, eye_mode="open", mouth_mode="small_o", paw_wave=-0.4),
                MochiPose(offset_y=-3.0, scale_x=0.98, scale_y=1.03, ear_droop=-0.12, eye_mode="open", mouth_mode="wide_o", paw_wave=0.4),
                MochiPose(offset_y=-1.0, scale_x=1.01, scale_y=0.99, ear_droop=-0.04, eye_mode="blink", mouth_mode="medium_e", paw_wave=-0.2),
            ],
        ),
    }


def generate_default_buddy(output_dir: Path | None = None) -> Path:
    """Generate Mochi PNG frames and character.json inside ``assets/characters/default_buddy``."""
    app = QApplication.instance()
    if app is None:
        QApplication([])

    target_dir = output_dir or (Path(__file__).resolve().parents[1] / "assets" / "characters" / "default_buddy")
    target_dir.mkdir(parents=True, exist_ok=True)

    animations_meta: dict[str, dict] = {}
    spec = build_mochi_animations()

    for state_name, (meta, poses) in spec.items():
        state_dir = target_dir / state_name
        state_dir.mkdir(parents=True, exist_ok=True)
        frame_rel_paths: list[str] = []
        for idx, pose in enumerate(poses, start=1):
            filename = f"frame_{idx:03d}.png"
            frame_path = state_dir / filename
            image = render_mochi_frame(pose)
            if not image.save(str(frame_path), "PNG"):
                raise RuntimeError(f"Failed to save generated frame {frame_path}")
            frame_rel_paths.append(f"{state_name}/{filename}")

        animations_meta[state_name] = {
            "frames": frame_rel_paths,
            **meta,
        }

    manifest = {
        "schema_version": 1,
        "character_id": "default_buddy",
        "display_name": "Mochi",
        "asset_version": "0.1.0",
        "canvas_width": CANVAS_SIZE,
        "canvas_height": CANVAS_SIZE,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(spec.keys()),
        "animations": animations_meta,
    }

    manifest_path = target_dir / "character.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


if __name__ == "__main__":
    out = generate_default_buddy()
    print(f"Generated Mochi assets and manifest at: {out}")
