"""Phase 06.1 surgical layer extraction & hidden-region reconstruction for Mitsuri, Nezuko, and Yuki.

Repairs the three partial Phase 06 character packs directly from their approved illustrations
without hiding body parts, ensuring seamless animation across head tilt, upward surprised,
wide arm swings, and sad squash poses.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, Qt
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

from scripts.phase06_core import (
    assemble_manifest_and_preview,
    draw_expression_suite,
    draw_festive_bow,
    draw_santa_hat_overlay,
    draw_shadow_layer,
    erase_polygon_region,
    extract_rgba_from_white_bg,
    inpaint_face_features,
    keep_polygon_region,
    paint_soft_ellipse_fill,
    place_mapped_layer,
)


def _feather_inpaint_bounded(
    head_rgba: QImage,
    *,
    skin_rgb: tuple[int, int, int],
    eye_l_xy: tuple[float, float],
    eye_r_xy: tuple[float, float],
    mouth_xy: tuple[float, float] | None,
    eye_rx: float,
    eye_ry: float,
    brow_dy: float = -46.0,
    max_y: float | None = None,
) -> QImage:
    """Erase eyes/brows cleanly with optional lower-y clip so features like Nezuko's muzzle stay crisp."""
    out = head_rgba.copy()
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    if max_y is not None:
        p.setClipRect(0.0, 0.0, float(out.width()), float(max_y))
    r, g, b = skin_rgb

    def _oval(cx: float, cy: float, rx: float, ry: float) -> None:
        grad = QRadialGradient(cx, cy, max(rx, ry))
        grad.setColorAt(0.0, QColor(r, g, b, 255))
        grad.setColorAt(0.78, QColor(r, g, b, 255))
        grad.setColorAt(1.0, QColor(r, g, b, 0))
        p.setBrush(grad)
        p.drawEllipse(QPointF(cx, cy), rx, ry)

    _oval(eye_l_xy[0], eye_l_xy[1], eye_rx, eye_ry)
    _oval(eye_r_xy[0], eye_r_xy[1], eye_rx, eye_ry)
    _oval(eye_l_xy[0], eye_l_xy[1] + brow_dy, eye_rx * 0.96, 24.0)
    _oval(eye_r_xy[0], eye_r_xy[1] + brow_dy, eye_rx * 0.96, 24.0)
    if mouth_xy is not None:
        _oval(mouth_xy[0], mouth_xy[1], 36.0, 22.0)
    p.end()
    return out


