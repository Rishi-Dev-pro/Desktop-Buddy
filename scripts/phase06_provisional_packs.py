"""Provisional layered 2.5D rig builders for the 6 characters blocked by image-generator quota.

All 6 characters use accurate silhouettes, palettes, parent-child joints, calibrated
facial expression suites, and dedicated Christmas accessories while remaining explicitly
marked ``hybrid_2_5d_chibi_placeholder`` until image-generation quota resets.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainterPath,
    QPen,
    QPolygonF,
)

from desktop_buddy.characters.catalog import get_expansion_character_spec
from scripts.phase06_core import (
    CANVAS,
    SUPERSAMPLE,
    assemble_manifest_and_preview,
    draw_expression_suite,
    draw_festive_bow,
    draw_holly_clasp,
    draw_santa_hat_overlay,
    draw_shadow_layer,
    draw_starlight_wreath,
    new_canvas,
    save_logical_png,
)

_PLACEHOLDER_AUTHOR = "Desktop Buddy (Phase 06 Provisional Placeholder)"
_PLACEHOLDER_STYLE = "hybrid_2_5d_chibi_placeholder"


def _pen(hex_color: str, width: float = 2.6, *, square: bool = False) -> QPen:
    return QPen(
        QColor(hex_color),
        width * SUPERSAMPLE,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.SquareCap if square else Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.MiterJoin if square else Qt.PenJoinStyle.RoundJoin,
    )


def build_minecraft_steve(out_root: Path) -> Path:
    spec = get_expansion_character_spec("minecraft_steve")
    assert spec is not None
    char_dir = out_root / "minecraft_steve"
    parts = char_dir / "parts"
    s = SUPERSAMPLE
    outline = _pen("#1E293B", 2.4, square=True)
    draw_shadow_layer(parts / "shadow.png", rx=44.0, ry=10.0, anchor_y=232.0)

    # Blocky boots & indigo trousers
    for side, fname in ((-1, "leg_left.png"), (1, "leg_right.png")):
        img, p = new_canvas(CANVAS * s)
        lx = (128.0 + side * 12.0) * s
        p.setPen(outline)
        p.setBrush(QColor("#4338CA"))
        p.drawRect(QRectF(lx - 10 * s, 186 * s, 20 * s, 32 * s))
        p.setBrush(QColor("#64748B"))
        p.drawRect(QRectF(lx - 10.5 * s, 216 * s, 21 * s, 14 * s))
        p.end()
        save_logical_png(img, parts / fname)

    # Cyan voxel V-neck torso
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    tg = QLinearGradient(104 * s, 134 * s, 152 * s, 194 * s)
    tg.setColorAt(0.0, QColor("#06B6D4"))
    tg.setColorAt(1.0, QColor("#0284C7"))
    p.setBrush(tg)
    p.drawRect(QRectF(104 * s, 134 * s, 48 * s, 60 * s))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#E0F2FE"))
    p.drawPolygon(QPolygonF([QPointF(120 * s, 135 * s), QPointF(136 * s, 135 * s), QPointF(128 * s, 146 * s)]))
    p.end()
    save_logical_png(img, parts / "body.png")

    # Blocky arms angled slightly outward
    for side, fname in ((-1, "arm_left.png"), (1, "arm_right.png")):
        img, p = new_canvas(CANVAS * s)
        ax = (128.0 + side * 34.0) * s
        p.setPen(outline)
        p.setBrush(QColor("#0EA5E9"))
        p.drawRect(QRectF(ax - 9 * s, 134 * s, 18 * s, 24 * s))
        p.setBrush(QColor("#D99B78"))
        p.drawRect(QRectF(ax - 8.5 * s, 158 * s, 17 * s, 32 * s))
        p.end()
        save_logical_png(img, parts / fname)

    # Square voxel head + short brown goatee + nose block
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    hg = QLinearGradient(90 * s, 66 * s, 166 * s, 138 * s)
    hg.setColorAt(0.0, QColor("#E5A982"))
    hg.setColorAt(1.0, QColor("#C68660"))
    p.setBrush(hg)
    p.drawRect(QRectF(90 * s, 68 * s, 76 * s, 68 * s))
    # Nose brick + pixel goatee frame
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#A16245"))
    p.drawRect(QRectF(123 * s, 108 * s, 10 * s, 7 * s))
    p.setBrush(QColor("#5C3A21"))
    p.drawRect(QRectF(116 * s, 121 * s, 24 * s, 9 * s))
    p.drawRect(QRectF(116 * s, 115 * s, 5 * s, 8 * s))
    p.drawRect(QRectF(135 * s, 115 * s, 5 * s, 8 * s))
    p.end()
    save_logical_png(img, parts / "head.png")

    # Stepped voxel brown hair
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    p.setBrush(QColor("#4A2E1B"))
    hair = QPainterPath()
    hair.addRect(QRectF(88 * s, 64 * s, 80 * s, 21 * s))
    hair.addRect(QRectF(88 * s, 84 * s, 10 * s, 14 * s))
    hair.addRect(QRectF(158 * s, 84 * s, 10 * s, 14 * s))
    p.drawPath(hair)
    p.end()
    save_logical_png(img, parts / "hair_front.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="voxel",
        iris_top=QColor("#4F46E5"),
        iris_bottom=QColor("#38BDF8"),
        ink_color=QColor("#1E293B"),
        brow_color=QColor("#3F2515"),
        eye_dx=17.0,
        eye_y=99.0,
        eye_rx=7.5,
        eye_ry=8.0,
        brow_y=88.5,
        mouth_y=120.0,
        cheek_dx=24.0,
        cheek_y=111.0,
    )
    draw_santa_hat_overlay(
        char_dir / "seasonal" / "christmas" / "voxel_santa_hat.png",
        cx=128.0,
        brim_y=66.0,
        scale=1.02,
        rot_deg=0.0,
        ink_hex="#1E293B",
        vox_mode=True,
    )
    parts_meta = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [116, 192], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [140, 192], "slot": "leg_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 166], "slot": "body"},
        "arm_left": {"image": "parts/arm_left.png", "z": 58, "parent": "body", "pivot": [95, 138], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 58, "parent": "body", "pivot": [161, 138], "slot": "arm_right"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 134], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 111], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 99], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 89], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 120], "slot": "mouth"},
        "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 76], "slot": "hair_front"},
    }
    seasonal_attachments = {
        "santa_hat": {
            "image": "seasonal/christmas/voxel_santa_hat.png",
            "parent": "head",
            "z": 120,
            "pivot": [128, 66],
            "offset": [0.0, -2.0],
            "rotation": 0.0,
            "scale": 1.0,
            "swing_lag": 0.10,
        }
    }
    anim_profile = {
        "preset": "default_gentle",
        "blink_interval_ms": [3000, 5200],
        "blink_duration_ms": 130,
        "breath_period_ms": 2300,
        "idle_amplitude": 0.92,
        "bounce_scale": 1.02,
        "idle_continuous": False,
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id="minecraft_steve",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["voxel_cube_head", "cyan_tunic", "brown_goatee"]},
        parts_meta=parts_meta,
        animation_profile=anim_profile,
        seasonal_attachments=seasonal_attachments,
        description=spec.description,
        tagline=spec.tagline,
        author=_PLACEHOLDER_AUTHOR,
        art_style=_PLACEHOLDER_STYLE,
    )


def _draw_anime_placeholder_base(
    parts: Path,
    *,
    skin_hex: str,
    skin_shadow: str,
    outline_hex: str,
    tunic_top: str,
    tunic_bot: str,
    shoe_hex: str,
    sock_hex: str = "#F8FAFC",
    skirt: bool = True,
) -> None:
    s = SUPERSAMPLE
    outline = _pen(outline_hex, 2.5)
    for side, fname in ((-1, "leg_left.png"), (1, "leg_right.png")):
        img, p = new_canvas(CANVAS * s)
        lx = (128.0 + side * 12.0) * s
        p.setPen(outline)
        p.setBrush(QColor(skin_hex))
        p.drawRoundedRect(QRectF(lx - 6.5 * s, 184 * s, 13 * s, 24 * s), 5 * s, 5 * s)
        p.setBrush(QColor(sock_hex))
        p.drawRoundedRect(QRectF(lx - 6.5 * s, 200 * s, 13 * s, 24 * s), 5 * s, 5 * s)
        p.setBrush(QColor(shoe_hex))
        p.drawRoundedRect(QRectF(lx - 7.5 * s, 222 * s, 15 * s, 9 * s), 4.5 * s, 4.5 * s)
        p.end()
        save_logical_png(img, parts / fname)

    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    tg = QLinearGradient(128 * s, 136 * s, 128 * s, 194 * s)
    tg.setColorAt(0.0, QColor(tunic_top))
    tg.setColorAt(1.0, QColor(tunic_bot))
    p.setBrush(tg)
    if skirt:
        p.drawRoundedRect(QRectF(108 * s, 136 * s, 40 * s, 34 * s), 10 * s, 10 * s)
        skirt_poly = QPolygonF([
            QPointF(108 * s, 166 * s),
            QPointF(148 * s, 166 * s),
            QPointF(160 * s, 196 * s),
            QPointF(96 * s, 196 * s),
        ])
        p.drawPolygon(skirt_poly)
    else:
        p.drawRoundedRect(QRectF(108 * s, 136 * s, 40 * s, 54 * s), 10 * s, 10 * s)
    p.setBrush(QColor("#F8FAFC"))
    p.drawRoundedRect(QRectF(108 * s, 164 * s, 40 * s, 6 * s), 3 * s, 3 * s)
    p.end()
    save_logical_png(img, parts / "body.png")

    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    hg = QLinearGradient(96 * s, 64 * s, 160 * s, 136 * s)
    hg.setColorAt(0.0, QColor(skin_hex))
    hg.setColorAt(1.0, QColor(skin_shadow))
    p.setBrush(hg)
    p.drawRoundedRect(QRectF(122 * s, 124 * s, 12 * s, 16 * s), 4 * s, 4 * s)
    p.drawEllipse(QPointF(94 * s, 106 * s), 6 * s, 8 * s)
    p.drawEllipse(QPointF(162 * s, 106 * s), 6 * s, 8 * s)
    p.drawEllipse(QPointF(128 * s, 100 * s), 35 * s, 33 * s)
    p.end()
    save_logical_png(img, parts / "head.png")


def build_obanai(out_root: Path) -> Path:
    spec = get_expansion_character_spec("obanai")
    assert spec is not None
    char_dir = out_root / "obanai"
    parts = char_dir / "parts"
    s = SUPERSAMPLE
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5)
    _draw_anime_placeholder_base(
        parts,
        skin_hex="#FFF1E6",
        skin_shadow="#F3D6C1",
        outline_hex="#1E1B2E",
        tunic_top="#18181B",
        tunic_bot="#27272A",
        shoe_hex="#3F3F46",
        skirt=False,
    )
    # Add lower-face bandages neatly onto Obanai head + subtle white coiled snake
    head = (parts / "head.png")
    img, p = new_canvas(CANVAS * s)
    from PySide6.QtGui import QImage
    base_h = QImage(str(head)).scaled(CANVAS * s, CANVAS * s)
    p.drawImage(0, 0, base_h)
    p.setPen(_pen("#334155", 1.8))
    p.setBrush(QColor("#F8FAFC"))
    bandage = QPainterPath()
    bandage.moveTo(96 * s, 108 * s)
    bandage.cubicTo(116 * s, 114 * s, 140 * s, 114 * s, 160 * s, 108 * s)
    bandage.cubicTo(156 * s, 134 * s, 100 * s, 134 * s, 96 * s, 108 * s)
    bandage.closeSubpath()
    p.drawPath(bandage)
    p.end()
    save_logical_png(img, head)

    outline = _pen("#18181B", 2.4)
    # Back hair + small cute white coiled snake shoulder companion
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    p.setBrush(QColor("#18181B"))
    p.drawRoundedRect(QRectF(90 * s, 72 * s, 76 * s, 64 * s), 22 * s, 22 * s)
    p.end()
    save_logical_png(img, parts / "back_hair.png")

    img, p = new_canvas(CANVAS * s)
    p.setPen(_pen("#475569", 2.0))
    p.setBrush(QColor("#F8FAFC"))
    p.drawEllipse(QPointF(108 * s, 140 * s), 12 * s, 8 * s)
    p.drawEllipse(QPointF(102 * s, 134 * s), 7 * s, 6 * s)
    p.end()
    save_logical_png(img, parts / "back_snake.png")

    # Striped black & white haori sleeves
    for side, fname in ((-1, "arm_left.png"), (1, "arm_right.png")):
        img, p = new_canvas(CANVAS * s)
        sx = (128 + side * 22) * s
        ex = (128 + side * 46) * s
        p.setPen(outline)
        p.setBrush(QColor("#18181B" if side == -1 else "#F8FAFC"))
        p.drawPolygon(QPolygonF([QPointF(sx, 140 * s), QPointF(ex, 166 * s), QPointF(ex - side * 12 * s, 188 * s), QPointF(sx - side * 2 * s, 174 * s)]))
        p.setBrush(QColor("#FFF1E6"))
        p.drawEllipse(QPointF(ex - side * 5 * s, 184 * s), 5.5 * s, 5.5 * s)
        p.end()
        save_logical_png(img, parts / fname)

    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    p.setBrush(QColor("#18181B"))
    bangs = QPainterPath()
    bangs.moveTo(90 * s, 100 * s)
    bangs.cubicTo(90 * s, 56 * s, 166 * s, 56 * s, 166 * s, 100 * s)
    bangs.lineTo(148 * s, 82 * s)
    bangs.lineTo(132 * s, 96 * s)
    bangs.lineTo(116 * s, 82 * s)
    bangs.closeSubpath()
    p.drawPath(bangs)
    p.end()
    save_logical_png(img, parts / "hair_front.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=QColor("#FACC15"),
        iris_bottom=QColor("#FEF08A"),
        iris_top_right=QColor("#06B6D4"),
        iris_bottom_right=QColor("#A5F3FC"),
        ink_color=QColor("#18181B"),
        brow_color=QColor("#18181B"),
        eye_dx=13.5,
        eye_y=99.0,
        eye_rx=6.4,
        eye_ry=7.0,
        brow_y=88.0,
        mouth_y=116.0,
        cheek_dx=18.0,
        cheek_y=106.5,
        mouth_style="bandaged",
    )
    draw_santa_hat_overlay(
        char_dir / "seasonal" / "christmas" / "winter_cap.png",
        cx=125.0,
        brim_y=67.0,
        scale=0.84,
        rot_deg=-5.0,
        primary_red="#991B1B",
        shadow_red="#7F1D1D",
    )
    return assemble_manifest_and_preview(
        char_dir,
        char_id="obanai",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["heterochromia_eyes", "face_bandages", "white_snake", "striped_haori"]},
        parts_meta={
            "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
            "back_accessories": {"image": "parts/back_snake.png", "z": 24, "parent": "body", "pivot": [108, 140], "slot": "back_accessories", "swing_lag": 0.2},
            "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 108], "slot": "back_hair"},
            "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [116, 194], "slot": "leg_left"},
            "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [140, 194], "slot": "leg_right"},
            "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 168], "slot": "body"},
            "arm_left": {"image": "parts/arm_left.png", "z": 58, "parent": "body", "pivot": [106, 142], "slot": "arm_left"},
            "arm_right": {"image": "parts/arm_right.png", "z": 58, "parent": "body", "pivot": [150, 142], "slot": "arm_right"},
            "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 134], "slot": "head"},
            "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 107], "slot": "cheeks"},
            "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 99], "slot": "eyes"},
            "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 88], "slot": "eyebrows"},
            "mouth": {"variants": mouth_vars, "default_variant": "neutral", "z": 90, "parent": "head", "pivot": [128, 116], "slot": "mouth"},
            "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 80], "slot": "hair_front"},
        },
        animation_profile={"preset": "composed_grace", "blink_interval_ms": [3400, 5600], "blink_duration_ms": 130, "breath_period_ms": 2700, "idle_amplitude": 0.78, "bounce_scale": 0.72, "idle_continuous": False},
        seasonal_attachments={"winter_cap": {"image": "seasonal/christmas/winter_cap.png", "parent": "head", "z": 120, "pivot": [126, 70], "offset": [-2.0, 0.0], "rotation": -4.0, "scale": 1.0, "swing_lag": 0.14}},
        description=spec.description,
        tagline=spec.tagline,
        author=_PLACEHOLDER_AUTHOR,
        art_style=_PLACEHOLDER_STYLE,
    )


def _build_themed_christmas_girl(
    out_root: Path,
    *,
    char_id: str,
    skin_hex: str,
    skin_shadow: str,
    outline_hex: str,
    hair_top: str,
    hair_bot: str,
    tunic_top: str,
    tunic_bot: str,
    shoe_hex: str,
    iris_top: str,
    iris_bot: str,
    back_acc_kind: str,  # "icing_tail" | "fairy_wings" | "angel_wings" | "reindeer_tail"
    head_dec_kind: str,  # "buns" | "candy_bow" | "halo" | "antlers"
    seasonal_filename: str,
    seasonal_id: str,
    seasonal_drawer: str,
    anim_preset: str,
    visual_traits: list[str],
) -> Path:
    spec = get_expansion_character_spec(char_id)
    assert spec is not None
    char_dir = out_root / char_id
    parts = char_dir / "parts"
    s = SUPERSAMPLE
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5)
    _draw_anime_placeholder_base(
        parts,
        skin_hex=skin_hex,
        skin_shadow=skin_shadow,
        outline_hex=outline_hex,
        tunic_top=tunic_top,
        tunic_bot=tunic_bot,
        shoe_hex=shoe_hex,
        skirt=True,
    )
    outline = _pen(outline_hex, 2.4)

    # Back hair
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    hg = QLinearGradient(128 * s, 64 * s, 128 * s, 148 * s)
    hg.setColorAt(0.0, QColor(hair_top))
    hg.setColorAt(1.0, QColor(hair_bot))
    p.setBrush(hg)
    p.drawRoundedRect(QRectF(88 * s, 70 * s, 80 * s, 74 * s), 26 * s, 26 * s)
    p.end()
    save_logical_png(img, parts / "back_hair.png")

    # Back accessories (wings or festive cape/tail)
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    if back_acc_kind == "fairy_wings":
        p.setBrush(QColor(167, 243, 208, 195))
        for sx in (-1, 1):
            p.drawEllipse(QPointF((128 + sx * 36) * s, 148 * s), 22 * s, 14 * s)
            p.drawEllipse(QPointF((128 + sx * 28) * s, 166 * s), 16 * s, 10 * s)
    elif back_acc_kind == "angel_wings":
        p.setBrush(QColor(224, 242, 254, 235))
        for sx in (-1, 1):
            wing = QPainterPath()
            wing.moveTo(128 * s, 150 * s)
            wing.cubicTo((128 + sx * 52) * s, 120 * s, (128 + sx * 56) * s, 178 * s, (128 + sx * 16) * s, 176 * s)
            p.drawPath(wing)
    else:
        p.setBrush(QColor(tunic_bot))
        p.drawRoundedRect(QRectF(94 * s, 144 * s, 68 * s, 48 * s), 16 * s, 16 * s)
    p.end()
    save_logical_png(img, parts / "back_accessories.png")

    # Arms
    for side, fname in ((-1, "arm_left.png"), (1, "arm_right.png")):
        img, p = new_canvas(CANVAS * s)
        sx = (128 + side * 20) * s
        ex = (128 + side * 44) * s
        p.setPen(outline)
        p.setBrush(QColor(tunic_top))
        p.drawPolygon(QPolygonF([QPointF(sx, 140 * s), QPointF(ex, 166 * s), QPointF(ex - side * 8 * s, 180 * s), QPointF(sx - side * 2 * s, 160 * s)]))
        p.setBrush(QColor(skin_hex))
        p.drawEllipse(QPointF(ex - side * 4 * s, 178 * s), 5.5 * s, 5.5 * s)
        p.end()
        save_logical_png(img, parts / fname)

    # Front hair bangs
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    p.setBrush(hg)
    bangs = QPainterPath()
    bangs.moveTo(90 * s, 100 * s)
    bangs.cubicTo(90 * s, 54 * s, 166 * s, 54 * s, 166 * s, 100 * s)
    bangs.cubicTo(150 * s, 80 * s, 138 * s, 84 * s, 128 * s, 92 * s)
    bangs.cubicTo(118 * s, 84 * s, 106 * s, 80 * s, 90 * s, 100 * s)
    bangs.closeSubpath()
    p.drawPath(bangs)
    p.end()
    save_logical_png(img, parts / "hair_front.png")

    # Head decoration (buns, halo, antlers, etc.)
    img, p = new_canvas(CANVAS * s)
    p.setPen(outline)
    if head_dec_kind == "buns":
        p.setBrush(QColor(hair_top))
        p.drawEllipse(QPointF(92 * s, 68 * s), 13 * s, 13 * s)
        p.drawEllipse(QPointF(164 * s, 68 * s), 13 * s, 13 * s)
        p.setPen(_pen("#FFFBEB", 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(92 * s, 68 * s), 10 * s, 10 * s)
        p.drawEllipse(QPointF(164 * s, 68 * s), 10 * s, 10 * s)
    elif head_dec_kind == "halo":
        p.setPen(_pen("#D97706", 2.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(128 * s, 54 * s), 20 * s, 6 * s)
    elif head_dec_kind == "antlers":
        p.setPen(_pen("#78350F", 4.0))
        for sx in (-1, 1):
            ax = (128 + sx * 18) * s
            p.drawLine(QPointF(ax, 70 * s), QPointF(ax + sx * 12 * s, 44 * s))
            p.drawLine(QPointF(ax + sx * 6 * s, 58 * s), QPointF(ax + sx * 18 * s, 52 * s))
        p.setPen(outline)
        p.setBrush(QColor("#B45309"))
        p.drawEllipse(QPointF(92 * s, 74 * s), 10 * s, 6 * s)
        p.drawEllipse(QPointF(164 * s, 74 * s), 10 * s, 6 * s)
    else:
        p.setBrush(QColor("#F43F5E"))
        p.drawEllipse(QPointF(152 * s, 66 * s), 9 * s, 7 * s)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(152 * s, 66 * s), 4 * s, 4 * s)
    p.end()
    save_logical_png(img, parts / "head_decoration.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=QColor(iris_top),
        iris_bottom=QColor(iris_bot),
        ink_color=QColor(outline_hex),
        brow_color=QColor(outline_hex),
        eye_dx=13.5,
        eye_y=99.0,
        eye_rx=6.2,
        eye_ry=6.8,
        brow_y=88.5,
        mouth_y=114.5,
        cheek_dx=18.5,
        cheek_y=107.0,
    )

    xmas_path = char_dir / "seasonal" / "christmas" / seasonal_filename
    if seasonal_drawer == "santa_hat":
        draw_santa_hat_overlay(xmas_path, cx=128.0, brim_y=64.0, scale=0.88, rot_deg=6.0)
    elif seasonal_drawer == "candy_bow":
        draw_festive_bow(xmas_path, cx=146.0, cy=64.0, c1="#F43F5E", c2="#A7F3D0", accent="#FFFFFF", rot_deg=15.0)
    elif seasonal_drawer == "wreath":
        draw_starlight_wreath(xmas_path, cx=128.0, cy=58.0)
    else:
        draw_holly_clasp(xmas_path, cx=112.0, cy=62.0, scale=1.15)

    return assemble_manifest_and_preview(
        char_dir,
        char_id=char_id,
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": visual_traits},
        parts_meta={
            "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
            "back_accessories": {"image": "parts/back_accessories.png", "z": 24, "parent": "body", "pivot": [128, 162], "slot": "back_accessories", "swing_lag": 0.28},
            "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 108], "slot": "back_hair"},
            "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [116, 194], "slot": "leg_left"},
            "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [140, 194], "slot": "leg_right"},
            "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 168], "slot": "body"},
            "arm_left": {"image": "parts/arm_left.png", "z": 58, "parent": "body", "pivot": [108, 142], "slot": "arm_left"},
            "arm_right": {"image": "parts/arm_right.png", "z": 58, "parent": "body", "pivot": [148, 142], "slot": "arm_right"},
            "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 134], "slot": "head"},
            "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 107], "slot": "cheeks"},
            "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 99], "slot": "eyes"},
            "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 88], "slot": "eyebrows"},
            "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 115], "slot": "mouth"},
            "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 80], "slot": "hair_front"},
            "head_decoration": {"image": "parts/head_decoration.png", "z": 108, "parent": "head", "pivot": [128, 66], "slot": "head_decoration"},
        },
        animation_profile={"preset": anim_preset, "blink_interval_ms": [2800, 4800], "blink_duration_ms": 135, "breath_period_ms": 2300, "idle_amplitude": 1.0, "bounce_scale": 1.0, "idle_continuous": False},
        seasonal_attachments={
            seasonal_id: {
                "image": f"seasonal/christmas/{seasonal_filename}",
                "parent": "head",
                "z": 120,
                "pivot": [128, 64],
                "offset": [0.0, 0.0],
                "rotation": 0.0,
                "scale": 1.0,
                "swing_lag": 0.28,
            }
        },
        description=spec.description,
        tagline=spec.tagline,
        author=_PLACEHOLDER_AUTHOR,
        art_style=_PLACEHOLDER_STYLE,
    )


def build_ginger(out_root: Path) -> Path:
    return _build_themed_christmas_girl(
        out_root,
        char_id="ginger",
        skin_hex="#D97706",
        skin_shadow="#B45309",
        outline_hex="#451A03",
        hair_top="#92400E",
        hair_bot="#B45309",
        tunic_top="#B91C1C",
        tunic_bot="#DC2626",
        shoe_hex="#78350F",
        iris_top="#16A34A",
        iris_bot="#86EFAC",
        back_acc_kind="icing_tail",
        head_dec_kind="buns",
        seasonal_filename="icing_beanie.png",
        seasonal_id="icing_beanie",
        seasonal_drawer="santa_hat",
        anim_preset="bouncy_chibi",
        visual_traits=["gingerbread_skin", "royal_icing_trim", "gumdrop_buttons"],
    )


def build_peppermint(out_root: Path) -> Path:
    return _build_themed_christmas_girl(
        out_root,
        char_id="peppermint",
        skin_hex="#FFF1E6",
        skin_shadow="#F3D6C1",
        outline_hex="#4C0519",
        hair_top="#F43F5E",
        hair_bot="#FDA4AF",
        tunic_top="#E11D48",
        tunic_bot="#FFFFFF",
        shoe_hex="#BE123C",
        iris_top="#E11D48",
        iris_bot="#6EE7B7",
        back_acc_kind="fairy_wings",
        head_dec_kind="candy_bow",
        seasonal_filename="candy_fascinator.png",
        seasonal_id="candy_fascinator",
        seasonal_drawer="candy_bow",
        anim_preset="bouncy_chibi",
        visual_traits=["candy_fairy_wings", "peppermint_swirls", "ruby_eyes"],
    )


def build_lumi(out_root: Path) -> Path:
    return _build_themed_christmas_girl(
        out_root,
        char_id="lumi",
        skin_hex="#FFF5EE",
        skin_shadow="#F2DCD0",
        outline_hex="#334155",
        hair_top="#F8FAFC",
        hair_bot="#BAE6FD",
        tunic_top="#F8FAFC",
        tunic_bot="#E0F2FE",
        shoe_hex="#94A3B8",
        iris_top="#0284C7",
        iris_bot="#BAE6FD",
        back_acc_kind="angel_wings",
        head_dec_kind="halo",
        seasonal_filename="starlight_wreath.png",
        seasonal_id="starlight_wreath",
        seasonal_drawer="wreath",
        anim_preset="composed_grace",
        visual_traits=["winter_angel_wings", "golden_halo", "pearl_palette"],
    )


def build_holly(out_root: Path) -> Path:
    return _build_themed_christmas_girl(
        out_root,
        char_id="holly",
        skin_hex="#FCE8D5",
        skin_shadow="#E6C2A3",
        outline_hex="#451A03",
        hair_top="#78350F",
        hair_bot="#B45309",
        tunic_top="#DC2626",
        tunic_bot="#FEF3C7",
        shoe_hex="#78350F",
        iris_top="#D97706",
        iris_bot="#FDE68A",
        back_acc_kind="reindeer_tail",
        head_dec_kind="antlers",
        seasonal_filename="holly_bells.png",
        seasonal_id="holly_bells",
        seasonal_drawer="holly",
        anim_preset="bouncy_chibi",
        visual_traits=["reindeer_antlers", "reindeer_ears", "jingle_scarf"],
    )
