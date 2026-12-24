"""Core Phase 06 2.5D extraction, inpainting, expression, and seasonal asset helpers."""

from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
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

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.animation.rig_animations import build_animation_profile_from_manifest
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.manifest import load_character_manifest
from desktop_buddy.seasonal.catalog import get_character_seasonal_profile

CANVAS = 256
SUPERSAMPLE = 2


def new_canvas(size: int = CANVAS * SUPERSAMPLE) -> tuple[QImage, QPainter]:
    """Create a transparent premultiplied ARGB canvas and active antialiased QPainter."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    return img, painter


def save_logical_png(img: QImage, path: Path, target_size: int = CANVAS) -> None:
    """Smooth-downsample ``img`` to ``target_size`` square RGBA PNG safely."""
    if img.width() != target_size or img.height() != target_size:
        out = img.scaled(
            target_size,
            target_size,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    else:
        out = img
    out = out.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not out.save(str(path), "PNG"):
        raise RuntimeError(f"Failed saving PNG layer: {path}")


def extract_rgba_from_white_bg(
    image_path: Path,
    *,
    white_thresh: int = 236,
    chroma_thresh: int = 20,
    extra_seed_points: tuple[tuple[int, int], ...] = (),
) -> QImage:
    """Remove exterior near-white background via BFS without removing interior white artwork."""
    src = QImage(str(image_path)).convertToFormat(QImage.Format.Format_RGBA8888)
    if src.isNull():
        raise RuntimeError(f"Unable to load image: {image_path}")
    w, h = src.width(), src.height()
    buf = bytearray(src.constBits())
    bg = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()

    def _is_bg(idx: int) -> bool:
        off = idx * 4
        r, g, b = buf[off], buf[off + 1], buf[off + 2]
        lo = min(r, g, b)
        hi = max(r, g, b)
        return lo >= white_thresh and (hi - lo) <= chroma_thresh

    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if not bg[idx] and _is_bg(idx):
                bg[idx] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            idx = y * w + x
            if not bg[idx] and _is_bg(idx):
                bg[idx] = 1
                q.append((x, y))
    for sx, sy in extra_seed_points:
        if 0 <= sx < w and 0 <= sy < h:
            idx = sy * w + sx
            if not bg[idx] and _is_bg(idx):
                bg[idx] = 1
                q.append((sx, sy))

    while q:
        cx, cy = q.popleft()
        row = cy * w
        if cx > 0:
            ni = row + cx - 1
            if not bg[ni] and _is_bg(ni):
                bg[ni] = 1
                q.append((cx - 1, cy))
        if cx + 1 < w:
            ni = row + cx + 1
            if not bg[ni] and _is_bg(ni):
                bg[ni] = 1
                q.append((cx + 1, cy))
        if cy > 0:
            ni = (cy - 1) * w + cx
            if not bg[ni] and _is_bg(ni):
                bg[ni] = 1
                q.append((cx, cy - 1))
        if cy + 1 < h:
            ni = (cy + 1) * w + cx
            if not bg[ni] and _is_bg(ni):
                bg[ni] = 1
                q.append((cx, cy + 1))

    for y in range(h):
        row = y * w
        for x in range(w):
            idx = row + x
            off = idx * 4
            if bg[idx]:
                buf[off] = 0
                buf[off + 1] = 0
                buf[off + 2] = 0
                buf[off + 3] = 0
                continue
            touches_bg = False
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < w and 0 <= ny < h and bg[ny * w + nx]:
                    touches_bg = True
                    break
            if touches_bg:
                r, g, b = buf[off], buf[off + 1], buf[off + 2]
                lum = (r + g + b) / 3.0
                if lum >= 185:
                    alpha = max(32, min(230, round((255.0 - lum) / 70.0 * 255.0)))
                    buf[off + 3] = alpha
                    if alpha > 0:
                        scale = max(0.35, min(1.0, (255.0 - lum) / 90.0))
                        buf[off] = int(r * scale)
                        buf[off + 1] = int(g * scale)
                        buf[off + 2] = int(b * scale)

    out = QImage(bytes(buf), w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
    return out.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def tight_alpha_crop(img: QImage, *, alpha_min: int = 8) -> QImage:
    """Trim outer transparent border pixels cleanly."""
    src = img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = src.width(), src.height()
    buf = memoryview(src.constBits())
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        row = y * w * 4
        for x in range(w):
            if buf[row + x * 4 + 3] >= alpha_min:
                x0 = min(x0, x)
                x1 = max(x1, x)
                y0 = min(y0, y)
                y1 = max(y1, y)
    if x1 < x0 or y1 < y0:
        return src.copy(0, 0, 1, 1)
    return img.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def crop_component(
    rgba_img: QImage,
    bbox: tuple[int, int, int, int],
    *,
    pad: int = 2,
    isolate_largest: bool = True,
) -> QImage:
    """Crop a region safely, isolating main connected component to eliminate stray corner artifacts."""
    w, h = rgba_img.width(), rgba_img.height()
    bx0, by0, bx1, by1 = bbox
    bx0 = max(0, bx0 - pad)
    by0 = max(0, by0 - pad)
    bx1 = min(w, bx1 + pad)
    by1 = min(h, by1 + pad)
    cropped = rgba_img.copy(bx0, by0, bx1 - bx0, by1 - by0)
    if not isolate_largest:
        return tight_alpha_crop(cropped)

    rgba = cropped.convertToFormat(QImage.Format.Format_RGBA8888)
    cw, ch = rgba.width(), rgba.height()
    buf = bytearray(rgba.constBits())
    comp_id = [-1] * (cw * ch)
    comp_sizes: list[int] = []
    for y in range(ch):
        for x in range(cw):
            idx = y * cw + x
            if comp_id[idx] != -1 or buf[idx * 4 + 3] < 10:
                continue
            cid = len(comp_sizes)
            q = deque([(x, y)])
            comp_id[idx] = cid
            cnt = 0
            while q:
                px, py = q.popleft()
                cnt += 1
                for nx, ny in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1)):
                    if 0 <= nx < cw and 0 <= ny < ch:
                        ni = ny * cw + nx
                        if comp_id[ni] == -1 and buf[ni * 4 + 3] >= 10:
                            comp_id[ni] = cid
                            q.append((nx, ny))
            comp_sizes.append(cnt)

    if comp_sizes:
        max_sz = max(comp_sizes)
        keep_ids = {cid for cid, sz in enumerate(comp_sizes) if sz == max_sz or sz >= max_sz * 0.18}
        for i in range(cw * ch):
            if comp_id[i] not in keep_ids:
                buf[i * 4 : i * 4 + 4] = b"\x00\x00\x00\x00"
        cleaned = QImage(bytes(buf), cw, ch, cw * 4, QImage.Format.Format_RGBA8888).copy()
        rgba = cleaned.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    else:
        rgba = cropped
    return tight_alpha_crop(rgba)


def place_sprite_on_canvas(
    sprite: QImage,
    *,
    anchor_logical_xy: tuple[float, float],
    target_height_logical: float | None = None,
    target_width_logical: float | None = None,
    sprite_anchor_uv: tuple[float, float] = (0.5, 0.5),
    out_path: Path | None = None,
) -> QImage:
    """Place ``sprite`` smoothly onto a 512x512 canvas and write downsampled 256x256 PNG."""
    canvas_img, p = new_canvas(CANVAS * SUPERSAMPLE)
    sw, sh = max(1, sprite.width()), max(1, sprite.height())
    if target_height_logical is not None:
        scale = (target_height_logical * SUPERSAMPLE) / float(sh)
    elif target_width_logical is not None:
        scale = (target_width_logical * SUPERSAMPLE) / float(sw)
    else:
        scale = 1.0
    dw = sw * scale
    dh = sh * scale
    dx = anchor_logical_xy[0] * SUPERSAMPLE - sprite_anchor_uv[0] * dw
    dy = anchor_logical_xy[1] * SUPERSAMPLE - sprite_anchor_uv[1] * dh
    p.drawImage(QRectF(dx, dy, dw, dh), sprite)
    p.end()
    if out_path is not None:
        save_logical_png(canvas_img, out_path)
    return canvas_img


def place_mapped_layer(
    layer_full: QImage,
    *,
    src_cx: float,
    src_y_feet: float,
    scale: float,
    out_path: Path,
) -> None:
    """Place a full-size source-space masked layer onto normalized 256x256 rig canvas."""
    canvas_img, p = new_canvas(CANVAS * SUPERSAMPLE)
    dw = layer_full.width() * scale * SUPERSAMPLE
    dh = layer_full.height() * scale * SUPERSAMPLE
    dx = (128.0 - src_cx * scale) * SUPERSAMPLE
    dy = (232.0 - src_y_feet * scale) * SUPERSAMPLE
    p.drawImage(QRectF(dx, dy, dw, dh), layer_full)
    p.end()
    save_logical_png(canvas_img, out_path)


def inpaint_face_features(
    head_rgba: QImage,
    *,
    skin_rgb: tuple[int, int, int],
    eye_l_xy: tuple[float, float],
    eye_r_xy: tuple[float, float],
    mouth_xy: tuple[float, float] | None,
    eye_rx: float = 48.0,
    eye_ry: float = 52.0,
    mouth_rx: float = 42.0,
    mouth_ry: float = 24.0,
    clear_brows: bool = True,
    brow_dy: float = -48.0,
) -> QImage:
    """Cleanly replace baked eyes/brows/mouth on ``head_rgba`` with smooth feathered matching skin."""
    out = head_rgba.copy()
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    r, g, b = skin_rgb

    def _feathered_oval(cx: float, cy: float, rx: float, ry: float) -> None:
        grad = QRadialGradient(cx, cy, max(rx, ry))
        grad.setColorAt(0.0, QColor(r, g, b, 255))
        grad.setColorAt(0.76, QColor(r, g, b, 255))
        grad.setColorAt(1.0, QColor(r, g, b, 0))
        p.setBrush(grad)
        p.drawEllipse(QPointF(cx, cy), rx, ry)

    _feathered_oval(eye_l_xy[0], eye_l_xy[1], eye_rx, eye_ry)
    _feathered_oval(eye_r_xy[0], eye_r_xy[1], eye_rx, eye_ry)
    if clear_brows:
        _feathered_oval(eye_l_xy[0], eye_l_xy[1] + brow_dy, eye_rx * 0.92, 22.0)
        _feathered_oval(eye_r_xy[0], eye_r_xy[1] + brow_dy, eye_rx * 0.92, 22.0)
    if mouth_xy is not None:
        _feathered_oval(mouth_xy[0], mouth_xy[1], mouth_rx, mouth_ry)
    p.end()
    return out


def keep_polygon_region(rgba_img: QImage, polygon: list[tuple[float, float]]) -> QImage:
    """Clip ``rgba_img`` cleanly to a smooth polygon mask preserving alpha."""
    out = QImage(rgba_img.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    path = QPainterPath()
    poly = QPolygonF([QPointF(x, y) for x, y in polygon])
    path.addPolygon(poly)
    path.closeSubpath()
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setClipPath(path)
    p.drawImage(0, 0, rgba_img)
    p.end()
    return out


def erase_polygon_region(rgba_img: QImage, polygon: list[tuple[float, float]]) -> QImage:
    """Subtract a polygon mask from ``rgba_img`` cleanly."""
    out = rgba_img.copy()
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(x, y) for x, y in polygon]))
    path.closeSubpath()
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(Qt.GlobalColor.transparent)
    p.drawPath(path)
    p.end()
    return out


def paint_soft_ellipse_fill(img: QImage, center: QPointF, rx: float, ry: float, color: QColor) -> None:
    """Extend a soft rounded joint cap in image space so rotations never tear seams."""
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawEllipse(center, rx, ry)
    p.end()


def split_horizontal_masked(img: QImage, cut_y: int, *, overlap: int = 12) -> tuple[QImage, QImage]:
    """Split ``img`` horizontally at ``cut_y`` with overlap band."""
    w, h = img.width(), img.height()
    top = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    top.fill(Qt.GlobalColor.transparent)
    pt = QPainter(top)
    pt.drawImage(0, 0, img, 0, 0, w, min(h, cut_y + overlap))
    pt.end()

    bot = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    bot.fill(Qt.GlobalColor.transparent)
    pb = QPainter(bot)
    sy = max(0, cut_y - overlap)
    pb.drawImage(0, sy, img, 0, sy, w, h - sy)
    pb.end()
    return top, bot


def split_vertical_masked(img: QImage, split_x: int, *, pad: int = 4) -> tuple[QImage, QImage]:
    """Split ``img`` vertically around ``split_x``."""
    w, h = img.width(), img.height()
    left = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    left.fill(Qt.GlobalColor.transparent)
    pl = QPainter(left)
    pl.drawImage(0, 0, img, 0, 0, min(w, split_x + pad), h)
    pl.end()

    right = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    right.fill(Qt.GlobalColor.transparent)
    pr = QPainter(right)
    sx = max(0, split_x - pad)
    pr.drawImage(sx, 0, img, sx, 0, w - sx, h)
    pr.end()
    return left, right


def draw_shadow_layer(out_path: Path, *, rx: float = 44.0, ry: float = 11.0, anchor_y: float = 232.0) -> None:
    """Paint soft translucent ground contact shadow layer anchored cleanly at (128, anchor_y)."""
    img, p = new_canvas(CANVAS * SUPERSAMPLE)
    cx = 128.0 * SUPERSAMPLE
    cy = anchor_y * SUPERSAMPLE
    s_rx = rx * SUPERSAMPLE
    s_ry = ry * SUPERSAMPLE
    grad = QRadialGradient(cx, cy, s_rx)
    grad.setColorAt(0.0, QColor(24, 30, 52, 92))
    grad.setColorAt(0.68, QColor(24, 30, 52, 42))
    grad.setColorAt(1.0, QColor(24, 30, 52, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(grad)
    p.drawEllipse(QPointF(cx, cy), s_rx, s_ry)
    p.end()
    save_logical_png(img, out_path)


def draw_expression_suite(
    parts_dir: Path,
    *,
    eye_style: str = "anime",
    iris_top: QColor,
    iris_bottom: QColor,
    iris_top_right: QColor | None = None,
    iris_bottom_right: QColor | None = None,
    ink_color: QColor | None = None,
    brow_color: QColor | None = None,
    eye_dx: float = 16.0,
    eye_y: float = 102.0,
    eye_rx: float = 7.4,
    eye_ry: float = 8.4,
    brow_y: float = 90.0,
    mouth_y: float = 117.0,
    cheek_dx: float = 22.0,
    cheek_y: float = 111.0,
    cheek_color: QColor | None = None,
    mouth_style: str = "standard",
    center_x: float = 128.0,
) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, str]]:
    """Paint calibrated 2x supersampled facial expressions compatible with EXPRESSION_PRESETS."""
    ink_color = ink_color or QColor("#2B213A")
    brow_color = brow_color or QColor("#31263F")
    cheek_color = cheek_color or QColor(251, 113, 133)
    eye_vars: dict[str, str] = {}
    brow_vars: dict[str, str] = {}
    mouth_vars: dict[str, str] = {}
    cheek_vars: dict[str, str] = {}

    s = SUPERSAMPLE
    cx0 = center_x * s
    sy_eye = eye_y * s
    sdx = eye_dx * s
    srx = eye_rx * s
    sry = eye_ry * s

    for mode in ("neutral", "curious", "shy", "frustrated", "surprised"):
        img, p = new_canvas(CANVAS * s)
        for side in (-1, 1):
            ex = cx0 + side * sdx
            ey = sy_eye
            itop = iris_top_right if (side == 1 and iris_top_right is not None) else iris_top
            ibot = iris_bottom_right if (side == 1 and iris_bottom_right is not None) else iris_bottom

            if eye_style == "coal":
                rad = srx * (1.14 if mode == "surprised" else 0.94)
                ry_coal = rad * (1.18 if mode == "surprised" else (0.86 if mode == "frustrated" else 1.04))
                c_grad = QRadialGradient(ex - 2 * s, ey - 2 * s, rad * 1.3)
                c_grad.setColorAt(0.0, QColor("#334155"))
                c_grad.setColorAt(0.7, QColor("#0F172A"))
                c_grad.setColorAt(1.0, ink_color)
                p.setPen(QPen(ink_color, 1.8 * s))
                p.setBrush(c_grad)
                p.drawEllipse(QPointF(ex, ey), rad, ry_coal)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 240))
                p.drawEllipse(QPointF(ex - 2.3 * s, ey - 2.6 * s), 2.3 * s, 2.3 * s)
                p.drawEllipse(QPointF(ex + 2.0 * s, ey + 2.4 * s), 1.1 * s, 1.1 * s)
            elif eye_style == "voxel":
                bw = srx * 1.78
                bh = sry * (1.18 if mode == "surprised" else (0.85 if mode == "frustrated" else 1.0))
                p.setPen(QPen(ink_color, 1.8 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
                p.setBrush(QColor("#FFFFFF"))
                p.drawRect(QRectF(ex - bw * 0.54, ey - bh * 0.48, bw * 1.08, bh))
                shift_x = (1.4 * s) if mode == "curious" else (-1.0 * s * side if mode == "shy" else 0.0)
                iris_rect = QRectF(ex - bw * 0.28 + shift_x, ey - bh * 0.42, bw * 0.58, bh * 0.84)
                ig = QLinearGradient(iris_rect.topLeft(), iris_rect.bottomLeft())
                ig.setColorAt(0.0, itop)
                ig.setColorAt(1.0, ibot)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(ig)
                p.drawRect(iris_rect)
                p.setBrush(QColor(255, 255, 255, 230))
                p.drawRect(QRectF(iris_rect.left() + 1.0 * s, iris_rect.top() + 1.0 * s, 2.2 * s, 2.2 * s))
            else:
                ry_m = sry * (1.14 if mode == "surprised" else (0.84 if mode == "frustrated" else 1.0))
                shift_x = (1.5 * s) if mode == "curious" else (-1.2 * s if mode == "shy" else 0.0)
                shift_y = (0.9 * s) if mode == "shy" else 0.0
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FCFDFE"))
                p.drawEllipse(QPointF(ex, ey), srx + 1.1 * s, ry_m + 0.5 * s)
                p.setBrush(QColor(180, 178, 205, 80))
                p.drawChord(QRectF(ex - srx, ey - ry_m, srx * 2, ry_m * 0.9), 0, 180 * 16)
                ir_x = ex + shift_x
                ir_y = ey + shift_y
                ir_rx = srx * (0.78 if mode == "surprised" else 0.84)
                ir_ry = ry_m * (0.78 if mode == "surprised" else 0.88)
                ig = QLinearGradient(ir_x, ir_y - ir_ry, ir_x, ir_y + ir_ry)
                ig.setColorAt(0.0, itop.darker(130))
                ig.setColorAt(0.45, itop)
                ig.setColorAt(1.0, ibot)
                p.setBrush(ig)
                p.drawEllipse(QPointF(ir_x, ir_y), ir_rx, ir_ry)
                p.setBrush(QColor(22, 16, 36, 235))
                pr = 2.9 * s if mode != "surprised" else 2.0 * s
                p.drawEllipse(QPointF(ir_x, ir_y + 0.3 * s), pr, pr * 1.14)
                glow = ibot.lighter(135)
                glow.setAlpha(155)
                p.setBrush(glow)
                p.drawEllipse(QPointF(ir_x, ir_y + ir_ry * 0.56), ir_rx * 0.58, ir_ry * 0.24)
                p.setBrush(QColor(255, 255, 255, 248))
                p.drawEllipse(QPointF(ir_x - ir_rx * 0.35, ir_y - ir_ry * 0.35), 2.5 * s, 2.3 * s)
                p.drawEllipse(QPointF(ir_x + ir_rx * 0.34, ir_y + ir_ry * 0.36), 1.25 * s, 1.25 * s)
                p.setPen(QPen(ink_color, 2.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(ex - srx - 1.3 * s, ey - ry_m - 0.4 * s, (srx + 1.3 * s) * 2, ry_m * 1.32), 12 * 16, 156 * 16)
                p.setPen(QPen(ink_color, 1.1 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(ex - srx * 0.68, ey + ry_m * 0.46, srx * 1.36, ry_m * 0.62), 220 * 16, 100 * 16)
        p.end()
        save_logical_png(img, parts_dir / f"eyes_{mode}.png")
        eye_vars[mode] = f"parts/eyes_{mode}.png"

    for mode in ("blink", "sleepy", "sad"):
        img, p = new_canvas(CANVAS * s)
        for side in (-1, 1):
            ex = cx0 + side * sdx
            p.setPen(QPen(ink_color, 2.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if mode == "blink":
                p.drawArc(QRectF(ex - srx, sy_eye - 2 * s, srx * 2, 9 * s), 195 * 16, 150 * 16)
            elif mode == "sleepy":
                p.drawLine(QPointF(ex - srx, sy_eye + 1.5 * s), QPointF(ex + srx, sy_eye + 1.5 * s))
                p.drawArc(QRectF(ex - srx * 0.85, sy_eye, srx * 1.7, 6.5 * s), 195 * 16, 150 * 16)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(147, 197, 253, 185))
                p.drawEllipse(QPointF(ex + side * srx * 0.55, sy_eye + 5.0 * s), 2.1 * s, 3.0 * s)
                p.setPen(QPen(ink_color, 2.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(ex - srx * 0.9, sy_eye - 1 * s, srx * 1.8, 9 * s), 18 * 16, 144 * 16)
        p.end()
        save_logical_png(img, parts_dir / f"eyes_{mode}.png")
        eye_vars[mode] = f"parts/eyes_{mode}.png"

    for mode in ("happy", "excited"):
        img, p = new_canvas(CANVAS * s)
        for side in (-1, 1):
            ex = cx0 + side * sdx
            p.setPen(QPen(ink_color, 2.9 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(ex - srx * 0.92, sy_eye - 3.5 * s, srx * 1.84, 12 * s), 18 * 16, 144 * 16)
            if mode == "excited":
                sp_x = ex + side * (srx + 2.8 * s)
                sp_y = sy_eye - 6.8 * s
                p.setPen(QPen(QColor("#FBBF24"), 1.7 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(sp_x - 2.6 * s, sp_y), QPointF(sp_x + 2.6 * s, sp_y))
                p.drawLine(QPointF(sp_x, sp_y - 2.6 * s), QPointF(sp_x, sp_y + 2.6 * s))
        p.end()
        save_logical_png(img, parts_dir / f"eyes_{mode}.png")
        eye_vars[mode] = f"parts/eyes_{mode}.png"

    b_y = brow_y * s
    for mode in ("neutral", "happy", "sad", "tilted", "stern"):
        img, p = new_canvas(CANVAS * s)
        p.setPen(QPen(brow_color, 2.1 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for side in (-1, 1):
            bx = cx0 + side * sdx
            if mode == "neutral":
                p.drawArc(QRectF(bx - 6.5 * s, b_y - 2.2 * s, 13 * s, 6.0 * s), 20 * 16, 140 * 16)
            elif mode == "happy":
                p.drawArc(QRectF(bx - 7.0 * s, b_y - 5.0 * s, 14 * s, 7.0 * s), 20 * 16, 140 * 16)
            elif mode == "sad":
                p.drawLine(QPointF(bx - 6.0 * s * side, b_y - 1.5 * s), QPointF(bx + 6.0 * s * side, b_y + 2.0 * s))
            elif mode == "tilted":
                dy = (-2.6 * s) if side == 1 else (0.8 * s)
                p.drawArc(QRectF(bx - 6.5 * s, b_y + dy - 2.2 * s, 13 * s, 5.5 * s), 20 * 16, 140 * 16)
            else:
                p.drawLine(QPointF(bx - 6.0 * s * side, b_y + 2.4 * s), QPointF(bx + 6.0 * s * side, b_y - 2.0 * s))
        p.end()
        save_logical_png(img, parts_dir / f"brows_{mode}.png")
        brow_vars[mode] = f"parts/brows_{mode}.png"

    my = mouth_y * s
    for mode in ("neutral", "smile", "open", "pout", "surprised"):
        img, p = new_canvas(CANVAS * s)
        if mouth_style == "bandaged":
            p.setPen(QPen(QColor("#94A3B8"), 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if mode == "neutral":
                p.setPen(QPen(QColor(148, 163, 184, 110), 1.3 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(cx0 - 5.0 * s, my), QPointF(cx0 + 5.0 * s, my))
            elif mode in {"smile", "open"}:
                p.drawArc(QRectF(cx0 - 6.5 * s, my - 2.5 * s, 13 * s, 6.5 * s), 200 * 16, 140 * 16)
            elif mode == "pout":
                p.drawLine(QPointF(cx0 - 5.5 * s, my), QPointF(cx0 + 5.5 * s, my - 1 * s))
            elif mode == "surprised":
                p.drawEllipse(QPointF(cx0, my), 2.8 * s, 2.8 * s)
        elif mouth_style == "bamboo":
            if mode in {"open", "surprised"}:
                p.setPen(QPen(QColor("#15803D"), 1.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(cx0 - 4.5 * s, my + 1.5 * s, 9 * s, 4.5 * s), 200 * 16, 140 * 16)
            else:
                p.setPen(QPen(QColor(21, 128, 61, 80), 1.2 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(cx0 - 4.0 * s, my + 0.5 * s, 8 * s, 3.0 * s), 205 * 16, 130 * 16)
        else:
            p.setPen(QPen(ink_color, 1.9 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if mode == "neutral":
                p.drawArc(QRectF(cx0 - 4.8 * s, my - 1.5 * s, 9.6 * s, 4.5 * s), 205 * 16, 130 * 16)
            elif mode == "smile":
                p.drawArc(QRectF(cx0 - 6.2 * s, my - 3.2 * s, 12.4 * s, 7.2 * s), 195 * 16, 150 * 16)
            elif mode == "open":
                p.setBrush(QColor("#F43F5E"))
                p.drawChord(QRectF(cx0 - 5.8 * s, my - 2.0 * s, 11.6 * s, 8.6 * s), 180 * 16, 180 * 16)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FDA4AF"))
                p.drawEllipse(QPointF(cx0, my + 3.6 * s), 3.3 * s, 1.6 * s)
            elif mode == "pout":
                p.drawArc(QRectF(cx0 - 4.8 * s, my + 0.5 * s, 9.6 * s, 5.0 * s), 22 * 16, 136 * 16)
            else:
                p.setBrush(QColor("#FB7185"))
                p.drawEllipse(QPointF(cx0, my + 1.2 * s), 3.4 * s, 4.3 * s)
        p.end()
        save_logical_png(img, parts_dir / f"mouth_{mode}.png")
        mouth_vars[mode] = f"parts/mouth_{mode}.png"

    cy = cheek_y * s
    cdx = cheek_dx * s
    for mode, alpha in (("soft", 70), ("blush", 145)):
        img, p = new_canvas(CANVAS * s)
        for side in (-1, 1):
            px = cx0 + side * cdx
            grad = QRadialGradient(px, cy, 9.8 * s)
            c_mid = QColor(cheek_color)
            c_mid.setAlpha(alpha)
            c_edge = QColor(cheek_color)
            c_edge.setAlpha(0)
            grad.setColorAt(0.0, c_mid)
            grad.setColorAt(1.0, c_edge)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QPointF(px, cy), 9.8 * s, 5.2 * s)
        p.end()
        save_logical_png(img, parts_dir / f"cheeks_{mode}.png")
        cheek_vars[mode] = f"parts/cheeks_{mode}.png"

    return eye_vars, brow_vars, mouth_vars, cheek_vars


def draw_santa_hat_overlay(
    out_path: Path,
    *,
    cx: float = 128.0,
    brim_y: float = 70.0,
    scale: float = 1.0,
    rot_deg: float = -6.0,
    primary_red: str = "#EF4444",
    shadow_red: str = "#991B1B",
    trim_hex: str = "#F8FAFC",
    ink_hex: str = "#2E2344",
    vox_mode: bool = False,
) -> None:
    """Paint crisp cel-shaded Christmas Santa cap matching collection line weight."""
    s = SUPERSAMPLE
    img, p = new_canvas(CANVAS * s)
    p.translate(cx * s, brim_y * s)
    p.rotate(rot_deg)
    p.scale(scale * s, scale * s)
    outline = QPen(QColor(ink_hex), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    if vox_mode:
        p.setPen(QPen(QColor(ink_hex), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
        rg = QLinearGradient(-30, -34, 30, 0)
        rg.setColorAt(0.0, QColor(primary_red))
        rg.setColorAt(1.0, QColor(shadow_red))
        p.setBrush(rg)
        p.drawRect(QRectF(-34, -26, 68, 22))
        p.drawRect(QRectF(-22, -40, 44, 14))
        p.setBrush(QColor(trim_hex))
        p.drawRect(QRectF(-38, -8, 76, 13))
        p.drawRect(QRectF(20, -40, 12, 12))
    else:
        cone = QPainterPath()
        cone.moveTo(-34, 0)
        cone.cubicTo(-22, -40, 14, -48, 34, -18)
        cone.cubicTo(40, -6, 30, 0, 34, 0)
        cone.closeSubpath()
        rg = QLinearGradient(-28, -42, 28, 0)
        rg.setColorAt(0.0, QColor(primary_red))
        rg.setColorAt(1.0, QColor(shadow_red))
        p.setPen(outline)
        p.setBrush(rg)
        p.drawPath(cone)
        p.setBrush(QColor(trim_hex))
        p.drawRoundedRect(QRectF(-38, -7, 74, 16), 8.0, 8.0)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(37, -16), 9.0, 9.0)
    p.end()
    save_logical_png(img, out_path)


def draw_holly_clasp(out_path: Path, *, cx: float = 112.0, cy: float = 68.0, scale: float = 1.0) -> None:
    """Paint shaded emerald holly leaves & glossy ruby berries."""
    s = SUPERSAMPLE
    img, p = new_canvas(CANVAS * s)
    p.translate(cx * s, cy * s)
    p.scale(scale * s, scale * s)
    ink = QPen(QColor("#1E293B"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    for angle in (-35.0, 22.0):
        p.save()
        p.rotate(angle)
        leaf = QPainterPath()
        leaf.moveTo(0, 0)
        leaf.cubicTo(-7, -12, -16, -8, -14, 0)
        leaf.cubicTo(-16, 8, -7, 12, 0, 0)
        lg = QLinearGradient(-14, -8, 0, 8)
        lg.setColorAt(0.0, QColor("#22C55E"))
        lg.setColorAt(1.0, QColor("#15803D"))
        p.setPen(ink)
        p.setBrush(lg)
        p.drawPath(leaf)
        p.restore()
    for bx, by in ((-3.5, 1.5), (3.5, 1.5), (0.0, -3.5)):
        p.setPen(ink)
        p.setBrush(QColor("#DC2626"))
        p.drawEllipse(QPointF(bx, by), 4.0, 4.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawEllipse(QPointF(bx - 1.2, by - 1.3), 1.2, 1.2)
    p.end()
    save_logical_png(img, out_path)


def draw_festive_bow(
    out_path: Path,
    *,
    cx: float = 112.0,
    cy: float = 68.0,
    twin_cx: float | None = None,
    c1: str = "#EC4899",
    c2: str = "#BE123C",
    accent: str = "#FDE68A",
    rot_deg: float = -12.0,
    scale: float = 1.0,
) -> None:
    """Paint plush velvet holiday bow(s) with gold bell/berry center."""
    s = SUPERSAMPLE
    img, p = new_canvas(CANVAS * s)
    ink = QPen(QColor("#2E2344"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    centers = [(cx, cy, rot_deg)]
    if twin_cx is not None:
        centers.append((twin_cx, cy, -rot_deg))
    for bx, by, ang in centers:
        p.save()
        p.translate(bx * s, by * s)
        p.rotate(ang)
        p.scale(scale * s, scale * s)
        bg = QLinearGradient(-16, -10, 16, 10)
        bg.setColorAt(0.0, QColor(c1))
        bg.setColorAt(1.0, QColor(c2))
        p.setPen(ink)
        p.setBrush(bg)
        for sx in (-1, 1):
            wing = QPainterPath()
            wing.moveTo(0, 0)
            wing.cubicTo(sx * 10, -13, sx * 21, -7, sx * 17, 4)
            wing.cubicTo(sx * 13, 10, sx * 6, 5, 0, 0)
            p.drawPath(wing)
            tail = QPainterPath()
            tail.moveTo(0, 2)
            tail.lineTo(sx * 11, 15)
            tail.lineTo(sx * 4, 15)
            tail.closeSubpath()
            p.drawPath(tail)
        p.setBrush(QColor(accent))
        p.drawEllipse(QPointF(0, 0), 4.6, 4.6)
        p.restore()
    p.end()
    save_logical_png(img, out_path)


def draw_winter_snowflake_pin(out_path: Path, *, cx: float = 144.0, cy: float = 68.0, scale: float = 1.0) -> None:
    """Paint crisp ice-blue hexagonal snowflake clasp."""
    s = SUPERSAMPLE
    img, p = new_canvas(CANVAS * s)
    p.translate(cx * s, cy * s)
    p.scale(scale * s, scale * s)
    p.setPen(QPen(QColor("#1E3A8A"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for k in range(6):
        ang = k * math.pi / 3.0
        p.drawLine(QPointF(0, 0), QPointF(math.cos(ang) * 11.0, math.sin(ang) * 11.0))
    p.setPen(QPen(QColor("#93C5FD"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for k in range(6):
        ang = k * math.pi / 3.0
        p.drawLine(QPointF(0, 0), QPointF(math.cos(ang) * 10.2, math.sin(ang) * 10.2))
    p.setPen(QPen(QColor("#1E3A8A"), 1.6))
    p.setBrush(QColor("#EFF6FF"))
    p.drawEllipse(QPointF(0, 0), 3.6, 3.6)
    p.end()
    save_logical_png(img, out_path)


def draw_starlight_wreath(out_path: Path, *, cx: float = 128.0, cy: float = 62.0) -> None:
    """Paint luminous winter angel starlight mistletoe wreath."""
    s = SUPERSAMPLE
    img, p = new_canvas(CANVAS * s)
    p.translate(cx * s, cy * s)
    p.scale(s, s)
    p.setPen(QPen(QColor("#38BDF8"), 2.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(0, 0), 22.0, 7.5)
    p.setPen(QPen(QColor("#B45309"), 1.4))
    p.setBrush(QColor("#FDE68A"))
    for ang_deg in (-120, -45, 45, 120):
        rad = math.radians(ang_deg)
        sx, sy = math.cos(rad) * 22.0, math.sin(rad) * 7.5
        p.drawEllipse(QPointF(sx, sy), 3.0, 3.0)
    p.end()
    save_logical_png(img, out_path)


def assemble_manifest_and_preview(
    char_dir: Path,
    *,
    char_id: str,
    display_name: str,
    category: str,
    base_profile_id: str,
    identity: dict[str, Any],
    parts_meta: dict[str, Any],
    animation_profile: dict[str, Any],
    seasonal_attachments: dict[str, Any],
    description: str,
    tagline: str,
    author: str = "Desktop Buddy (Phase 06 Production Art)",
    art_style: str = "hybrid_2_5d_chibi",
) -> Path:
    """Write Schema v2 manifest, composite preview.png via RigRenderer, and validate files."""
    seasonal_prof = get_character_seasonal_profile(char_id, theme_id="christmas")
    manifest_dict: dict[str, Any] = {
        "schema_version": 2,
        "character_id": char_id,
        "display_name": display_name,
        "description": description,
        "tagline": tagline,
        "author": author,
        "art_style": art_style,
        "asset_version": "1.0.0",
        "canvas_width": CANVAS,
        "canvas_height": CANVAS,
        "default_scale": 1.0,
        "default_animation": "idle",
        "preview": "preview.png",
        "character_category": category,
        "identity": identity,
        "personality": {
            "base_profile_id": base_profile_id,
            "fallback_python_profile_id": "default_buddy",
        },
        "rig": {
            "render_mode": "layered_2_5d",
            "logical_width": CANVAS,
            "logical_height": CANVAS,
            "anchor_ground": [128, 232],
            "parts": parts_meta,
        },
        "animation_profile": animation_profile,
        "seasonal_appearance": {
            "christmas": {
                "display_label": seasonal_prof.accessory_style.replace("_", " ").title() if seasonal_prof else "Christmas",
                "particle_preset": seasonal_prof.effect_preset if seasonal_prof else "gentle_snow",
                "attachments": seasonal_attachments,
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
    pre_img, pre_p = new_canvas(CANVAS)
    pre_p.end()
    save_logical_png(pre_img, char_dir / "preview.png")

    manifest = load_character_manifest(char_dir / "character.json", verify_files_exist=True, is_builtin=False)
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(manifest)
    if bundle is None:
        raise RuntimeError(f"Failed to load RigAssetBundle for '{char_id}'")
    profile = build_animation_profile_from_manifest(manifest.animation_profile_meta)
    player = RigAnimationPlayer(bundle.rig, profile)
    player.play_state("idle", force=True)
    if player.current_pose is None:
        raise RuntimeError(f"Failed to compute idle pose for '{char_id}'")
    preview_pm = RigRenderer.render_to_pixmap(bundle, player.current_pose)
    if not preview_pm.save(str(char_dir / "preview.png"), "PNG"):
        raise RuntimeError(f"Failed saving rendered preview for '{char_id}'")
    loader.clear_cache()
    player.cleanup()
    return char_dir


def render_character_preview_strip(char_dir: Path, out_path: Path) -> None:
    """Render Normal, Happy, Sad, Surprised, Waving, and Christmas preview strip."""
    manifest = load_character_manifest(char_dir / "character.json", verify_files_exist=True, is_builtin=False)
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(manifest)
    assert bundle is not None
    profile = build_animation_profile_from_manifest(manifest.animation_profile_meta)
    player = RigAnimationPlayer(bundle.rig, profile)

    specs: list[tuple[str, float, str | None, str | None]] = [
        ("idle", 0.0, None, None),
        ("happy", 320.0, "happy", None),
        ("sad", 750.0, "sad", None),
        ("surprised", 300.0, "surprised", None),
        ("waving", 380.0, "happy", None),
        ("idle", 0.0, "calm", "christmas"),
    ]
    panels: list[QImage] = []
    for state, advance, expr, theme in specs:
        player.set_seasonal_theme(theme or "none", smooth=False)
        player.play_state(state, force=True, expression_override=expr)
        if advance > 0:
            player.advance_ms(advance)
        pm = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256))
        panels.append(pm.toImage())

    strip = QImage(256 * len(panels), 256, QImage.Format.Format_ARGB32_Premultiplied)
    strip.fill(QColor(30, 41, 59, 255))
    p = QPainter(strip)
    for i, pan in enumerate(panels):
        p.drawImage(i * 256, 0, pan)
    p.end()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    strip.save(str(out_path), "PNG")
    player.cleanup()
    loader.clear_cache()
