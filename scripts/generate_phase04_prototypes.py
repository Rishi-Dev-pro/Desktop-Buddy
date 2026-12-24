"""Deterministically generate Phase 04 2.5D prototype packs for Snowman and Shinobu.

NOTE: Artwork produced by this script consists strictly of clean original vector
placeholder/prototype PNG parts designed to validate the 2.5D rig engine, NOT
final production character artwork. Generated assets live under `assets/prototypes/`
without altering `assets/characters/`.
"""

from __future__ import annotations

import json
import os
import sys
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
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.manifest import load_character_manifest

CANVAS = 256


def _ensure_qt() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _new_layer() -> tuple[QImage, QPainter]:
    img = QImage(CANVAS, CANVAS, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    return img, painter


def _save_layer(img: QImage, painter: QPainter, path: Path) -> None:
    painter.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not img.save(str(path), "PNG"):
        raise RuntimeError(f"Failed saving PNG layer: {path}")


def _draw_shadow(path: Path, rx: float = 52.0, ry: float = 13.0) -> None:
    img, p = _new_layer()
    grad = QRadialGradient(128.0, 232.0, rx)
    grad.setColorAt(0.0, QColor(20, 28, 48, 95))
    grad.setColorAt(0.7, QColor(20, 28, 48, 45))
    grad.setColorAt(1.0, QColor(20, 28, 48, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    p.drawEllipse(QPointF(128.0, 232.0), rx, ry)
    _save_layer(img, p, path)


def _draw_santa_hat(path: Path, *, center_x: float = 128.0, brim_y: float = 76.0, scale: float = 1.0) -> None:
    img, p = _new_layer()
    p.translate(center_x, brim_y)
    p.scale(scale, scale)

    outline = QPen(QColor("#3A2430"), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    # Red hat cone drooping nicely to the right
    cone = QPainterPath()
    cone.moveTo(-36, 0)
    cone.cubicTo(-26, -38, 12, -52, 34, -22)
    cone.cubicTo(42, -10, 32, -2, 36, 0)
    cone.closeSubpath()
    red_grad = QLinearGradient(-30, -45, 30, 0)
    red_grad.setColorAt(0.0, QColor("#EF4444"))
    red_grad.setColorAt(1.0, QColor("#B91C1C"))
    p.setPen(outline)
    p.setBrush(red_grad)
    p.drawPath(cone)

    # White fluffy brim
    p.setBrush(QColor("#F8FAFC"))
    p.drawRoundedRect(QRectF(-40, -9, 78, 19), 9.5, 9.5)

    # Pom-pom
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(38, -20), 10.5, 10.5)
    _save_layer(img, p, path)


def _draw_shared_eyes(parts_dir: Path, *, eye_color: QColor, style: str = "anime") -> dict[str, str]:
    variants: dict[str, str] = {}
    eye_y = 104.0 if style == "anime" else 102.0
    dx = 21.0 if style == "anime" else 18.0
    ink = QColor("#252236")

    def _finish(mode: str, img: QImage, p: QPainter) -> None:
        out = parts_dir / f"eyes_{mode}.png"
        _save_layer(img, p, out)
        variants[mode] = f"parts/eyes_{mode}.png"

    # Neutral / curious / shy / frustrated
    for mode in ("neutral", "curious", "shy", "frustrated", "surprised"):
        img, p = _new_layer()
        for side in (-1, 1):
            cx = 128.0 + side * dx
            cy = eye_y
            if style == "coal":
                r = 7.2 if mode == "surprised" else 6.0
                p.setPen(QPen(ink, 1.8))
                p.setBrush(QColor("#1E293B"))
                p.drawEllipse(QPointF(cx, cy), r, r * (1.15 if mode == "surprised" else 1.0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 230))
                p.drawEllipse(QPointF(cx - 2.0, cy - 2.2), 2.1, 2.1)
            else:
                rx = 9.0
                ry = 11.5 if mode == "surprised" else (9.5 if mode == "frustrated" else 10.5)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(cx, cy), rx + 1.0, ry + 0.5)
                iris_grad = QLinearGradient(cx, cy - ry, cx, cy + ry)
                iris_grad.setColorAt(0.0, eye_color.darker(135))
                iris_grad.setColorAt(1.0, eye_color.lighter(120))
                p.setBrush(iris_grad)
                p.drawEllipse(QPointF(cx + (2.0 if mode == "curious" else 0.0), cy + (1.0 if mode == "shy" else 0.0)), rx * 0.82, ry * 0.86)
                p.setBrush(QColor("#1E1B2E"))
                p.drawEllipse(QPointF(cx, cy), 3.6 if mode != "surprised" else 2.6, 4.2 if mode != "surprised" else 3.0)
                p.setBrush(QColor(255, 255, 255, 240))
                p.drawEllipse(QPointF(cx - 3.2, cy - 4.0), 2.8, 2.8)
                p.drawEllipse(QPointF(cx + 2.8, cy + 3.2), 1.5, 1.5)
                p.setPen(QPen(ink, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(cx - rx - 1, cy - ry, (rx + 1) * 2, ry * 1.4), 15 * 16, 150 * 16)
        _finish(mode, img, p)

    # Blink / sleepy / sad
    for mode in ("blink", "sleepy", "sad"):
        img, p = _new_layer()
        p.setPen(QPen(ink, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for side in (-1, 1):
            cx = 128.0 + side * dx
            if mode == "blink":
                p.drawArc(QRectF(cx - 9, eye_y - 3, 18, 10), 200 * 16, 140 * 16)
            elif mode == "sleepy":
                p.drawLine(QPointF(cx - 9, eye_y + 1), QPointF(cx + 9, eye_y + 1))
                p.drawArc(QRectF(cx - 8, eye_y, 16, 8), 200 * 16, 140 * 16)
            else:
                p.drawArc(QRectF(cx - 8, eye_y - 1, 16, 10), 20 * 16, 140 * 16)
        _finish(mode, img, p)

    # Happy & Excited curved joyful eyes
    for mode in ("happy", "excited"):
        img, p = _new_layer()
        p.setPen(QPen(ink, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for side in (-1, 1):
            cx = 128.0 + side * dx
            p.drawArc(QRectF(cx - 9, eye_y - 4, 18, 12), 20 * 16, 140 * 16)
            if mode == "excited":
                p.setPen(QPen(QColor("#FACC15"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(cx + side * 12, eye_y - 8), QPointF(cx + side * 15, eye_y - 11))
                p.setPen(QPen(ink, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        _finish(mode, img, p)

    return variants


def _draw_shared_eyebrows(parts_dir: Path, *, color: QColor) -> dict[str, str]:
    variants: dict[str, str] = {}
    pen = QPen(color, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    for mode in ("neutral", "happy", "sad", "tilted", "stern"):
        img, p = _new_layer()
        p.setPen(pen)
        for side in (-1, 1):
            cx = 128.0 + side * 20.0
            y = 89.0
            if mode == "neutral":
                p.drawArc(QRectF(cx - 8, y - 3, 16, 7), 20 * 16, 140 * 16)
            elif mode == "happy":
                p.drawArc(QRectF(cx - 8, y - 6, 16, 8), 20 * 16, 140 * 16)
            elif mode == "sad":
                p.drawLine(QPointF(cx - 7 * side, y - 2), QPointF(cx + 7 * side, y + 2))
            elif mode == "tilted":
                dy = -3.0 if side == 1 else 1.0
                p.drawLine(QPointF(cx - 7, y + dy), QPointF(cx + 7, y + dy - 1.0))
            else:
                p.drawLine(QPointF(cx - 7 * side, y + 3), QPointF(cx + 7 * side, y - 2))
        out = parts_dir / f"brows_{mode}.png"
        _save_layer(img, p, out)
        variants[mode] = f"parts/brows_{mode}.png"
    return variants


def _draw_shared_mouth(parts_dir: Path, *, mouth_y: float = 121.0) -> dict[str, str]:
    variants: dict[str, str] = {}
    ink = QColor("#3B2838")
    for mode in ("neutral", "smile", "open", "pout", "surprised"):
        img, p = _new_layer()
        p.setPen(QPen(ink, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if mode == "neutral":
            p.drawArc(QRectF(122, mouth_y - 2, 12, 6), 210 * 16, 120 * 16)
        elif mode == "smile":
            p.drawArc(QRectF(119, mouth_y - 4, 18, 10), 195 * 16, 150 * 16)
        elif mode == "open":
            p.setBrush(QColor("#F472B6"))
            p.drawChord(QRectF(120, mouth_y - 3, 16, 12), 180 * 16, 180 * 16)
        elif mode == "pout":
            p.drawArc(QRectF(122, mouth_y + 1, 12, 6), 25 * 16, 130 * 16)
        else:
            p.setBrush(QColor("#FB7185"))
            p.drawEllipse(QPointF(128.0, mouth_y + 2.0), 4.5, 5.5)
        out = parts_dir / f"mouth_{mode}.png"
        _save_layer(img, p, out)
        variants[mode] = f"parts/mouth_{mode}.png"
    return variants


def _draw_shared_cheeks(parts_dir: Path) -> dict[str, str]:
    variants: dict[str, str] = {}
    for mode, alpha in (("soft", 65), ("blush", 145)):
        img, p = _new_layer()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(251, 113, 133, alpha))
        p.drawEllipse(QPointF(97.0, 113.0), 9.5, 5.2)
        p.drawEllipse(QPointF(159.0, 113.0), 9.5, 5.2)
        out = parts_dir / f"cheeks_{mode}.png"
        _save_layer(img, p, out)
        variants[mode] = f"parts/cheeks_{mode}.png"
    return variants


def build_snowman_prototype(root: Path) -> Path:
    char_dir = root / "snowman"
    parts = char_dir / "parts"
    outline = QPen(QColor("#475569"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    _draw_shadow(parts / "shadow.png", rx=54.0, ry=13.0)

    # Back scarf tail
    img, p = _new_layer()
    p.setPen(outline)
    p.setBrush(QColor("#DC2626"))
    tail = QPainterPath()
    tail.moveTo(116, 150)
    tail.cubicTo(86, 156, 76, 184, 86, 200)
    tail.lineTo(104, 194)
    tail.cubicTo(98, 178, 108, 166, 122, 160)
    tail.closeSubpath()
    p.drawPath(tail)
    _save_layer(img, p, parts / "back_scarf.png")

    # Plump snow body + buttons + striped collar wrap
    img, p = _new_layer()
    p.setPen(outline)
    snow_grad = QRadialGradient(120.0, 174.0, 56.0)
    snow_grad.setColorAt(0.0, QColor("#FFFFFF"))
    snow_grad.setColorAt(1.0, QColor("#E2E8F0"))
    p.setBrush(snow_grad)
    p.drawEllipse(QPointF(128.0, 188.0), 46.0, 42.0)
    # Coal buttons
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#334155"))
    p.drawEllipse(QPointF(128.0, 176.0), 4.5, 4.5)
    p.drawEllipse(QPointF(128.0, 194.0), 4.5, 4.5)
    # Cozy red scarf wrap at neck
    p.setPen(outline)
    p.setBrush(QColor("#EF4444"))
    p.drawRoundedRect(QRectF(94, 140, 68, 16), 8, 8)
    p.setBrush(QColor("#F8FAFC"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(104, 142, 10, 12), 3, 3)
    p.drawRoundedRect(QRectF(140, 142, 10, 12), 3, 3)
    _save_layer(img, p, parts / "body.png")

    # Twig arms
    for side, fname in ((-1, "arm_left.png"), (1, "arm_right.png")):
        img, p = _new_layer()
        p.setPen(QPen(QColor("#78350F"), 5.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        sx = 128.0 + side * 38.0
        ex = 128.0 + side * 66.0
        p.drawLine(QPointF(sx, 166.0), QPointF(ex, 152.0))
        p.setPen(QPen(QColor("#78350F"), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(ex - side * 7, 155.0), QPointF(ex - side * 2, 144.0))
        _save_layer(img, p, parts / fname)

    # Rounded snow head + carrot nose
    img, p = _new_layer()
    p.setPen(outline)
    head_grad = QRadialGradient(118.0, 96.0, 46.0)
    head_grad.setColorAt(0.0, QColor("#FFFFFF"))
    head_grad.setColorAt(1.0, QColor("#E2E8F0"))
    p.setBrush(head_grad)
    p.drawEllipse(QPointF(128.0, 106.0), 39.0, 36.0)
    # Carrot nose
    p.setBrush(QColor("#F97316"))
    p.setPen(QPen(QColor("#9A3412"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    nose = QPolygonF([QPointF(127.0, 106.0), QPointF(146.0, 111.0), QPointF(127.0, 115.0)])
    p.drawPolygon(nose)
    _save_layer(img, p, parts / "head.png")

    # Small earmuff / winter pom band permanent ornament (head_decoration slot)
    img, p = _new_layer()
    p.setPen(QPen(QColor("#1E293B"), 2.4))
    p.setBrush(QColor("#38BDF8"))
    p.drawEllipse(QPointF(89.0, 106.0), 8.5, 11.0)
    p.drawEllipse(QPointF(167.0, 106.0), 8.5, 11.0)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(89.0, 68.0, 78.0, 56.0), 10 * 16, 160 * 16)
    _save_layer(img, p, parts / "earmuffs.png")

    eye_vars = _draw_shared_eyes(parts, eye_color=QColor("#1E293B"), style="coal")
    brow_vars = _draw_shared_eyebrows(parts, color=QColor("#475569"))
    mouth_vars = _draw_shared_mouth(parts, mouth_y=122.0)
    cheek_vars = _draw_shared_cheeks(parts)

    _draw_santa_hat(char_dir / "seasonal" / "christmas" / "santa_hat.png", center_x=128.0, brim_y=72.0, scale=0.95)

    manifest_dict = {
        "schema_version": 2,
        "character_id": "snowman",
        "display_name": "Snowball",
        "description": "Phase 04 prototype 2.5D cheerful snowman companion (placeholder procedural art).",
        "tagline": "Cheerful winter snowman prototype validating the 2.5D rig.",
        "author": "Desktop Buddy (Phase 04 Prototype Art)",
        "art_style": "hybrid_2_5d_chibi_prototype",
        "asset_version": "0.1.0",
        "canvas_width": CANVAS,
        "canvas_height": CANVAS,
        "default_scale": 1.0,
        "default_animation": "idle",
        "preview": "preview.png",
        "character_category": "original",
        "identity": {
            "universe": "desktop_buddy_original",
            "species_or_form": "christmas_snowman",
            "visual_traits": ["snow_body", "carrot_nose", "red_scarf", "twig_arms"],
        },
        "personality": {
            "base_profile_id": "best_friend",
            "fallback_python_profile_id": "default_buddy",
        },
        "rig": {
            "render_mode": "layered_2_5d",
            "logical_width": CANVAS,
            "logical_height": CANVAS,
            "anchor_ground": [128, 232],
            "parts": {
                "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
                "back_accessories": {"image": "parts/back_scarf.png", "z": 28, "parent": "body", "pivot": [120, 152], "slot": "back_accessories", "swing_lag": 0.3},
                "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 184], "slot": "body"},
                "arm_left": {"image": "parts/arm_left.png", "z": 60, "parent": "body", "pivot": [92, 166], "slot": "arm_left"},
                "arm_right": {"image": "parts/arm_right.png", "z": 60, "parent": "body", "pivot": [164, 166], "slot": "arm_right"},
                "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 138], "slot": "head"},
                "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 113], "slot": "cheeks"},
                "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 102], "slot": "eyes"},
                "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 89], "slot": "eyebrows"},
                "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 122], "slot": "mouth"},
                "earmuffs": {"image": "parts/earmuffs.png", "z": 105, "parent": "head", "pivot": [128, 82], "slot": "head_decoration"},
            },
        },
        "animation_profile": {
            "preset": "bouncy_chibi",
            "blink_interval_ms": [2600, 4400],
            "blink_duration_ms": 140,
            "breath_period_ms": 2100,
            "idle_amplitude": 1.15,
            "bounce_scale": 1.2,
            "idle_continuous": False,
        },
        "seasonal_appearance": {
            "christmas": {
                "display_label": "Santa Hat",
                "particle_preset": "gentle_snow",
                "attachments": {
                    "santa_hat": {
                        "image": "seasonal/christmas/santa_hat.png",
                        "parent": "head",
                        "z": 120,
                        "pivot": [128, 72],
                        "offset": [2.0, -4.0],
                        "rotation": -6.0,
                        "scale": 1.0,
                        "swing_lag": 0.35,
                        "replaces_slots": ["head_decoration"],
                    }
                },
            }
        },
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": {
            st: {
                "frames": ["preview.png"],
                "frame_duration_ms": 220,
                "loop": st not in {"happy", "excited"},
                "priority": 20 if st in {"happy", "excited"} else 0,
                "next_state": "idle" if st in {"happy", "excited"} else None,
            }
            for st in MANDATORY_CHARACTER_STATES
        },
    }

    (char_dir / "character.json").write_text(json.dumps(manifest_dict, indent=2), encoding="utf-8")
    # Write a valid preview placeholder first so load_character_manifest verifies preview.png exists, then render crisp composite preview!
    pre_img, pre_p = _new_layer()
    _save_layer(pre_img, pre_p, char_dir / "preview.png")

    manifest = load_character_manifest(char_dir / "character.json", verify_files_exist=True, is_builtin=False)
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(manifest)
    assert bundle is not None
    player = RigAnimationPlayer(bundle.rig)
    player.play_state("idle", force=True)
    if player.current_pose is not None:
        preview_pm = RigRenderer.render_to_pixmap(bundle, player.current_pose)
        preview_pm.save(str(char_dir / "preview.png"), "PNG")
    loader.clear_cache()
    player.cleanup()
    return char_dir


def build_shinobu_prototype(root: Path) -> Path:
    char_dir = root / "shinobu"
    parts = char_dir / "parts"
    outline = QPen(QColor("#2E2344"), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    _draw_shadow(parts / "shadow.png", rx=44.0, ry=11.0)

    # Back butterfly haori cape behind body
    img, p = _new_layer()
    p.setPen(outline)
    haori_grad = QLinearGradient(88, 145, 168, 215)
    haori_grad.setColorAt(0.0, QColor("#F8FAFC"))
    haori_grad.setColorAt(0.65, QColor("#E2E8F0"))
    haori_grad.setColorAt(1.0, QColor("#A7F3D0"))
    p.setBrush(haori_grad)
    cape = QPainterPath()
    cape.moveTo(108, 142)
    cape.lineTo(148, 142)
    cape.lineTo(172, 206)
    cape.cubicTo(152, 212, 104, 212, 84, 206)
    cape.closeSubpath()
    p.drawPath(cape)
    _save_layer(img, p, parts / "back_haori.png")

    # Dark purple-tipped swept back hair
    img, p = _new_layer()
    p.setPen(outline)
    hair_grad = QLinearGradient(128, 72, 128, 142)
    hair_grad.setColorAt(0.0, QColor("#1E1B3A"))
    hair_grad.setColorAt(1.0, QColor("#6D28D9"))
    p.setBrush(hair_grad)
    bh = QPainterPath()
    bh.moveTo(92, 92)
    bh.cubicTo(78, 118, 86, 138, 100, 142)
    bh.lineTo(156, 142)
    bh.cubicTo(170, 138, 178, 118, 164, 92)
    bh.closeSubpath()
    p.drawPath(bh)
    _save_layer(img, p, parts / "back_hair.png")

    # Chibi legs / sandals
    for side, fname in ((-1, "leg_left.png"), (1, "leg_right.png")):
        img, p = _new_layer()
        lx = 128.0 + side * 14.0
        p.setPen(outline)
        p.setBrush(QColor("#F8FAFC"))
        p.drawRoundedRect(QRectF(lx - 7, 204, 14, 22), 5, 5)
        p.setBrush(QColor("#7C3AED"))
        p.drawRoundedRect(QRectF(lx - 8, 222, 16, 8), 4, 4)
        _save_layer(img, p, parts / fname)

    # Slayer uniform + butterfly-gradient tunic torso
    img, p = _new_layer()
    p.setPen(outline)
    p.setBrush(QColor("#231B32"))
    p.drawRoundedRect(QRectF(104, 140, 48, 66), 14, 14)
    # White collar + belt accent
    p.setBrush(QColor("#F8FAFC"))
    p.drawRoundedRect(QRectF(104, 172, 48, 7), 3, 3)
    p.setBrush(QColor("#C4B5FD"))
    p.drawPolygon(QPolygonF([QPointF(121, 140), QPointF(135, 140), QPointF(128, 154)]))
    _save_layer(img, p, parts / "body.png")

    # Butterfly sleeves arms
    for side, fname in ((-1, "arm_left.png"), (1, "arm_right.png")):
        img, p = _new_layer()
        p.setPen(outline)
        sl_grad = QLinearGradient(128 + side * 24, 146, 128 + side * 52, 192)
        sl_grad.setColorAt(0.0, QColor("#FFFFFF"))
        sl_grad.setColorAt(0.7, QColor("#DDD6FE"))
        sl_grad.setColorAt(1.0, QColor("#EC4899"))
        p.setBrush(sl_grad)
        sx = 128.0 + side * 24.0
        ex = 128.0 + side * 46.0
        sleeve = QPolygonF([
            QPointF(sx, 146),
            QPointF(ex, 166),
            QPointF(ex - side * 8, 190),
            QPointF(sx - side * 2, 174),
        ])
        p.drawPolygon(sleeve)
        p.setBrush(QColor("#FFEAD5"))
        p.drawEllipse(QPointF(ex - side * 4, 188), 6.0, 6.0)
        _save_layer(img, p, parts / fname)

    # Delicate anime chibi head
    img, p = _new_layer()
    p.setPen(outline)
    p.setBrush(QColor("#FFF1E6"))
    p.drawEllipse(QPointF(128.0, 105.0), 38.0, 36.0)
    _save_layer(img, p, parts / "head.png")

    # Front bangs + purple hair crown
    img, p = _new_layer()
    p.setPen(outline)
    bangs_grad = QLinearGradient(128, 60, 128, 106)
    bangs_grad.setColorAt(0.0, QColor("#1E1B3A"))
    bangs_grad.setColorAt(1.0, QColor("#7C3AED"))
    p.setBrush(bangs_grad)
    crown = QPainterPath()
    crown.moveTo(88, 102)
    crown.cubicTo(88, 55, 168, 55, 168, 102)
    crown.cubicTo(154, 82, 138, 86, 128, 96)
    crown.cubicTo(118, 86, 102, 82, 88, 102)
    crown.closeSubpath()
    p.drawPath(crown)
    _save_layer(img, p, parts / "hair_front.png")

    # Signature Butterfly Kanzashi ornament
    img, p = _new_layer()
    p.setPen(outline)
    p.setBrush(QColor("#C084FC"))
    p.drawEllipse(QPointF(152.0, 74.0), 10.0, 7.0)
    p.drawEllipse(QPointF(165.0, 82.0), 8.5, 6.5)
    p.setBrush(QColor("#67E8F9"))
    p.drawEllipse(QPointF(157.0, 78.0), 4.0, 4.0)
    _save_layer(img, p, parts / "kanzashi.png")

    eye_vars = _draw_shared_eyes(parts, eye_color=QColor("#7C3AED"), style="anime")
    brow_vars = _draw_shared_eyebrows(parts, color=QColor("#312E81"))
    mouth_vars = _draw_shared_mouth(parts, mouth_y=121.0)
    cheek_vars = _draw_shared_cheeks(parts)

    _draw_santa_hat(char_dir / "seasonal" / "christmas" / "santa_hat.png", center_x=124.0, brim_y=68.0, scale=0.88)

    manifest_dict = {
        "schema_version": 2,
        "character_id": "shinobu",
        "display_name": "Shinobu",
        "description": "Phase 04 prototype 2.5D composed butterfly-ornament chibi companion (placeholder procedural art).",
        "tagline": "Poised, gentle 2.5D anime prototype validating the rig & metadata pipeline.",
        "author": "Desktop Buddy (Phase 04 Prototype Art)",
        "art_style": "hybrid_2_5d_chibi_prototype",
        "asset_version": "0.1.0",
        "canvas_width": CANVAS,
        "canvas_height": CANVAS,
        "default_scale": 1.0,
        "default_animation": "idle",
        "preview": "preview.png",
        "character_category": "anime",
        "identity": {
            "universe": "demon_slayer",
            "species_or_form": "butterfly_swordswoman_chibi",
            "visual_traits": ["violet_eyes", "butterfly_kanzashi", "butterfly_haori"],
        },
        "personality": {
            "base_profile_id": "calm_companion",
            "fallback_python_profile_id": "default_buddy",
        },
        "rig": {
            "render_mode": "layered_2_5d",
            "logical_width": CANVAS,
            "logical_height": CANVAS,
            "anchor_ground": [128, 232],
            "parts": {
                "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
                "back_accessories": {"image": "parts/back_haori.png", "z": 24, "parent": "body", "pivot": [128, 166], "slot": "back_accessories", "swing_lag": 0.25},
                "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 114], "slot": "back_hair"},
                "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [114, 212], "slot": "leg_left"},
                "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [142, 212], "slot": "leg_right"},
                "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 176], "slot": "body"},
                "arm_left": {"image": "parts/arm_left.png", "z": 60, "parent": "body", "pivot": [104, 148], "slot": "arm_left"},
                "arm_right": {"image": "parts/arm_right.png", "z": 60, "parent": "body", "pivot": [152, 148], "slot": "arm_right"},
                "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 134], "slot": "head"},
                "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 113], "slot": "cheeks"},
                "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 104], "slot": "eyes"},
                "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 89], "slot": "eyebrows"},
                "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 121], "slot": "mouth"},
                "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 84], "slot": "hair_front"},
                "kanzashi": {"image": "parts/kanzashi.png", "z": 108, "parent": "head", "pivot": [156, 78], "slot": "head_decoration"},
            },
        },
        "animation_profile": {
            "preset": "composed_grace",
            "blink_interval_ms": [3200, 5600],
            "blink_duration_ms": 130,
            "breath_period_ms": 2800,
            "idle_amplitude": 0.72,
            "bounce_scale": 0.65,
            "idle_continuous": False,
        },
        "seasonal_appearance": {
            "christmas": {
                "display_label": "Santa Hat",
                "particle_preset": "gentle_snow",
                "attachments": {
                    "santa_hat": {
                        "image": "seasonal/christmas/santa_hat.png",
                        "parent": "head",
                        "z": 120,
                        "pivot": [124, 68],
                        "offset": [-6.0, 5.0],
                        "rotation": -10.0,
                        "scale": 0.94,
                        "swing_lag": 0.22,
                    }
                },
            }
        },
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": {
            st: {
                "frames": ["preview.png"],
                "frame_duration_ms": 240,
                "loop": st not in {"happy", "excited"},
                "priority": 20 if st in {"happy", "excited"} else 0,
                "next_state": "idle" if st in {"happy", "excited"} else None,
            }
            for st in MANDATORY_CHARACTER_STATES
        },
    }

    (char_dir / "character.json").write_text(json.dumps(manifest_dict, indent=2), encoding="utf-8")
    pre_img, pre_p = _new_layer()
    _save_layer(pre_img, pre_p, char_dir / "preview.png")

    manifest = load_character_manifest(char_dir / "character.json", verify_files_exist=True, is_builtin=False)
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(manifest)
    assert bundle is not None
    player = RigAnimationPlayer(bundle.rig)
    player.play_state("idle", force=True)
    if player.current_pose is not None:
        preview_pm = RigRenderer.render_to_pixmap(bundle, player.current_pose)
        preview_pm.save(str(char_dir / "preview.png"), "PNG")
    loader.clear_cache()
    player.cleanup()
    return char_dir


def main() -> None:
    _ensure_qt()
    out_root = REPO_ROOT / "assets" / "prototypes"
    snow_dir = build_snowman_prototype(out_root)
    shi_dir = build_shinobu_prototype(out_root)
    print(f"Generated Phase 04 prototype packs:\n - {snow_dir}\n - {shi_dir}")


if __name__ == "__main__":
    main()
