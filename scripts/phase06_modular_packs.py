"""Phase 06.1 production modular-sheet builders for upgraded expansion companions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF, QTransform

from desktop_buddy.characters.catalog import get_expansion_character_spec
from scripts.phase06_core import (
    assemble_manifest_and_preview,
    crop_component,
    draw_expression_suite,
    draw_shadow_layer,
    erase_polygon_region,
    extract_rgba_from_white_bg,
    keep_polygon_region,
    place_sprite_on_canvas,
    split_horizontal_masked,
    split_vertical_masked,
    tight_alpha_crop,
)


def _rotate_image(img: QImage, angle_deg: float) -> QImage:
    """Rotate sprite cleanly around center on an expanded transparent canvas."""
    return tight_alpha_crop(
        img.transformed(QTransform().rotate(angle_deg), Qt.TransformationMode.SmoothTransformation)
    )


def _split_body_and_legs(body_legs_raw: QImage, cut_ratio: float = 0.72) -> tuple[QImage, QImage, QImage]:
    """Separate standing torso+skirt cleanly from articulated left/right legs."""
    bh, bw = body_legs_raw.height(), body_legs_raw.width()
    cut_y = int(bh * cut_ratio)
    torso_raw, legs_raw = split_horizontal_masked(body_legs_raw, cut_y, overlap=14)
    torso_clean = QImage(bw, torso_raw.height(), QImage.Format.Format_ARGB32_Premultiplied)
    torso_clean.fill(Qt.GlobalColor.transparent)
    pt = QPainter(torso_clean)
    pt.drawImage(0, 0, torso_raw, 0, 0, bw, cut_y + 4)
    pt.end()
    torso_crop = tight_alpha_crop(torso_clean)

    legs_trimmed = erase_polygon_region(
        legs_raw,
        [(0.0, 0.0), (float(bw), 0.0), (float(bw), float(cut_y - 16)), (0.0, float(cut_y - 16))],
    )
    leg_l_raw, leg_r_raw = split_vertical_masked(legs_trimmed, bw // 2, pad=2)
    return torso_crop, tight_alpha_crop(leg_l_raw), tight_alpha_crop(leg_r_raw)


def build_minecraft_steve_production(out_root: Path, artifact_root: Path) -> Path:
    """Assemble Minecraft Steve production pack from his Phase 06.1 2x3 modular voxel sheet."""
    spec = get_expansion_character_spec("minecraft_steve")
    assert spec is not None
    char_dir = out_root / "minecraft_steve"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=44.0, ry=10.0, anchor_y=232.0)

    sheet = artifact_root / "minecraft_steve_sprite_sheet_1797940188117.jpg"
    rgba = extract_rgba_from_white_bg(sheet, white_thresh=236, chroma_thresh=18)

    head_crop = crop_component(rgba, (80, 88, 336, 340))
    hat_crop = crop_component(rgba, (502, 224, 756, 400))
    holly_crop = crop_component(rgba, (960, 276, 1094, 388))
    body_legs_raw = crop_component(rgba, (70, 452, 350, 808))
    arm_l_rot = _rotate_image(crop_component(rgba, (534, 496, 712, 748)), -6.0)
    arm_r_rot = _rotate_image(crop_component(rgba, (954, 500, 1132, 748)), 6.0)

    bh, bw = body_legs_raw.height(), body_legs_raw.width()
    cut_y = int(bh * 0.565)
    torso_raw, legs_raw = split_horizontal_masked(body_legs_raw, cut_y, overlap=10)
    torso_clean = QImage(bw, torso_raw.height(), QImage.Format.Format_ARGB32_Premultiplied)
    torso_clean.fill(Qt.GlobalColor.transparent)
    pt = QPainter(torso_clean)
    pt.drawImage(0, 0, torso_raw, 0, 0, bw, cut_y + 2)
    pt.end()
    torso_clean = erase_polygon_region(torso_clean, [(0.0, 0.0), (bw * 0.25, 0.0), (bw * 0.25, float(cut_y + 8)), (0.0, float(cut_y + 8))])
    torso_clean = erase_polygon_region(torso_clean, [(bw * 0.75, 0.0), (float(bw), 0.0), (float(bw), float(cut_y + 8)), (bw * 0.75, float(cut_y + 8))])
    p_sh = QPainter(torso_clean)
    p_sh.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p_sh.setPen(Qt.PenStyle.NoPen)
    p_sh.setBrush(QColor("#16B8BD"))
    p_sh.drawPolygon(QPolygonF([QPointF(bw * 0.23, 34.0), QPointF(bw * 0.29, 32.0), QPointF(bw * 0.29, 134.0), QPointF(bw * 0.23, 128.0)]))
    p_sh.drawPolygon(QPolygonF([QPointF(bw * 0.71, 32.0), QPointF(bw * 0.77, 34.0), QPointF(bw * 0.77, 128.0), QPointF(bw * 0.71, 134.0)]))
    p_sh.end()
    torso_crop = tight_alpha_crop(torso_clean)

    legs_trimmed = erase_polygon_region(legs_raw, [(0.0, 0.0), (float(bw), 0.0), (float(bw), float(cut_y - 10)), (0.0, float(cut_y - 10))])
    leg_l_raw, leg_r_raw = split_vertical_masked(legs_trimmed, int(bw * 0.49), pad=3)

    place_sprite_on_canvas(tight_alpha_crop(leg_l_raw), anchor_logical_xy=(119.5, 232.0), target_height_logical=54.0, sprite_anchor_uv=(0.54, 1.0), out_path=parts / "leg_left.png")
    place_sprite_on_canvas(tight_alpha_crop(leg_r_raw), anchor_logical_xy=(138.0, 232.0), target_height_logical=54.0, sprite_anchor_uv=(0.46, 1.0), out_path=parts / "leg_right.png")
    place_sprite_on_canvas(torso_crop, anchor_logical_xy=(128.0, 189.0), target_height_logical=58.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(arm_l_rot, anchor_logical_xy=(104.0, 134.0), target_height_logical=58.0, sprite_anchor_uv=(0.82, 0.14), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_rot, anchor_logical_xy=(152.0, 134.0), target_height_logical=58.0, sprite_anchor_uv=(0.18, 0.14), out_path=parts / "arm_right.png")
    place_sprite_on_canvas(head_crop, anchor_logical_xy=(129.0, 141.0), target_height_logical=70.0, sprite_anchor_uv=(0.52, 0.98), out_path=parts / "head.png")
    place_sprite_on_canvas(holly_crop, anchor_logical_xy=(127.0, 144.0), target_width_logical=22.0, sprite_anchor_uv=(0.50, 0.50), out_path=char_dir / "seasonal" / "christmas" / "holly_badge.png")
    place_sprite_on_canvas(hat_crop, anchor_logical_xy=(128.0, 91.0), target_width_logical=78.0, sprite_anchor_uv=(0.52, 0.80), out_path=char_dir / "seasonal" / "christmas" / "voxel_santa_hat.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="voxel",
        iris_top=QColor("#4F46E5"),
        iris_bottom=QColor("#38BDF8"),
        ink_color=QColor("#1E293B"),
        brow_color=QColor("#3F2515"),
        eye_dx=10.8,
        eye_y=103.5,
        eye_rx=5.4,
        eye_ry=6.2,
        brow_y=94.0,
        mouth_y=126.0,
        cheek_dx=15.0,
        cheek_y=112.5,
        center_x=118.5,
    )
    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118, 186], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138, 186], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 58, "parent": "body", "pivot": [99, 141], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 58, "parent": "body", "pivot": [155, 141], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 162], "slot": "body"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 136], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [122, 114], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [122, 102], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [122, 92], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [122, 126], "slot": "mouth"},
    }
    seasonal_attachments = {
        "santa_hat": {"image": "seasonal/christmas/voxel_santa_hat.png", "parent": "head", "z": 120, "pivot": [128, 76], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.14},
        "holly_badge": {"image": "seasonal/christmas/holly_badge.png", "parent": "body", "z": 54, "pivot": [129, 145], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.05},
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id="minecraft_steve",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["voxel_cube_head", "cyan_tunic", "brown_goatee", "blocky_limbs"]},
        parts_meta=parts_meta,
        animation_profile={"preset": "default_gentle", "blink_interval_ms": [3000, 5200], "blink_duration_ms": 130, "breath_period_ms": 2300, "idle_amplitude": 0.92, "bounce_scale": 1.02, "idle_continuous": False},
        seasonal_attachments=seasonal_attachments,
        description=spec.description,
        tagline=spec.tagline,
        author="Desktop Buddy (Phase 06.1 Production Art)",
        art_style="hybrid_2_5d_chibi",
    )


def build_ginger_production(out_root: Path, artifact_root: Path) -> Path:
    """Assemble Ginger (living gingerbread girl) production pack from her 2x3 modular sheet."""
    spec = get_expansion_character_spec("ginger")
    assert spec is not None
    char_dir = out_root / "ginger"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5, anchor_y=232.0)

    sheet = artifact_root / "ginger_chibi_spritesheet_v3_1797940474524.jpg"
    rgba = extract_rgba_from_white_bg(sheet, white_thresh=236, chroma_thresh=18)

    head_crop = crop_component(rgba, (76, 88, 340, 334))
    hair_front_crop = crop_component(rgba, (456, 62, 790, 274))
    beanie_crop = crop_component(rgba, (548, 272, 698, 392))
    back_hair_crop = crop_component(rgba, (894, 76, 1184, 374))
    torso_crop, leg_l_crop, leg_r_crop = _split_body_and_legs(crop_component(rgba, (86, 464, 330, 806)))
    arm_l_crop = crop_component(rgba, (530, 512, 682, 720))
    arm_r_crop = crop_component(rgba, (978, 512, 1132, 720))

    place_sprite_on_canvas(leg_l_crop, anchor_logical_xy=(119.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.56, 1.0), out_path=parts / "leg_left.png")
    place_sprite_on_canvas(leg_r_crop, anchor_logical_xy=(136.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.44, 1.0), out_path=parts / "leg_right.png")
    place_sprite_on_canvas(torso_crop, anchor_logical_xy=(128.0, 203.0), target_height_logical=68.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(arm_l_crop, anchor_logical_xy=(111.0, 141.0), target_height_logical=50.0, sprite_anchor_uv=(0.82, 0.14), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_crop, anchor_logical_xy=(145.0, 141.0), target_height_logical=50.0, sprite_anchor_uv=(0.18, 0.14), out_path=parts / "arm_right.png")
    place_sprite_on_canvas(head_crop, anchor_logical_xy=(128.0, 140.0), target_height_logical=72.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "head.png")
    place_sprite_on_canvas(back_hair_crop, anchor_logical_xy=(128.0, 146.0), target_width_logical=86.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "back_hair.png")
    place_sprite_on_canvas(hair_front_crop, anchor_logical_xy=(128.0, 62.0), target_width_logical=94.0, sprite_anchor_uv=(0.50, 0.08), out_path=parts / "hair_front.png")
    place_sprite_on_canvas(beanie_crop, anchor_logical_xy=(128.0, 74.0), target_width_logical=52.0, sprite_anchor_uv=(0.50, 0.88), out_path=char_dir / "seasonal" / "christmas" / "icing_beanie.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=QColor("#16A34A"),
        iris_bottom=QColor("#86EFAC"),
        ink_color=QColor("#451A03"),
        brow_color=QColor("#5C2D16"),
        eye_dx=13.5,
        eye_y=107.5,
        eye_rx=6.2,
        eye_ry=6.8,
        brow_y=97.0,
        mouth_y=122.0,
        cheek_dx=18.5,
        cheek_y=115.5,
        cheek_color=QColor("#F43F5E"),
    )
    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 114], "slot": "back_hair", "swing_lag": 0.14},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118, 198], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138, 198], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 58, "parent": "body", "pivot": [109, 144], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 58, "parent": "body", "pivot": [147, 144], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 170], "slot": "body"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 136], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 114], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 107], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 97], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 122], "slot": "mouth"},
        "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 84], "slot": "hair_front"},
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id="ginger",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["gingerbread_skin", "royal_icing_hair", "cookie_buns", "gumdrop_apron"]},
        parts_meta=parts_meta,
        animation_profile={"preset": "bouncy_chibi", "blink_interval_ms": [2800, 4800], "blink_duration_ms": 135, "breath_period_ms": 2300, "idle_amplitude": 1.0, "bounce_scale": 1.0, "idle_continuous": False},
        seasonal_attachments={"icing_beanie": {"image": "seasonal/christmas/icing_beanie.png", "parent": "head", "z": 120, "pivot": [128, 72], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.24}},
        description=spec.description,
        tagline=spec.tagline,
        author="Desktop Buddy (Phase 06.1 Production Art)",
        art_style="hybrid_2_5d_chibi",
    )


def build_peppermint_production(out_root: Path, artifact_root: Path) -> Path:
    """Assemble Peppermint (candy fairy) production pack from her 2x3 modular sheet."""
    spec = get_expansion_character_spec("peppermint")
    assert spec is not None
    char_dir = out_root / "peppermint"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5, anchor_y=232.0)

    sheet = artifact_root / "peppermint_sprite_sheet_v2_1797940574922.jpg"
    rgba = extract_rgba_from_white_bg(sheet, white_thresh=236, chroma_thresh=18)

    head_crop = crop_component(rgba, (74, 72, 342, 346))
    hair_front_crop = crop_component(rgba, (452, 52, 796, 286))
    fascinator_crop = crop_component(rgba, (612, 288, 714, 384))
    wings_crop = crop_component(rgba, (896, 40, 1184, 248))
    back_hair_crop = crop_component(rgba, (960, 240, 1118, 396))
    torso_crop, leg_l_crop, leg_r_crop = _split_body_and_legs(crop_component(rgba, (86, 448, 330, 802)))
    arm_l_crop = crop_component(rgba, (508, 502, 680, 742))
    arm_r_crop = crop_component(rgba, (982, 502, 1156, 742))

    place_sprite_on_canvas(leg_l_crop, anchor_logical_xy=(119.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.55, 1.0), out_path=parts / "leg_left.png")
    place_sprite_on_canvas(leg_r_crop, anchor_logical_xy=(136.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.45, 1.0), out_path=parts / "leg_right.png")
    place_sprite_on_canvas(torso_crop, anchor_logical_xy=(128.0, 203.0), target_height_logical=68.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(wings_crop, anchor_logical_xy=(128.0, 168.0), target_width_logical=112.0, sprite_anchor_uv=(0.50, 0.88), out_path=parts / "back_accessories.png")
    place_sprite_on_canvas(arm_l_crop, anchor_logical_xy=(115.0, 142.0), target_height_logical=54.0, sprite_anchor_uv=(0.86, 0.12), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_crop, anchor_logical_xy=(141.0, 142.0), target_height_logical=54.0, sprite_anchor_uv=(0.14, 0.12), out_path=parts / "arm_right.png")
    place_sprite_on_canvas(head_crop, anchor_logical_xy=(128.0, 140.0), target_height_logical=64.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "head.png")
    place_sprite_on_canvas(back_hair_crop, anchor_logical_xy=(128.0, 144.0), target_width_logical=68.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "back_hair.png")
    place_sprite_on_canvas(hair_front_crop, anchor_logical_xy=(128.0, 66.0), target_width_logical=100.0, sprite_anchor_uv=(0.50, 0.08), out_path=parts / "hair_front.png")
    place_sprite_on_canvas(fascinator_crop, anchor_logical_xy=(152.0, 74.0), target_width_logical=36.0, sprite_anchor_uv=(0.50, 0.50), out_path=char_dir / "seasonal" / "christmas" / "candy_fascinator.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=QColor("#E11D48"),
        iris_bottom=QColor("#6EE7B7"),
        ink_color=QColor("#4C0519"),
        brow_color=QColor("#9F1239"),
        eye_dx=13.5,
        eye_y=110.5,
        eye_rx=6.2,
        eye_ry=6.8,
        brow_y=100.0,
        mouth_y=124.5,
        cheek_dx=18.5,
        cheek_y=117.5,
        cheek_color=QColor("#FB7185"),
    )
    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "back_accessories": {"image": "parts/back_accessories.png", "z": 24, "parent": "body", "pivot": [128, 154], "slot": "back_accessories", "swing_lag": 0.28},
        "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 114], "slot": "back_hair", "swing_lag": 0.14},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118, 198], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138, 198], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 58, "parent": "body", "pivot": [111, 144], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 58, "parent": "body", "pivot": [145, 144], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 170], "slot": "body"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 136], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 115], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 110], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 100], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 124], "slot": "mouth"},
        "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 84], "slot": "hair_front"},
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id="peppermint",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["candy_fairy_wings", "peppermint_swirls", "ruby_eyes", "candy_dress"]},
        parts_meta=parts_meta,
        animation_profile={"preset": "bouncy_chibi", "blink_interval_ms": [2800, 4800], "blink_duration_ms": 135, "breath_period_ms": 2300, "idle_amplitude": 1.0, "bounce_scale": 1.0, "idle_continuous": False},
        seasonal_attachments={"candy_fascinator": {"image": "seasonal/christmas/candy_fascinator.png", "parent": "head", "z": 120, "pivot": [152, 74], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.26}},
        description=spec.description,
        tagline=spec.tagline,
        author="Desktop Buddy (Phase 06.1 Production Art)",
        art_style="hybrid_2_5d_chibi",
    )


def build_lumi_production(out_root: Path, artifact_root: Path) -> Path:
    """Assemble Lumi (gentle winter angel) production pack from her 2x3 modular sheet."""
    spec = get_expansion_character_spec("lumi")
    assert spec is not None
    char_dir = out_root / "lumi"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5, anchor_y=232.0)

    sheet = artifact_root / "lumi_sprite_sheet_1797940777163.jpg"
    rgba = extract_rgba_from_white_bg(sheet, white_thresh=236, chroma_thresh=18)

    head_crop = crop_component(rgba, (80, 76, 334, 344), isolate_largest=True)
    halo_crop = crop_component(rgba, (530, 44, 720, 122), isolate_largest=False)
    hair_front_crop = crop_component(rgba, (506, 124, 744, 308), isolate_largest=False)
    sprig_l = crop_component(rgba, (534, 326, 618, 396), isolate_largest=True)
    sprig_r = crop_component(rgba, (628, 326, 714, 396), isolate_largest=True)
    wings_crop = crop_component(rgba, (898, 82, 1182, 196), isolate_largest=False)
    back_hair_crop = crop_component(rgba, (936, 234, 1142, 390), isolate_largest=True)
    torso_crop, leg_l_crop, leg_r_crop = _split_body_and_legs(crop_component(rgba, (84, 452, 332, 796), isolate_largest=True))
    arm_l_crop = crop_component(rgba, (524, 524, 684, 738), isolate_largest=True)
    arm_r_crop = crop_component(rgba, (980, 524, 1140, 738), isolate_largest=True)

    wreath_canvas = QImage(220, 96, QImage.Format.Format_ARGB32_Premultiplied)
    wreath_canvas.fill(Qt.GlobalColor.transparent)
    pw = QPainter(wreath_canvas)
    pw.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pw.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    pw.setPen(QPen(QColor("#7DD3FC"), 3.2))
    pw.setBrush(Qt.BrushStyle.NoBrush)
    pw.drawArc(24, 18, 172, 60, 0, 360 * 16)
    pw.drawImage(14, 14, sprig_l.scaled(88, 68, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    pw.drawImage(118, 14, sprig_r.scaled(88, 68, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    pw.setPen(QPen(QColor("#B45309"), 1.6))
    pw.setBrush(QColor("#FDE68A"))
    pw.drawEllipse(QPointF(110.0, 18.0), 6.0, 6.0)
    pw.end()
    wreath_crop = tight_alpha_crop(wreath_canvas)

    place_sprite_on_canvas(leg_l_crop, anchor_logical_xy=(119.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.56, 1.0), out_path=parts / "leg_left.png")
    place_sprite_on_canvas(leg_r_crop, anchor_logical_xy=(136.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.44, 1.0), out_path=parts / "leg_right.png")
    place_sprite_on_canvas(torso_crop, anchor_logical_xy=(128.0, 203.0), target_height_logical=70.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(wings_crop, anchor_logical_xy=(128.0, 162.0), target_width_logical=108.0, sprite_anchor_uv=(0.50, 0.90), out_path=parts / "back_accessories.png")
    place_sprite_on_canvas(arm_l_crop, anchor_logical_xy=(114.0, 142.0), target_height_logical=54.0, sprite_anchor_uv=(0.86, 0.12), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_crop, anchor_logical_xy=(142.0, 142.0), target_height_logical=54.0, sprite_anchor_uv=(0.14, 0.12), out_path=parts / "arm_right.png")
    place_sprite_on_canvas(head_crop, anchor_logical_xy=(128.0, 141.0), target_height_logical=69.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "head.png")
    place_sprite_on_canvas(back_hair_crop, anchor_logical_xy=(128.0, 146.0), target_width_logical=72.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "back_hair.png")
    place_sprite_on_canvas(hair_front_crop, anchor_logical_xy=(128.0, 62.5), target_width_logical=78.0, sprite_anchor_uv=(0.50, 0.04), out_path=parts / "hair_front.png")
    place_sprite_on_canvas(halo_crop, anchor_logical_xy=(128.0, 49.0), target_width_logical=54.0, sprite_anchor_uv=(0.50, 0.56), out_path=parts / "head_decoration.png")
    place_sprite_on_canvas(wreath_crop, anchor_logical_xy=(128.0, 55.0), target_width_logical=58.0, sprite_anchor_uv=(0.50, 0.55), out_path=char_dir / "seasonal" / "christmas" / "starlight_wreath.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=QColor("#0284C7"),
        iris_bottom=QColor("#BAE6FD"),
        ink_color=QColor("#334155"),
        brow_color=QColor("#475569"),
        eye_dx=13.5,
        eye_y=111.0,
        eye_rx=6.0,
        eye_ry=6.5,
        brow_y=100.5,
        mouth_y=124.0,
        cheek_dx=18.5,
        cheek_y=117.5,
        cheek_color=QColor("#F9A8D4"),
    )
    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "back_accessories": {"image": "parts/back_accessories.png", "z": 24, "parent": "body", "pivot": [128, 154], "slot": "back_accessories", "swing_lag": 0.28},
        "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 114], "slot": "back_hair", "swing_lag": 0.14},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118, 198], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138, 198], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 46, "parent": "body", "pivot": [112, 146], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 46, "parent": "body", "pivot": [144, 146], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 170], "slot": "body"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 136], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 115], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 107], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 97], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 121], "slot": "mouth"},
        "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 84], "slot": "hair_front"},
        "head_decoration": {"image": "parts/head_decoration.png", "z": 108, "parent": "head", "pivot": [128, 56], "slot": "head_decoration"},
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id="lumi",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["winter_angel_wings", "golden_halo", "pearl_palette", "fur_coat"]},
        parts_meta=parts_meta,
        animation_profile={"preset": "composed_grace", "blink_interval_ms": [2800, 4800], "blink_duration_ms": 135, "breath_period_ms": 2300, "idle_amplitude": 1.0, "bounce_scale": 1.0, "idle_continuous": False},
        seasonal_attachments={"starlight_wreath": {"image": "seasonal/christmas/starlight_wreath.png", "parent": "head", "z": 120, "pivot": [128, 62], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.24}},
        description=spec.description,
        tagline=spec.tagline,
        author="Desktop Buddy (Phase 06.1 Production Art)",
        art_style="hybrid_2_5d_chibi",
    )


def build_holly_production(out_root: Path, artifact_root: Path) -> Path:
    """Assemble Holly (reindeer girl) production pack from her 2x3 modular sheet."""
    spec = get_expansion_character_spec("holly")
    assert spec is not None
    char_dir = out_root / "holly"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5, anchor_y=232.0)

    sheet = artifact_root / "holly_sprite_sheet_1797940856614.jpg"
    rgba = extract_rgba_from_white_bg(sheet, white_thresh=236, chroma_thresh=18)

    head_crop = crop_component(rgba, (96, 88, 318, 336), isolate_largest=True)
    # Extract reindeer ears + antlers strictly excluding chestnut bangs below (556..688, y>=196)
    ea_zone = keep_polygon_region(
        rgba,
        [(460.0, 30.0), (786.0, 30.0), (786.0, 224.0), (688.0, 224.0), (688.0, 194.0), (556.0, 194.0), (556.0, 224.0), (460.0, 224.0)],
    )
    ears_antlers_crop = crop_component(ea_zone, (460, 30, 786, 224), isolate_largest=False)
    hair_front_crop = crop_component(rgba, (520, 200, 716, 390), isolate_largest=True)
    holly_bells_crop = crop_component(rgba, (1054, 50, 1184, 176), isolate_largest=True)
    back_hair_crop = crop_component(rgba, (914, 202, 1164, 372), isolate_largest=True)
    torso_crop, leg_l_crop, leg_r_crop = _split_body_and_legs(crop_component(rgba, (114, 460, 298, 798), isolate_largest=True))
    arm_l_crop = crop_component(rgba, (550, 506, 684, 744), isolate_largest=True)
    arm_r_crop = crop_component(rgba, (980, 506, 1112, 744), isolate_largest=True)

    place_sprite_on_canvas(leg_l_crop, anchor_logical_xy=(119.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.56, 1.0), out_path=parts / "leg_left.png")
    place_sprite_on_canvas(leg_r_crop, anchor_logical_xy=(136.5, 232.0), target_height_logical=42.0, sprite_anchor_uv=(0.44, 1.0), out_path=parts / "leg_right.png")
    place_sprite_on_canvas(torso_crop, anchor_logical_xy=(128.0, 203.0), target_height_logical=70.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(arm_l_crop, anchor_logical_xy=(114.0, 141.0), target_height_logical=54.0, sprite_anchor_uv=(0.86, 0.12), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_crop, anchor_logical_xy=(142.0, 141.0), target_height_logical=54.0, sprite_anchor_uv=(0.14, 0.12), out_path=parts / "arm_right.png")
    place_sprite_on_canvas(head_crop, anchor_logical_xy=(128.0, 141.0), target_height_logical=64.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "head.png")
    place_sprite_on_canvas(back_hair_crop, anchor_logical_xy=(128.0, 146.0), target_width_logical=78.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "back_hair.png")
    place_sprite_on_canvas(hair_front_crop, anchor_logical_xy=(128.0, 74.0), target_width_logical=66.0, sprite_anchor_uv=(0.50, 0.08), out_path=parts / "hair_front.png")
    place_sprite_on_canvas(ears_antlers_crop, anchor_logical_xy=(128.0, 92.0), target_width_logical=104.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "head_decoration.png")
    place_sprite_on_canvas(holly_bells_crop, anchor_logical_xy=(150.0, 62.0), target_width_logical=36.0, sprite_anchor_uv=(0.50, 0.50), out_path=char_dir / "seasonal" / "christmas" / "holly_bells.png")

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=QColor("#D97706"),
        iris_bottom=QColor("#FDE68A"),
        ink_color=QColor("#451A03"),
        brow_color=QColor("#5C2D16"),
        eye_dx=13.5,
        eye_y=111.0,
        eye_rx=6.2,
        eye_ry=6.8,
        brow_y=100.5,
        mouth_y=125.0,
        cheek_dx=18.5,
        cheek_y=118.0,
        cheek_color=QColor("#FB7185"),
    )
    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 114], "slot": "back_hair", "swing_lag": 0.14},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118, 198], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138, 198], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 46, "parent": "body", "pivot": [112, 146], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 46, "parent": "body", "pivot": [144, 146], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 170], "slot": "body"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 136], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 118], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 111], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 100], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile", "z": 90, "parent": "head", "pivot": [128, 125], "slot": "mouth"},
        "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 84], "slot": "hair_front"},
        "head_decoration": {"image": "parts/head_decoration.png", "z": 108, "parent": "head", "pivot": [128, 66], "slot": "head_decoration"},
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id="holly",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["reindeer_antlers", "reindeer_ears", "jingle_scarf", "crimson_dress"]},
        parts_meta=parts_meta,
        animation_profile={"preset": "bouncy_chibi", "blink_interval_ms": [2800, 4800], "blink_duration_ms": 135, "breath_period_ms": 2300, "idle_amplitude": 1.0, "bounce_scale": 1.0, "idle_continuous": False},
        seasonal_attachments={"holly_bells": {"image": "seasonal/christmas/holly_bells.png", "parent": "head", "z": 120, "pivot": [150, 62], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.24}},
        description=spec.description,
        tagline=spec.tagline,
        author="Desktop Buddy (Phase 06.1 Production Art)",
        art_style="hybrid_2_5d_chibi",
    )


def _recolor_sleeve_cap_to_charcoal(img: QImage) -> QImage:
    """Convert exposed flesh-tone shoulder socket pixels on sleeve top to haori charcoal."""
    out = img.copy()
    w, h = out.width(), out.height()
    limit_y = int(h * 0.34)
    fill = QColor(36, 36, 44)
    for y in range(limit_y):
        for x in range(w):
            c = out.pixelColor(x, y)
            if c.alpha() > 20 and c.red() > 195 and c.green() > 155 and c.blue() > 125 and (c.red() - c.blue()) > 14:
                fill.setAlpha(c.alpha())
                out.setPixelColor(x, y, fill)
    return out


def build_obanai_production(out_root: Path, artifact_root: Path) -> Path:
    """Assemble Obanai Iguro production pack from his 2x3 modular sprite sheet."""
    spec = get_expansion_character_spec("obanai")
    assert spec is not None
    char_dir = out_root / "obanai"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=42.0, ry=10.5, anchor_y=232.0)

    sheet = artifact_root / "serpent_tamer_chibi_sprite_sheet_1797941189436.jpg"
    rgba = extract_rgba_from_white_bg(sheet, white_thresh=236, chroma_thresh=18)

    head_crop = crop_component(rgba, (90, 90, 326, 344), isolate_largest=True)
    hair_front_crop = crop_component(rgba, (496, 50, 748, 282), isolate_largest=True)
    winter_cap_crop = crop_component(rgba, (540, 288, 706, 392), isolate_largest=True)
    back_hair_crop = crop_component(rgba, (926, 50, 1152, 276), isolate_largest=True)
    snake_crop = crop_component(rgba, (986, 288, 1100, 392), isolate_largest=True)
    torso_crop, leg_l_crop, leg_r_crop = _split_body_and_legs(
        crop_component(rgba, (114, 464, 302, 808), isolate_largest=True),
        cut_ratio=0.72,
    )
    arm_l_crop = _recolor_sleeve_cap_to_charcoal(crop_component(rgba, (524, 496, 704, 754), isolate_largest=True))
    arm_r_crop = _recolor_sleeve_cap_to_charcoal(crop_component(rgba, (960, 496, 1140, 754), isolate_largest=True))

    place_sprite_on_canvas(leg_l_crop, anchor_logical_xy=(119.5, 232.0), target_height_logical=40.0, sprite_anchor_uv=(0.56, 1.0), out_path=parts / "leg_left.png")
    place_sprite_on_canvas(leg_r_crop, anchor_logical_xy=(136.5, 232.0), target_height_logical=40.0, sprite_anchor_uv=(0.44, 1.0), out_path=parts / "leg_right.png")
    place_sprite_on_canvas(torso_crop, anchor_logical_xy=(128.0, 206.0), target_height_logical=72.0, sprite_anchor_uv=(0.50, 1.0), out_path=parts / "body.png")
    place_sprite_on_canvas(arm_l_crop, anchor_logical_xy=(116.0, 141.5), target_height_logical=54.0, sprite_anchor_uv=(0.86, 0.14), out_path=parts / "arm_left.png")
    place_sprite_on_canvas(arm_r_crop, anchor_logical_xy=(140.0, 141.5), target_height_logical=54.0, sprite_anchor_uv=(0.14, 0.14), out_path=parts / "arm_right.png")
    place_sprite_on_canvas(snake_crop, anchor_logical_xy=(105.5, 141.5), target_width_logical=27.0, sprite_anchor_uv=(0.50, 0.65), out_path=parts / "back_snake.png")
    place_sprite_on_canvas(head_crop, anchor_logical_xy=(128.0, 140.0), target_height_logical=64.0, sprite_anchor_uv=(0.50, 0.96), out_path=parts / "head.png")
    place_sprite_on_canvas(back_hair_crop, anchor_logical_xy=(128.0, 134.0), target_width_logical=70.0, sprite_anchor_uv=(0.50, 0.94), out_path=parts / "back_hair.png")
    place_sprite_on_canvas(hair_front_crop, anchor_logical_xy=(128.0, 68.0), target_width_logical=72.0, sprite_anchor_uv=(0.50, 0.06), out_path=parts / "hair_front.png")
    place_sprite_on_canvas(winter_cap_crop, anchor_logical_xy=(126.0, 74.0), target_width_logical=62.0, sprite_anchor_uv=(0.50, 0.85), out_path=char_dir / "seasonal" / "christmas" / "winter_cap.png")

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
        eye_y=103.5,
        eye_rx=6.1,
        eye_ry=6.5,
        brow_y=93.0,
        mouth_y=124.5,
        cheek_dx=18.5,
        cheek_y=110.5,
        mouth_style="bandaged",
    )
    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "back_hair": {"image": "parts/back_hair.png", "z": 28, "parent": "head", "pivot": [128, 108], "slot": "back_hair", "swing_lag": 0.14},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118, 198], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138, 198], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 46, "parent": "body", "pivot": [112, 146], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 46, "parent": "body", "pivot": [144, 146], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 168], "slot": "body"},
        "back_accessories": {"image": "parts/back_snake.png", "z": 64, "parent": "body", "pivot": [104, 140], "slot": "back_accessories", "swing_lag": 0.2},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 134], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, 110], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, 103], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, 93], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "neutral", "z": 90, "parent": "head", "pivot": [128, 121], "slot": "mouth"},
        "hair_front": {"image": "parts/hair_front.png", "z": 100, "parent": "head", "pivot": [128, 82], "slot": "hair_front"},
    }
    return assemble_manifest_and_preview(
        char_dir,
        char_id="obanai",
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": ["heterochromia_eyes", "face_bandages", "white_snake", "striped_haori"]},
        parts_meta=parts_meta,
        animation_profile={"preset": "composed_grace", "blink_interval_ms": [3400, 5600], "blink_duration_ms": 130, "breath_period_ms": 2700, "idle_amplitude": 0.78, "bounce_scale": 0.72, "idle_continuous": False},
        seasonal_attachments={"winter_cap": {"image": "seasonal/christmas/winter_cap.png", "parent": "head", "z": 120, "pivot": [126, 70], "offset": [0.0, 0.0], "rotation": -4.0, "scale": 1.0, "swing_lag": 0.14}},
        description=spec.description,
        tagline=spec.tagline,
        author="Desktop Buddy (Phase 06.1 Production Art)",
        art_style="hybrid_2_5d_chibi",
    )