def _drop_dust_islands(rgba_img: QImage, *, min_ratio: float = 0.03) -> QImage:
    """Remove tiny disconnected stray specks/splinters while keeping multi-part symmetrical components."""
    from collections import deque

    rgba = rgba_img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    buf = bytearray(rgba.constBits())
    comp_id = [-1] * (w * h)
    sizes: list[int] = []
    for y in range(h):
        for x in range(w):
            idx = y * w + x
            if comp_id[idx] != -1 or buf[idx * 4 + 3] < 10:
                continue
            cid = len(sizes)
            q = deque([(x, y)])
            comp_id[idx] = cid
            cnt = 0
            while q:
                px, py = q.popleft()
                cnt += 1
                for nx, ny in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        ni = ny * w + nx
                        if comp_id[ni] == -1 and buf[ni * 4 + 3] >= 10:
                            comp_id[ni] = cid
                            q.append((nx, ny))
            sizes.append(cnt)
    if not sizes:
        return rgba_img
    thresh = max(80, int(max(sizes) * min_ratio))
    keep = {cid for cid, sz in enumerate(sizes) if sz >= thresh}
    for i in range(w * h):
        if comp_id[i] not in keep:
            buf[i * 4 : i * 4 + 4] = b"\x00\x00\x00\x00"
    out = QImage(bytes(buf), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    return out.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def _erase_orange_hair_cuff(rgba_img: QImage, *, is_left: bool) -> QImage:
    """Strip any stray flame-orange hair curl near Nezuko's kimono wrist/fingers cleanly."""
    rgba = rgba_img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    buf = bytearray(rgba.constBits())
    for y in range(620, min(h, 666)):
        for x in range(w):
            if is_left and not (230 <= x <= 312):
                continue
            if not is_left and not (712 <= x <= 794):
                continue
            off = (y * w + x) * 4
            if buf[off + 3] == 0:
                continue
            r, g, b = buf[off], buf[off + 1], buf[off + 2]
            if r - b >= 48 and g < 145:
                buf[off : off + 4] = b"\x00\x00\x00\x00"
    out = QImage(bytes(buf), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    return out.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def _draw_closed_poly(img: QImage, pts: list[tuple[float, float]], brush: QColor | QLinearGradient, outline: QColor | None = None, pen_w: float = 4.0) -> None:
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if outline is not None:
        p.setPen(QPen(outline, pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    else:
        p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(brush)
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
    p.end()


def _finalize_segmented_pack(
    *,
    spec: Any,
    char_dir: Path,
    char_id: str,
    src_cx: float,
    src_y_feet: float,
    scale: float,
    eye_l_src: tuple[float, float],
    eye_r_src: tuple[float, float],
    mouth_src: tuple[float, float] | None,
    chin_y_src: float,
    shoulder_l_256: tuple[float, float],
    shoulder_r_256: tuple[float, float],
    hem_y_src: float,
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
    has_back_hair: bool = False,
    back_hair_pivot: list[float] | None = None,
    back_hair_lag: float = 0.14,
    has_back_acc: bool = False,
    back_acc_pivot: list[float] | None = None,
    back_acc_lag: float = 0.28,
    seasonal_attachments: dict[str, Any],
) -> Path:
    parts = char_dir / "parts"

    def _to_256(sx: float, sy: float) -> tuple[float, float]:
        return (128.0 + (sx - src_cx) * scale, 232.0 - (src_y_feet - sy) * scale)

    eye_mid = _to_256((eye_l_src[0] + eye_r_src[0]) * 0.5, (eye_l_src[1] + eye_r_src[1]) * 0.5)
    eye_dx = abs(eye_r_src[0] - eye_l_src[0]) * 0.5 * scale
    mouth_y = _to_256(mouth_src[0], mouth_src[1])[1] if mouth_src is not None else eye_mid[1] + 15.0

    eye_vars, brow_vars, mouth_vars, cheek_vars = draw_expression_suite(
        parts,
        eye_style="anime",
        iris_top=iris_top,
        iris_bottom=iris_bottom,
        ink_color=ink_color,
        brow_color=brow_color,
        eye_dx=eye_dx,
        eye_y=eye_mid[1],
        eye_rx=6.2,
        eye_ry=7.0,
        brow_y=eye_mid[1] - 10.5,
        mouth_y=mouth_y,
        cheek_dx=eye_dx + 4.5,
        cheek_y=eye_mid[1] + 8.5,
        mouth_style=mouth_style,
    )

    hem_256_y = _to_256(src_cx, hem_y_src)[1]
    head_pivot_y = _to_256(src_cx, chin_y_src + 4.0)[1]
    parts_meta: dict[str, Any] = {
        "ground_shadow": {"image": "parts/shadow.png", "z": 10, "parent": "ground", "pivot": [128, 232], "slot": "shadow"},
        "leg_left": {"image": "parts/leg_left.png", "z": 40, "parent": "root", "pivot": [118.0, round(hem_256_y, 1)], "slot": "leg_left"},
        "leg_right": {"image": "parts/leg_right.png", "z": 40, "parent": "root", "pivot": [138.0, round(hem_256_y, 1)], "slot": "leg_right"},
        "arm_left": {"image": "parts/arm_left.png", "z": 46, "parent": "body", "pivot": [round(shoulder_l_256[0], 1), round(shoulder_l_256[1], 1)], "slot": "arm_left"},
        "arm_right": {"image": "parts/arm_right.png", "z": 46, "parent": "body", "pivot": [round(shoulder_r_256[0], 1), round(shoulder_r_256[1], 1)], "slot": "arm_right"},
        "body": {"image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, round((head_pivot_y + hem_256_y) * 0.5, 1)], "slot": "body"},
        "head": {"image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, round(head_pivot_y, 1)], "slot": "head"},
        "cheeks": {"variants": cheek_vars, "default_variant": "soft", "z": 76, "parent": "head", "pivot": [128, round(eye_mid[1] + 8.0, 1)], "slot": "cheeks"},
        "eyes": {"variants": eye_vars, "default_variant": "neutral", "z": 80, "parent": "head", "pivot": [128, round(eye_mid[1], 1)], "slot": "eyes"},
        "eyebrows": {"variants": brow_vars, "default_variant": "neutral", "z": 85, "parent": "head", "pivot": [128, round(eye_mid[1] - 10.0, 1)], "slot": "eyebrows"},
        "mouth": {"variants": mouth_vars, "default_variant": "smile" if mouth_style == "standard" else "neutral", "z": 90, "parent": "head", "pivot": [128, round(mouth_y, 1)], "slot": "mouth"},
    }
    if has_back_acc:
        parts_meta["back_accessories"] = {
            "image": "parts/back_accessories.png",
            "z": 24,
            "parent": "body",
            "pivot": back_acc_pivot or [108, 178],
            "slot": "back_accessories",
            "swing_lag": back_acc_lag,
        }
    if has_back_hair:
        parts_meta["back_hair"] = {
            "image": "parts/back_hair.png",
            "z": 28,
            "parent": "head",
            "pivot": back_hair_pivot or [128, 110],
            "slot": "back_hair",
            "swing_lag": back_hair_lag,
        }

    return assemble_manifest_and_preview(
        char_dir,
        char_id=char_id,
        display_name=spec.display_name,
        category=spec.category,
        base_profile_id=spec.base_ts_profile_id,
        identity={"universe": spec.universe, "species_or_form": spec.species_or_form, "visual_traits": visual_traits},
        parts_meta=parts_meta,
        animation_profile={
            "preset": anim_preset,
            "blink_interval_ms": blink_interval_ms,
            "blink_duration_ms": 135,
            "breath_period_ms": 2400,
            "idle_amplitude": idle_amp,
            "bounce_scale": bounce_scale,
            "idle_continuous": False,
        },
        seasonal_attachments=seasonal_attachments,
        description=spec.description,
        tagline=spec.tagline,
    )


def build_mitsuri_repaired(out_root: Path, artifact_root: Path, spec: Any) -> Path:
    """Repair Mitsuri twin braids, hidden shoulder fabric, and clean haori sleeve extraction."""
    char_dir = out_root / "mitsuri"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=44.0, ry=11.0, anchor_y=232.0)

    rgba = extract_rgba_from_white_bg(
        artifact_root / "mitsuri_chibi_sprite_1797855350457.jpg",
        white_thresh=238,
        chroma_thresh=18,
        extra_seed_points=((372, 520), (656, 520)),
    )
    src_cx, src_y0, src_y_feet = 510.0, 72.0, 984.0
    scale = 184.0 / float(src_y_feet - src_y0)

    # 1. Back hair: keep full twin braids from y=250 behind ears/cheeks all the way down to y=745,
    #    avoiding the center head & avoiding the haori sleeves/torso entirely.
    braid_polys = [
        [(195.0, 260.0), (355.0, 260.0), (392.0, 428.0), (384.0, 488.0), (344.0, 545.0), (306.0, 622.0), (296.0, 742.0), (195.0, 742.0)],
        [(665.0, 260.0), (825.0, 260.0), (825.0, 742.0), (724.0, 742.0), (714.0, 622.0), (676.0, 545.0), (636.0, 488.0), (628.0, 428.0)],
    ]
    bh_layer = keep_polygon_region(rgba, braid_polys[0])
    p_bh = QPainter(bh_layer)
    p_bh.drawImage(0, 0, keep_polygon_region(rgba, braid_polys[1]))
    p_bh.end()
    bh_layer = erase_polygon_region(bh_layer, [(298.0, 535.0), (726.0, 535.0), (726.0, 750.0), (298.0, 750.0)])
    bh_layer = erase_polygon_region(bh_layer, [(220.0, 636.0), (318.0, 636.0), (318.0, 675.0), (220.0, 675.0)])
    bh_layer = erase_polygon_region(bh_layer, [(706.0, 636.0), (804.0, 636.0), (804.0, 675.0), (706.0, 675.0)])
    bh_layer = erase_polygon_region(bh_layer, [(332.0, 485.0), (692.0, 485.0), (692.0, 565.0), (332.0, 565.0)])
    pink_grad = QLinearGradient(510.0, 320.0, 510.0, 430.0)
    pink_grad.setColorAt(0.0, QColor("#F8BDD0"))
    pink_grad.setColorAt(0.6, QColor("#F19AB6"))
    pink_grad.setColorAt(1.0, QColor("#E489A6"))
    p_br = QPainter(bh_layer)
    p_br.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p_br.setPen(Qt.PenStyle.NoPen)
    p_br.setBrush(pink_grad)
    p_br.drawEllipse(QPointF(374.0, 386.0), 30.0, 34.0)
    p_br.drawEllipse(QPointF(646.0, 386.0), 30.0, 34.0)
    p_br.drawEllipse(QPointF(510.0, 398.0), 86.0, 18.0)
    p_br.end()
    p_restamp = QPainter(bh_layer)
    p_restamp.drawImage(0, 0, keep_polygon_region(rgba, [(220.0, 340.0), (376.0, 340.0), (376.0, 484.0), (220.0, 484.0)]))
    p_restamp.drawImage(0, 0, keep_polygon_region(rgba, [(644.0, 340.0), (800.0, 340.0), (800.0, 484.0), (644.0, 484.0)]))
    p_restamp.end()
    bh_layer = erase_polygon_region(bh_layer, [(332.0, 485.0), (692.0, 485.0), (692.0, 565.0), (332.0, 565.0)])
    bh_layer = _drop_dust_islands(bh_layer, min_ratio=0.05)
    place_mapped_layer(bh_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "back_hair.png")

    # 2. Head: strictly above chin/jaw & front bangs only (erase lower cheek/braid overlaps outside face contour!)
    head_poly = [
        (0.0, 0.0), (1024.0, 0.0), (1024.0, 368.0),
        (686.0, 388.0), (642.0, 434.0), (546.0, 444.0),
        (474.0, 444.0), (378.0, 434.0), (334.0, 388.0),
        (0.0, 368.0),
    ]
    head_raw = keep_polygon_region(rgba, head_poly)
    # Trim any outer side-braid bumps on head below y=320 outside ears/cheeks
    head_raw = erase_polygon_region(head_raw, [(0.0, 315.0), (336.0, 315.0), (350.0, 460.0), (0.0, 460.0)])
    head_raw = erase_polygon_region(head_raw, [(684.0, 315.0), (1024.0, 315.0), (1024.0, 460.0), (670.0, 460.0)])
    head_clean = inpaint_face_features(
        head_raw,
        skin_rgb=(253, 231, 214),
        eye_l_xy=(429.0, 333.0),
        eye_r_xy=(590.0, 333.0),
        mouth_xy=(510.0, 396.0),
        eye_rx=48.0,
        eye_ry=46.0,
        mouth_rx=36.0,
        mouth_ry=22.0,
        clear_brows=True,
        brow_dy=-46.0,
    )
    place_mapped_layer(head_clean, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "head.png")

    # 3. Torso + clean white haori shoulders (zero pink braid triangles on shoulders!)
    body_poly = [
        (402.0, 434.0), (618.0, 434.0),
        (618.0, 505.0), (602.0, 625.0), (638.0, 742.0),
        (382.0, 742.0), (418.0, 625.0), (402.0, 505.0),
    ]
    body_layer = keep_polygon_region(rgba, body_poly)
    # Paint clean inner pink braid-stub erase + white haori shoulder reconstruction
    haori_l = QLinearGradient(398.0, 444.0, 442.0, 476.0)
    haori_l.setColorAt(0.0, QColor("#F5F6FA"))
    haori_l.setColorAt(1.0, QColor("#E2E6F0"))
    body_layer = erase_polygon_region(body_layer, [(380.0, 430.0), (434.0, 430.0), (418.0, 478.0), (380.0, 478.0)])
    body_layer = erase_polygon_region(body_layer, [(586.0, 430.0), (640.0, 430.0), (640.0, 478.0), (602.0, 478.0)])
    _draw_closed_poly(body_layer, [(406.0, 456.0), (442.0, 444.0), (432.0, 495.0), (400.0, 492.0)], haori_l, QColor("#3D2434"), 3.5)
    _draw_closed_poly(body_layer, [(578.0, 444.0), (614.0, 456.0), (620.0, 492.0), (588.0, 495.0)], haori_l, QColor("#3D2434"), 3.5)
    # Clean skin neck peg + crisp dark uniform shoulder bridge
    paint_soft_ellipse_fill(body_layer, QPointF(src_cx, 446.0), 28.0, 20.0, QColor(253, 231, 214))
    place_mapped_layer(body_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "body.png")

    # 4. Arms: clean haori sleeves & hands ONLY (excluding every pixel of braids/skirt!)
    arm_l_poly = [
        (398.0, 456.0), (428.0, 456.0), (412.0, 622.0), (385.0, 728.0),
        (242.0, 710.0), (242.0, 646.0), (314.0, 620.0), (370.0, 520.0),
    ]
    arm_r_poly = [
        (592.0, 456.0), (622.0, 456.0), (650.0, 520.0), (706.0, 620.0),
        (778.0, 646.0), (778.0, 710.0), (635.0, 728.0), (608.0, 622.0),
    ]
    arm_l = keep_polygon_region(rgba, arm_l_poly)
    # Erase any green hair tip left inside hand corner around (242..300, 610..652)
    arm_l = erase_polygon_region(arm_l, [(240.0, 595.0), (310.0, 595.0), (298.0, 646.0), (240.0, 646.0)])
    # Paint smooth shaded white haori shoulder cap inside body overlap (z=46 < body z=50)
    cap_grad = QLinearGradient(392.0, 454.0, 434.0, 512.0)
    cap_grad.setColorAt(0.0, QColor("#F5F6FA"))
    cap_grad.setColorAt(1.0, QColor("#DEE2EE"))
    _draw_closed_poly(arm_l, [(386.0, 456.0), (434.0, 456.0), (438.0, 516.0), (378.0, 516.0)], cap_grad)
    place_mapped_layer(arm_l, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_left.png")

    arm_r = keep_polygon_region(rgba, arm_r_poly)
    arm_r = erase_polygon_region(arm_r, [(710.0, 595.0), (780.0, 595.0), (780.0, 646.0), (722.0, 646.0)])
    _draw_closed_poly(arm_r, [(586.0, 456.0), (634.0, 456.0), (642.0, 516.0), (582.0, 516.0)], cap_grad)
    place_mapped_layer(arm_r, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_right.png")

    # 5. Articulated striped legs tucked 32px under skirt hem (y_hem = 738)
    legs_zone = keep_polygon_region(rgba, [(360.0, 706.0), (660.0, 706.0), (660.0, 1024.0), (360.0, 1024.0)])
    # Exclude lower haori corner triangles outside thighs (x < 405 or x > 615 above y=755)
    legs_zone = erase_polygon_region(legs_zone, [(355.0, 702.0), (412.0, 702.0), (402.0, 760.0), (355.0, 760.0)])
    legs_zone = erase_polygon_region(legs_zone, [(608.0, 702.0), (665.0, 702.0), (665.0, 760.0), (618.0, 760.0)])
    place_mapped_layer(keep_polygon_region(legs_zone, [(0.0, 0.0), (src_cx, 0.0), (src_cx, 1024.0), (0.0, 1024.0)]), src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_left.png")
    place_mapped_layer(keep_polygon_region(legs_zone, [(src_cx, 0.0), (1024.0, 0.0), (1024.0, 1024.0), (src_cx, 1024.0)]), src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_right.png")

    draw_festive_bow(char_dir / "seasonal" / "christmas" / "festive_bow.png", cx=100.0, twin_cx=156.0, cy=72.0, c1="#F472B6", c2="#DC2626", scale=0.78)

    def _to256(sx: float, sy: float) -> tuple[float, float]:
        return (128.0 + (sx - src_cx) * scale, 232.0 - (src_y_feet - sy) * scale)

    return _finalize_segmented_pack(
        spec=spec,
        char_dir=char_dir,
        char_id="mitsuri",
        src_cx=src_cx,
        src_y_feet=src_y_feet,
        scale=scale,
        eye_l_src=(429.0, 333.0),
        eye_r_src=(590.0, 333.0),
        mouth_src=(510.0, 396.0),
        chin_y_src=437.0,
        shoulder_l_256=_to256(414.0, 472.0),
        shoulder_r_256=_to256(606.0, 472.0),
        hem_y_src=738.0,
        iris_top=QColor("#16A34A"),
        iris_bottom=QColor("#BEF264"),
        ink_color=QColor("#3D2434"),
        brow_color=QColor("#9D4E6E"),
        anim_preset="bouncy_chibi",
        blink_interval_ms=[2500, 4400],
        idle_amp=1.12,
        bounce_scale=1.16,
        visual_traits=["pink_lime_braids", "moss_green_eyes", "white_haori", "striped_socks"],
        has_back_hair=True,
        back_hair_pivot=[128.0, 114.0],
        back_hair_lag=0.14,
        seasonal_attachments={"festive_bow": {"image": "seasonal/christmas/festive_bow.png", "parent": "head", "z": 120, "pivot": [100.0, 72.0], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.24}},
    )


def build_nezuko_repaired(out_root: Path, artifact_root: Path, spec: Any) -> Path:
    """Repair Nezuko long orange-tipped hair vs. kimono sleeve separation & clean iris inpaint."""
    char_dir = out_root / "nezuko"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=44.0, ry=11.0, anchor_y=232.0)

    rgba = extract_rgba_from_white_bg(
        artifact_root / "nezuko_chibi_sprite_1797855347632.jpg",
        white_thresh=238,
        chroma_thresh=18,
        extra_seed_points=((324, 724), (704, 724)),
    )
    src_cx, src_y0, src_y_feet = 512.0, 104.0, 948.0
    scale = 180.0 / float(src_y_feet - src_y0)

    # 1. Head: spotless face inpaint strictly above green bamboo muzzle (y <= 406) + clean jawline
    head_poly = [
        (0.0, 0.0), (1024.0, 0.0), (1024.0, 412.0),
        (718.0, 418.0), (636.0, 434.0), (546.0, 444.0),
        (478.0, 444.0), (388.0, 434.0), (306.0, 418.0), (0.0, 412.0),
    ]
    head_raw = keep_polygon_region(rgba, head_poly)
    # Trim lower cheek locks below y=412 outside jaw so back_hair owns all lower waving hair cleanly
    head_raw = erase_polygon_region(head_raw, [(0.0, 396.0), (362.0, 396.0), (376.0, 460.0), (0.0, 460.0)])
    head_raw = erase_polygon_region(head_raw, [(662.0, 396.0), (1024.0, 396.0), (1024.0, 460.0), (648.0, 460.0)])
    head_clean = _feather_inpaint_bounded(
        head_raw,
        skin_rgb=(252, 224, 205),
        eye_l_xy=(419.0, 365.0),
        eye_r_xy=(597.0, 366.0),
        mouth_xy=None,
        eye_rx=52.0,
        eye_ry=42.0,
        brow_dy=-46.0,
        max_y=406.0,
    )
    place_mapped_layer(head_clean, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "head.png")

    # 2. Back hair: full flowing waist-length black-to-flame-orange hair BEHIND sleeves & torso (z=28)
    #    Exclude hands/sleeve corners & haori hem triangles cleanly + paint organic scalloped flame tips!
    bh_outer_polys = [
        [(215.0, 375.0), (392.0, 375.0), (376.0, 475.0), (290.0, 616.0), (235.0, 618.0), (215.0, 465.0)],
        [(235.0, 682.0), (292.0, 682.0), (318.0, 725.0), (318.0, 765.0), (235.0, 765.0)],
        [(632.0, 375.0), (809.0, 375.0), (809.0, 465.0), (789.0, 618.0), (734.0, 616.0), (648.0, 475.0)],
        [(732.0, 682.0), (789.0, 682.0), (789.0, 765.0), (706.0, 765.0), (706.0, 725.0)],
    ]
    bh_layer = keep_polygon_region(rgba, bh_outer_polys[0])
    p_bh = QPainter(bh_layer)
    for poly in bh_outer_polys[1:]:
        p_bh.drawImage(0, 0, keep_polygon_region(rgba, poly))
    p_bh.end()
    bh_layer = erase_polygon_region(bh_layer, [(224.0, 618.0), (344.0, 618.0), (344.0, 686.0), (224.0, 686.0)])
    bh_layer = erase_polygon_region(bh_layer, [(680.0, 618.0), (800.0, 618.0), (800.0, 686.0), (680.0, 686.0)])

    hair_grad_l = QLinearGradient(340.0, 405.0, 330.0, 736.0)
    hair_grad_l.setColorAt(0.0, QColor("#2C2224"))
    hair_grad_l.setColorAt(0.58, QColor("#362626"))
    hair_grad_l.setColorAt(0.84, QColor("#C65B38"))
    hair_grad_l.setColorAt(1.0, QColor("#EA7D4B"))
    p_h = QPainter(bh_layer)
    p_h.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p_h.setPen(QPen(QColor("#2E1D27"), 2.4))
    p_h.setBrush(hair_grad_l)
    curtain = QPainterPath()
    curtain.moveTo(318.0, 402.0)
    curtain.lineTo(706.0, 402.0)
    curtain.cubicTo(745.0, 518.0, 756.0, 635.0, 728.0, 734.0)
    curtain.quadTo(708.0, 718.0, 694.0, 738.0)
    curtain.quadTo(672.0, 718.0, 656.0, 730.0)
    curtain.cubicTo(638.0, 708.0, 620.0, 645.0, 608.0, 468.0)
    curtain.lineTo(416.0, 468.0)
    curtain.cubicTo(404.0, 645.0, 386.0, 708.0, 368.0, 730.0)
    curtain.quadTo(352.0, 718.0, 330.0, 738.0)
    curtain.quadTo(316.0, 718.0, 296.0, 734.0)
    curtain.cubicTo(268.0, 635.0, 279.0, 518.0, 318.0, 402.0)
    curtain.closeSubpath()
    p_h.drawPath(curtain)
    p_h.end()

    p_top = QPainter(bh_layer)
    # Re-stamp ONLY clean outer hair tips (avoid erasing behind-arm continuous curtain!)
    clean_outer_l = erase_polygon_region(keep_polygon_region(rgba, bh_outer_polys[0]), [(224.0, 618.0), (344.0, 618.0), (344.0, 686.0), (224.0, 686.0)])
    clean_outer_r = erase_polygon_region(keep_polygon_region(rgba, bh_outer_polys[2]), [(680.0, 618.0), (800.0, 618.0), (800.0, 686.0), (680.0, 686.0)])
    p_top.drawImage(0, 0, clean_outer_l)
    p_top.drawImage(0, 0, keep_polygon_region(rgba, bh_outer_polys[1]))
    p_top.drawImage(0, 0, clean_outer_r)
    p_top.drawImage(0, 0, keep_polygon_region(rgba, bh_outer_polys[3]))
    p_top.end()
    bh_layer = _drop_dust_islands(bh_layer, min_ratio=0.02)
    place_mapped_layer(bh_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "back_hair.png")

    arm_l_poly = [
        (398.0, 446.0), (438.0, 446.0), (426.0, 560.0), (350.0, 654.0),
        (285.0, 682.0), (232.0, 676.0), (232.0, 652.0), (294.0, 622.0), (366.0, 496.0),
    ]
    arm_r_poly = [
        (586.0, 446.0), (626.0, 446.0), (658.0, 496.0), (730.0, 622.0),
        (792.0, 652.0), (792.0, 676.0), (739.0, 682.0), (674.0, 654.0), (598.0, 560.0),
    ]
    haori_cap = QLinearGradient(392.0, 448.0, 412.0, 595.0)
    haori_cap.setColorAt(0.0, QColor("#3F3136"))
    haori_cap.setColorAt(1.0, QColor("#34282C"))

    arm_l = keep_polygon_region(rgba, arm_l_poly)
    _draw_closed_poly(arm_l, [(376.0, 446.0), (434.0, 446.0), (416.0, 582.0), (356.0, 652.0), (326.0, 648.0), (296.0, 622.0), (368.0, 514.0)], haori_cap, QColor("#2E1D27"), 3.2)
    hand_l = keep_polygon_region(rgba, [(230.0, 652.0), (302.0, 652.0), (302.0, 680.0), (230.0, 680.0)])
    p_cuff_l = QPainter(arm_l)
    p_cuff_l.drawImage(0, 0, hand_l)
    p_cuff_l.end()
    arm_l = erase_polygon_region(arm_l, [(240.0, 626.0), (298.0, 626.0), (288.0, 661.0), (240.0, 661.0)])
    arm_l = erase_polygon_region(arm_l, [(342.0, 648.0), (430.0, 648.0), (430.0, 690.0), (342.0, 690.0)])
    arm_l = _drop_dust_islands(arm_l, min_ratio=0.04)
    place_mapped_layer(arm_l, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_left.png")

    arm_r = keep_polygon_region(rgba, arm_r_poly)
    _draw_closed_poly(arm_r, [(590.0, 446.0), (648.0, 446.0), (656.0, 514.0), (728.0, 622.0), (698.0, 648.0), (668.0, 652.0), (608.0, 582.0)], haori_cap, QColor("#2E1D27"), 3.2)
    hand_r = keep_polygon_region(rgba, [(722.0, 652.0), (794.0, 652.0), (794.0, 680.0), (722.0, 680.0)])
    p_cuff_r = QPainter(arm_r)
    p_cuff_r.drawImage(0, 0, hand_r)
    p_cuff_r.end()
    arm_r = erase_polygon_region(arm_r, [(726.0, 626.0), (784.0, 626.0), (784.0, 661.0), (736.0, 661.0)])
    arm_r = erase_polygon_region(arm_r, [(594.0, 648.0), (682.0, 648.0), (682.0, 690.0), (594.0, 690.0)])
    arm_r = _drop_dust_islands(arm_r, min_ratio=0.04)
    place_mapped_layer(arm_r, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_right.png")

    # 4. Clean torso & haori coat body (z=50, no orange locks protruding at shoulders!)
    body_poly = [
        (410.0, 434.0), (614.0, 434.0),
        (606.0, 575.0), (662.0, 745.0), (610.0, 838.0),
        (414.0, 838.0), (362.0, 745.0), (418.0, 575.0),
    ]
    body_layer = keep_polygon_region(rgba, body_poly)
    # Clean any thin inner curl near shoulder collar on chest/haori lapel
    paint_soft_ellipse_fill(body_layer, QPointF(src_cx, 448.0), 28.0, 20.0, QColor(252, 224, 205))
    place_mapped_layer(body_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "body.png")

    # 5. Articulated legs + sandals below kimono hem (y >= 800)
    legs_zone = keep_polygon_region(rgba, [(380.0, 798.0), (644.0, 798.0), (644.0, 1024.0), (380.0, 1024.0)])
    place_mapped_layer(keep_polygon_region(legs_zone, [(0.0, 0.0), (src_cx, 0.0), (src_cx, 1024.0), (0.0, 1024.0)]), src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_left.png")
    place_mapped_layer(keep_polygon_region(legs_zone, [(src_cx, 0.0), (1024.0, 0.0), (1024.0, 1024.0), (src_cx, 1024.0)]), src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_right.png")

    draw_festive_bow(char_dir / "seasonal" / "christmas" / "festive_ribbon.png", cx=152.0, cy=68.0, c1="#DC2626", c2="#FB7185", scale=0.92)

    def _to256(sx: float, sy: float) -> tuple[float, float]:
        return (128.0 + (sx - src_cx) * scale, 232.0 - (src_y_feet - sy) * scale)

    return _finalize_segmented_pack(
        spec=spec,
        char_dir=char_dir,
        char_id="nezuko",
        src_cx=src_cx,
        src_y_feet=src_y_feet,
        scale=scale,
        eye_l_src=(419.0, 367.0),
        eye_r_src=(597.0, 370.0),
        mouth_src=None,
        chin_y_src=435.0,
        shoulder_l_256=_to256(416.0, 472.0),
        shoulder_r_256=_to256(608.0, 472.0),
        hem_y_src=832.0,
        iris_top=QColor("#DB2777"),
        iris_bottom=QColor("#FBCFE8"),
        ink_color=QColor("#2E1D27"),
        brow_color=QColor("#2E1D27"),
        anim_preset="bouncy_chibi",
        blink_interval_ms=[2600, 4600],
        idle_amp=1.08,
        bounce_scale=1.10,
        visual_traits=["pink_kimono", "bamboo_muzzle", "flame_tip_hair", "pink_ribbon"],
        mouth_style="bamboo",
        has_back_hair=True,
        back_hair_pivot=[128.0, 118.0],
        back_hair_lag=0.14,
        seasonal_attachments={"festive_ribbon": {"image": "seasonal/christmas/festive_ribbon.png", "parent": "head", "z": 120, "pivot": [152.0, 68.0], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.24}},
    )


def build_yuki_repaired(out_root: Path, artifact_root: Path, spec: Any) -> Path:
    """Repair Yuki fox tail behind left sleeve/wrist & eliminate arm cut seams."""
    char_dir = out_root / "yuki"
    parts = char_dir / "parts"
    draw_shadow_layer(parts / "shadow.png", rx=44.0, ry=11.0, anchor_y=232.0)

    rgba = extract_rgba_from_white_bg(
        artifact_root / "test_yuki_concept_1797852322726.jpg",
        white_thresh=243,
        chroma_thresh=18,
        extra_seed_points=((370, 532), (664, 520)),
    )
    src_cx, src_y0, src_y_feet = 512.0, 64.0, 984.0
    scale = 184.0 / float(src_y_feet - src_y0)

    # 1. Back accessories: snow-fox tail strictly below hair locks (y >= 468) + smooth rounded seamless fur body without lower skirt edge!
    tail_outer_poly = [
        (195.0, 464.0), (330.0, 464.0), (336.0, 558.0), (298.0, 642.0),
        (280.0, 668.0), (288.0, 698.0), (324.0, 710.0), (370.0, 716.0),
        (395.0, 770.0), (195.0, 770.0),
    ]
    tail_layer = keep_polygon_region(rgba, tail_outer_poly)
    tail_layer = erase_polygon_region(tail_layer, [(280.0, 636.0), (352.0, 636.0), (352.0, 708.0), (280.0, 708.0)])
    tail_layer = erase_polygon_region(tail_layer, [(345.0, 704.0), (425.0, 704.0), (425.0, 775.0), (345.0, 775.0)])
    tail_grad = QLinearGradient(255.0, 560.0, 435.0, 755.0)
    tail_grad.setColorAt(0.0, QColor("#FFFFFF"))
    tail_grad.setColorAt(0.55, QColor("#E7F2FC"))
    tail_grad.setColorAt(1.0, QColor("#C6DCF0"))
    p_tl = QPainter(tail_layer)
    p_tl.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p_tl.setPen(Qt.PenStyle.NoPen)
    p_tl.setBrush(tail_grad)
    tail_fill = QPainterPath()
    tail_fill.moveTo(274.0, 534.0)
    tail_fill.cubicTo(340.0, 536.0, 436.0, 595.0, 438.0, 678.0)
    tail_fill.cubicTo(438.0, 735.0, 380.0, 756.0, 336.0, 752.0)
    tail_fill.cubicTo(290.0, 742.0, 268.0, 695.0, 264.0, 628.0)
    tail_fill.closeSubpath()
    p_tl.drawPath(tail_fill)
    outer_clean = keep_polygon_region(rgba, [(195.0, 464.0), (326.0, 464.0), (328.0, 558.0), (282.0, 642.0), (278.0, 702.0), (342.0, 720.0), (348.0, 756.0), (195.0, 756.0)])
    p_tl.drawImage(0, 0, outer_clean)
    p_tl.end()
    tail_layer = erase_polygon_region(tail_layer, [(340.0, 720.0), (430.0, 720.0), (430.0, 775.0), (340.0, 775.0)])
    tail_layer = _drop_dust_islands(tail_layer, min_ratio=0.10)
    place_mapped_layer(tail_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "back_accessories.png")

    head_poly = [
        (0.0, 0.0), (1024.0, 0.0), (1024.0, 452.0),
        (556.0, 464.0), (468.0, 464.0), (0.0, 452.0),
    ]
    head_raw = keep_polygon_region(rgba, head_poly)
    head_clean = inpaint_face_features(
        head_raw,
        skin_rgb=(254, 227, 215),
        eye_l_xy=(443.0, 344.0),
        eye_r_xy=(577.0, 344.0),
        mouth_xy=(512.0, 399.0),
        eye_rx=48.0,
        eye_ry=46.0,
        mouth_rx=36.0,
        mouth_ry=22.0,
        clear_brows=True,
        brow_dy=-46.0,
    )
    head_clean = _drop_dust_islands(head_clean, min_ratio=0.04)
    place_mapped_layer(head_clean, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "head.png")

    below_head = erase_polygon_region(rgba, [(0.0, 0.0), (1024.0, 0.0), (1024.0, 456.0), (0.0, 456.0)])
    arm_l_poly = [
        (396.0, 468.0), (434.0, 468.0), (420.0, 578.0), (392.0, 678.0),
        (356.0, 720.0), (314.0, 712.0), (308.0, 686.0), (284.0, 672.0),
        (288.0, 650.0), (318.0, 642.0), (354.0, 604.0), (380.0, 548.0),
    ]
    arm_r_poly = [
        (590.0, 468.0), (630.0, 468.0), (672.0, 548.0), (696.0, 668.0),
        (676.0, 718.0), (632.0, 718.0), (608.0, 588.0),
    ]
    sleeve_grad = QLinearGradient(392.0, 464.0, 434.0, 560.0)
    sleeve_grad.setColorAt(0.0, QColor("#D5E7F7"))
    sleeve_grad.setColorAt(1.0, QColor("#B9D5EE"))

    arm_l = keep_polygon_region(below_head, arm_l_poly)
    p_cap_l = QPainter(arm_l)
    p_cap_l.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p_cap_l.setPen(Qt.PenStyle.NoPen)
    p_cap_l.setBrush(sleeve_grad)
    p_cap_l.drawEllipse(QPointF(406.0, 504.0), 26.0, 30.0)
    p_cap_l.drawImage(0, 0, keep_polygon_region(below_head, [(284.0, 520.0), (422.0, 520.0), (416.0, 720.0), (310.0, 720.0), (308.0, 686.0), (284.0, 672.0)]))
    p_cap_l.end()
    arm_l = keep_polygon_region(arm_l, arm_l_poly)
    arm_l = _drop_dust_islands(arm_l, min_ratio=0.08)
    place_mapped_layer(arm_l, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_left.png")

    arm_r = keep_polygon_region(below_head, arm_r_poly)
    p_cap_r = QPainter(arm_r)
    p_cap_r.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p_cap_r.setPen(Qt.PenStyle.NoPen)
    p_cap_r.setBrush(sleeve_grad)
    p_cap_r.drawEllipse(QPointF(618.0, 504.0), 26.0, 30.0)
    p_cap_r.drawImage(0, 0, keep_polygon_region(below_head, [(600.0, 520.0), (706.0, 520.0), (706.0, 722.0), (600.0, 722.0)]))
    p_cap_r.end()
    arm_r = _drop_dust_islands(arm_r, min_ratio=0.08)
    place_mapped_layer(arm_r, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "arm_right.png")

    torso_plus_legs = erase_polygon_region(below_head, tail_outer_poly)
    torso_plus_legs = erase_polygon_region(torso_plus_legs, [(0.0, 450.0), (424.0, 450.0), (412.0, 560.0), (358.0, 650.0), (355.0, 725.0), (0.0, 725.0)])
    torso_plus_legs = erase_polygon_region(torso_plus_legs, [(596.0, 450.0), (1024.0, 450.0), (1024.0, 755.0), (634.0, 755.0), (642.0, 640.0), (610.0, 560.0)])

    body_layer = keep_polygon_region(torso_plus_legs, [(356.0, 444.0), (638.0, 444.0), (638.0, 750.0), (356.0, 750.0)])
    paint_soft_ellipse_fill(body_layer, QPointF(src_cx, 453.0), 28.0, 20.0, QColor(254, 227, 215))
    body_layer = _drop_dust_islands(body_layer, min_ratio=0.05)
    place_mapped_layer(body_layer, src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "body.png")

    # 5. Articulated legs tucked cleanly under kimono skirt hem
    legs_zone = keep_polygon_region(torso_plus_legs, [(370.0, 710.0), (654.0, 710.0), (654.0, 1024.0), (370.0, 1024.0)])
    legs_zone = erase_polygon_region(legs_zone, [(355.0, 706.0), (424.0, 706.0), (424.0, 765.0), (355.0, 765.0)])
    legs_zone = erase_polygon_region(legs_zone, [(600.0, 706.0), (665.0, 706.0), (665.0, 765.0), (600.0, 765.0)])
    place_mapped_layer(keep_polygon_region(legs_zone, [(0.0, 0.0), (src_cx, 0.0), (src_cx, 1024.0), (0.0, 1024.0)]), src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_left.png")
    place_mapped_layer(keep_polygon_region(legs_zone, [(src_cx, 0.0), (1024.0, 0.0), (1024.0, 1024.0), (src_cx, 1024.0)]), src_cx=src_cx, src_y_feet=src_y_feet, scale=scale, out_path=parts / "leg_right.png")

    draw_santa_hat_overlay(char_dir / "seasonal" / "christmas" / "mini_winter_cap.png", cx=128.0, brim_y=72.0, scale=0.56, rot_deg=-4.0)

    def _to256(sx: float, sy: float) -> tuple[float, float]:
        return (128.0 + (sx - src_cx) * scale, 232.0 - (src_y_feet - sy) * scale)

    return _finalize_segmented_pack(
        spec=spec,
        char_dir=char_dir,
        char_id="yuki",
        src_cx=src_cx,
        src_y_feet=src_y_feet,
        scale=scale,
        eye_l_src=(443.0, 344.0),
        eye_r_src=(577.0, 344.0),
        mouth_src=(512.0, 399.0),
        chin_y_src=439.0,
        shoulder_l_256=_to256(414.0, 488.0),
        shoulder_r_256=_to256(610.0, 488.0),
        hem_y_src=742.0,
        iris_top=QColor("#0284C7"),
        iris_bottom=QColor("#BAE6FD"),
        ink_color=QColor("#2C3550"),
        brow_color=QColor("#475569"),
        anim_preset="default_gentle",
        blink_interval_ms=[2900, 4900],
        idle_amp=0.96,
        bounce_scale=0.96,
        visual_traits=["snow_fox_ears", "fluffy_fox_tail", "fur_winter_kimono", "ice_blue_eyes"],
        has_back_acc=True,
        back_acc_pivot=[108.0, 178.0],
        back_acc_lag=0.34,
        seasonal_attachments={"mini_winter_cap": {"image": "seasonal/christmas/mini_winter_cap.png", "parent": "head", "z": 120, "pivot": [128.0, 72.0], "offset": [0.0, 0.0], "rotation": 0.0, "scale": 1.0, "swing_lag": 0.24}},
    )
