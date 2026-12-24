"""Generalized 2.5D animated chibi rig builder for the remaining 10 redesigned companions."""

from __future__ import annotations

import json
import math
from collections import deque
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

from scripts.redesign_10_configs import CharacterRigSpec

REPO_ROOT = Path(__file__).resolve().parents[1]
PROTO_ROOT = REPO_ROOT / "assets" / "redesign_prototypes"
RIG_ROOT = REPO_ROOT / "assets" / "redesign_rigs"

ALL_INTERACTION_STATES: tuple[str, ...] = (
    "idle",
    "typing",
    "thinking",
    "laughing",
    "petting",
    "hugging",
    "playing",
    "waving",
    "listening",
    "sleeping",
    "happy",
    "sad",
    "surprised",
    "shy",
)


def _load_rgba(path: Path) -> QImage:
    return QImage(str(path)).convertToFormat(QImage.Format.Format_RGBA8888)


def _blank_512() -> QImage:
    img = QImage(512, 512, QImage.Format.Format_RGBA8888)
    img.fill(0)
    return img


def _buf(img: QImage) -> bytearray:
    return bytearray(img.constBits())


def _dist_to_box(x: float, y: float, x0: float, y0: float, x1: float, y1: float) -> float:
    return math.hypot(max(x0 - x, 0.0, x - x1), max(y0 - y, 0.0, y - y1))


def _align_expr(src: QImage, scale: float, dx: float, dy: float) -> QImage:
    out = _blank_512()
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(QRectF(dx, dy, 512.0 * scale, 512.0 * scale), src)
    p.end()
    return out


def _align_shift(src: QImage, dx: int, dy: int = 0) -> QImage:
    out = _blank_512()
    p = QPainter(out)
    p.drawImage(-dx, -dy, src)
    p.end()
    return out


def _save_tight_crop(
    img: QImage,
    out_path: Path,
    *,
    logical_pivot: tuple[float, float],
    pad: int = 2,
) -> tuple[float, float] | None:
    """Save tightly cropped RGBA PNG with transparent corners and return adjusted sprite_pivot."""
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


def _make_shadow() -> QImage:
    img = _blank_512()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    grad = QRadialGradient(QPointF(0.0, 0.0), 62.0)
    grad.setColorAt(0.0, QColor(42, 34, 58, 74))
    grad.setColorAt(0.55, QColor(42, 34, 58, 36))
    grad.setColorAt(1.0, QColor(42, 34, 58, 0))
    p.save()
    p.translate(256.0, 488.0)
    p.scale(1.0, 0.24)
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(0.0, 0.0), 62.0, 62.0)
    p.restore()
    p.end()
    return img


def _is_skin_pixel_for_mode(mode: str, r: int, g: int, b: int, a: int) -> bool:
    if a < 210:
        return False
    if mode == "snow":
        return r > 224 and g > 228 and b > 232 and abs(r - b) <= 18
    if mode == "caramel":
        return r > 175 and g > 118 and b > 82 and (r - b) >= 24
    if mode == "pale":
        return r > 218 and g > 195 and b > 186 and abs(r - b) <= 38
    # human
    return r > 214 and g > 165 and b > 138 and (r - b) >= 6


