"""Build all 13 Phase 06 2.5D layered expansion character packs under assets/expansion/.

Includes:
- Modular 2x3 + edited production packs: snowman, shinobu
- Segmented & joint-reconstructed AI-illustrated packs: yuki, tanjiro, nezuko, mitsuri, giyu
- Explicit provisional layered placeholder packs (AI image-gen HTTP 429 blocked):
  minecraft_steve, obanai, ginger, peppermint, lumi, holly

Generates valid Schema v2 manifests, previews rendered via RigRenderer, individual
6-panel preview strips, and the full 13-character contact sheet.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
from PySide6.QtWidgets import QApplication

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.catalog import get_expansion_character_spec
from desktop_buddy.characters.manifest import load_character_manifest
from scripts.phase06_core import (
    assemble_manifest_and_preview,
    crop_component,
    draw_expression_suite,
    draw_festive_bow,
    draw_holly_clasp,
    draw_santa_hat_overlay,
    draw_shadow_layer,
    draw_winter_snowflake_pin,
    erase_polygon_region,
    extract_rgba_from_white_bg,
    inpaint_face_features,
    keep_polygon_region,
    paint_soft_ellipse_fill,
    place_mapped_layer,
    place_sprite_on_canvas,
    render_character_preview_strip,
    split_horizontal_masked,
    split_vertical_masked,
    tight_alpha_crop,
)
from scripts.phase06_modular_packs import (
    build_ginger_production,
    build_holly_production,
    build_lumi_production,
    build_minecraft_steve_production,
    build_obanai_production,
    build_peppermint_production,
)
from scripts.phase06_repairs import (
    build_mitsuri_repaired,
    build_nezuko_repaired,
    build_yuki_repaired,
)

ARTIFACT_ROOT = Path(
    r"C:\Users\USER\.gemini\antigravity\brain\8363bc89-0de2-4527-8bb3-fb0749c9f8b3"
)


def _ensure_qt() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _extract_snowman_earmuffs(concept_path: Path, blank_path: Path) -> QImage:
    """Extract only the sky-blue earmuffs + connecting top headband from Snowman concept image."""
    c_img = QImage(str(concept_path)).convertToFormat(QImage.Format.Format_RGBA8888)
    b_img = QImage(str(blank_path)).convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = c_img.width(), c_img.height()
    cb = memoryview(c_img.constBits())
    bb = memoryview(b_img.constBits())
    out = bytearray(w * h * 4)
    for y in range(min(h, 465)):
        row = y * w
        for x in range(w):
            if 342 <= x <= 682 and y >= 242:
                continue
            idx = row + x
            off = idx * 4
            cr, cg, cbv = cb[off], cb[off + 1], cb[off + 2]
            br, bgv, bbv = bb[off], bb[off + 1], bb[off + 2]
            diff = abs(cr - br) + abs(cg - bgv) + abs(cbv - bbv)
            is_blue = cbv - cr >= 22 and cbv >= 120
            is_band_edge = diff > 42 and (x < 336 or x > 688 or y < 236)
            if (is_blue or is_band_edge) and min(cr, cg, cbv) < 245:
                out[off] = cr
                out[off + 1] = cg
                out[off + 2] = cbv
                out[off + 3] = 255
    res = QImage(bytes(out), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    return crop_component(res, (0, 0, w, min(h, 465)), pad=0, isolate_largest=True)


# ============================================================================
# TIER 1A: MODULAR PROTOTYPES (Snowman & Shinobu)
# ============================================================================

def build_snowman(out_root: Path) -> Path:
    spec = get_expansion_character_spec("snowman")
    assert spec is not None
    char_dir = out_root / "snowman"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=52.0, ry=12.0, anchor_y=232.0)

    blank_path = ARTIFACT_ROOT / "chibi_snowman_modular_rig_santa_hat_1797852522689.jpg"
    concept_path = ARTIFACT_ROOT / "chibi_snowman_sprite_v2_1797852427624.jpg"
    rgba = extract_rgba_from_white_bg(blank_path, white_thresh=236, chroma_thresh=20)

    hat_crop = crop_component(rgba, (44, 64, 380, 320))
    main_crop = crop_component(rgba, (300, 212, 728, 884))
    arm_l_crop = crop_component(rgba, (124, 560, 296, 704))
    arm_r_crop = crop_component(rgba, (728, 560, 900, 704))

    mh = main_crop.height()
    head_raw, below_head = split_horizontal_masked(main_crop, int(mh * 0.365), overlap=18)
    head_completed = head_raw.copy()
    paint_soft_ellipse_fill(
        head_completed,
        QPointF(head_completed.width() * 0.50, int(mh * 0.36)),
        head_completed.width() * 0.30,
        24.0,
        QColor("#EDF2F7"),
    )
    head_tight = tight_alpha_crop(head_completed)
    body_crop = tight_alpha_crop(below_head)

    place_sprite_on_canvas(body_crop, anchor_logical_xy=(128.0, 232.0), target_height_logical=110.0, sprite_anchor_uv=(0.48, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(head_tight, anchor_logical_xy=(128.0, 141.0), target_height_logical=74.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "head.png")
    place_sprite_on_canvas(arm_l_crop, anchor_logical_xy=(89.0, 168.0), target_width_logical=36.0, sprite_anchor_uv=(0.96, 0.14), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_crop, anchor_logical_xy=(167.0, 168.0), target_width_logical=36.0, sprite_anchor_uv=(0.04, 0.14), out_path=parts / "arm_right.png")

    earmuffs_crop = _extract_snowman_earmuffs(concept_path, blank_path)
    place_sprite_on_canvas(earmuffs_crop, anchor_logical_xy=(128.0, 96.0), target_width_logical=90.0, sprite_anchor_uv=(0.50, 0.56), out_path=parts / "earmuffs.png")
    place_sprite_on_canvas(hat_crop, anchor_logical_xy=(128.0, 90.0), target_width_logical=88.0, sprite_anchor_uv=(0.56, 0.84), out_path=char_dir / "seasonal" / "christmas" / "santa_hat.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="coal",
        iris_top=QColor("#334155"),
        iris_bottom=QColor("#0F172A"),
        ink_color=QColor("#243044"),
        brow_color=QColor("#334155"),
        eye_dx=16.5,
        eye_y=94.0,
        eye_rx=5.5,
        eye_ry=5.8,
        brow_y=84.0,
        mouth_y=119.5,
        cheek_dx=22.0,
        cheek_y=106.5,
    )
    return assemble_manifest_and_preview(
        char_dir,
        char_id="snowman",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["snow_body", "carrot_nose", "red_scarf", "twig_arms", "sky_earmuffs"]},
        parts_meta={
            "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
            "arm_left": {"image": "parts/arm_left.png", "z": 45, "parent": "body", "pivot": [90, 166], "slot": "arm_left"},
            "arm_right": {"image": "parts/arm_right.png", "z": 45, "parent": "body", "pivot": [166, 166], "slot": "arm_right"},
            "head": {"image": "parts/head.png", "z": 66, "parent": "body", "pivot": [128, 138], "slot": "head"},
            "body": {"image": "parts/body.png", "z": 72, "parent": "root", "pivot": [128, 184], "slot": "body"},
            "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 112], "slot": "cheeks"},
            "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 102], "slot": "eyes"},
            "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 91], "slot": "eyebrows"},
            "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 120], "slot": "mouth"},
            "earmuffs": {"image": "parts/earmuffs.png", "z": 105, "parent": "head", "pivot": [128, 82], "slot": "head_decoration"},
        },
        animation_profile={"preset": "bouncy_chibi", "blink_interval_ms": [2600, 4400], "blink_duration_ms": 140, "breath_period_ms": 2100, "idle_amplitude": 1.12, "bounce_scale": 1.18, "idle_continuous": False},
        seasonal_attachments={"santa_hat": {"image": "seasonal/christmas/santa_hat.png", "parent": "head", "z": 120, "pivot": [128, 74], "offset": [1.0, 0.0], "rotation": -4.0, "scale": 1.0, "swing_lag": 0.35, "replaces_slots": ["head_decoration"]}},
        description=spec.description,
        tagline=spec.tagline,
    )


def build_shinobu(out_root: Path) -> Path:
    spec = get_expansion_character_spec("shinobu")
    assert spec is not None
    char_dir = out_root / "shinobu"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5, anchor_y=232.0)

    sheet_path = ARTIFACT_ROOT / "chibi_butterfly_girl_modular_sprite_sheet_1797852510408.jpg"
    rgba = extract_rgba_from_white_bg(sheet_path, white_thresh=236, chroma_thresh=20)

    head_crop = crop_component(rgba, (108, 88, 308, 348))
    front_hair_crop = crop_component(rgba, (488, 128, 760, 396))
    kanzashi_crop = crop_component(rgba, (664, 24, 780, 192))
    back_hair_crop = crop_component(rgba, (936, 24, 1144, 220))
    back_haori_crop = crop_component(rgba, (940, 236, 1140, 404))
    body_legs_crop = crop_component(rgba, (128, 440, 288, 816))
    arm_l_crop = crop_component(rgba, (440, 476, 600, 776))
    arm_r_crop = crop_component(rgba, (648, 476, 808, 776))
    xmas_hat_crop = crop_component(rgba, (932, 512, 1184, 668))

    bl_h = body_legs_crop.height()
    cut_y = int(bl_h * 0.56)
    torso_crop_raw, legs_raw = split_horizontal_masked(body_legs_crop, cut_y, overlap=14)
    torso_clean = QImage(torso_crop_raw.width(), torso_crop_raw.height(), QImage.Format.Format_ARGB32_Premultiplied)
    torso_clean.fill(Qt.GlobalColor.transparent)
    pt = QPainter(torso_clean)
    pt.drawImage(0, 0, torso_crop_raw, 0, 0, torso_crop_raw.width(), cut_y + 2)
    pt.end()
    torso_crop = tight_alpha_crop(torso_clean)

    leg_l_raw, leg_r_raw = split_vertical_masked(legs_raw, legs_raw.width() // 2, pad=2)
    leg_l_crop = tight_alpha_crop(leg_l_raw)
    leg_r_crop = tight_alpha_crop(leg_r_raw)

    arm_l_padded = QImage(arm_l_crop.width() + 18, arm_l_crop.height(), QImage.Format.Format_ARGB32_Premultiplied)
    arm_l_padded.fill(Qt.GlobalColor.transparent)
    pl = QPainter(arm_l_padded)
    pl.drawImage(0, 0, arm_l_crop)
    pl.end()
    paint_soft_ellipse_fill(arm_l_padded, QPointF(arm_l_crop.width() - 4, 22), 16, 16, QColor("#EFEFF5"))

    arm_r_padded = QImage(arm_r_crop.width() + 18, arm_r_crop.height(), QImage.Format.Format_ARGB32_Premultiplied)
    arm_r_padded.fill(Qt.GlobalColor.transparent)
    pr = QPainter(arm_r_padded)
    pr.drawImage(18, 0, arm_r_crop)
    pr.end()
    paint_soft_ellipse_fill(arm_r_padded, QPointF(22, 22), 16, 16, QColor("#EFEFF5"))

    place_sprite_on_canvas(leg_l_crop, anchor_logical_xy=(119.0, 232.0), target_height_logical=46.0, sprite_anchor_uv=(0.55, 1.0), out_path=parts / "leg_left.png")
    place_sprite_on_canvas(leg_r_crop, anchor_logical_xy=(137.0, 232.0), target_height_logical=46.0, sprite_anchor_uv=(0.45, 1.0), out_path=parts / "leg_right.png")
    place_sprite_on_canvas(torso_crop, anchor_logical_xy=(128.0, 194.0), target_height_logical=62.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(back_haori_crop, anchor_logical_xy=(128.0, 206.0), target_width_logical=78.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "back_haori.png")
    place_sprite_on_canvas(arm_l_padded, anchor_logical_xy=(114.0, 143.0), target_height_logical=68.0, sprite_anchor_uv=(0.86, 0.08), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_padded, anchor_logical_xy=(142.0, 143.0), target_height_logical=68.0, sprite_anchor_uv=(0.14, 0.08), out_path=parts / "arm_right.png")
    place_sprite_on_canvas(head_crop, anchor_logical_xy=(128.0, 143.0), target_height_logical=82.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "head.png")
    place_sprite_on_canvas(back_hair_crop, anchor_logical_xy=(128.0, 136.0), target_width_logical=80.0, sprite_anchor_uv=(0.50, 0.92), out_path=parts / "back_hair.png")
    place_sprite_on_canvas(front_hair_crop, anchor_logical_xy=(128.0, 60.0), target_width_logical=85.0, sprite_anchor_uv=(0.50, 0.04), out_path=parts / "hair_front.png")
    place_sprite_on_canvas(kanzashi_crop, anchor_logical_xy=(152.0, 66.0), target_width_logical=33.0, sprite_anchor_uv=(0.45, 0.58), out_path=parts / "kanzashi.png")
    place_sprite_on_canvas(xmas_hat_crop, anchor_logical_xy=(121.0, 72.0), target_width_logical=64.0, sprite_anchor_uv=(0.46, 0.72), out_path=char_dir / "seasonal" / "christmas" / "santa_hat.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=QColor("#6D28D9"),
        iris_bottom=QColor("#C4B5FD"),
        ink_color=QColor("#2D2142"),
        brow_color=QColor("#2E2346"),
        eye_dx=12.0,
        eye_y=101.5,
        eye_rx=5.9,
        eye_ry=6.7,
        brow_y=90.5,
        mouth_y=115.0,
        cheek_dx=16.5,
        cheek_y=109.5,
    )
    return assemble_manifest_and_preview(
        char_dir,
        char_id="shinobu",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["violet_eyes", "purple_tips", "butterfly_kanzashi", "butterfly_haori"]},
        parts_meta={
            "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
            "back_accessories": {"image": "parts/back_haori.png", "z": 24, "parent": "body", "pivot": [128, 166], "slot": "back_accessories", "swing_lag": 0.25},
            "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 114], "slot": "back_hair"},
            "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118, 200], "slot": "leg_left"},
            "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138, 200], "slot": "leg_right"},
            "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 174], "slot": "body"},
            "arm_left": {"image": "parts/arm_left.png", "z": 58, "parent": "body", "pivot": [113, 146], "slot": "arm_left"},
            "arm_right": {"image": "parts/arm_right.png", "z": 58, "parent": "body", "pivot": [143, 146], "slot": "arm_right"},
            "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 134], "slot": "head"},
            "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 114], "slot": "cheeks"},
            "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 105], "slot": "eyes"},
            "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 92], "slot": "eyebrows"},
            "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 122], "slot": "mouth"},
            "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 84], "slot": "hair_front"},
            "kanzashi": {"image": "parts/kanzashi.png", "z": 108, "parent": "head", "pivot": [152, 68], "slot": "head_decoration"},
        },
        animation_profile={"preset": "composed_grace", "blink_interval_ms": [3200, 5600], "blink_duration_ms": 130, "breath_period_ms": 2800, "idle_amplitude": 0.72, "bounce_scale": 0.65, "idle_continuous": False},
        seasonal_attachments={"santa_hat": {"image": "seasonal/christmas/santa_hat.png", "parent": "head", "z": 120, "pivot": [121, 66], "offset": [-2.0, 2.0], "rotation": -6.0, "scale": 1.0, "swing_lag": 0.22}},
        description=spec.description,
        tagline=spec.tagline,
    )


# ============================================================================
# TIER 1B: SEGMENTED & JOINT-RECONSTRUCTED AI CONCEPT PACKS
# ============================================================================

def _build_from_segmented_concept(
    out_root: Path,
    *,
    char_id: str,
    src_filename: str,
    src_cx: float,
    src_y0: float,
    src_y_feet: float,
    target_height: float,
    skin_rgb: tuple[int, int, int],
    eye_l_src: tuple[float, float],
    eye_r_src: tuple[float, float],
    mouth_src: tuple[float, float] | None,
    chin_y_src: float,
    shoulder_l_x: float,
    shoulder_r_x: float,
    armpit_l_x: float,
    armpit_r_x: float,
    armpit_y_src: float,
    hem_y_src: float,
    arm_cap_color: QColor,
    iris_top: QColor,
    iris_bottom: QColor,
    ink_color: QColor,
    brow_color: QColor,
    anim_preset: str,
    blink_interval_ms: list[int],
    idle_amp: float,
    bounce_scale: float,
    visual_traits: list[str],
    mouth_style: str = "standard",
    white_thresh: int = 238,
    extra_bg_seeds: tuple[tuple[int, int], ...] = (),
    tail_polygon: list[tuple[float, float]] | None = None,
    tail_cap: tuple[float, float, QColor] | None = None,
    back_hair_polygon: list[tuple[float, float]] | None = None,
    arm_top_offset: float = -2.0,
    arm_bottom_y: float = 1024.0,
    eye_erase_rx: float = 44.0,
    eye_erase_ry: float = 44.0,
    eye_rx_256: float = 6.2,
    eye_ry_256: float = 7.0,
    seasonal_kind: str = "santa_hat",
    seasonal_cfg: dict[str, Any] | None = None,
) -> Path:
    spec = get_expansion_character_spec(char_id)
    assert spec is not None
    char_dir = out_root / char_id
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=44.0, ry=11.0, anchor_y=232.0)

    rgba = extract_rgba_from_white_bg(
        ARTIFACT_ROOT / src_filename,
        white_thresh=white_thresh,
        chroma_thresh=18,
        extra_seed_points=extra_bg_seeds,
    )
    scale = target_height / float(src_y_feet - src_y0)

    def _to_256(sx: float, sy: float) -> tuple[float, float]:
        return (128.0 + (sx - src_cx) * scale, 232.0 - (src_y_feet - sy) * scale)

    working = rgba.copy()

    # Optional tail extraction (Yuki fluffy snow-fox tail) before arm/torso separation
    has_back_acc = False
    if tail_polygon is not None:
        tail_layer = keep_polygon_region(working, tail_polygon)
        if tail_cap is not None:
            paint_soft_ellipse_fill(tail_layer, QPointF(tail_cap[0], tail_cap[1]), 42.0, 42.0, tail_cap[2])
        place_mapped_layer(tail_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "back_accessories.png")
        working = erase_polygon_region(working, tail_polygon)
        has_back_acc = True

    # Optional rear hair/braid layer behind torso & sleeves (supports multi-region polygons for twin braids)
    has_back_hair = False
    if back_hair_polygon is not None:
        if isinstance(back_hair_polygon[0], list):
            bh_layer = keep_polygon_region(working, back_hair_polygon[0])
            for poly in back_hair_polygon[1:]:
                extra = keep_polygon_region(working, poly)
                p_bh = QPainter(bh_layer)
                p_bh.drawImage(0, 0, extra)
                p_bh.end()
            for poly in back_hair_polygon:
                working = erase_polygon_region(working, poly)
        else:
            bh_layer = keep_polygon_region(working, back_hair_polygon)
            working = erase_polygon_region(working, back_hair_polygon)
        place_mapped_layer(bh_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "back_hair.png")
        has_back_hair = True

    # Clean blank-skin head above chin_y_src + subtle neck extension tucked under collar
    head_poly = [
        (0.0, 0.0),
        (1024.0, 0.0),
        (1024.0, chin_y_src + 16.0),
        (src_cx + 42.0, chin_y_src + 24.0),
        (src_cx - 42.0, chin_y_src + 24.0),
        (0.0, chin_y_src + 16.0),
    ]
    # Keep long side-hair drops on head only down to shoulder collar if chin_y_src exceeds collar slightly
    head_raw = keep_polygon_region(working, head_poly)
    head_clean = inpaint_face_features(
        head_raw,
        skin_rgb=skin_rgb,
        eye_l_xy=eye_l_src,
        eye_r_xy=eye_r_src,
        mouth_xy=mouth_src,
        eye_rx=eye_erase_rx,
        eye_ry=eye_erase_ry,
        mouth_rx=36.0,
        mouth_ry=22.0,
        clear_brows=True,
        brow_dy=-46.0,
    )
    place_mapped_layer(head_clean, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "head.png")

    # Remaining below-head torso/arms/legs
    below_head = erase_polygon_region(working, [(0.0, 0.0), (1024.0, 0.0), (1024.0, chin_y_src + 8.0), (0.0, chin_y_src + 8.0)])

    # Arms separated cleanly down to arm_bottom_y along the shoulder-to-armpit cut (hidden caps at z=46 < body z=50)
    arm_y_top = chin_y_src + arm_top_offset
    arm_l_poly = [(0.0, arm_y_top), (shoulder_l_x, arm_y_top), (armpit_l_x, armpit_y_src), (armpit_l_x - 36.0, arm_bottom_y), (0.0, arm_bottom_y)]
    arm_r_poly = [(shoulder_r_x, arm_y_top), (1024.0, arm_y_top), (1024.0, arm_bottom_y), (armpit_r_x + 36.0, arm_bottom_y), (armpit_r_x, armpit_y_src)]

    arm_l_layer = keep_polygon_region(below_head, arm_l_poly)
    paint_soft_ellipse_fill(arm_l_layer, QPointF(shoulder_l_x + 8.0, arm_y_top + 36.0), 28.0, 30.0, arm_cap_color)
    place_mapped_layer(arm_l_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_left.png")

    arm_r_layer = keep_polygon_region(below_head, arm_r_poly)
    paint_soft_ellipse_fill(arm_r_layer, QPointF(shoulder_r_x - 8.0, arm_y_top + 36.0), 28.0, 30.0, arm_cap_color)
    place_mapped_layer(arm_r_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_right.png")

    # Torso: erase entire arm polygons cleanly so zero ghost hands remain behind moving sleeves
    erase_arm_l = [(0.0, arm_y_top - 2.0), (shoulder_l_x - 6.0, arm_y_top - 2.0), (armpit_l_x + 4.0, armpit_y_src + 4.0), (armpit_l_x - 34.0, arm_bottom_y), (0.0, arm_bottom_y)]
    erase_arm_r = [(shoulder_r_x + 6.0, arm_y_top - 2.0), (1024.0, arm_y_top - 2.0), (1024.0, arm_bottom_y), (armpit_r_x + 34.0, arm_bottom_y), (armpit_r_x - 4.0, armpit_y_src + 4.0)]
    torso_plus_legs = erase_polygon_region(below_head, erase_arm_l)
    torso_plus_legs = erase_polygon_region(torso_plus_legs, erase_arm_r)

    body_layer = keep_polygon_region(torso_plus_legs, [(0.0, 0.0), (1024.0, 0.0), (1024.0, hem_y_src + 6.0), (0.0, hem_y_src + 6.0)])
    # Paint subtle skin neck peg inside collar top so tilted head never gaps
    paint_soft_ellipse_fill(body_layer, QPointF(src_cx, chin_y_src + 14.0), 28.0, 20.0, QColor(*skin_rgb))
    place_mapped_layer(body_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "body.png")

    # Articulated legs tucked cleanly 34 src-px up under hem_y_src (z=40 < body z=50)
    legs_zone = keep_polygon_region(torso_plus_legs, [(src_cx - 170.0, hem_y_src - 34.0), (src_cx + 170.0, hem_y_src - 34.0), (src_cx + 170.0, 1024.0), (src_cx - 170.0, 1024.0)])
    leg_l_layer = keep_polygon_region(legs_zone, [(0.0, 0.0), (src_cx, 0.0), (src_cx, 1024.0), (0.0, 1024.0)])
    leg_r_layer = keep_polygon_region(legs_zone, [(src_cx, 0.0), (1024.0, 0.0), (1024.0, 1024.0), (src_cx, 1024.0)])
    place_mapped_layer(leg_l_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_left.png")
    place_mapped_layer(leg_r_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_right.png")

    # Calibrated facial expressions aligned strictly to AI sprite eye/mouth geometry
    eye_mid_256 = _to_256((eye_l_src[0] + eye_r_src[0]) * 0.5, (eye_l_src[1] + eye_r_src[1]) * 0.5)
    eye_dx_256 = abs(eye_r_src[0] - eye_l_src[0]) * 0.5 * scale
    if mouth_src is not None:
        mouth_y_256 = _to_256(mouth_src[0], mouth_src[1])[1]
    else:
        mouth_y_256 = eye_mid_256[1] + 15.0

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=iris_top,
        iris_bottom=iris_bottom,
        ink_color=ink_color,
        brow_color=brow_color,
        eye_dx=eye_dx_256,
        eye_y=eye_mid_256[1],
        eye_rx=eye_rx_256,
        eye_ry=eye_ry_256,
        brow_y=eye_mid_256[1] - 10.5,
        mouth_y=mouth_y_256,
        cheek_dx=eye_dx_256 + 4.5,
        cheek_y=eye_mid_256[1] + 8.5,
        mouth_style=mouth_style,
    )

    # Cohesive seasonal overlay painted cleanly above head crown
    crown_y_256 = _to_256(src_cx, src_y0)[1]
    sh_l_256 = _to_256(shoulder_l_x, chin_y_src + 42.0)
    sh_r_256 = _to_256(shoulder_r_x, chin_y_src + 42.0)
    hem_256_y = _to_256(src_cx, hem_y_src)[1]
    head_pivot_y = _to_256(src_cx, chin_y_src + 4.0)[1]

    scfg = seasonal_cfg or {}
    if seasonal_kind == "holly":
        x_fname, x_id = "holly_clasp.png", "holly_clasp"
        draw_holly_clasp(char_dir / "seasonal" / "christmas" / x_fname, cx=scfg.get("cx", 110.0), cy=scfg.get("cy", max(52.0, crown_y_256 + 18.0)), scale=scfg.get("scale", 1.12))
    elif seasonal_kind == "bow":
        x_fname, x_id = scfg.get("filename", "festive_bow.png"), scfg.get("id", "festive_bow")
        draw_festive_bow(
            char_dir / "seasonal" / "christmas" / x_fname,
            cx=scfg.get("cx", 104.0),
            cy=scfg.get("cy", max(52.0, crown_y_256 + 18.0)),
            twin_cx=scfg.get("twin_cx"),
            c1=scfg.get("c1", "#EC4899"),
            c2=scfg.get("c2", "#BE123C"),
            scale=scfg.get("scale", 0.95),
        )
    elif seasonal_kind == "snowflake":
        x_fname, x_id = "winter_pin.png", "winter_pin"
        draw_winter_snowflake_pin(char_dir / "seasonal" / "christmas" / x_fname, cx=scfg.get("cx", 148.0), cy=scfg.get("cy", max(54.0, crown_y_256 + 20.0)))
    else:
        x_fname, x_id = scfg.get("filename", "mini_winter_cap.png"), scfg.get("id", "mini_winter_cap")
        draw_santa_hat_overlay(
            char_dir / "seasonal" / "christmas" / x_fname,
            cx=scfg.get("cx", 128.0),
            brim_y=scfg.get("cy", max(54.0, crown_y_256 + 24.0)),
            scale=scfg.get("scale", 0.72),
            rot_deg=scfg.get("rot", -4.0),
        )

    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118.0, round(hem_256_y, 1)], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138.0, round(hem_256_y, 1)], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 46, "parent": "body", "pivot": [round(sh_l_256[0], 1), round(sh_l_256[1], 1)], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 46, "parent": "body", "pivot": [round(sh_r_256[0], 1), round(sh_r_256[1], 1)], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, round((head_pivot_y + hem_256_y) * 0.5, 1)], "slot": "body"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, round(head_pivot_y, 1)], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, round(eye_mid_256[1] + 8.0, 1)], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, round(eye_mid_256[1], 1)], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, round(eye_mid_256[1] - 10.0, 1)], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile" if mouth_style == "standard" else "neutral", "z": 90, "parent": "head", "pivot": [128, round(mouth_y_256, 1)], "slot": "mouth"},
    }
    if has_back_acc:
        parts_meta["back_accessories"] = {"image": "parts/back_accessories.png", "z": 24, "parent": "body", "pivot": [108, 178], "slot": "back_accessories", "swing_lag": 0.34}
    if has_back_hair:
        parts_meta["back_hair"] = {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 114], "slot": "back_hair", "swing_lag": 0.18}

    seasonal_attachments = {
        x_id: {
            "image": f"seasonal/christmas/{x_fname}",
            "parent": "head",
            "z": 120,
            "pivot": [scfg.get("cx", 128.0), scfg.get("cy", 66.0)],
            "offset": [0.0, 0.0],
            "rotation": 0.0,
            "scale": 1.0,
            "swing_lag": 0.24,
        }
    }
    anim_profile = {
        "preset": anim_preset,
        "blink_interval_ms": blink_interval_ms,
        "blink_duration_ms": 135,
        "breath_period_ms": 2400,
        "idle_amplitude": idle_amp,
        "bounce_scale": bounce_scale,
        "idle_continuous": False,
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id=char_id,
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": visual_traits},
        parts_meta=parts_meta,
        animation_profile=anim_profile,
        seasonal_attachments=seasonal_attachments,
        description=spec.description,
        tagline=spec.tagline,
    )


def build_yuki(out_root: Path) -> Path:
    spec = get_expansion_character_spec("yuki")
    assert spec is not None
    return build_yuki_repaired(out_root, ARTIFACT_ROOT, spec)


def build_tanjiro(out_root: Path) -> Path:
    return _build_from_segmented_concept(
        out_root,
        char_id="tanjiro",
        src_filename="tanjiro_chibi_sprite_v2_1797855393394.jpg",
        src_cx=512.0,
        src_y0=72.0,
        src_y_feet=964.0,
        target_height=182.0,
        skin_rgb=(252, 217, 184),
        eye_l_src=(429.0, 340.0),
        eye_r_src=(590.0, 343.0),
        mouth_src=(512.0, 396.0),
        chin_y_src=427.0,
        shoulder_l_x=438.0,
        shoulder_r_x=586.0,
        armpit_l_x=402.0,
        armpit_r_x=622.0,
        armpit_y_src=625.0,
        hem_y_src=765.0,
        arm_cap_color=QColor("#20846C"),
        iris_top=QColor("#881337"),
        iris_bottom=QColor("#F43F5E"),
        ink_color=QColor("#2D1C22"),
        brow_color=QColor("#451A1A"),
        anim_preset="default_gentle",
        blink_interval_ms=[2800, 4800],
        idle_amp=1.0,
        bounce_scale=1.02,
        visual_traits=["forehead_scar", "checkered_haori", "hanafuda_earrings", "burgundy_hair"],
        eye_erase_rx=50.0,
        eye_erase_ry=48.0,
        seasonal_kind="holly",
        seasonal_cfg={"cx": 108.0, "cy": 72.0, "scale": 1.05},
    )


def build_nezuko(out_root: Path) -> Path:
    spec = get_expansion_character_spec("nezuko")
    assert spec is not None
    return build_nezuko_repaired(out_root, ARTIFACT_ROOT, spec)


def build_mitsuri(out_root: Path) -> Path:
    spec = get_expansion_character_spec("mitsuri")
    assert spec is not None
    return build_mitsuri_repaired(out_root, ARTIFACT_ROOT, spec)


def build_giyu(out_root: Path) -> Path:
    return _build_from_segmented_concept(
        out_root,
        char_id="giyu",
        src_filename="giyu_chibi_sprite_1797855347106.jpg",
        src_cx=512.0,
        src_y0=96.0,
        src_y_feet=960.0,
        target_height=180.0,
        skin_rgb=(250, 224, 201),
        eye_l_src=(424.0, 338.0),
        eye_r_src=(599.0, 343.0),
        mouth_src=(512.0, 405.0),
        chin_y_src=459.0,
        shoulder_l_x=444.0,
        shoulder_r_x=580.0,
        armpit_l_x=402.0,
        armpit_r_x=622.0,
        armpit_y_src=625.0,
        hem_y_src=768.0,
        arm_cap_color=QColor("#7C2D3D"),
        iris_top=QColor("#1D4ED8"),
        iris_bottom=QColor("#93C5FD"),
        ink_color=QColor("#1E293B"),
        brow_color=QColor("#1E293B"),
        anim_preset="composed_grace",
        blink_interval_ms=[3400, 5800],
        idle_amp=0.72,
        bounce_scale=0.68,
        visual_traits=["split_patterned_haori", "sapphire_eyes", "spiky_low_ponytail"],
        eye_erase_rx=50.0,
        eye_erase_ry=46.0,
        seasonal_kind="snowflake",
        seasonal_cfg={"cx": 152.0, "cy": 74.0},
    )


def generate_all13_contact_sheet(out_root: Path, out_path: Path) -> None:
    """Render all 13 expansion characters side-by-side through RigRenderer into a cohesive grid."""
    ordered = (
        "snowman", "minecraft_steve", "shinobu", "mitsuri", "obanai",
        "giyu", "tanjiro", "nezuko", "yuki", "ginger",
        "peppermint", "lumi", "holly",
    )
    cols = 5
    rows = 3
    cell = 200
    sheet = QImage(cols * cell, rows * cell, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QColor(24, 34, 52, 255))
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for font_file in (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"):
        fid = QFontDatabase.addApplicationFont(font_file)
        if fid >= 0:
            fams = QFontDatabase.applicationFontFamilies(fid)
            if fams:
                painter.setFont(QFont(fams[0], 9))
                break
    loader = CharacterAssetLoader()

    for idx, cid in enumerate(ordered):
        r, c = divmod(idx, cols)
        cdir = out_root / cid
        manifest = load_character_manifest(cdir / "character.json", verify_files_exist=True, is_builtin=False)
        bundle = loader.load_rig_bundle(manifest)
        assert bundle is not None
        from desktop_buddy.animation.rig_animations import (
            build_animation_profile_from_manifest,
        )

        player = RigAnimationPlayer(bundle.rig, build_animation_profile_from_manifest(manifest.animation_profile_meta))
        player.play_state("idle", force=True)
        pm = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(cell - 16, cell - 26))
        x = c * cell + 8
        y = r * cell + 6
        painter.drawPixmap(QRect(x, y, cell - 16, cell - 26), pm)
        painter.setPen(QColor("#E2E8F0"))
        painter.drawText(QRect(c * cell, r * cell + cell - 24, cell, 20), Qt.AlignmentFlag.AlignCenter, f"{manifest.display_name} ({cid})")
        player.cleanup()
        loader.evict_character(cid)

    painter.end()
    loader.clear_cache()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(out_path), "PNG")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build all 13 Phase 06 expansion character packs.")
    parser.add_argument("--only", nargs="*", help="Build only specific character IDs.")
    parser.add_argument(
        "--sheet-only",
        action="store_true",
        help="Regenerate only the 13-character contact sheet without rebuilding character packs.",
    )
    args = parser.parse_args()
    _ensure_qt()

    out_root = REPO_ROOT / "assets" / "expansion"
    if args.sheet_only:
        sheet_out = REPO_ROOT / "screenshots" / "phase06_previews" / "phase06_all13_contact_sheet.png"
        generate_all13_contact_sheet(out_root, sheet_out)
        print(f"Saved 13-character contact sheet -> {sheet_out}")
        return
    builders = {
        "snowman": build_snowman,
        "minecraft_steve": lambda out_root: build_minecraft_steve_production(out_root, ARTIFACT_ROOT),
        "shinobu": build_shinobu,
        "mitsuri": build_mitsuri,
        "obanai": lambda out_root: build_obanai_production(out_root, ARTIFACT_ROOT),
        "giyu": build_giyu,
        "tanjiro": build_tanjiro,
        "nezuko": build_nezuko,
        "yuki": build_yuki,
        "ginger": lambda out_root: build_ginger_production(out_root, ARTIFACT_ROOT),
        "peppermint": lambda out_root: build_peppermint_production(out_root, ARTIFACT_ROOT),
        "lumi": lambda out_root: build_lumi_production(out_root, ARTIFACT_ROOT),
        "holly": lambda out_root: build_holly_production(out_root, ARTIFACT_ROOT),
    }
    targets = args.only if args.only else list(builders.keys())
    for cid in targets:
        if cid not in builders:
            raise ValueError(f"Unknown character '{cid}'. Available: {list(builders)}")
        cdir = builders[cid](out_root)
        strip_out = REPO_ROOT / "screenshots" / "phase06_previews" / f"{cid}_strip.png"
        render_character_preview_strip(cdir, strip_out)
        print(f"Built & verified {cid} -> {cdir}")

    if len(targets) == len(builders):
        sheet_out = REPO_ROOT / "screenshots" / "phase06_previews" / "phase06_all13_contact_sheet.png"
        generate_all13_contact_sheet(out_root, sheet_out)
        print(f"Saved 13-character contact sheet -> {sheet_out}")


if __name__ == "__main__":
    main()
