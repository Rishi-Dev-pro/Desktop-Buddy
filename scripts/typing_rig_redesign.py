"""Redesign typing arms, multi-pose hand sprites, focused expressions, and grounded keyboard for all 13 characters."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROTO_ROOT = REPO_ROOT / "assets" / "redesign_prototypes"
RIG_ROOT = REPO_ROOT / "assets" / "redesign_rigs"


@dataclass(frozen=True)
class TypingCharacterConfig:
    """Character-exact arm separation, articulated sleeve/hand art, and typing cadence spec."""

    character_id: str
    head_pivot: tuple[float, float]
    chin_y_center: float
    chin_y_edge: float
    neck_half_w: float
    collar_src_y: int
    collar_x_span: tuple[int, int]
    shoulder_l: tuple[float, float]
    shoulder_r: tuple[float, float]
    elbow_l: tuple[float, float]
    elbow_r: tuple[float, float]
    wrist_l: tuple[float, float]
    wrist_r: tuple[float, float]
    arm_slice_y0: int
    arm_slice_y1: int
    torso_seam_l: tuple[int, int]  # (at top y0, at waist y=355)
    torso_seam_r: tuple[int, int]  # (at top y0, at waist y=355)
    sleeve_l: tuple[int, int, int]
    trim_l: tuple[int, int, int]
    cuff_l: tuple[int, int, int]
    sleeve_r: tuple[int, int, int]
    trim_r: tuple[int, int, int]
    cuff_r: tuple[int, int, int]
    skin_rgb: tuple[int, int, int]
    eye_centers: tuple[tuple[float, float], tuple[float, float]]
    eye_top_y: int
    face_box: tuple[int, int, int, int]
    typing_duration_ms: int
    body_lean_ty: float = 2.4
    head_focus_ty: float = 2.0
    head_sway_deg: float = 2.8
    arm_swing_deg: float = 7.5
    hand_tap_px: float = 4.5
    easing: str = "ease_in_out"
    style: str = "chibi"  # "chibi" | "voxel" | "twig"
    pattern: str = "solid"  # "solid" | "checkered" | "striped" | "candy_stripe" | "iced" | "butterfly"
    preserve_hair_mode: str = "none"  # "none" | "nezuko" | "peppermint" | "lumi" | "yuki" | "mitsuri"
    bandage_top_y: int | None = None
    has_muzzle: bool = False
    carrot_nose: bool = False
    # Skirt / kimono flare Y where sleeve transitions outward to wide hem
    flare_start_y: int = 342
    flare_out_px: float = 26.0
    extra_typing_tracks: dict[str, list[float]] | None = None


def _blank_512() -> QImage:
    img = QImage(512, 512, QImage.Format.Format_RGBA8888)
    img.fill(0)
    return img


def _load_rgba(path: Path) -> QImage:
    return QImage(str(path)).convertToFormat(QImage.Format.Format_RGBA8888)


def _save_tight_crop(
    img: QImage,
    out_path: Path,
    *,
    logical_pivot: tuple[float, float],
    pad: int = 2,
) -> tuple[float, float] | None:
    w, h = img.width(), img.height()
    b = img.constBits()
    xs: list[int] = []
    ys: list[int] = []
    for y in range(h):
        row = y * w * 4
        for x in range(w):
            if b[row + x * 4 + 3] > 2:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    x0 = max(0, min(xs) - pad)
    y0 = max(0, min(ys) - pad)
    x1 = min(w - 1, max(xs) + pad)
    y1 = min(h - 1, max(ys) + pad)
    cw = (x1 - x0 + 1) + 2
    ch = (y1 - y0 + 1) + 2
    cropped = QImage(cw, ch, QImage.Format.Format_RGBA8888)
    cropped.fill(0)
    p = QPainter(cropped)
    p.drawImage(QPointF(1.0, 1.0), img, QRectF(x0, y0, x1 - x0 + 1, y1 - y0 + 1))
    p.end()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(str(out_path))
    return (round(logical_pivot[0] - (x0 - 1.0), 2), round(logical_pivot[1] - (y0 - 1.0), 2))


def _is_preserved_outer_feature(cfg: TypingCharacterConfig, x: int, y: int, r: int, g: int, b: int) -> bool:
    """Keep long hair curls, wings, or fox tails cleanly on torso when separating sleeves."""
    if cfg.preserve_hair_mode == "nezuko":
        # Wavy black/orange hair framing outer sleeves cleanly
        if x < 163 or x > 349:
            return True
        if y < 350 and ((r > g + 42 and r > 140) or (r < 75 and g < 65 and b < 70 and (x < 176 or x > 336))):
            return True
    elif cfg.preserve_hair_mode == "peppermint":
        # Never preserve hanging resting hands/cuffs at y=338..388
        is_hand_skin = r > 215 and g > 170 and b > 140 and (r - b) > 15 and 130 <= x <= 382 and 338 <= y <= 388
        if is_hand_skin:
            return False
        # Long strawberry-pink twintails sit strictly outside sleeves/hands (x <= 150 or x >= 362),
        # and mint wings protrude outside torso upper-back (never preserve striped sleeves in 151..361!)
        if x <= 150 or x >= 362:
            return True
        if (x < 176 or x > 336) and g > r + 4 and y < 352:
            return True
    elif cfg.preserve_hair_mode == "lumi":
        # Ivory wings extend outside sleeves (and upper silver curls)
        if x < 166 or x > 346:
            return True
    elif cfg.preserve_hair_mode == "yuki" and x >= 304 and y >= 278:
        # Fox tail on lower right x >= 304
        return True
    return False


def _slice_body_and_full_rest_arms(cfg: TypingCharacterConfig, n_img: QImage) -> dict[str, QImage]:
    """Separate full hanging sleeves+hands into ``arm_rest_left/right`` while sealing torso cleanly."""
    nb = bytearray(n_img.constBits())
    body_buf = bytearray(512 * 512 * 4)
    arm_l_buf = bytearray(512 * 512 * 4)
    arm_r_buf = bytearray(512 * 512 * 4)

    for y in range(512):
        for x in range(512):
            off = (y * 512 + x) * 4
            r, g, b, a = nb[off], nb[off + 1], nb[off + 2], nb[off + 3]
            if a < 20:
                continue
            if cfg.character_id == "lumi" and y <= 96 and r > b + 20 and r > 155:
                continue
            if cfg.character_id == "yuki" and x > 312 and 270 <= y <= 420:
                continue
            if cfg.character_id in {"peppermint", "lumi"} and (x <= 176 or x >= 336) and 236 <= y <= 354:
                is_pink = cfg.character_id == "peppermint" and (r > g + 14 and r > 155)
                if not is_pink and (x < 164 or x > 348):
                    continue

            dx_c = abs(x - cfg.head_pivot[0]) if cfg.character_id == "yuki" else abs(x - 256.0)
            body_top = cfg.chin_y_center - 5.0 - (dx_c ** 2) * 0.0016
            if cfg.character_id == "nezuko":
                body_top = 240.0
            if y < body_top or (y < cfg.chin_y_edge + 3.0 and (x < 190 or x > 322)):
                continue

            # Determine seam X at this y:
            # 1) Top shoulder bevel (first 18px below arm_slice_y0) follows shoulder slope instead of leaving flat stumps
            # 2) Mid torso seam hugs waist cleanly
            # 3) Lower flare bevel curves outward below flare_start_y so wide skirts & haori wings stay seamless
            in_arm_y = cfg.arm_slice_y0 <= y <= cfg.arm_slice_y1
            t_seam = max(0.0, min(1.0, (y - cfg.arm_slice_y0) / max(1.0, 355 - cfg.arm_slice_y0)))
            seam_lx = cfg.torso_seam_l[0] * (1.0 - t_seam) + cfg.torso_seam_l[1] * t_seam
            seam_rx = cfg.torso_seam_r[0] * (1.0 - t_seam) + cfg.torso_seam_r[1] * t_seam
            if cfg.style not in {"twig", "voxel"}:
                if y < cfg.arm_slice_y0 + 18:
                    t_top = 1.0 - max(0.0, (y - cfg.arm_slice_y0) / 18.0)
                    seam_lx -= 18.0 * (t_top ** 1.3)
                    seam_rx += 18.0 * (t_top ** 1.3)
                if y > cfg.flare_start_y and cfg.arm_slice_y1 > cfg.flare_start_y + 4:
                    t_flare = ((y - cfg.flare_start_y) / float(cfg.arm_slice_y1 - cfg.flare_start_y)) ** 1.35
                    seam_lx -= cfg.flare_out_px * t_flare
                    seam_rx += cfg.flare_out_px * t_flare

            is_arm_px = False
            if in_arm_y and not _is_preserved_outer_feature(cfg, x, y, r, g, b):
                if cfg.style == "twig":
                    # Snowball warm twigs + beige cuffs strictly separate from cool-toned white snowbelly
                    is_cool_snow = (b >= r + 1 and 164 <= x <= 348 and y >= 332)
                    if (x < seam_lx or x > seam_rx) and not is_cool_snow and (r > b + 6 or x < 164 or x > 348 or max(r, g, b) < 224 and y < 332):
                        is_arm_px = True
                elif cfg.style == "voxel":
                    # Minecraft Steve clean air gap around x=196..199 and 312..315
                    if x < seam_lx or x > seam_rx:
                        is_arm_px = True
                elif (
                    x < seam_lx
                    or x > seam_rx
                    or (
                        cfg.character_id == "peppermint"
                        and 344 <= y <= 386
                        and (x < 174 or x > 338)
                        and not (x <= 150 or x >= 362)
                        and ((r > 215 and g > 170 and b > 140 and (r - b) > 15) or (x < 166 or x > 346))
                    )
                ):
                    is_arm_px = True

            if is_arm_px:
                if x < 256:
                    arm_l_buf[off : off + 4] = nb[off : off + 4]
                else:
                    arm_r_buf[off : off + 4] = nb[off : off + 4]
            else:
                body_buf[off : off + 4] = nb[off : off + 4]

    # Collar upward fill so head tilts never show neck gaps
    collar_y = cfg.collar_src_y
    cx0, cx1 = cfg.collar_x_span
    for dy_fill in range(1, 14):
        dst_y = collar_y - dy_fill
        for x in range(cx0, cx1):
            soff = (collar_y * 512 + x) * 4
            doff = (dst_y * 512 + x) * 4
            if nb[soff + 3] > 200 and body_buf[doff + 3] == 0:
                body_buf[doff : doff + 4] = nb[soff : soff + 4]

    body_img = QImage(bytes(body_buf), 512, 512, QImage.Format.Format_RGBA8888).copy()

    return {
        "body": body_img,
        "arm_rest_left": QImage(bytes(arm_l_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "arm_rest_right": QImage(bytes(arm_r_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
    }


def _draw_grounded_keyboard(cfg: TypingCharacterConfig) -> QImage:
    """Create a grounded 2.5D miniature keyboard with crisp dark desk mat & high-contrast keycaps."""
    voxel = cfg.style == "voxel"
    img = _blank_512()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, not voxel)

    outline = QColor(38, 30, 44) if voxel else QColor(44, 30, 48)
    bevel_col = QColor(98, 112, 130) if voxel else QColor(126, 112, 142)
    deck_col = QColor(170, 182, 198) if voxel else QColor(196, 182, 208)
    well_col = QColor(52, 60, 76) if voxel else QColor(62, 50, 78)
    key_col = QColor(202, 212, 224) if voxel else QColor(156, 142, 178)
    esc_col = QColor(88, 196, 204) if voxel else QColor(238, 134, 166)
    enter_col = QColor(108, 202, 102) if voxel else QColor(118, 202, 184)

    # Dark soft desk tray shadow around base so white-coated characters also separate cleanly from keyboard
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(30, 22, 44, 105))
    p.drawRoundedRect(QRectF(168.0, 390.0, 176.0, 18.0), 2.5 if voxel else 8.0, 2.5 if voxel else 8.0)

    lip_poly = QPolygonF(
        [QPointF(180.0, 353.0), QPointF(332.0, 353.0), QPointF(344.0, 400.0), QPointF(168.0, 400.0)]
    )
    p.setBrush(bevel_col)
    p.setPen(QPen(outline, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolygon(lip_poly)

    top_poly = QPolygonF(
        [QPointF(182.0, 351.0), QPointF(330.0, 351.0), QPointF(340.0, 392.0), QPointF(172.0, 392.0)]
    )
    p.setBrush(deck_col)
    p.drawPolygon(top_poly)

    well_poly = QPolygonF(
        [QPointF(188.0, 356.0), QPointF(324.0, 356.0), QPointF(332.0, 387.0), QPointF(180.0, 387.0)]
    )
    p.setBrush(well_col)
    p.setPen(QPen(QColor(56, 62, 78) if voxel else QColor(68, 54, 78), 1.4))
    p.drawPolygon(well_poly)

    rad = 0.6 if voxel else 1.8
    row_specs = (
        (357.8, 6.4, 10, (190.0, 322.0)),
        (365.2, 6.4, 10, (188.0, 324.0)),
        (372.6, 6.4, 9, (185.5, 326.5)),
    )
    key_outline = QPen(QColor(52, 58, 72) if voxel else QColor(72, 54, 78), 1.15)
    for r_idx, (ry, kh, ncols, (rx0, rx1)) in enumerate(row_specs):
        step = (rx1 - rx0) / ncols
        for c in range(ncols):
            kx = rx0 + c * step + 1.2
            kw = step - 2.4
            col = key_col
            if r_idx == 0 and c == 0:
                col = esc_col
            elif r_idx == 2 and c == ncols - 1:
                col = enter_col
            p.setPen(key_outline)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(kx, ry, kw, kh), rad, rad)

    bot_y, bot_h = 380.2, 5.5
    bottom_blocks = (
        (183.0, 17.0, esc_col if voxel else QColor(220, 204, 244)),
        (202.0, 15.0, key_col),
        (219.0, 74.0, QColor(200, 214, 228) if voxel else QColor(255, 228, 238)),
        (295.0, 15.0, key_col),
        (312.0, 17.0, esc_col if voxel else QColor(220, 204, 244)),
    )
    for bx, bw, bcol in bottom_blocks:
        p.setPen(key_outline)
        p.setBrush(bcol)
        p.drawRoundedRect(QRectF(bx, bot_y, bw, bot_h), rad, rad)

    p.end()
    return img


def _draw_articulated_typing_arm(cfg: TypingCharacterConfig, is_left: bool) -> QImage:
    """Draw connected upper-arm -> elbow -> forearm sleeve anchored right at character shoulder."""
    sh = cfg.shoulder_l if is_left else cfg.shoulder_r
    el = cfg.elbow_l if is_left else cfg.elbow_r
    wr = cfg.wrist_l if is_left else cfg.wrist_r
    sleeve = QColor(*(cfg.sleeve_l if is_left else cfg.sleeve_r))
    trim = QColor(*(cfg.trim_l if is_left else cfg.trim_r))
    cuff = QColor(*(cfg.cuff_l if is_left else cfg.cuff_r))
    skin = QColor(*cfg.skin_rgb)
    outline = QColor(54, 38, 48)

    img = _blank_512()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, cfg.style != "voxel")
    sign = 1.0 if is_left else -1.0

    if cfg.style == "twig":
        # Snowball: bold bent brown wooden twig branch from middle snow sphere to wrist (zero floating elbow spikes)
        path = QPainterPath()
        path.moveTo(sh[0], sh[1])
        path.quadTo(el[0], el[1], wr[0], wr[1])
        p.setPen(QPen(outline, 11.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(QColor(142, 94, 62), 7.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.end()
        return img

    if cfg.style == "voxel":
        # Minecraft Steve: crisp 2-part voxel arm (cyan tunic upper sleeve + tan boxy forearm)
        p.setPen(QPen(outline, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
        # Upper cyan sleeve
        upper = QPolygonF([
            QPointF(sh[0] - 8.5 * sign, sh[1] - 4.0),
            QPointF(sh[0] + 7.5 * sign, sh[1] + 2.0),
            QPointF(el[0] + 7.0 * sign, el[1] + 4.0),
            QPointF(el[0] - 8.0 * sign, el[1] - 2.0),
        ])
        p.setBrush(sleeve)
        p.drawPolygon(upper)
        # Lower square tan forearm from elbow to wrist
        fore = QPolygonF([
            QPointF(el[0] - 6.5 * sign, el[1] - 3.5),
            QPointF(el[0] + 6.5 * sign, el[1] + 3.5),
            QPointF(wr[0] + 4.0 * sign, wr[1] + 6.5),
            QPointF(wr[0] - 5.5 * sign, wr[1] - 3.5),
        ])
        p.setBrush(skin)
        p.drawPolygon(fore)
        p.end()
        return img

    # Smooth curved upper-arm -> elbow -> sleeve forearm + wrist cuff leaning forward over keyboard
    outer_dx = -11.5 * sign
    inner_dx = 9.5 * sign
    sleeve_path = QPainterPath()
    sleeve_path.moveTo(sh[0] + inner_dx, sh[1] - 4.0)
    sleeve_path.quadTo(el[0] + inner_dx * 0.9, el[1] - 3.0, wr[0] - 4.0 * sign, wr[1] - 6.0)
    sleeve_path.lineTo(wr[0] + 4.5 * sign, wr[1] + 7.5)
    sleeve_path.quadTo(el[0] + outer_dx * 1.12, el[1] + 6.5, sh[0] + outer_dx, sh[1] + 3.5)
    sleeve_path.quadTo(sh[0], sh[1] - 9.0, sh[0] + inner_dx, sh[1] - 4.0)
    sleeve_path.closeSubpath()

    # Soft outer rim shadow under bent sleeve so even white sleeves pop crisply over white robes
    p.setPen(QPen(QColor(46, 32, 52, 95), 4.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(sleeve_path)

    p.setPen(QPen(outline, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(sleeve)
    p.drawPath(sleeve_path)

    # Signature sleeve pattern clipped cleanly inside sleeve silhouette
    p.save()
    p.setClipPath(sleeve_path)
    if cfg.pattern == "checkered":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(trim)
        for gx in range(int(min(sh[0], wr[0]) - 22), int(max(sh[0], wr[0]) + 22), 14):
            for gy in range(int(sh[1] - 10), int(wr[1] + 14), 14):
                if ((gx // 7) + (gy // 7)) % 2 == 0:
                    p.drawRect(QRectF(float(gx), float(gy), 7.5, 7.5))
    elif cfg.pattern == "striped":
        p.setPen(QPen(trim, 2.6))
        for k in range(-24, 30, 8):
            p.drawLine(QPointF(sh[0] + k, sh[1] - 12), QPointF(wr[0] + k * 0.8, wr[1] + 14))
    elif cfg.pattern == "candy_stripe":
        p.setPen(QPen(QColor(255, 250, 252, 210), 4.0))
        for k in range(-10, 65, 11):
            p.drawLine(QPointF(sh[0] - 20, sh[1] + k), QPointF(wr[0] + 20, sh[1] + k - 10))
    elif cfg.character_id == "giyu" and not is_left:
        # Giyu right sleeve golden geometric kikkō diamonds
        p.setPen(QPen(QColor(232, 186, 78, 210), 1.4))
        for cy in range(int(sh[1]), int(wr[1] + 10), 11):
            p.drawRect(QRectF(el[0] - 6.0, float(cy), 8.0, 6.0))
    elif cfg.pattern == "butterfly":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(244, 178, 210, 175))
        p.drawEllipse(QPointF(wr[0] - 4.0 * sign, wr[1] - 3.0), 10.0, 7.0)
    p.restore()

    # Re-stroke clean outline on top + crisp cuff trim band right at wrist
    p.setPen(QPen(outline, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(sleeve_path)

    cuff_poly = QPolygonF([
        QPointF(wr[0] - 5.5 * sign, wr[1] - 5.0),
        QPointF(wr[0] + 3.5 * sign, wr[1] + 7.2),
        QPointF(wr[0] - 0.5 * sign, wr[1] + 9.2),
        QPointF(wr[0] - 9.0 * sign, wr[1] - 2.2),
    ])
    p.setPen(QPen(outline, 1.5))
    p.setBrush(cuff)
    p.drawPolygon(cuff_poly)

    p.end()
    return img


def _draw_typing_hand_pose(cfg: TypingCharacterConfig, is_left: bool, pose_kind: str) -> QImage:
    """Draw distinct sculpted hand poses attached directly at wrist -> keycaps: 'hover', 'press', 'reach'."""
    wr = cfg.wrist_l if is_left else cfg.wrist_r
    skin = QColor(*cfg.skin_rgb)
    outline = QColor(54, 38, 48)
    sign = 1.0 if is_left else -1.0

    # Key target offset relative to wrist -> visibly clear hand movement across hover / press / reach
    if pose_kind == "hover":
        palm_x = wr[0] + 10.0 * sign
        palm_y = wr[1] + 2.5
    elif pose_kind == "press":
        palm_x = wr[0] + 14.5 * sign
        palm_y = wr[1] + 13.5  # strongly depressed downward onto middle/front keycaps
    else:  # "reach": left extends outer ESC/Q side; right reaches center Spacebar/Enter
        palm_x = wr[0] + (-6.5 * sign if is_left else 25.0 * sign)
        palm_y = wr[1] + (7.5 if is_left else 15.0)

    img = _blank_512()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, cfg.style != "voxel")

    if cfg.style == "twig":
        # Snowball forked brown branch fingers (never human hands!)
        p.setPen(QPen(outline, 6.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(wr[0], wr[1]), QPointF(palm_x, palm_y))
        p.setPen(QPen(QColor(138, 92, 62), 3.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(wr[0], wr[1]), QPointF(palm_x, palm_y))
        prong_dy = 7.0 if pose_kind == "press" else (6.0 if pose_kind == "reach" else 2.5)
        p.setPen(QPen(outline, 4.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(palm_x, palm_y), QPointF(palm_x + 6.5 * sign, palm_y + prong_dy))
        p.drawLine(QPointF(palm_x, palm_y), QPointF(palm_x + 0.5 * sign, palm_y + prong_dy + 2.5))
        p.setPen(QPen(QColor(138, 92, 62), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(palm_x, palm_y), QPointF(palm_x + 6.5 * sign, palm_y + prong_dy))
        p.drawLine(QPointF(palm_x, palm_y), QPointF(palm_x + 0.5 * sign, palm_y + prong_dy + 2.5))
        if pose_kind == "press":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(135, 215, 255, 220))
            p.drawEllipse(QPointF(palm_x + 5.5 * sign, palm_y + 8.5), 5.2, 2.8)
        p.end()
        return img

    if cfg.style == "voxel":
        # Minecraft Steve blocky pixel hand & protruding square index pixel finger
        p.setPen(QPen(outline, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
        p.setBrush(skin)
        bx0 = min(wr[0], palm_x) - 4.0
        bw = abs(palm_x - wr[0]) + 10.0
        p.drawRect(QRectF(bx0, wr[1] - 3.5, bw, 10.5))
        p.drawRect(QRectF(palm_x - 10.0, palm_y - 5.5, 20.0, 12.5))
        if pose_kind == "press":
            p.drawRect(QRectF(palm_x + 1.5 * sign - 3.5, palm_y + 5.0, 7.0, 7.5))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(95, 230, 222, 220))
            p.drawRect(QRectF(palm_x + 1.5 * sign - 5.0, palm_y + 11.5, 10.0, 3.5))
        elif pose_kind == "reach":
            p.drawRect(QRectF(palm_x - 6.0, palm_y + 4.0, 7.0, 7.5))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(140, 225, 255, 210))
            p.drawRect(QRectF(palm_x - 6.0, palm_y + 11.0, 8.0, 3.0))
        p.end()
        return img

    # Anime chibi sculpted hand connected flush to cuff wrist + distinct finger pose silhouette
    bridge = QPolygonF([
        QPointF(wr[0] - 4.5 * sign, wr[1] - 3.5),
        QPointF(wr[0] + 4.5 * sign, wr[1] + 8.0),
        QPointF(palm_x + 1.5 * sign, palm_y + 7.5),
        QPointF(palm_x - 5.0 * sign, palm_y - 5.0),
    ])
    p.setPen(QPen(outline, 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(skin)
    p.drawPolygon(bridge)

    if pose_kind == "hover":
        # Raised open arched chibi hand with distinct gentle finger spacing above keys
        p.drawRoundedRect(QRectF(palm_x - 12.0, palm_y - 6.8, 24.0, 14.0), 6.5, 6.5)
        p.setPen(QPen(QColor(168, 114, 100), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(palm_x - 4.2, palm_y + 0.5), QPointF(palm_x - 4.2, palm_y + 6.8))
        p.drawLine(QPointF(palm_x + 4.2, palm_y + 0.5), QPointF(palm_x + 4.2, palm_y + 6.8))
    elif pose_kind == "press":
        # Steep angled palm + crisp pressing fingertip touching keycap + luminous key strike glow
        p.drawRoundedRect(QRectF(palm_x - 11.5, palm_y - 7.0, 23.0, 13.0), 6.0, 6.0)
        finger_x = palm_x + 4.5 * sign
        p.drawRoundedRect(QRectF(finger_x - 4.4, palm_y + 2.0, 8.8, 11.5), 3.8, 3.8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 224, 128, 235))
        p.drawEllipse(QPointF(finger_x, palm_y + 14.2), 7.8, 3.2)
    else:  # "reach": noticeably stretched laterally/inward to Shift/ESC or Spacebar/Enter
        p.drawRoundedRect(QRectF(palm_x - 11.5, palm_y - 6.8, 23.0, 13.5), 6.0, 6.0)
        reach_fx = palm_x - 6.5 * sign if is_left else palm_x + 5.8 * sign
        p.drawRoundedRect(QRectF(reach_fx - 4.0, palm_y + 2.2, 8.0, 11.0), 3.6, 3.6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(156, 220, 255, 235))
        p.drawEllipse(QPointF(reach_fx, palm_y + 13.8), 7.0, 3.0)

    p.end()
    return img


def _build_focused_typing_face(cfg: TypingCharacterConfig, proto_dir: Path) -> QImage:
    """Create focused concentration ``face_typing.png`` preserving muzzle/bandages/carrot nose/scars."""
    n_img = _load_rgba(proto_dir / "neutral.png")
    nb = bytearray(n_img.constBits())
    fx0, fy0, fx1, fy1 = (
        min(196, cfg.face_box[0] - 10),
        min(152, cfg.face_box[1] - 10),
        max(316, cfg.face_box[2] + 10),
        max(248, cfg.face_box[3] + 10),
    )

    focused = QImage(n_img)
    p = QPainter(focused)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, cfg.style != "voxel")

    # Sample lid skin shade near upper brow/cheek
    hc_x = int(cfg.head_pivot[0])
    off_s = (max(150, cfg.eye_top_y - 4) * 512 + hc_x) * 4
    lid_fill = QColor(244, 248, 252) if cfg.style == "twig" else QColor(nb[off_s], nb[off_s + 1], nb[off_s + 2])
    if cfg.skin_rgb != (138, 92, 62) and cfg.style != "twig":
        lid_fill = QColor(min(255, cfg.skin_rgb[0] + 6), min(255, cfg.skin_rgb[1] + 6), min(255, cfg.skin_rgb[2] + 6))

    lash_col = QColor(54, 36, 46)
    for idx, (cx, cy) in enumerate(cfg.eye_centers):
        side = -1 if idx == 0 else 1
        # Soft focused half-lowered upper lid over upper ~22% of iris + slight determined brow slant!
        lid_y = cy - 7.5 if cfg.character_id != "snowman" else cy - 6.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(lid_fill.red(), lid_fill.green(), lid_fill.blue(), 235))
        if cfg.style == "voxel":
            p.drawRect(QRectF(cx - 19.0, lid_y - 8.5, 38.0, 9.5))
            p.setPen(QPen(lash_col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawLine(QPointF(cx - 18.0, lid_y + 1.0), QPointF(cx + 18.0, lid_y + 1.0))
        else:
            lid_cap = QPainterPath()
            lid_cap.moveTo(cx - 14.5, lid_y + 1.0)
            lid_cap.quadTo(cx, lid_y - 7.5, cx + 14.5, lid_y + 1.0)
            lid_cap.lineTo(cx + 13.5, lid_y + 3.0)
            lid_cap.quadTo(cx, lid_y + 1.5, cx - 13.5, lid_y + 3.0)
            lid_cap.closeSubpath()
            p.drawPath(lid_cap)
            # Clean determined horizontal/gently angled focused lash line across upper lid
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(lash_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(
                QPointF(cx - 12.5, lid_y + (2.4 if side < 0 else 0.8)),
                QPointF(cx + 12.5, lid_y + (0.8 if side < 0 else 2.4)),
            )

        # Soft focus cheek glow
        blush_y = cy + 16.0 if cfg.bandage_top_y is None else min(cy + 13.0, float(cfg.bandage_top_y - 6))
        grad = QRadialGradient(QPointF(cx, blush_y), 12.0)
        grad.setColorAt(0.0, QColor(255, 148, 168, 48))
        grad.setColorAt(1.0, QColor(255, 148, 168, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawEllipse(QPointF(cx, blush_y), 12.0, 5.5)

    p.end()

    # Tight feathered crop matching manifest face_box
    x0, y0, x1, y1 = cfg.face_box
    fw, fh = fx1 - fx0, fy1 - fy0
    fb = bytearray(focused.constBits())
    crop = QImage(fw, fh, QImage.Format.Format_RGBA8888)
    crop.fill(0)
    cb = bytearray(crop.constBits())
    for y in range(fy0, fy1):
        for x in range(fx0, fx1):
            soff = (y * 512 + x) * 4
            doff = ((y - fy0) * fw + (x - fx0)) * 4
            dx = max(x0 - x, 0.0, x - x1)
            dy = max(y0 - y, 0.0, y - y1)
            d = (dx * dx + dy * dy) ** 0.5
            w = 1.0 if d <= 0.0 else (1.0 - d / 7.0 if d < 7.0 else 0.0)
            if w > 0.0 and fb[soff + 3] > 200:
                cb[doff : doff + 3] = fb[soff : soff + 3]
                cb[doff + 3] = int(255 * w)
    return QImage(bytes(cb), fw, fh, QImage.Format.Format_RGBA8888).copy()


def _build_multiphase_typing_clip(cfg: TypingCharacterConfig) -> dict[str, Any]:
    """9-keyframe seamless loop cycling Neutral Hover -> Left Press -> Right Press -> Both Outer/Chord -> Hover."""
    tap = cfg.hand_tap_px
    sway = cfg.head_sway_deg
    lean = cfg.body_lean_ty
    h_ty = cfg.head_focus_ty
    arm_s = cfg.arm_swing_deg

    tracks: dict[str, list[float]] = {
        "body.sy": [0.992, 0.984, 0.982, 0.988, 0.982, 0.980, 0.984, 0.990, 0.992],
        "body.sx": [1.006, 1.012, 1.014, 1.008, 1.014, 1.016, 1.012, 1.008, 1.006],
        "body.ty": [lean * 0.5, lean, lean * 1.15, lean * 0.75, lean * 1.15, lean * 1.25, lean, lean * 0.65, lean * 0.5],
        "body.rot": [0.0, -1.3, -1.6, 1.3, 1.6, -1.0, 1.2, 0.0, 0.0],
        "head.ty": [h_ty * 0.6, h_ty, h_ty * 1.15, h_ty * 0.85, h_ty * 1.15, h_ty * 1.2, h_ty * 1.1, h_ty * 0.75, h_ty * 0.6],
        "head.rot": [0.0, -sway, -sway * 1.15, sway, sway * 1.15, -sway * 0.7, sway * 0.7, 0.0, 0.0],
        # Fold resting side arms completely out of view so ONLY articulated typing arms remain
        "arm_rest_left.opacity": [0.0],
        "arm_rest_right.opacity": [0.0],
        # Grounded keyboard with crisp directional recoil on left/right strikes
        "keyboard.opacity": [1.0],
        "keyboard.ty": [0.0, 0.8, 1.1, 0.7, 1.1, 1.4, 1.3, 0.3, 0.0],
        "keyboard.rot": [0.0, -1.2, -1.4, 1.2, 1.4, -0.8, 0.8, 0.0, 0.0],
        # Shoulder-anchored articulated typing arms swing clearly inward/outward onto keys
        # Note (Qt Y-down CW+): negative rot brings left wrist INWARD/UP onto center keys; positive rot brings right wrist INWARD
        "typing_arm_left.opacity": [1.0],
        "typing_arm_left.rot": [0.0, -arm_s, -arm_s * 1.15, arm_s * 0.45, arm_s * 0.35, arm_s * 1.1, -arm_s * 1.1, 0.0, 0.0],
        "typing_arm_left.ty": [-1.5, 2.5, 3.2, -2.5, -2.0, 1.8, 3.0, -0.5, -1.5],
        "typing_arm_right.opacity": [1.0],
        "typing_arm_right.rot": [0.0, -arm_s * 0.45, -arm_s * 0.35, arm_s, arm_s * 1.15, arm_s * 0.95, -arm_s * 0.85, 0.0, 0.0],
        "typing_arm_right.ty": [-1.5, -2.5, -2.0, 2.5, 3.2, 2.2, 2.8, -0.5, -1.5],
        # Distinct 3-pose left hand variants (hover -> press -> hover -> reach -> press -> hover)
        "typing_hand_left.opacity":       [1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0],
        "typing_hand_left_press.opacity": [0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0],
        "typing_hand_left_reach.opacity": [0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
        "typing_hand_left.ty":       [-2.5, -3.5, -3.5, -2.5, -2.0, -2.5, -2.5, -2.2, -2.5],
        "typing_hand_left_press.ty": [0.0, tap * 1.15, tap * 1.4, 0.0, 0.0, 0.0, tap * 1.35, 0.0, 0.0],
        "typing_hand_left_reach.ty": [0.0, 0.0, 0.0, 0.0, 0.0, tap * 0.9, 0.0, 0.0, 0.0],
        # Distinct 3-pose right hand variants (hover -> hover -> press -> press -> reach -> hover)
        "typing_hand_right.opacity":       [1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0],
        "typing_hand_right_press.opacity": [0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0],
        "typing_hand_right_reach.opacity": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0],
        "typing_hand_right.ty":       [-2.5, -2.5, -2.0, -3.5, -3.5, -2.5, -2.5, -2.2, -2.5],
        "typing_hand_right_press.ty": [0.0, 0.0, 0.0, tap * 1.15, tap * 1.4, tap * 1.25, 0.0, 0.0, 0.0],
        "typing_hand_right_reach.ty": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, tap * 1.05, 0.0, 0.0],
    }
    if cfg.extra_typing_tracks:
        tracks.update(cfg.extra_typing_tracks)

    return {
        "duration_ms": cfg.typing_duration_ms,
        "loop": True,
        "priority": 10,
        "interruptible": True,
        "next_state": None,
        "easing": cfg.easing,
        "expression": "typing",
        "continuous": True,
        "tracks": tracks,
    }


def apply_typing_redesign_to_character(cfg: TypingCharacterConfig) -> Path:
    """Safely upgrade arm separation, articulated typing arms/hands, keyboard & typing expression in-place."""
    cid = cfg.character_id
    out_dir = RIG_ROOT / cid
    parts_dir = out_dir / "parts"
    manifest_path = out_dir / "character.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    n_img = _load_rgba(PROTO_ROOT / cid / "neutral.png")
    sliced = _slice_body_and_full_rest_arms(cfg, n_img)
    kb_img = _draw_grounded_keyboard(cfg)
    arm_l_img = _draw_articulated_typing_arm(cfg, True)
    arm_r_img = _draw_articulated_typing_arm(cfg, False)
    hl_hover = _draw_typing_hand_pose(cfg, True, "hover")
    hl_press = _draw_typing_hand_pose(cfg, True, "press")
    hl_reach = _draw_typing_hand_pose(cfg, True, "reach")
    hr_hover = _draw_typing_hand_pose(cfg, False, "hover")
    hr_press = _draw_typing_hand_pose(cfg, False, "press")
    hr_reach = _draw_typing_hand_pose(cfg, False, "reach")
    face_typing = _build_focused_typing_face(cfg, PROTO_ROOT / cid)

    face_typing.save(str(parts_dir / "face_typing.png"))

    parts = manifest["rig"]["parts"]
    parts["face_expr"]["variants"]["typing"] = "parts/face_typing.png"

    body_pivot = (256.0, 385.0)
    body_sp = _save_tight_crop(sliced["body"], parts_dir / "body.png", logical_pivot=body_pivot)
    parts["body"] = {
        "image": "parts/body.png",
        "z": 30,
        "parent": "root",
        "pivot": list(body_pivot),
        "sprite_pivot": list(body_sp or body_pivot),
        "slot": "body",
    }

    arm_rl_sp = _save_tight_crop(sliced["arm_rest_left"], parts_dir / "arm_rest_left.png", logical_pivot=cfg.shoulder_l)
    if arm_rl_sp is not None:
        parts["arm_rest_left"] = {
            "image": "parts/arm_rest_left.png",
            "z": 31,
            "parent": "body",
            "pivot": list(cfg.shoulder_l),
            "sprite_pivot": list(arm_rl_sp),
            "slot": "arm_left",
        }

    arm_rr_sp = _save_tight_crop(sliced["arm_rest_right"], parts_dir / "arm_rest_right.png", logical_pivot=cfg.shoulder_r)
    if arm_rr_sp is not None:
        parts["arm_rest_right"] = {
            "image": "parts/arm_rest_right.png",
            "z": 31,
            "parent": "body",
            "pivot": list(cfg.shoulder_r),
            "sprite_pivot": list(arm_rr_sp),
            "slot": "arm_right",
        }

    kb_pivot = (256.0, 374.0)
    kb_sp = _save_tight_crop(kb_img, parts_dir / "keyboard.png", logical_pivot=kb_pivot)
    parts["keyboard"] = {
        "image": "parts/keyboard.png",
        "z": 60,
        "parent": "root",
        "pivot": list(kb_pivot),
        "sprite_pivot": list(kb_sp or kb_pivot),
        "slot": "prop_keyboard",
        "visible": False,
    }

    tal_sp = _save_tight_crop(arm_l_img, parts_dir / "typing_arm_left.png", logical_pivot=cfg.shoulder_l)
    parts["typing_arm_left"] = {
        "image": "parts/typing_arm_left.png",
        "z": 63,
        "parent": "body",
        "pivot": list(cfg.shoulder_l),
        "sprite_pivot": list(tal_sp or cfg.shoulder_l),
        "slot": "typing_arm_left",
        "visible": False,
    }
    tar_sp = _save_tight_crop(arm_r_img, parts_dir / "typing_arm_right.png", logical_pivot=cfg.shoulder_r)
    parts["typing_arm_right"] = {
        "image": "parts/typing_arm_right.png",
        "z": 63,
        "parent": "body",
        "pivot": list(cfg.shoulder_r),
        "sprite_pivot": list(tar_sp or cfg.shoulder_r),
        "slot": "typing_arm_right",
        "visible": False,
    }

    for part_id, img, fname, parent_id, wpivot, z_idx in (
        ("typing_hand_left", hl_hover, "typing_hand_left.png", "typing_arm_left", cfg.wrist_l, 66),
        ("typing_hand_left_press", hl_press, "typing_hand_left_press.png", "typing_arm_left", cfg.wrist_l, 67),
        ("typing_hand_left_reach", hl_reach, "typing_hand_left_reach.png", "typing_arm_left", cfg.wrist_l, 67),
        ("typing_hand_right", hr_hover, "typing_hand_right.png", "typing_arm_right", cfg.wrist_r, 66),
        ("typing_hand_right_press", hr_press, "typing_hand_right_press.png", "typing_arm_right", cfg.wrist_r, 67),
        ("typing_hand_right_reach", hr_reach, "typing_hand_right_reach.png", "typing_arm_right", cfg.wrist_r, 67),
    ):
        sp = _save_tight_crop(img, parts_dir / fname, logical_pivot=wpivot)
        parts[part_id] = {
            "image": f"parts/{fname}",
            "z": z_idx,
            "parent": parent_id,
            "pivot": list(wpivot),
            "sprite_pivot": list(sp or wpivot),
            "slot": part_id,
            "visible": False,
        }

    # Update typing clip cleanly (preserve every other clip, seasonal_appearance, and identity field)
    manifest["animation_profile"]["clips"]["typing"] = _build_multiphase_typing_clip(cfg)
    manifest["animation_profile"]["motion_smoothing_ms"] = max(
        int(manifest["animation_profile"].get("motion_smoothing_ms", 160)),
        175 if cfg.style != "voxel" else 135,
    )
    manifest["animations"]["typing"] = {
        "frames": ["preview.png"],
        "frame_duration_ms": 200,
        "loop": True,
        "priority": 10,
        "next_state": None,
    }

    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out_dir


def build_all_13_typing_configs() -> dict[str, TypingCharacterConfig]:
    """Return calibrated typing & arm configs for all 13 companions."""
    configs: tuple[TypingCharacterConfig, ...] = (
        TypingCharacterConfig(
            character_id="shinobu",
            head_pivot=(256.0, 256.0), chin_y_center=259.0, chin_y_edge=274.0, neck_half_w=46.0,
            collar_src_y=262, collar_x_span=(228, 284),
            shoulder_l=(206.0, 280.0), shoulder_r=(306.0, 280.0),
            elbow_l=(170.0, 322.0), elbow_r=(342.0, 322.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=392, flare_start_y=342, flare_out_px=28.0,
            torso_seam_l=(204, 203), torso_seam_r=(308, 308),
            sleeve_l=(244, 232, 238), trim_l=(184, 228, 218), cuff_l=(218, 178, 194),
            sleeve_r=(244, 232, 238), trim_r=(184, 228, 218), cuff_r=(218, 178, 194),
            skin_rgb=(252, 232, 218),
            eye_centers=((222.0, 199.5), (290.0, 199.5)), eye_top_y=184,
            face_box=(206, 162, 306, 238),
            typing_duration_ms=2280, body_lean_ty=1.8, head_focus_ty=1.6, head_sway_deg=2.2,
            arm_swing_deg=8.0, hand_tap_px=4.8, pattern="butterfly",
        ),
        TypingCharacterConfig(
            character_id="mitsuri",
            head_pivot=(256.0, 256.0), chin_y_center=260.0, chin_y_edge=270.0, neck_half_w=52.0,
            collar_src_y=262, collar_x_span=(188, 324),
            shoulder_l=(206.0, 280.0), shoulder_r=(306.0, 280.0),
            elbow_l=(172.0, 322.0), elbow_r=(340.0, 322.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=392, flare_start_y=342, flare_out_px=28.0,
            torso_seam_l=(207, 206), torso_seam_r=(306, 307),
            sleeve_l=(250, 248, 248), trim_l=(246, 206, 220), cuff_l=(68, 52, 68),
            sleeve_r=(250, 248, 248), trim_r=(246, 206, 220), cuff_r=(68, 52, 68),
            skin_rgb=(252, 232, 218),
            eye_centers=((222.5, 200.5), (289.5, 200.5)), eye_top_y=184,
            face_box=(206, 162, 306, 238),
            typing_duration_ms=1780, body_lean_ty=3.2, head_focus_ty=2.4, head_sway_deg=3.8,
            arm_swing_deg=10.5, hand_tap_px=6.0,
        ),
        TypingCharacterConfig(
            character_id="nezuko",
            head_pivot=(256.0, 245.0), chin_y_center=244.0, chin_y_edge=252.0, neck_half_w=44.0,
            collar_src_y=245, collar_x_span=(228, 284),
            shoulder_l=(204.0, 272.0), shoulder_r=(308.0, 272.0),
            elbow_l=(170.0, 318.0), elbow_r=(342.0, 318.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=272, arm_slice_y1=376, flare_start_y=338, flare_out_px=24.0,
            torso_seam_l=(200, 198), torso_seam_r=(312, 312),
            sleeve_l=(94, 64, 62), trim_l=(244, 178, 192), cuff_l=(244, 178, 192),
            sleeve_r=(94, 64, 62), trim_r=(244, 178, 192), cuff_r=(244, 178, 192),
            skin_rgb=(252, 232, 218),
            eye_centers=((221.0, 181.5), (291.0, 181.5)), eye_top_y=168,
            face_box=(206, 162, 306, 213),
            typing_duration_ms=1980, body_lean_ty=2.6, head_focus_ty=2.2, head_sway_deg=4.2,
            arm_swing_deg=9.5, hand_tap_px=5.5, preserve_hair_mode="nezuko", has_muzzle=True,
        ),
        TypingCharacterConfig(
            character_id="tanjiro",
            head_pivot=(256.0, 256.0), chin_y_center=258.0, chin_y_edge=272.0, neck_half_w=46.0,
            collar_src_y=260, collar_x_span=(224, 288),
            shoulder_l=(204.0, 280.0), shoulder_r=(308.0, 280.0),
            elbow_l=(168.0, 322.0), elbow_r=(344.0, 322.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=390, flare_start_y=342, flare_out_px=26.0,
            torso_seam_l=(198, 196), torso_seam_r=(314, 315),
            sleeve_l=(42, 128, 102), trim_l=(34, 30, 38), cuff_l=(44, 36, 46),
            sleeve_r=(42, 128, 102), trim_r=(34, 30, 38), cuff_r=(44, 36, 46),
            skin_rgb=(250, 210, 182),
            eye_centers=((222.5, 197.0), (288.5, 197.0)), eye_top_y=182,
            face_box=(206, 162, 306, 238),
            typing_duration_ms=1960, body_lean_ty=2.6, head_focus_ty=2.0, head_sway_deg=2.8,
            arm_swing_deg=9.5, hand_tap_px=5.5, pattern="checkered",
        ),
        TypingCharacterConfig(
            character_id="giyu",
            head_pivot=(256.0, 256.0), chin_y_center=254.0, chin_y_edge=268.0, neck_half_w=46.0,
            collar_src_y=257, collar_x_span=(222, 290),
            shoulder_l=(202.0, 278.0), shoulder_r=(310.0, 278.0),
            elbow_l=(168.0, 322.0), elbow_r=(344.0, 322.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=390, flare_start_y=342, flare_out_px=26.0,
            torso_seam_l=(198, 196), torso_seam_r=(314, 315),
            sleeve_l=(132, 52, 72), trim_l=(82, 28, 40), cuff_l=(48, 34, 46),
            sleeve_r=(66, 132, 92), trim_r=(230, 180, 74), cuff_r=(52, 42, 48),
            skin_rgb=(252, 218, 194),
            eye_centers=((222.5, 193.5), (290.0, 193.5)), eye_top_y=179,
            face_box=(206, 162, 306, 238),
            typing_duration_ms=2420, body_lean_ty=1.5, head_focus_ty=1.4, head_sway_deg=1.6,
            arm_swing_deg=7.0, hand_tap_px=4.5,
        ),
        TypingCharacterConfig(
            character_id="obanai",
            head_pivot=(256.0, 256.0), chin_y_center=264.0, chin_y_edge=278.0, neck_half_w=46.0,
            collar_src_y=267, collar_x_span=(220, 292),
            shoulder_l=(202.0, 282.0), shoulder_r=(310.0, 282.0),
            elbow_l=(168.0, 324.0), elbow_r=(344.0, 324.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=278, arm_slice_y1=388, flare_start_y=342, flare_out_px=26.0,
            torso_seam_l=(197, 195), torso_seam_r=(315, 316),
            sleeve_l=(236, 234, 240), trim_l=(46, 42, 52), cuff_l=(46, 40, 50),
            sleeve_r=(236, 234, 240), trim_r=(46, 42, 52), cuff_r=(46, 40, 50),
            skin_rgb=(250, 224, 202),
            eye_centers=((223.0, 194.5), (289.0, 194.5)), eye_top_y=180,
            face_box=(206, 162, 306, 215),
            typing_duration_ms=2200, body_lean_ty=1.8, head_focus_ty=1.5, head_sway_deg=2.2,
            arm_swing_deg=8.0, hand_tap_px=4.8, pattern="striped", bandage_top_y=216,
        ),
        TypingCharacterConfig(
            character_id="snowman",
            head_pivot=(256.0, 256.0), chin_y_center=236.0, chin_y_edge=246.0, neck_half_w=54.0,
            collar_src_y=242, collar_x_span=(208, 304),
            shoulder_l=(196.0, 294.0), shoulder_r=(316.0, 294.0),
            elbow_l=(164.0, 332.0), elbow_r=(348.0, 332.0),
            wrist_l=(212.0, 350.0), wrist_r=(300.0, 350.0),
            arm_slice_y0=275, arm_slice_y1=388,
            torso_seam_l=(198, 198), torso_seam_r=(314, 314),
            sleeve_l=(138, 92, 62), trim_l=(112, 72, 46), cuff_l=(138, 92, 62),
            sleeve_r=(138, 92, 62), trim_r=(112, 72, 46), cuff_r=(138, 92, 62),
            skin_rgb=(138, 92, 62),
            eye_centers=((220.0, 188.5), (288.0, 188.5)), eye_top_y=176,
            face_box=(202, 160, 308, 232),
            typing_duration_ms=1860, body_lean_ty=3.0, head_focus_ty=2.4, head_sway_deg=3.8,
            arm_swing_deg=10.5, hand_tap_px=6.0, style="twig", carrot_nose=True,
        ),
        TypingCharacterConfig(
            character_id="minecraft_steve",
            head_pivot=(256.0, 256.0), chin_y_center=248.0, chin_y_edge=250.0, neck_half_w=48.0,
            collar_src_y=256, collar_x_span=(208, 304),
            shoulder_l=(188.0, 274.0), shoulder_r=(324.0, 274.0),
            elbow_l=(170.0, 322.0), elbow_r=(342.0, 322.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=260, arm_slice_y1=382,
            torso_seam_l=(198, 198), torso_seam_r=(313, 313),
            sleeve_l=(44, 174, 184), trim_l=(32, 138, 148), cuff_l=(44, 174, 184),
            sleeve_r=(44, 174, 184), trim_r=(32, 138, 148), cuff_r=(44, 174, 184),
            skin_rgb=(228, 174, 140),
            eye_centers=((220.5, 185.0), (289.5, 185.0)), eye_top_y=172,
            face_box=(186, 152, 324, 238),
            typing_duration_ms=1920, body_lean_ty=2.0, head_focus_ty=1.8, head_sway_deg=4.0,
            arm_swing_deg=11.0, hand_tap_px=6.2, easing="linear", style="voxel",
        ),
        TypingCharacterConfig(
            character_id="yuki",
            head_pivot=(237.0, 256.0), chin_y_center=258.0, chin_y_edge=272.0, neck_half_w=46.0,
            collar_src_y=260, collar_x_span=(216, 286),
            shoulder_l=(198.0, 280.0), shoulder_r=(294.0, 280.0),
            elbow_l=(168.0, 324.0), elbow_r=(330.0, 324.0),
            wrist_l=(214.0, 344.0), wrist_r=(294.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=396, flare_start_y=362, flare_out_px=10.0,
            torso_seam_l=(202, 184), torso_seam_r=(298, 314),
            sleeve_l=(208, 228, 240), trim_l=(246, 248, 252), cuff_l=(246, 248, 252),
            sleeve_r=(208, 228, 240), trim_r=(246, 248, 252), cuff_r=(246, 248, 252),
            skin_rgb=(252, 232, 222),
            eye_centers=((205.5, 210.5), (268.5, 210.5)), eye_top_y=194,
            face_box=(184, 162, 290, 244),
            typing_duration_ms=2080, body_lean_ty=2.2, head_focus_ty=1.8, head_sway_deg=3.4,
            arm_swing_deg=9.0, hand_tap_px=5.2, preserve_hair_mode="yuki",
            extra_typing_tracks={"back_accessory.rot": [0.0, 7.5, 9.0, -6.5, -7.5, 8.5, -8.0, 3.0, 0.0]},
        ),
        TypingCharacterConfig(
            character_id="ginger",
            head_pivot=(256.0, 256.0), chin_y_center=258.0, chin_y_edge=272.0, neck_half_w=46.0,
            collar_src_y=260, collar_x_span=(220, 292),
            shoulder_l=(204.0, 280.0), shoulder_r=(308.0, 280.0),
            elbow_l=(170.0, 322.0), elbow_r=(342.0, 322.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=394, flare_start_y=362, flare_out_px=10.0,
            torso_seam_l=(200, 184), torso_seam_r=(312, 328),
            sleeve_l=(188, 126, 84), trim_l=(248, 240, 230), cuff_l=(248, 240, 230),
            sleeve_r=(188, 126, 84), trim_r=(248, 240, 230), cuff_r=(248, 240, 230),
            skin_rgb=(228, 162, 118),
            eye_centers=((219.5, 195.0), (290.5, 195.0)), eye_top_y=180,
            face_box=(206, 162, 306, 238),
            typing_duration_ms=1760, body_lean_ty=3.2, head_focus_ty=2.4, head_sway_deg=4.2,
            arm_swing_deg=11.0, hand_tap_px=6.2, pattern="iced",
        ),
        TypingCharacterConfig(
            character_id="peppermint",
            head_pivot=(256.0, 256.0), chin_y_center=254.0, chin_y_edge=268.0, neck_half_w=46.0,
            collar_src_y=257, collar_x_span=(216, 296),
            shoulder_l=(204.0, 278.0), shoulder_r=(308.0, 278.0),
            elbow_l=(174.0, 320.0), elbow_r=(338.0, 320.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=274, arm_slice_y1=386, flare_start_y=366, flare_out_px=6.0,
            torso_seam_l=(196, 178), torso_seam_r=(316, 334),
            sleeve_l=(244, 184, 194), trim_l=(254, 248, 250), cuff_l=(180, 228, 214),
            sleeve_r=(244, 184, 194), trim_r=(254, 248, 250), cuff_r=(180, 228, 214),
            skin_rgb=(252, 226, 210),
            eye_centers=((218.5, 194.5), (290.5, 194.5)), eye_top_y=180,
            face_box=(206, 162, 306, 238),
            typing_duration_ms=1840, body_lean_ty=2.8, head_focus_ty=2.2, head_sway_deg=3.8,
            arm_swing_deg=10.2, hand_tap_px=5.8, pattern="candy_stripe", preserve_hair_mode="peppermint",
            extra_typing_tracks={"back_accessory.sx": [1.0, 1.03, 1.01, 1.035, 1.01, 1.04, 1.01, 1.02, 1.0]},
        ),
        TypingCharacterConfig(
            character_id="lumi",
            head_pivot=(256.0, 256.0), chin_y_center=254.0, chin_y_edge=268.0, neck_half_w=46.0,
            collar_src_y=257, collar_x_span=(216, 296),
            shoulder_l=(208.0, 280.0), shoulder_r=(304.0, 280.0),
            elbow_l=(174.0, 322.0), elbow_r=(338.0, 322.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=396, flare_start_y=364, flare_out_px=10.0,
            torso_seam_l=(206, 190), torso_seam_r=(306, 322),
            sleeve_l=(224, 228, 240), trim_l=(248, 250, 254), cuff_l=(248, 250, 254),
            sleeve_r=(224, 228, 240), trim_r=(248, 250, 254), cuff_r=(248, 250, 254),
            skin_rgb=(252, 236, 230),
            eye_centers=((220.0, 211.0), (290.0, 211.0)), eye_top_y=194,
            face_box=(204, 162, 308, 246),
            typing_duration_ms=2360, body_lean_ty=1.6, head_focus_ty=1.5, head_sway_deg=2.0,
            arm_swing_deg=7.5, hand_tap_px=4.6, preserve_hair_mode="lumi",
            extra_typing_tracks={
                "halo.ty": [0.0, -2.2, -2.6, -1.8, -2.4, -2.8, -2.0, -1.0, 0.0],
                "back_accessory.sx": [1.0, 1.02, 1.015, 1.02, 1.015, 1.025, 1.015, 1.01, 1.0],
            },
        ),
        TypingCharacterConfig(
            character_id="holly",
            head_pivot=(256.0, 256.0), chin_y_center=264.0, chin_y_edge=278.0, neck_half_w=46.0,
            collar_src_y=267, collar_x_span=(216, 296),
            shoulder_l=(206.0, 282.0), shoulder_r=(306.0, 282.0),
            elbow_l=(172.0, 324.0), elbow_r=(340.0, 324.0),
            wrist_l=(216.0, 344.0), wrist_r=(296.0, 344.0),
            arm_slice_y0=276, arm_slice_y1=382, flare_start_y=332, flare_out_px=34.0,
            torso_seam_l=(207, 208), torso_seam_r=(304, 303),
            sleeve_l=(196, 52, 62), trim_l=(248, 244, 244), cuff_l=(248, 244, 244),
            sleeve_r=(196, 52, 62), trim_r=(248, 244, 244), cuff_r=(248, 244, 244),
            skin_rgb=(252, 224, 204),
            eye_centers=((220.0, 211.0), (290.0, 211.0)), eye_top_y=194,
            face_box=(204, 162, 308, 246),
            typing_duration_ms=1900, body_lean_ty=2.8, head_focus_ty=2.2, head_sway_deg=3.4,
            arm_swing_deg=9.8, hand_tap_px=5.6,
        ),
    )
    return {cfg.character_id: cfg for cfg in configs}


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Upgrade typing arms, hands, keyboard, and focus faces.")
    parser.add_argument(
        "--characters",
        nargs="+",
        default=list(build_all_13_typing_configs().keys()),
    )
    args = parser.parse_args()
    cfgs = build_all_13_typing_configs()
    for cid in args.characters:
        out = apply_typing_redesign_to_character(cfgs[cid])
        print(f"Upgraded typing rig: {out}")


if __name__ == "__main__":
    main()