def _extract_christmas_parts(
    spec: CharacterRigSpec,
    n_buf: bytearray,
    xmas_img: QImage,
) -> tuple[QImage, QImage | None]:
    dx, dy = spec.christmas_shift
    xmas_al = _align_shift(xmas_img, dx, dy)
    xb = _buf(xmas_al)

    y_max_hat = spec.christmas_y_max
    cand = [[False] * 512 for _ in range(512)]
    for y in range(y_max_hat):
        for x in range(80, 432):
            off = (y * 512 + x) * 4
            if xb[off + 3] < 20:
                continue
            na = n_buf[off + 3]
            diff = abs(n_buf[off] - xb[off]) + abs(n_buf[off + 1] - xb[off + 1]) + abs(n_buf[off + 2] - xb[off + 2])
            if na < 40 or diff > 44:
                cand[y][x] = True

    keep = [[False] * 512 for _ in range(512)]
    q: deque[tuple[int, int]] = deque()
    seed_y_max = 128 if spec.character_id in {"lumi", "holly", "yuki"} else 108
    for y in range(seed_y_max):
        for x in range(100, 412):
            if cand[y][x] and not keep[y][x]:
                keep[y][x] = True
                q.append((x, y))
    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 85 <= nx < 428 and 0 <= ny < y_max_hat and cand[ny][nx] and not keep[ny][nx]:
                keep[ny][nx] = True
                q.append((nx, ny))

    hat_buf = bytearray(512 * 512 * 4)
    for y in range(1, y_max_hat):
        for x in range(85, 428):
            if keep[y][x] or any(keep[y + ay][x + ax] for ax, ay in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                off = (y * 512 + x) * 4
                if xb[off + 3] > 20:
                    hat_buf[off : off + 4] = xb[off : off + 4]
    hat_img = QImage(bytes(hat_buf), 512, 512, QImage.Format.Format_RGBA8888).copy()

    collar_img: QImage | None = None
    if spec.christmas_body_region is not None:
        cx0, cx1, cy0, cy1 = spec.christmas_body_region
        col_buf = bytearray(512 * 512 * 4)
        for y in range(cy0, cy1):
            for x in range(cx0, cx1):
                off = (y * 512 + x) * 4
                if xb[off + 3] < 40:
                    continue
                diff = abs(n_buf[off] - xb[off]) + abs(n_buf[off + 1] - xb[off + 1]) + abs(n_buf[off + 2] - xb[off + 2])
                if diff > 65:
                    col_buf[off : off + 4] = xb[off : off + 4]
        collar_img = QImage(bytes(col_buf), 512, 512, QImage.Format.Format_RGBA8888).copy()

    return hat_img, collar_img


def _build_seamless_eyelid_base_v2(
    spec: CharacterRigSpec,
    n_img: QImage,
) -> tuple[QImage, float, tuple[int, int, int]]:
    """Reconstruct smooth closed-eye skin base preserving character hair, scars, bandages, & noses."""
    nb = _buf(n_img)
    out = QImage(n_img)
    ob = bytearray(out.constBits())

    defaults: dict[str, tuple[int, int, int]] = {
        "snow": (244, 248, 252),
        "caramel": (228, 172, 130),
        "pale": (246, 232, 228),
        "human": (251, 226, 204),
    }
    base_default = defaults.get(spec.skin_mode, defaults["human"])

    def median_skin_box(
        x0: int,
        x1: int,
        y0: int,
        y1: int,
        fallback: tuple[int, int, int],
    ) -> tuple[int, int, int]:
        rs: list[int] = []
        gs: list[int] = []
        bs: list[int] = []
        for y in range(max(0, y0), min(512, y1)):
            for x in range(max(0, x0), min(512, x1)):
                off = (y * 512 + x) * 4
                if _is_skin_pixel_for_mode(spec.skin_mode, nb[off], nb[off + 1], nb[off + 2], nb[off + 3]):
                    rs.append(nb[off])
                    gs.append(nb[off + 1])
                    bs.append(nb[off + 2])
        if not rs:
            return fallback
        rs.sort()
        gs.sort()
        bs.sort()
        mid = len(rs) // 2
        return (rs[mid], gs[mid], bs[mid])

    hc_x = spec.head_pivot[0]
    forehead_skin = median_skin_box(int(hc_x - 20), int(hc_x + 20), 152, 168, base_default)
    cheek_y0 = 205 if spec.bandage_top_y is None else max(168, spec.bandage_top_y - 12)
    cheek_y1 = cheek_y0 + 10
    lower_cheek_skin = median_skin_box(int(hc_x - 48), int(hc_x - 20), cheek_y0, cheek_y1, forehead_skin)
    sym_top_skin = median_skin_box(int(hc_x - 44), int(hc_x + 44), max(145, spec.eye_y_bounds[0] - 8), spec.eye_y_bounds[0], forehead_skin)
    sym_bot_y0 = spec.eye_y_bounds[1] if spec.bandage_top_y is None else min(spec.eye_y_bounds[1], spec.bandage_top_y - 6)
    sym_bot_skin = median_skin_box(int(hc_x - 48), int(hc_x + 48), sym_bot_y0, sym_bot_y0 + 8, lower_cheek_skin)

    rx, ry = spec.eye_radii
    top_min_y, bot_max_y, lash_cy = spec.eye_y_bounds

    for cx, cy in spec.eye_centers:
        local_top = sym_top_skin
        local_bot = sym_bot_skin

        for y in range(top_min_y, bot_max_y + 1):
            if spec.bandage_top_y is not None and y >= spec.bandage_top_y:
                continue
            v_t = max(0.0, min(1.0, (y - top_min_y) / max(1.0, bot_max_y - top_min_y)))
            smooth_rgb = (
                int(local_top[0] * (1.0 - v_t) + local_bot[0] * v_t),
                int(local_top[1] * (1.0 - v_t) + local_bot[1] * v_t),
                int(local_top[2] * (1.0 - v_t) + local_bot[2] * v_t),
            )
            for x in range(int(cx - rx - 1), int(cx + rx + 2)):
                if spec.carrot_nose_guard is not None:
                    nx0, ny0, nx1, ny1 = spec.carrot_nose_guard
                    if nx0 <= x <= nx1 and ny0 <= y <= ny1:
                        continue
                if spec.eye_style == "voxel":
                    d = max(abs(x - cx) / rx, abs(y - cy) / ry)
                else:
                    d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                if d >= 1.0:
                    continue
                off = (y * 512 + x) * 4
                r, g, b, a = nb[off], nb[off + 1], nb[off + 2], nb[off + 3]
                if a < 40:
                    continue
                if spec.bandage_top_y is not None and r > 224 and g > 224 and b > 224 and y >= spec.bandage_top_y - 4:
                    continue
                # Preserve narrow center hair bangs strictly between eyes (never touching inner eye corners)
                if abs(x - int(hc_x)) <= 12 and y <= int(cy) and r < 115 and g < 115 and b < 125:
                    continue
                if spec.character_id in {"yuki", "lumi"} and abs(x - int(hc_x)) <= 12 and y <= int(cy + 4) and not _is_skin_pixel_for_mode(spec.skin_mode, r, g, b, a):
                    continue
                if spec.character_id == "holly" and abs(x - int(hc_x)) <= 12 and y <= int(cy + 4) and r < 190 and not _is_skin_pixel_for_mode(spec.skin_mode, r, g, b, a):
                    continue
                if (x <= int(hc_x - 58) or x >= int(hc_x + 58)) and r < 150 and spec.skin_mode != "snow" and not spec.voxel_style:
                    continue
                w = 1.0 if d < 0.85 else max(0.0, (1.0 - d) / 0.15)
                ob[off] = int(r * (1.0 - w) + smooth_rgb[0] * w)
                ob[off + 1] = int(g * (1.0 - w) + smooth_rgb[1] * w)
                ob[off + 2] = int(b * (1.0 - w) + smooth_rgb[2] * w)

    res = QImage(bytes(ob), 512, 512, QImage.Format.Format_RGBA8888).copy()
    return res, lash_cy, lower_cheek_skin


def _draw_sleeping_eyelids_for_style(
    sp: QPainter,
    spec: CharacterRigSpec,
    lash_cy: float,
) -> None:
    lash_col = QColor(52, 34, 46)
    if spec.character_id == "snowman":
        lash_col = QColor(56, 46, 56)
    elif spec.character_id == "minecraft_steve":
        lash_col = QColor(68, 42, 36)
    crease_col = QColor(175, 138, 134, 95) if spec.skin_mode != "snow" else QColor(175, 192, 212, 115)

    for idx, (cx, _cy) in enumerate(spec.eye_centers):
        side = -1 if idx == 0 else 1
        sp.setBrush(Qt.BrushStyle.NoBrush)

        if spec.eye_style == "voxel":
            # Crisp blocky horizontal closed lid matching Steve's voxel eyes
            sp.setPen(QPen(lash_col, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            y_lid = lash_cy + 1.5
            sp.drawLine(QPointF(cx - 12.0, y_lid), QPointF(cx + 12.0, y_lid))
            sp.setPen(QPen(QColor(115, 78, 60, 145), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            sp.drawLine(QPointF(cx - 11.0, y_lid - 3.5), QPointF(cx + 11.0, y_lid - 3.5))
            continue

        # Subtle lid crease above closed eye
        sp.setPen(QPen(crease_col, 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        crease = QPainterPath()
        crease.moveTo(cx - 10.5, lash_cy - 3.5)
        crease.quadTo(cx, lash_cy + 1.2, cx + 10.5, lash_cy - 3.5)
        sp.drawPath(crease)

        # Peaceful curved downward closed sleeping eyelid
        curve_drop = 6.2 if spec.eye_style == "calm" else (7.0 if spec.eye_style == "mascot" else 7.8)
        sp.setPen(QPen(lash_col, 2.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        lid = QPainterPath()
        lid.moveTo(cx - 12.5, lash_cy - 1.0)
        lid.quadTo(cx, lash_cy + curve_drop, cx + 12.5, lash_cy - 1.0)
        sp.drawPath(lid)

        if spec.eye_style != "mascot":
            sp.setPen(QPen(lash_col, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            outer_x = cx + side * 12.5
            sp.drawLine(QPointF(outer_x - side * 1.4, lash_cy - 0.5), QPointF(outer_x + side * 2.8, lash_cy - 2.3))
            if spec.eye_style == "anime_curved":
                sp.drawLine(QPointF(outer_x - side * 3.0, lash_cy + 1.0), QPointF(outer_x + side * 1.2, lash_cy + 0.2))


def _extract_faces_v2(
    spec: CharacterRigSpec,
    proto: Path,
    n_img: QImage,
) -> dict[str, QImage]:
    sc, dx, dy = spec.expr_transform
    nb = _buf(n_img)
    x0, y0, x1, y1 = spec.face_box
    fx0, fy0, fx1, fy1 = min(196, x0 - 10), min(152, y0 - 10), max(316, x1 + 10), max(248, y1 + 10)
    fw, fh = fx1 - fx0, fy1 - fy0

    def crop_face(full_buf: bytearray) -> QImage:
        c = QImage(fw, fh, QImage.Format.Format_RGBA8888)
        c.fill(0)
        cb = bytearray(c.constBits())
        for y in range(fy0, fy1):
            for x in range(fx0, fx1):
                soff = (y * 512 + x) * 4
                doff = ((y - fy0) * fw + (x - fx0)) * 4
                d = _dist_to_box(x, y, x0, y0, x1, y1)
                w = 1.0 if d <= 0.0 else (1.0 - d / 7.0 if d < 7.0 else 0.0)
                if w > 0.0 and full_buf[soff + 3] > 200:
                    cb[doff] = full_buf[soff]
                    cb[doff + 1] = full_buf[soff + 1]
                    cb[doff + 2] = full_buf[soff + 2]
                    cb[doff + 3] = int(255 * w)
        return QImage(bytes(cb), fw, fh, QImage.Format.Format_RGBA8888).copy()

    faces: dict[str, QImage] = {"neutral": crop_face(nb)}
    aligned_imgs: dict[str, QImage] = {}
    for ename in ("happy", "sad", "shy", "surprised"):
        al = _align_expr(_load_rgba(proto / f"expr_{ename}.png"), sc, dx, dy)
        aligned_imgs[ename] = al
        faces[ename] = crop_face(_buf(al))

    lash_col = QColor(52, 34, 46)
    if spec.character_id == "minecraft_steve":
        lash_col = QColor(68, 42, 36)

    # 1. SLEEPY
    sleepy_base, lash_cy, _fallback_skin = _build_seamless_eyelid_base_v2(spec, n_img)
    sleepy_full = QImage(sleepy_base)
    sp = QPainter(sleepy_full)
    sp.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    blush_y = spec.blush_center_y if spec.bandage_top_y is None else min(spec.blush_center_y, float(spec.bandage_top_y - 6))
    for cx, _cy in spec.eye_centers:
        grad = QRadialGradient(QPointF(cx, blush_y), 14.0)
        grad.setColorAt(0.0, QColor(255, 142, 162, 42))
        grad.setColorAt(1.0, QColor(255, 142, 162, 0))
        sp.setPen(Qt.PenStyle.NoPen)
        sp.setBrush(grad)
        sp.save()
        sp.translate(cx, blush_y)
        sp.scale(1.1, 0.5)
        sp.drawEllipse(QPointF(0.0, 0.0), 14.0, 14.0)
        sp.restore()

    _draw_sleeping_eyelids_for_style(sp, spec, lash_cy)
    sp.end()
    faces["sleepy"] = crop_face(_buf(sleepy_full))

    # 2. BLINK (flatter quick line distinct from deeper curved sleepy & open happy)
    blink_full = QImage(sleepy_base)
    bp = QPainter(blink_full)
    bp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    bp.setBrush(Qt.BrushStyle.NoBrush)
    bp.setPen(QPen(lash_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    blink_y = lash_cy - 1.5
    for idx, (cx, _cy) in enumerate(spec.eye_centers):
        side = -1 if idx == 0 else 1
        bpath = QPainterPath()
        bpath.moveTo(cx - 11.0, blink_y)
        bpath.quadTo(cx, blink_y + 1.3, cx + 11.0, blink_y)
        bp.drawPath(bpath)
        if spec.eye_style != "voxel" and spec.eye_style != "mascot":
            bp.drawLine(QPointF(cx + side * 10.5, blink_y), QPointF(cx + side * 13.0, blink_y - 1.1))
    bp.end()
    faces["blink"] = crop_face(_buf(blink_full))

    # 3. LAUGHING
    laugh_full = QImage(aligned_imgs["happy"])
    lp = QPainter(laugh_full)
    lp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    lp.setPen(Qt.PenStyle.NoPen)
    lp.setBrush(QColor(255, 145, 165, 82))
    l_blush_y = blush_y
    for cx, _cy in spec.eye_centers:
        lp.drawEllipse(QPointF(cx, l_blush_y), 10.0, 5.2)
    lp.end()
    faces["laughing"] = crop_face(_buf(laugh_full))

    # 4. CURIOUS / THINKING (gentle cheek warmth + attentive upper eye spark without mangling dark bangs)
    curious_full = QImage(n_img)
    cp = QPainter(curious_full)
    cp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    cp.setPen(Qt.PenStyle.NoPen)
    cp.setBrush(QColor(255, 195, 165, 55))
    for cx, _cy in spec.eye_centers:
        cp.drawEllipse(QPointF(cx, blush_y), 8.5, 4.2)
    cp.end()
    faces["curious"] = crop_face(_buf(curious_full))

    # 5. PETTING
    if spec.bandage_top_y is not None:
        # Obanai: keep bandage look untouched, soft gentle eye-lid blush above bandages
        pet_full = QImage(aligned_imgs["happy"])
    else:
        pet_full = QImage(aligned_imgs["happy"])
    pp = QPainter(pet_full)
    pp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pp.setPen(Qt.PenStyle.NoPen)
    pp.setBrush(QColor(255, 138, 158, 90))
    for cx, _cy in spec.eye_centers:
        pp.drawEllipse(QPointF(cx, blush_y), 10.5, 5.4)
    pp.end()
    faces["petting"] = crop_face(_buf(pet_full))

    # 6. PLAYFUL
    if spec.character_id in {"giyu", "obanai", "lumi"}:
        # Reserved/calm characters stay poised & warm rather than overly bubbly
        play_full = QImage(aligned_imgs["happy"])
        plp = QPainter(play_full)
        plp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        plp.setPen(Qt.PenStyle.NoPen)
        plp.setBrush(QColor(255, 150, 175, 72))
        for cx, _cy in spec.eye_centers:
            plp.drawEllipse(QPointF(cx, blush_y), 9.5, 4.8)
        plp.end()
    else:
        play_full = QImage(aligned_imgs["happy"])
        plp = QPainter(play_full)
        plp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        plp.setPen(Qt.PenStyle.NoPen)
        plp.setBrush(QColor(255, 215, 120, 115))
        for cx, _cy in spec.eye_centers:
            plp.drawEllipse(QPointF(cx, blush_y - 2.0), 2.8, 2.8)
        plp.end()
    faces["playful"] = crop_face(_buf(play_full))

    return faces


def _draw_mini_keyboard(*, voxel: bool = False) -> QImage:
    """Create a 2.5D miniature chibi keyboard prop (optionally voxel-beveled for Steve)."""
    img = _blank_512()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, not voxel)

    outline = QColor(52, 42, 54) if voxel else QColor(62, 44, 58)
    bevel_col = QColor(158, 170, 184) if voxel else QColor(225, 212, 224)
    deck_col = QColor(224, 232, 238) if voxel else QColor(252, 246, 244)
    well_col = QColor(102, 112, 126) if voxel else QColor(186, 174, 192)
    key_col = QColor(242, 246, 250) if voxel else QColor(255, 252, 254)
    esc_col = QColor(98, 206, 212) if voxel else QColor(255, 176, 194)
    enter_col = QColor(126, 214, 120) if voxel else QColor(178, 226, 214)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(46, 36, 62, 58))
    p.drawRoundedRect(QRectF(176.0, 386.0, 160.0, 14.0), 2.0 if voxel else 7.0, 2.0 if voxel else 7.0)

    lip_poly = QPolygonF(
        [QPointF(186.0, 344.0), QPointF(326.0, 344.0), QPointF(338.0, 389.0), QPointF(174.0, 389.0)]
    )
    p.setBrush(bevel_col)
    p.setPen(QPen(outline, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolygon(lip_poly)

    top_poly = QPolygonF(
        [QPointF(187.0, 343.0), QPointF(325.0, 343.0), QPointF(335.0, 381.0), QPointF(177.0, 381.0)]
    )
    p.setBrush(deck_col)
    p.drawPolygon(top_poly)

    well_poly = QPolygonF(
        [QPointF(193.0, 347.5), QPointF(319.0, 347.5), QPointF(327.0, 376.5), QPointF(185.0, 376.5)]
    )
    p.setBrush(well_col)
    p.setPen(QPen(QColor(84, 90, 102) if voxel else QColor(125, 110, 132), 1.0))
    p.drawPolygon(well_poly)

    rad = 0.6 if voxel else 1.8
    row_specs = (
        (349.0, 6.2, 10, (195.0, 317.0)),
        (356.2, 6.2, 10, (193.0, 319.0)),
        (363.4, 6.2, 9, (190.5, 321.5)),
    )
    key_outline = QPen(QColor(72, 78, 92) if voxel else QColor(96, 76, 94), 1.0)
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

    bot_y, bot_h = 370.4, 5.4
    bottom_blocks = (
        (188.0, 16.0, esc_col if voxel else QColor(226, 214, 244)),
        (206.0, 14.0, key_col),
        (222.0, 68.0, QColor(206, 218, 228) if voxel else QColor(255, 236, 242)),
        (292.0, 14.0, key_col),
        (308.0, 16.0, esc_col if voxel else QColor(226, 214, 244)),
    )
    for bx, bw, bcol in bottom_blocks:
        p.setPen(key_outline)
        p.setBrush(bcol)
        p.drawRoundedRect(QRectF(bx, bot_y, bw, bot_h), rad, rad)

    p.end()
    return img


def _draw_typing_hands_v2(spec: CharacterRigSpec) -> tuple[QImage, QImage]:
    """Create character-matched foreground left & right sleeves + typing hands over the keyboard."""
    skin_col = QColor(*spec.hand_skin_rgb)
    outline_col = QColor(56, 38, 48)

    def make_hand(is_left: bool) -> QImage:
        palette = spec.left_hand_palette if is_left else spec.right_hand_palette
        sleeve_col = QColor(*palette[0])
        trim_col = QColor(*palette[1])
        cuff_band = QColor(*palette[2])

        img = _blank_512()
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, not spec.voxel_style)
        sign = 1.0 if is_left else -1.0
        sh_x, sh_y = (186.0, 328.0) if is_left else (326.0, 328.0)
        wrist_x, wrist_y = (212.0, 353.0) if is_left else (300.0, 353.0)
        palm_x, palm_y = (225.0, 360.0) if is_left else (287.0, 360.0)

        if spec.twig_arms:
            # Snowman: cute brown twig branch forearms reaching keys with small twig-bud fingertips
            p.setPen(QPen(outline_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(QColor(138, 92, 62))
            twig_poly = QPolygonF(
                [
                    QPointF(sh_x - 3.0 * sign, sh_y - 3.0),
                    QPointF(sh_x + 4.0 * sign, sh_y + 2.0),
                    QPointF(palm_x + 2.0 * sign, palm_y + 3.5),
                    QPointF(palm_x - 4.0 * sign, palm_y - 3.0),
                ]
            )
            p.drawPolygon(twig_poly)
            # Small cozy snowy-red cuff / mitten tip or forked twig finger
            p.drawRoundedRect(QRectF(palm_x - 7.5, palm_y - 4.5, 15.0, 9.5), 4.5, 4.5)
            p.end()
            return img

        if spec.voxel_style:
            # Minecraft Steve: boxy cyan tunic sleeve + square tan pixel hand
            arm_poly = QPolygonF(
                [
                    QPointF(sh_x - 7.0 * sign, sh_y - 7.0),
                    QPointF(sh_x + 9.0 * sign, sh_y + 3.0),
                    QPointF(wrist_x + 5.0 * sign, wrist_y + 11.0),
                    QPointF(wrist_x - 8.0 * sign, wrist_y - 4.0),
                ]
            )
            p.setPen(QPen(outline_col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
            p.setBrush(sleeve_col)
            p.drawPolygon(arm_poly)

            p.setBrush(skin_col)
            p.drawRect(QRectF(palm_x - 10.5, palm_y - 6.5, 21.0, 13.5))
            p.setPen(QPen(QColor(170, 118, 86), 1.3))
            p.drawLine(QPointF(palm_x - 3.5, palm_y), QPointF(palm_x - 3.5, palm_y + 6.5))
            p.drawLine(QPointF(palm_x + 3.5, palm_y), QPointF(palm_x + 3.5, palm_y + 6.5))
            p.end()
            return img

        # Standard anime chibi haori/winter forearm + trim + rounded chibi hand
        arm_poly = QPolygonF(
            [
                QPointF(sh_x - 6.0 * sign, sh_y - 6.0),
                QPointF(sh_x + 8.0 * sign, sh_y + 2.0),
                QPointF(wrist_x + 4.0 * sign, wrist_y + 11.0),
                QPointF(wrist_x - 7.0 * sign, wrist_y - 3.0),
            ]
        )
        p.setPen(QPen(outline_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(sleeve_col)
        p.drawPolygon(arm_poly)

        if spec.checkered_sleeve or spec.striped_sleeve:
            # Subtle haori pattern cue across forearm
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(trim_col)
            mid_x = (sh_x + wrist_x) * 0.5
            mid_y = (sh_y + wrist_y) * 0.5
            p.drawEllipse(QPointF(mid_x, mid_y), 4.2, 4.2)

        cuff_line = QPolygonF(
            [
                QPointF(wrist_x - 5.5 * sign, wrist_y - 2.0),
                QPointF(wrist_x + 3.0 * sign, wrist_y + 9.5),
                QPointF(wrist_x - 1.5 * sign, wrist_y + 11.0),
                QPointF(wrist_x - 9.0 * sign, wrist_y + 0.5),
            ]
        )
        p.setPen(QPen(cuff_band, 1.3))
        p.setBrush(trim_col)
        p.drawPolygon(cuff_line)

        p.setPen(QPen(outline_col, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(skin_col)
        p.drawRoundedRect(QRectF(palm_x - 10.5, palm_y - 6.5, 21.0, 14.0), 6.5, 6.5)

        p.setPen(QPen(QColor(196, 148, 134), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(palm_x - 3.0, palm_y + 1.0), QPointF(palm_x - 3.0, palm_y + 6.5))
        p.drawLine(QPointF(palm_x + 3.0, palm_y + 1.0), QPointF(palm_x + 3.0, palm_y + 6.5))
        p.end()
        return img

    return make_hand(True), make_hand(False)


def _is_exposed_rest_hand(spec: CharacterRigSpec, x: int, y: int, r: int, g: int, b: int, a: int) -> bool:
    if a < 100:
        return False
    lx0, lx1, ly0, ly1 = spec.arm_rest_left_box
    rx0, rx1, ry0, ry1 = spec.arm_rest_right_box
    in_left = lx0 <= x <= lx1 and ly0 <= y <= ly1
    in_right = rx0 <= x <= rx1 and ry0 <= y <= ry1
    if not (in_left or in_right):
        return False
    if spec.twig_arms:
        # Brown twig sticks & dark outline inside arm zone
        return (r < 185 and g < 150 and r >= b) or (r < 95 and g < 85 and b < 95)
    is_skin = r > 180 and g > 125 and b > 95 and (r - b) >= 12
    is_outline = r < 95 and g < 85 and b < 95
    return is_skin or is_outline


def _slice_body_head_v2(spec: CharacterRigSpec, n_img: QImage) -> dict[str, QImage]:
    """Slice head, optional back layer/halo, body, and exposed resting hands with seam overlap."""
    nb = _buf(n_img)
    body_buf = bytearray(512 * 512 * 4)
    head_buf = bytearray(512 * 512 * 4)
    back_buf = bytearray(512 * 512 * 4)
    halo_buf = bytearray(512 * 512 * 4)
    arm_rest_l_buf = bytearray(512 * 512 * 4)
    arm_rest_r_buf = bytearray(512 * 512 * 4)

    for y in range(512):
        for x in range(512):
            off = (y * 512 + x) * 4
            r, g, b, a = nb[off], nb[off + 1], nb[off + 2], nb[off + 3]
            if a < 20:
                continue
            if spec.halo_y_max is not None and y <= spec.halo_y_max and r > b + 20 and r > 155:
                halo_buf[off : off + 4] = nb[off : off + 4]
                continue

            dx_c = abs(x - 256.0)
            chin_y = (
                spec.chin_y_center - (dx_c ** 2) * 0.0024
                if dx_c <= spec.neck_half_w
                else spec.chin_y_edge
            )

            # Separate optional fluffy tail or translucent fairy/angel wings behind torso cleanly
            in_back = False
            if spec.back_layer_mode == "yuki_tail" and x >= 302 and 270 <= y <= 420:
                in_back = True
                back_buf[off : off + 4] = nb[off : off + 4]
                if x < 312:  # 10px seam overlap tucked under coat
                    body_buf[off : off + 4] = nb[off : off + 4]
            elif spec.back_layer_mode == "wings" and (x <= 176 or x >= 336) and 236 <= y <= 354:
                is_pink_hair = spec.character_id == "peppermint" and (r > g + 14 and r > 155)
                if not is_pink_hair:
                    in_back = True
                    back_buf[off : off + 4] = nb[off : off + 4]
                    if 164 <= x <= 348:
                        body_buf[off : off + 4] = nb[off : off + 4]

            if in_back and (x < 164 or x > 348 or (spec.back_layer_mode == "yuki_tail" and x > 312)):
                continue

            if y <= chin_y:
                head_buf[off : off + 4] = nb[off : off + 4]

            body_top = spec.chin_y_center - 5.0 - (dx_c ** 2) * 0.0016
            if y >= body_top and not (y < spec.chin_y_edge + 3.0 and (x < 194 or x > 318)):
                if _is_exposed_rest_hand(spec, x, y, r, g, b, a):
                    if x < 256:
                        arm_rest_l_buf[off : off + 4] = nb[off : off + 4]
                    else:
                        arm_rest_r_buf[off : off + 4] = nb[off : off + 4]
                else:
                    body_buf[off : off + 4] = nb[off : off + 4]

    # Collar / neck upward overlap fill so head tilting never shows a gap seam
    collar_y = spec.collar_src_y
    cx0, cx1 = spec.collar_x_span
    for dy_fill in range(1, 14):
        dst_y = collar_y - dy_fill
        for x in range(cx0, cx1):
            soff = (collar_y * 512 + x) * 4
            doff = (dst_y * 512 + x) * 4
            if nb[soff + 3] > 200 and body_buf[doff + 3] == 0:
                body_buf[doff : doff + 4] = nb[soff : soff + 4]

    return {
        "head": QImage(bytes(head_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "back_layer": QImage(bytes(back_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "halo": QImage(bytes(halo_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "body": QImage(bytes(body_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "arm_rest_left": QImage(bytes(arm_rest_l_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "arm_rest_right": QImage(bytes(arm_rest_r_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
    }


def generate_rig_pack_v2(spec: CharacterRigSpec) -> Path:
    """Derive a complete Schema V2 animated 2.5D rig pack into ``assets/redesign_rigs/<cid>/``."""
    cid = spec.character_id
    proto_dir = PROTO_ROOT / cid
    out_dir = RIG_ROOT / cid
    parts_dir = out_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    n_img = _load_rgba(proto_dir / "neutral.png")
    nb = _buf(n_img)
    xmas_img = _load_rgba(proto_dir / "christmas_idle.png")

    shadow = _make_shadow()
    keyboard_img = _draw_mini_keyboard(voxel=spec.voxel_style)
    t_hand_l, t_hand_r = _draw_typing_hands_v2(spec)
    sliced = _slice_body_head_v2(spec, n_img)
    faces = _extract_faces_v2(spec, proto_dir, n_img)
    hat_img, collar_img = _extract_christmas_parts(spec, nb, xmas_img)

    preview_256 = n_img.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    preview_256.save(str(out_dir / "preview.png"))

    parts_spec: dict[str, Any] = {}

    shadow_pivot = (256.0, 488.0)
    shadow_sp = _save_tight_crop(shadow, parts_dir / "shadow.png", logical_pivot=shadow_pivot)
    parts_spec["ground_shadow"] = {
        "image": "parts/shadow.png",
        "z": 2,
        "parent": "ground",
        "pivot": list(shadow_pivot),
        "sprite_pivot": list(shadow_sp or shadow_pivot),
        "slot": "shadow",
    }

    if spec.back_layer_mode in {"yuki_tail", "wings"}:
        back_pivot = (304.0, 360.0) if spec.back_layer_mode == "yuki_tail" else (256.0, 305.0)
        back_sp = _save_tight_crop(sliced["back_layer"], parts_dir / "back_accessory.png", logical_pivot=back_pivot)
        if back_sp is not None:
            parts_spec["back_accessory"] = {
                "image": "parts/back_accessory.png",
                "z": 14,
                "parent": "body",
                "pivot": list(back_pivot),
                "sprite_pivot": list(back_sp),
                "slot": "wings" if spec.back_layer_mode == "wings" else "tail",
                "swing_lag": 0.18,
            }

    body_pivot = (256.0, 385.0)
    body_sp = _save_tight_crop(sliced["body"], parts_dir / "body.png", logical_pivot=body_pivot)
    parts_spec["body"] = {
        "image": "parts/body.png",
        "z": 30,
        "parent": "root",
        "pivot": list(body_pivot),
        "sprite_pivot": list(body_sp or body_pivot),
        "slot": "body",
    }

    arm_l_pivot = (180.0, 372.0)
    arm_l_sp = _save_tight_crop(sliced["arm_rest_left"], parts_dir / "arm_rest_left.png", logical_pivot=arm_l_pivot)
    if arm_l_sp is not None:
        parts_spec["arm_rest_left"] = {
            "image": "parts/arm_rest_left.png",
            "z": 31,
            "parent": "body",
            "pivot": list(arm_l_pivot),
            "sprite_pivot": list(arm_l_sp),
            "slot": "arm_left",
        }

    arm_r_pivot = (332.0, 372.0)
    arm_r_sp = _save_tight_crop(sliced["arm_rest_right"], parts_dir / "arm_rest_right.png", logical_pivot=arm_r_pivot)
    if arm_r_sp is not None:
        parts_spec["arm_rest_right"] = {
            "image": "parts/arm_rest_right.png",
            "z": 31,
            "parent": "body",
            "pivot": list(arm_r_pivot),
            "sprite_pivot": list(arm_r_sp),
            "slot": "arm_right",
        }

    head_pivot = spec.head_pivot
    head_sp = _save_tight_crop(sliced["head"], parts_dir / "head.png", logical_pivot=head_pivot)
    parts_spec["head"] = {
        "image": "parts/head.png",
        "z": 50,
        "parent": "body",
        "pivot": list(head_pivot),
        "sprite_pivot": list(head_sp or head_pivot),
        "slot": "head",
    }

    if spec.halo_y_max is not None:
        halo_pivot = (256.0, 74.0)
        halo_sp = _save_tight_crop(sliced["halo"], parts_dir / "halo.png", logical_pivot=halo_pivot)
        if halo_sp is not None:
            parts_spec["halo"] = {
                "image": "parts/halo.png",
                "z": 86,
                "parent": "head",
                "pivot": list(halo_pivot),
                "sprite_pivot": list(halo_sp),
                "slot": "halo",
            }

    fx0, fy0 = min(196, spec.face_box[0] - 10), min(152, spec.face_box[1] - 10)
    face_sp = [round(head_pivot[0] - fx0, 2), round(head_pivot[1] - fy0, 2)]
    face_variants: dict[str, str] = {}
    for vname, f_img in faces.items():
        rel = f"parts/face_{vname}.png"
        f_img.save(str(out_dir / rel))
        face_variants[vname] = rel

    parts_spec["face_expr"] = {
        "image": face_variants["neutral"],
        "variants": face_variants,
        "default_variant": "neutral",
        "z": 58,
        "parent": "head",
        "pivot": list(head_pivot),
        "sprite_pivot": face_sp,
        "slot": "eyes",
    }

    kb_pivot = (256.0, 370.0)
    kb_sp = _save_tight_crop(keyboard_img, parts_dir / "keyboard.png", logical_pivot=kb_pivot)
    parts_spec["keyboard"] = {
        "image": "parts/keyboard.png",
        "z": 62,
        "parent": "root",
        "pivot": list(kb_pivot),
        "sprite_pivot": list(kb_sp or kb_pivot),
        "slot": "prop_keyboard",
        "visible": False,
    }

    thl_pivot = (224.0, 355.0)
    thl_sp = _save_tight_crop(t_hand_l, parts_dir / "typing_hand_left.png", logical_pivot=thl_pivot)
    parts_spec["typing_hand_left"] = {
        "image": "parts/typing_hand_left.png",
        "z": 66,
        "parent": "body",
        "pivot": list(thl_pivot),
        "sprite_pivot": list(thl_sp or thl_pivot),
        "slot": "typing_hand_left",
        "visible": False,
    }

    thr_pivot = (288.0, 355.0)
    thr_sp = _save_tight_crop(t_hand_r, parts_dir / "typing_hand_right.png", logical_pivot=thr_pivot)
    parts_spec["typing_hand_right"] = {
        "image": "parts/typing_hand_right.png",
        "z": 66,
        "parent": "body",
        "pivot": list(thr_pivot),
        "sprite_pivot": list(thr_sp or thr_pivot),
        "slot": "typing_hand_right",
        "visible": False,
    }

    attachments_cfg: dict[str, Any] = {}
    hat_sp = _save_tight_crop(hat_img, parts_dir / "christmas_hat.png", logical_pivot=head_pivot)
    attachments_cfg["christmas_hat"] = {
        "image": "parts/christmas_hat.png",
        "parent": "head",
        "z": 85,
        "pivot": list(head_pivot),
        "sprite_pivot": list(hat_sp or head_pivot),
        "swing_lag": 0.0,
    }
    if collar_img is not None:
        col_sp = _save_tight_crop(collar_img, parts_dir / "christmas_collar.png", logical_pivot=body_pivot)
        if col_sp is not None:
            attachments_cfg["christmas_collar"] = {
                "image": "parts/christmas_collar.png",
                "parent": "body",
                "z": 59,
                "pivot": list(body_pivot),
                "sprite_pivot": list(col_sp),
                "swing_lag": 0.0,
            }

    animations_cfg: dict[str, Any] = {}
    for st in ALL_INTERACTION_STATES:
        clip = spec.animation_profile["clips"][st]
        animations_cfg[st] = {
            "frames": ["preview.png"],
            "frame_duration_ms": 200,
            "loop": bool(clip["loop"]),
            "priority": int(clip["priority"]),
            "next_state": clip["next_state"],
        }

    manifest = {
        "schema_version": 2,
        "character_id": cid,
        "display_name": spec.display_name,
        "description": spec.description,
        "tagline": spec.tagline,
        "author": "Desktop Buddy (Redesigned Chibi 2.5D Rig)",
        "art_style": "nendoroid_anime_chibi_2_5d",
        "asset_version": "2.0.0",
        "canvas_width": 256,
        "canvas_height": 256,
        "default_scale": 1.0,
        "default_animation": "idle",
        "preview": "preview.png",
        "character_category": spec.character_category,
        "identity": {
            "universe": spec.universe,
            "species_or_form": spec.species_or_form,
            "visual_traits": list(spec.visual_traits),
        },
        "personality": {
            "base_profile_id": spec.base_profile_id,
            "fallback_python_profile_id": spec.fallback_python_profile_id,
        },
        "rig": {
            "render_mode": "layered_2_5d",
            "logical_width": 512,
            "logical_height": 512,
            "anchor_ground": [256.0, 488.0],
            "parts": parts_spec,
        },
        "seasonal_appearance": {
            "christmas": {
                "display_label": "Christmas Holiday Accessory",
                "particle_preset": "snowflakes",
                "attachments": attachments_cfg,
            }
        },
        "animation_profile": spec.animation_profile,
        "supported_states": list(ALL_INTERACTION_STATES),
        "animations": animations_cfg,
    }

    (out_dir / "character.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out_dir
