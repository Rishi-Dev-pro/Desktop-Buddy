"""Derive layered 2.5D animated chibi rig packs strictly from approved redesign prototypes."""

from __future__ import annotations

import json
import math
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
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


@dataclass(frozen=True)
class RedesignRigConfig:
    """Extraction geometry and character metadata for a redesigned 2.5D rig."""

    character_id: str
    display_name: str
    description: str
    tagline: str
    base_profile_id: str
    fallback_python_profile_id: str
    universe: str
    species_or_form: str
    visual_traits: tuple[str, ...]
    expr_transform: tuple[float, float, float]
    christmas_dx: int
    animation_profile: dict[str, Any]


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


def _extract_christmas_hat(cid: str, n_buf: bytearray, xmas_img: QImage, xmas_dx: int) -> QImage:
    xmas_al = _align_shift(xmas_img, xmas_dx, 0)
    xb = _buf(xmas_al)
    y_max_hat = 142 if cid != "nezuko" else 148
    cand = [[False] * 512 for _ in range(512)]
    for y in range(y_max_hat):
        for x in range(110, 405):
            off = (y * 512 + x) * 4
            if xb[off + 3] < 20:
                continue
            na = n_buf[off + 3]
            diff = abs(n_buf[off] - xb[off]) + abs(n_buf[off + 1] - xb[off + 1]) + abs(n_buf[off + 2] - xb[off + 2])
            if na < 40 or diff > 42:
                cand[y][x] = True

    keep = [[False] * 512 for _ in range(512)]
    q: deque[tuple[int, int]] = deque()
    for y in range(95):
        for x in range(120, 395):
            if cand[y][x] and not keep[y][x]:
                keep[y][x] = True
                q.append((x, y))
    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 105 <= nx < 410 and 0 <= ny < y_max_hat and cand[ny][nx] and not keep[ny][nx]:
                keep[ny][nx] = True
                q.append((nx, ny))

    hat_buf = bytearray(512 * 512 * 4)
    for y in range(1, y_max_hat):
        for x in range(110, 405):
            if keep[y][x] or any(keep[y + dy][x + dx] for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                off = (y * 512 + x) * 4
                if xb[off + 3] > 20:
                    hat_buf[off : off + 4] = xb[off : off + 4]
    return QImage(bytes(hat_buf), 512, 512, QImage.Format.Format_RGBA8888).copy()


def _is_clean_skin_pixel(r: int, g: int, b: int, a: int) -> bool:
    return a > 220 and r > 226 and g > 186 and b > 170 and (r - b) >= 8


def _sample_skin_at(nb: bytearray, x: int, y_min: int, y_max: int) -> tuple[int, int, int] | None:
    for y in range(y_min, y_max):
        off = (y * 512 + x) * 4
        if _is_clean_skin_pixel(nb[off], nb[off + 1], nb[off + 2], nb[off + 3]):
            return (nb[off], nb[off + 1], nb[off + 2])
    return None


def _build_seamless_eyelid_base(cid: str, n_img: QImage) -> tuple[QImage, float, tuple[int, int, int]]:
    """Remove open eyes seamlessly using smooth median 2D skin gradient + wide eye-ellipse feathering."""
    nb = _buf(n_img)
    out = QImage(n_img)
    ob = bytearray(out.constBits())

    def median_skin_box(x0: int, x1: int, y0: int, y1: int, default_rgb: tuple[int, int, int]) -> tuple[int, int, int]:
        rs: list[int] = []
        gs: list[int] = []
        bs: list[int] = []
        for y in range(y0, y1):
            for x in range(x0, x1):
                off = (y * 512 + x) * 4
                if _is_clean_skin_pixel(nb[off], nb[off + 1], nb[off + 2], nb[off + 3]):
                    rs.append(nb[off])
                    gs.append(nb[off + 1])
                    bs.append(nb[off + 2])
        if not rs:
            return default_rgb
        rs.sort()
        gs.sort()
        bs.sort()
        mid = len(rs) // 2
        return (rs[mid], gs[mid], bs[mid])

    forehead_skin = median_skin_box(236, 276, 146, 160, (253, 235, 220))
    lower_cheek_skin = median_skin_box(236, 276, 206, 220, forehead_skin)

    # Character-exact full eye + outer-lash + upper-lid crease bounds (eyebrows, Mitsuri bangs, beauty marks & Nezuko muzzle untouched)
    if cid == "nezuko":
        eye_centers = ((221.0, 181.5), (291.0, 181.5))
        rx, ry = 25.5, 22.0
        top_min_y, bot_max_y = 165, 203
        lash_cy = 185.0
    elif cid == "mitsuri":
        eye_centers = ((222.5, 200.5), (289.5, 200.5))
        rx, ry = 25.0, 24.5
        top_min_y, bot_max_y = 175, 221
        lash_cy = 198.5
    else:  # shinobu
        eye_centers = ((222.0, 199.5), (290.0, 199.5))
        rx, ry = 25.5, 24.0
        top_min_y, bot_max_y = 175, 221
        lash_cy = 199.0

    for cx, cy in eye_centers:
        # Sample clean per-eye top lid & cheek skin locally for zero vertical stripes
        local_top = median_skin_box(int(cx - 10), int(cx + 10), top_min_y - 6, top_min_y + 2, forehead_skin)
        local_bot = median_skin_box(int(cx - 10), int(cx + 10), bot_max_y, bot_max_y + 8, lower_cheek_skin)

        for y in range(top_min_y, bot_max_y + 1):
            v_t = max(0.0, min(1.0, (y - top_min_y) / max(1.0, bot_max_y - top_min_y)))
            # Smooth 2D vertical interpolation (constant along X -> zero vertical bands!)
            smooth_rgb = (
                int(local_top[0] * (1.0 - v_t) + local_bot[0] * v_t),
                int(local_top[1] * (1.0 - v_t) + local_bot[1] * v_t),
                int(local_top[2] * (1.0 - v_t) + local_bot[2] * v_t),
            )
            for x in range(int(cx - rx - 1), int(cx + rx + 2)):
                d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                if d >= 1.0:
                    continue
                off = (y * 512 + x) * 4
                r, g, b, a = nb[off], nb[off + 1], nb[off + 2], nb[off + 3]
                if a < 40:
                    continue
                # Preserve Mitsuri's foreground green/pink bangs cleanly
                if cid == "mitsuri" and y <= 190 and (g > r + 4 or (r > 205 and b > g and r - b < 35 and y <= 184)):
                    continue
                # Preserve outer side-hair silhouette framing face
                if (x <= 199 or x >= 313) and r < 150:
                    continue
                w = 1.0 if d < 0.85 else max(0.0, (1.0 - d) / 0.15)
                ob[off] = int(nb[off] * (1.0 - w) + smooth_rgb[0] * w)
                ob[off + 1] = int(nb[off + 1] * (1.0 - w) + smooth_rgb[1] * w)
                ob[off + 2] = int(nb[off + 2] * (1.0 - w) + smooth_rgb[2] * w)

    res = QImage(bytes(ob), 512, 512, QImage.Format.Format_RGBA8888).copy()
    return res, lash_cy, forehead_skin


def _extract_faces(cid: str, proto: Path, n_img: QImage, expr_tf: tuple[float, float, float]) -> dict[str, QImage]:
    sc, dx, dy = expr_tf
    nb = _buf(n_img)
    x0, y0, x1, y1 = 206, 162, 306, (213 if cid == "nezuko" else 238)
    fx0, fy0, fx1, fy1 = 196, 152, 316, 248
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

    lash_col = QColor(52, 34, 46) if cid != "mitsuri" else QColor(72, 42, 54)
    lid_crease_col = QColor(186, 146, 144, 110)

    # 1. Clean peaceful SLEEPY face built over seamless neutral eyelid base (preserves real smiles & Nezuko's muzzle!)
    sleepy_base, lash_cy, fallback_skin = _build_seamless_eyelid_base(cid, n_img)
    eye_xs = ((221.5, -1), (290.5, 1)) if cid == "nezuko" else ((222.5, -1), (289.5, 1))

    sleepy_full = QImage(sleepy_base)
    sp = QPainter(sleepy_full)
    sp.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Subtle cozy sleeping cheek glow
    blush_y = lash_cy + 15.0 if cid != "nezuko" else 203.0
    blush_alpha = 52 if cid == "mitsuri" else 38
    for cx, _side in eye_xs:
        grad = QRadialGradient(QPointF(cx, blush_y), 15.0)
        grad.setColorAt(0.0, QColor(255, 142, 162, blush_alpha))
        grad.setColorAt(1.0, QColor(255, 142, 162, 0))
        sp.setPen(Qt.PenStyle.NoPen)
        sp.setBrush(grad)
        sp.save()
        sp.translate(cx, blush_y)
        sp.scale(1.15, 0.55)
        sp.drawEllipse(QPointF(0.0, 0.0), 15.0, 15.0)
        sp.restore()

    for cx, side in eye_xs:
        # Soft thin upper eyelid crease
        sp.setBrush(Qt.BrushStyle.NoBrush)
        sp.setPen(QPen(lid_crease_col, 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        crease = QPainterPath()
        crease.moveTo(cx - 11.0, lash_cy - 3.5)
        crease.quadTo(cx, lash_cy + 1.5, cx + 11.0, lash_cy - 3.5)
        sp.drawPath(crease)

        # Smooth natural curved downward closed sleeping eyelid (deep peaceful u-curve)
        sp.setPen(QPen(lash_col, 2.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        lid = QPainterPath()
        lid.moveTo(cx - 13.0, lash_cy - 1.0)
        lid.quadTo(cx, lash_cy + 8.0, cx + 13.0, lash_cy - 1.0)
        sp.drawPath(lid)

        # Delicate outer corner eyelashes
        sp.setPen(QPen(lash_col, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        outer_x = cx + side * 13.0
        sp.drawLine(QPointF(outer_x - side * 1.5, lash_cy - 0.5), QPointF(outer_x + side * 3.0, lash_cy - 2.6))
        sp.drawLine(QPointF(outer_x - side * 3.2, lash_cy + 1.2), QPointF(outer_x + side * 1.2, lash_cy + 0.2))

    sp.end()
    faces["sleepy"] = crop_face(_buf(sleepy_full))

    # 2. Quick natural BLINK face (flatter calm stroke clearly distinct from sleepy's deeper relaxed curve & happy's ^ ^)
    blink_full = QImage(sleepy_base)
    bp = QPainter(blink_full)
    bp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    bp.setBrush(Qt.BrushStyle.NoBrush)
    bp.setPen(QPen(lash_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    blink_y = lash_cy - 1.0
    for cx, side in eye_xs:
        bpath = QPainterPath()
        bpath.moveTo(cx - 11.5, blink_y)
        bpath.quadTo(cx, blink_y + 1.6, cx + 11.5, blink_y)
        bp.drawPath(bpath)
        bp.drawLine(QPointF(cx + side * 11.0, blink_y), QPointF(cx + side * 13.5, blink_y - 1.2))
    bp.end()
    faces["blink"] = crop_face(_buf(blink_full))

    # 3. LAUGHING: radiant expr_happy + warm cheer cheeks
    laugh_full = QImage(aligned_imgs["happy"])
    lp = QPainter(laugh_full)
    lp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    lp.setPen(Qt.PenStyle.NoPen)
    lp.setBrush(QColor(255, 145, 165, 85))
    lp.drawEllipse(QPointF(222.0, 211.0), 10.5, 5.5)
    lp.drawEllipse(QPointF(290.0, 211.0), 10.5, 5.5)
    lp.end()
    faces["laughing"] = crop_face(_buf(laugh_full))

    # 4. CURIOUS / THINKING: subtle raised brow cue from neutral (no stacked mouth artifacts)
    skin_q = QColor(*fallback_skin)
    curious_full = QImage(n_img)
    cp = QPainter(curious_full)
    cp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    brow_y = 160 if cid == "nezuko" else 166
    brow_patch = n_img.copy(QRect(270, brow_y, 26, 12))
    cp.setPen(Qt.PenStyle.NoPen)
    cp.setBrush(skin_q)
    cp.drawRect(QRectF(270, brow_y, 26, 12))
    cp.drawImage(QPointF(270.0, float(brow_y - 2)), brow_patch)
    cp.end()
    faces["curious"] = crop_face(_buf(curious_full))

    # 5. PETTING: serene affectionate warmth
    pet_full = QImage(aligned_imgs["happy"])
    if cid == "shinobu":
        pp = QPainter(pet_full)
        pp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pp.drawImage(QRectF(236, 222, 40, 20), n_img, QRectF(236, 222, 40, 20))
        pp.setPen(Qt.PenStyle.NoPen)
        pp.setBrush(QColor(255, 138, 158, 95))
        pp.drawEllipse(QPointF(220.0, 212.0), 11.0, 5.5)
        pp.drawEllipse(QPointF(292.0, 212.0), 11.0, 5.5)
        pp.end()
    else:
        pp = QPainter(pet_full)
        pp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pp.setPen(Qt.PenStyle.NoPen)
        pp.setBrush(QColor(255, 138, 158, 95))
        pp.drawEllipse(QPointF(220.0, 212.0), 11.0, 5.5)
        pp.drawEllipse(QPointF(292.0, 212.0), 11.0, 5.5)
        pp.end()
    faces["petting"] = crop_face(_buf(pet_full))

    # 6. PLAYFUL: Shinobu poised open-eyed tease vs Mitsuri/Nezuko sparkly happy
    if cid == "shinobu":
        play_full = QImage(curious_full)
        plp = QPainter(play_full)
        plp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        plp.setPen(Qt.PenStyle.NoPen)
        plp.setBrush(QColor(255, 150, 175, 80))
        plp.drawEllipse(QPointF(220.0, 212.0), 10.0, 5.0)
        plp.drawEllipse(QPointF(292.0, 212.0), 10.0, 5.0)
        plp.end()
    else:
        play_full = QImage(aligned_imgs["happy"])
        plp = QPainter(play_full)
        plp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        plp.setPen(Qt.PenStyle.NoPen)
        plp.setBrush(QColor(255, 215, 120, 110))
        plp.drawEllipse(QPointF(214.0, 209.0), 3.0, 3.0)
        plp.drawEllipse(QPointF(298.0, 209.0), 3.0, 3.0)
        plp.end()
    faces["playful"] = crop_face(_buf(play_full))

    return faces


def _draw_mini_keyboard() -> QImage:
    """Create a cute perspective 2.5D miniature chibi keyboard prop matching anime line-art style."""
    img = _blank_512()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    outline = QColor(62, 44, 58)
    # Soft desk contact shadow beneath keyboard (x=172..340, y=384..404)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(46, 36, 62, 58))
    p.drawRoundedRect(QRectF(176.0, 386.0, 160.0, 14.0), 7.0, 7.0)

    # Lower 3D bevel lip
    lip_poly = QPolygonF(
        [
            QPointF(186.0, 344.0),
            QPointF(326.0, 344.0),
            QPointF(338.0, 389.0),
            QPointF(174.0, 389.0),
        ]
    )
    p.setBrush(QColor(225, 212, 224))
    p.setPen(QPen(outline, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolygon(lip_poly)

    # Top tilted deck face
    top_poly = QPolygonF(
        [
            QPointF(187.0, 343.0),
            QPointF(325.0, 343.0),
            QPointF(335.0, 381.0),
            QPointF(177.0, 381.0),
        ]
    )
    p.setBrush(QColor(252, 246, 244))
    p.drawPolygon(top_poly)

    # Inner recessed dark key-well bed
    well_poly = QPolygonF(
        [
            QPointF(193.0, 347.5),
            QPointF(319.0, 347.5),
            QPointF(327.0, 376.5),
            QPointF(185.0, 376.5),
        ]
    )
    p.setBrush(QColor(186, 174, 192))
    p.setPen(QPen(QColor(125, 110, 132), 1.0))
    p.drawPolygon(well_poly)

    # Individual sculpted keycaps across 4 perspective rows
    row_specs = (
        (349.0, 6.2, 10, (195.0, 317.0)),
        (356.2, 6.2, 10, (193.0, 319.0)),
        (363.4, 6.2, 9, (190.5, 321.5)),
    )
    key_outline = QPen(QColor(96, 76, 94), 1.0)
    for r_idx, (ry, kh, ncols, (rx0, rx1)) in enumerate(row_specs):
        step = (rx1 - rx0) / ncols
        for c in range(ncols):
            kx = rx0 + c * step + 1.2
            kw = step - 2.4
            col = QColor(255, 252, 254)
            if r_idx == 0 and c == 0:
                col = QColor(255, 176, 194)  # Cute pastel coral ESC key
            elif r_idx == 2 and c == ncols - 1:
                col = QColor(178, 226, 214)  # Soft pastel mint Enter key
            p.setPen(key_outline)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(kx, ry, kw, kh), 1.8, 1.8)

    # Bottom row: modifier keys + wide sculpted spacebar
    bot_y, bot_h = 370.4, 5.4
    bottom_blocks = (
        (188.0, 16.0, QColor(226, 214, 244)),
        (206.0, 14.0, QColor(255, 252, 254)),
        (222.0, 68.0, QColor(255, 236, 242)),  # Spacebar
        (292.0, 14.0, QColor(255, 252, 254)),
        (308.0, 16.0, QColor(226, 214, 244)),
    )
    for bx, bw, bcol in bottom_blocks:
        p.setPen(key_outline)
        p.setBrush(bcol)
        p.drawRoundedRect(QRectF(bx, bot_y, bw, bot_h), 1.8, 1.8)

    p.end()
    return img


def _draw_typing_hands(cid: str) -> tuple[QImage, QImage]:
    """Create character-matched foreground left & right sleeves + chibi typing hands poised over keyboard."""
    if cid == "shinobu":
        sleeve_col = QColor(248, 244, 248)
        trim_col = QColor(184, 228, 218)
        cuff_band = QColor(56, 48, 66)
    elif cid == "mitsuri":
        sleeve_col = QColor(252, 250, 252)
        trim_col = QColor(246, 206, 220)
        cuff_band = QColor(68, 52, 68)
    else:  # nezuko
        sleeve_col = QColor(88, 60, 56)
        trim_col = QColor(244, 178, 192)
        cuff_band = QColor(58, 38, 38)

    skin_col = QColor(253, 233, 216)
    outline_col = QColor(56, 38, 48)

    def make_hand(is_left: bool) -> QImage:
        img = _blank_512()
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        sign = 1.0 if is_left else -1.0
        # Shoulder->forearm->wrist reaching neatly right onto keyboard keycaps (~x=224 or 288, y=359)
        sh_x, sh_y = (186.0, 328.0) if is_left else (326.0, 328.0)
        wrist_x, wrist_y = (212.0, 353.0) if is_left else (300.0, 353.0)
        palm_x, palm_y = (225.0, 360.0) if is_left else (287.0, 360.0)

        # Compact chibi haori forearm cuff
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

        # Signature pastel trim band right on cuff edge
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

        # Cute chibi mitten-finger hand angled cleanly onto keycaps
        p.setPen(QPen(outline_col, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(skin_col)
        hand_rect = QRectF(palm_x - 10.5, palm_y - 6.5, 21.0, 14.0)
        p.drawRoundedRect(hand_rect, 6.5, 6.5)

        # Subtle sculpted finger hints pressing downward toward keys
        p.setPen(QPen(QColor(196, 148, 134), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(palm_x - 3.0, palm_y + 1.0), QPointF(palm_x - 3.0, palm_y + 6.5))
        p.drawLine(QPointF(palm_x + 3.0, palm_y + 1.0), QPointF(palm_x + 3.0, palm_y + 6.5))
        p.end()
        return img

    return make_hand(True), make_hand(False)


def _is_exposed_hand_pixel(cid: str, x: int, y: int, r: int, g: int, b: int, a: int) -> bool:
    """Detect exposed side-resting skin hand pixels cleanly below sleeve cuffs."""
    if a < 100:
        return False
    is_skin_tone = r > 202 and g > 160 and b > 138 and abs(r - b) > 16
    is_hand_outline = r < 95 and g < 85 and b < 95
    if not (is_skin_tone or is_hand_outline):
        return False
    if cid == "shinobu":
        return 366 <= y <= 395 and (164 <= x <= 194 or 318 <= x <= 348)
    if cid == "mitsuri":
        return 367 <= y <= 393 and (166 <= x <= 187 or 325 <= x <= 346)
    # nezuko
    return 344 <= y <= 368 and (149 <= x <= 174 or 337 <= x <= 362)


def _slice_body_head(cid: str, n_img: QImage) -> dict[str, QImage]:
    """Slice head, hair_back, body, and exposed resting lower hands (hidden cleanly during typing)."""
    nb = _buf(n_img)
    body_buf = bytearray(512 * 512 * 4)
    head_buf = bytearray(512 * 512 * 4)
    hair_back_buf = bytearray(512 * 512 * 4)
    arm_rest_l_buf = bytearray(512 * 512 * 4)
    arm_rest_r_buf = bytearray(512 * 512 * 4)

    for y in range(512):
        for x in range(512):
            off = (y * 512 + x) * 4
            r, g, b, a = nb[off], nb[off + 1], nb[off + 2], nb[off + 3]
            if a < 20:
                continue
            dx_c = abs(x - 256.0)
            is_head = False
            is_body = False
            is_hair_back = False

            if cid == "shinobu":
                chin_y = 259.0 - (dx_c ** 2) * 0.0028 if dx_c <= 46 else 274.0
                if y <= chin_y:
                    is_head = True
                if y >= 256.0 - (dx_c ** 2) * 0.0018 and not (y < 275 and (x < 212 or x > 300)):
                    is_body = True
            elif cid == "mitsuri":
                chin_y = 260.0 - (dx_c ** 2) * 0.0025 if dx_c <= 52 else 270.0
                if y <= chin_y:
                    is_head = True
                if y >= 256.0:
                    is_body = True
            else:  # nezuko
                chin_y = 244.0 - (dx_c ** 2) * 0.0020 if dx_c <= 44 else 252.0
                if y <= chin_y:
                    is_head = True
                if y >= 240.0 and not (y < 268 and (x < 190 or x > 322)):
                    is_body = True
                if 200 <= y <= 292 and (x < 214 or x > 298):
                    is_hair_back = True

            if is_head:
                head_buf[off : off + 4] = nb[off : off + 4]
            if is_body:
                if _is_exposed_hand_pixel(cid, x, y, r, g, b, a):
                    if x < 256:
                        arm_rest_l_buf[off : off + 4] = nb[off : off + 4]
                    else:
                        arm_rest_r_buf[off : off + 4] = nb[off : off + 4]
                else:
                    body_buf[off : off + 4] = nb[off : off + 4]
            if is_hair_back:
                hair_back_buf[off : off + 4] = nb[off : off + 4]

    collar_src_y = 262 if cid != "nezuko" else 245
    x_span = (228, 284) if cid != "mitsuri" else (188, 324)
    for dy_fill in range(1, 14):
        dst_y = collar_src_y - dy_fill
        for x in range(*x_span):
            soff = (collar_src_y * 512 + x) * 4
            doff = (dst_y * 512 + x) * 4
            if nb[soff + 3] > 200 and body_buf[doff + 3] == 0:
                body_buf[doff : doff + 4] = nb[soff : soff + 4]

    return {
        "head": QImage(bytes(head_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "hair_back": QImage(bytes(hair_back_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "body": QImage(bytes(body_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "arm_rest_left": QImage(bytes(arm_rest_l_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
        "arm_rest_right": QImage(bytes(arm_rest_r_buf), 512, 512, QImage.Format.Format_RGBA8888).copy(),
    }


def _clip(
    duration_ms: int,
    expression: str,
    tracks: dict[str, list[float]],
    *,
    loop: bool = False,
    priority: int = 20,
    interruptible: bool = True,
    next_state: str | None = "idle",
    easing: str = "ease_in_out",
    continuous: bool | None = None,
) -> dict[str, Any]:
    return {
        "duration_ms": duration_ms,
        "loop": loop,
        "priority": priority,
        "interruptible": interruptible,
        "next_state": next_state,
        "easing": easing,
        "expression": expression,
        "continuous": (not loop) if continuous is None else continuous,
        "tracks": tracks,
    }


def build_first_three_configs() -> tuple[RedesignRigConfig, ...]:
    """Return calibrated art, rig, and 14-state personality animation configs for Shinobu, Mitsuri, Nezuko."""
    shinobu_clips = {
        "idle": _clip(
            3000, "calm",
            {"body.ty": [0.0, -1.6, 0.0], "body.sy": [1.0, 1.012, 1.0], "head.rot": [0.0, 1.2, 0.0, -1.0, 0.0]},
            loop=True, priority=0, next_state=None, continuous=False,
        ),
        "typing": _clip(
            1120, "typing",
            {
                "body.sy": [1.0, 1.01, 1.0, 1.008, 1.0],
                "body.ty": [0.0, 0.8, 0.3, 0.8, 0.0],
                "head.ty": [0.0, 1.4, 0.8, 1.5, 0.0],
                "head.rot": [0.0, 1.6, -1.2, 1.4, 0.0],
                "arm_rest_left.opacity": [0.0],
                "arm_rest_right.opacity": [0.0],
                "keyboard.opacity": [1.0],
                "keyboard.ty": [0.0, 0.3, 0.0, 0.3, 0.0],
                "typing_hand_left.opacity": [1.0],
                "typing_hand_left.ty": [-1.2, 5.2, -1.8, 4.8, -0.8, 2.2, -1.2],
                "typing_hand_left.tx": [-1.0, 3.2, -2.5, 2.4, -0.8, -2.0, -1.0],
                "typing_hand_left.rot": [-2.0, 7.5, -4.0, 6.5, -1.5, 3.5, -2.0],
                "typing_hand_right.opacity": [1.0],
                "typing_hand_right.ty": [3.5, -1.6, 5.2, -0.8, 4.8, -1.2, 3.5],
                "typing_hand_right.tx": [1.5, -2.8, 3.0, -1.0, -3.2, 2.2, 1.5],
                "typing_hand_right.rot": [-3.0, 3.5, -7.5, 1.5, -7.0, 2.5, -3.0],
            },
            loop=True, priority=10, next_state=None, continuous=True,
        ),
        "thinking": _clip(
            1800, "thinking",
            {"body.rot": [0.0, 1.6, 1.6, 0.0], "head.rot": [0.0, 6.2, 6.2, 0.0], "head.ty": [0.0, -1.0, -1.0, 0.0]},
            loop=True, priority=12, next_state=None, continuous=True,
        ),
        "laughing": _clip(
            1350, "laughing",
            {"root.ty": [0.0, -5.0, -1.5, -4.5, 0.0], "body.rot": [0.0, -2.0, 2.0, -1.5, 0.0], "head.rot": [0.0, -4.8, 3.8, -3.5, 0.0]},
            priority=22,
        ),
        "petting": _clip(
            1500, "petting",
            {"root.ty": [0.0, -2.0, 0.0], "body.rot": [0.0, 1.8, 1.5, 0.0], "head.rot": [0.0, 5.5, 4.5, 0.0], "head.ty": [0.0, 1.8, 1.4, 0.0]},
            priority=24,
        ),
        "hugging": _clip(
            1750, "happy",
            {"root.ty": [0.0, -3.0, -2.5, 0.0], "root.sx": [1.0, 1.028, 1.025, 1.0], "root.sy": [1.0, 0.985, 0.985, 1.0], "body.rot": [0.0, 2.5, 2.0, 0.0], "head.rot": [0.0, 5.0, 4.5, 0.0]},
            priority=30, interruptible=False,
        ),
        "playing": _clip(
            1400, "playful",
            {"root.ty": [0.0, -5.8, -1.0, -4.8, 0.0], "body.rot": [0.0, -2.6, 2.6, -1.8, 0.0], "head.rot": [0.0, -6.5, 6.2, -4.5, 0.0]},
            priority=24,
        ),
        "waving": _clip(
            1400, "happy",
            {"root.ty": [0.0, -3.5, -2.5, 0.0], "body.rot": [0.0, -3.2, 1.5, -2.5, 0.0], "head.rot": [0.0, -5.8, 3.0, -4.5, 0.0]},
            priority=22,
        ),
        "listening": _clip(
            1650, "listening",
            {"body.ty": [0.0, -1.0, 0.0], "head.rot": [0.0, 3.8, 3.2, 0.0], "head.ty": [0.0, 1.6, 0.0, 1.2, 0.0]},
            loop=True, priority=14, next_state=None, continuous=True,
        ),
        "sleeping": _clip(
            2800, "sleepy",
            {"body.ty": [0.0, 2.0, 2.0], "body.sy": [1.0, 0.988, 0.988], "head.ty": [0.0, 2.4, 2.4], "head.rot": [0.0, 4.5, 4.5]},
            loop=True, priority=8, next_state=None, continuous=False,
        ),
        "happy": _clip(
            1300, "happy",
            {"root.ty": [0.0, -4.8, 0.0, -3.2, 0.0], "body.rot": [0.0, -2.0, 1.8, 0.0], "head.rot": [0.0, -4.2, 3.8, 0.0]},
            priority=20,
        ),
        "sad": _clip(
            1800, "sad",
            {"body.ty": [0.0, 2.2, 2.0, 0.0], "head.ty": [0.0, 2.5, 2.2, 0.0], "head.rot": [0.0, 4.5, 4.0, 0.0]},
            priority=22,
        ),
        "surprised": _clip(
            1100, "surprised",
            {"root.ty": [0.0, -5.2, 0.0], "root.sy": [1.0, 1.028, 1.0], "head.rot": [0.0, -2.5, 1.5, 0.0]},
            priority=24, easing="ease_out_back",
        ),
        "shy": _clip(
            1650, "shy",
            {"root.sx": [1.0, 0.988, 0.99, 1.0], "body.rot": [0.0, -1.8, -1.5, 0.0], "head.rot": [0.0, -6.2, -5.5, 0.0], "head.ty": [0.0, 1.5, 1.2, 0.0]},
            priority=22,
        ),
    }

    mitsuri_clips = {
        "idle": _clip(
            2100, "calm",
            {"body.ty": [0.0, -2.4, 0.0], "body.sy": [1.0, 1.018, 1.0], "head.rot": [0.0, 2.2, 0.0, -2.2, 0.0]},
            loop=True, priority=0, next_state=None, continuous=False,
        ),
        "typing": _clip(
            840, "typing",
            {
                "body.ty": [0.0, -2.0, 0.5, -1.8, 0.0],
                "body.sy": [1.0, 1.015, 0.995, 1.015, 1.0],
                "head.ty": [0.0, 2.2, -0.5, 2.0, 0.0],
                "head.rot": [0.0, -3.5, 3.2, -2.5, 0.0],
                "arm_rest_left.opacity": [0.0],
                "arm_rest_right.opacity": [0.0],
                "keyboard.opacity": [1.0],
                "keyboard.ty": [0.0, 0.8, -0.3, 0.8, 0.0],
                "typing_hand_left.opacity": [1.0],
                "typing_hand_left.ty": [-1.5, 6.2, -2.2, 5.8, -1.2, 5.2, -1.5],
                "typing_hand_left.tx": [-1.5, 4.2, -3.5, 3.8, -2.5, 3.0, -1.5],
                "typing_hand_left.rot": [-3.0, 9.5, -5.5, 8.8, -2.0, 7.2, -3.0],
                "typing_hand_right.opacity": [1.0],
                "typing_hand_right.ty": [4.5, -2.2, 6.2, -1.2, 5.8, -1.8, 4.5],
                "typing_hand_right.tx": [2.0, -3.8, 4.2, -1.8, -4.2, 3.4, 2.0],
                "typing_hand_right.rot": [-4.0, 5.0, -9.5, 2.5, -8.8, 3.5, -4.0],
            },
            loop=True, priority=10, next_state=None, continuous=True,
        ),
        "thinking": _clip(
            1500, "thinking",
            {"root.ty": [0.0, -3.0, -2.5, 0.0], "body.rot": [0.0, 2.8, 2.5, 0.0], "head.rot": [0.0, 8.2, 7.8, 0.0]},
            loop=True, priority=12, next_state=None, continuous=True,
        ),
        "laughing": _clip(
            1200, "laughing",
            {"root.ty": [0.0, -14.0, -1.5, -12.0, 0.0], "root.sx": [1.0, 0.968, 1.038, 0.972, 1.0], "root.sy": [1.0, 1.045, 0.965, 1.04, 1.0], "body.rot": [0.0, -4.0, 4.0, -3.2, 0.0], "head.rot": [0.0, -7.8, 7.2, -6.0, 0.0]},
            priority=22,
        ),
        "petting": _clip(
            1450, "petting",
            {"root.ty": [0.0, -4.0, 0.0, -3.5, 0.0], "root.sx": [1.0, 1.035, 1.0, 1.03, 1.0], "root.sy": [1.0, 0.975, 1.0, 0.98, 1.0], "body.rot": [0.0, 3.2, -2.8, 2.8, 0.0], "head.rot": [0.0, 8.5, -4.5, 7.2, 0.0], "head.ty": [0.0, 2.2, 0.8, 2.0, 0.0]},
            priority=24,
        ),
        "hugging": _clip(
            1750, "happy",
            {"root.ty": [0.0, -5.8, -4.5, 0.0], "root.sx": [1.0, 1.055, 1.048, 1.0], "root.sy": [1.0, 0.96, 0.965, 1.0], "body.rot": [0.0, 4.4, 3.8, 0.0], "head.rot": [0.0, 8.0, 7.0, 0.0]},
            priority=30, interruptible=False,
        ),
        "playing": _clip(
            1250, "playing",
            {"root.ty": [0.0, -16.0, 0.0, -13.0, 0.0], "root.sx": [1.0, 0.96, 1.048, 0.968, 1.0], "root.sy": [1.0, 1.055, 0.955, 1.045, 1.0], "body.rot": [0.0, -4.8, 4.8, -3.5, 0.0], "head.rot": [0.0, -9.2, 9.0, -6.5, 0.0]},
            priority=24,
        ),
        "waving": _clip(
            1250, "happy",
            {"root.ty": [0.0, -7.5, 0.0, -5.5, 0.0], "body.rot": [0.0, -5.2, 3.5, -4.0, 0.0], "head.rot": [0.0, -8.8, 5.2, -6.5, 0.0]},
            priority=22,
        ),
        "listening": _clip(
            1400, "listening",
            {"body.ty": [0.0, -2.0, 0.0], "head.rot": [0.0, 4.6, 3.8, 0.0], "head.ty": [0.0, 3.0, 0.0, 2.4, 0.0]},
            loop=True, priority=14, next_state=None, continuous=True,
        ),
        "sleeping": _clip(
            2400, "sleepy",
            {"body.ty": [0.0, 2.8, 2.8], "body.sy": [1.0, 0.98, 0.98], "head.ty": [0.0, 3.0, 3.0], "head.rot": [0.0, 6.2, 6.2]},
            loop=True, priority=8, next_state=None, continuous=False,
        ),
        "happy": _clip(
            1200, "happy",
            {"root.ty": [0.0, -11.5, 0.0, -8.5, 0.0], "root.sx": [1.0, 0.975, 1.035, 0.98, 1.0], "root.sy": [1.0, 1.04, 0.97, 1.03, 1.0], "head.rot": [0.0, -6.5, 6.2, -4.0, 0.0]},
            priority=20,
        ),
        "sad": _clip(
            1750, "sad",
            {"body.ty": [0.0, 3.5, 3.0, 0.0], "head.ty": [0.0, 3.5, 3.0, 0.0], "head.rot": [0.0, 7.2, 6.8, 0.0]},
            priority=22,
        ),
        "surprised": _clip(
            980, "surprised",
            {"root.ty": [0.0, -14.0, 0.0], "root.sy": [1.0, 1.055, 1.0], "head.rot": [0.0, -4.5, 3.0, 0.0]},
            priority=24, easing="ease_out_back",
        ),
        "shy": _clip(
            1550, "shy",
            {"root.sx": [1.0, 0.972, 0.978, 1.0], "body.rot": [0.0, -3.5, 3.2, -2.5, 0.0], "head.rot": [0.0, -9.0, -7.2, 0.0], "head.ty": [0.0, 2.0, 1.8, 0.0]},
            priority=22,
        ),
    }

    nezuko_clips = {
        "idle": _clip(
            2300, "calm",
            {"body.ty": [0.0, -2.0, 0.0], "body.sy": [1.0, 1.015, 1.0], "head.rot": [0.0, 2.4, 0.0, -2.4, 0.0]},
            loop=True, priority=0, next_state=None, continuous=False,
        ),
        "typing": _clip(
            960, "typing",
            {
                "body.ty": [0.0, -1.5, 0.3, -1.2, 0.0],
                "body.rot": [0.0, -1.4, 1.4, -1.0, 0.0],
                "head.ty": [0.0, 1.8, 0.2, 1.8, 0.0],
                "head.rot": [0.0, -4.8, 4.5, -3.0, 0.0],
                "arm_rest_left.opacity": [0.0],
                "arm_rest_right.opacity": [0.0],
                "keyboard.opacity": [1.0],
                "keyboard.ty": [0.0, 0.5, 0.0, 0.5, 0.0],
                "typing_hand_left.opacity": [1.0],
                "typing_hand_left.ty": [-1.2, 5.6, -1.8, 5.2, -0.8, 4.0, -1.2],
                "typing_hand_left.tx": [-1.2, 3.6, -2.8, 3.0, -1.8, 2.2, -1.2],
                "typing_hand_left.rot": [-2.5, 8.2, -4.5, 7.5, -1.5, 5.2, -2.5],
                "typing_hand_right.opacity": [1.0],
                "typing_hand_right.ty": [3.8, -1.8, 5.6, -0.8, 5.0, -1.2, 3.8],
                "typing_hand_right.tx": [1.5, -3.0, 3.6, -1.2, -3.4, 2.5, 1.5],
                "typing_hand_right.rot": [-3.5, 4.2, -8.2, 2.0, -7.5, 3.0, -3.5],
            },
            loop=True, priority=10, next_state=None, continuous=True,
        ),
        "thinking": _clip(
            1650, "thinking",
            {"body.rot": [0.0, 2.2, 2.0, 0.0], "head.rot": [0.0, 10.5, 10.0, 0.0], "head.ty": [0.0, -1.0, -1.0, 0.0]},
            loop=True, priority=12, next_state=None, continuous=True,
        ),
        "laughing": _clip(
            1250, "laughing",
            {"root.ty": [0.0, -10.5, -1.0, -9.0, 0.0], "root.sx": [1.0, 0.975, 1.032, 0.978, 1.0], "root.sy": [1.0, 1.038, 0.97, 1.032, 1.0], "body.rot": [0.0, -3.8, 3.8, -2.8, 0.0], "head.rot": [0.0, -7.2, 7.2, -5.0, 0.0]},
            priority=22,
        ),
        "petting": _clip(
            1500, "petting",
            {"root.ty": [0.0, -3.0, 0.0, -2.5, 0.0], "root.sx": [1.0, 1.032, 1.0, 1.028, 1.0], "root.sy": [1.0, 0.98, 1.0, 0.982, 1.0], "body.rot": [0.0, 2.6, -2.2, 2.2, 0.0], "head.rot": [0.0, 9.5, 6.5, 8.2, 0.0], "head.ty": [0.0, 2.4, 1.4, 2.0, 0.0]},
            priority=24,
        ),
        "hugging": _clip(
            1750, "happy",
            {"root.ty": [0.0, -4.2, -3.5, 0.0], "root.sx": [1.0, 1.045, 1.04, 1.0], "root.sy": [1.0, 0.97, 0.975, 1.0], "body.rot": [0.0, 3.5, 3.0, 0.0], "head.rot": [0.0, 7.5, 6.5, 0.0]},
            priority=30, interruptible=False,
        ),
        "playing": _clip(
            1300, "playing",
            {"root.ty": [0.0, -13.0, 0.0, -10.5, 0.0], "root.sx": [1.0, 0.968, 1.04, 0.972, 1.0], "root.sy": [1.0, 1.045, 0.965, 1.038, 1.0], "body.rot": [0.0, -4.2, 4.2, -3.0, 0.0], "head.rot": [0.0, -10.0, 9.5, -7.0, 0.0]},
            priority=24,
        ),
        "waving": _clip(
            1300, "happy",
            {"root.ty": [0.0, -6.5, 0.0, -4.8, 0.0], "body.rot": [0.0, -4.5, 2.8, -3.2, 0.0], "head.rot": [0.0, -9.8, 4.8, -7.2, 0.0]},
            priority=22,
        ),
        "listening": _clip(
            1450, "listening",
            {"body.ty": [0.0, -1.5, 0.0], "head.rot": [0.0, 5.2, 4.5, 0.0], "head.ty": [0.0, 2.5, 0.0, 2.0, 0.0]},
            loop=True, priority=14, next_state=None, continuous=True,
        ),
        "sleeping": _clip(
            2600, "sleepy",
            {"body.ty": [0.0, 2.5, 2.5], "body.sy": [1.0, 0.982, 0.982], "head.ty": [0.0, 3.0, 3.0], "head.rot": [0.0, 6.0, 6.0]},
            loop=True, priority=8, next_state=None, continuous=False,
        ),
        "happy": _clip(
            1250, "happy",
            {"root.ty": [0.0, -10.0, 0.0, -7.2, 0.0], "root.sx": [1.0, 0.978, 1.03, 0.982, 1.0], "root.sy": [1.0, 1.035, 0.972, 1.028, 1.0], "head.rot": [0.0, -8.5, 8.0, -4.5, 0.0]},
            priority=20,
        ),
        "sad": _clip(
            1750, "sad",
            {"body.ty": [0.0, 3.0, 2.6, 0.0], "head.ty": [0.0, 3.0, 2.6, 0.0], "head.rot": [0.0, 6.5, 6.0, 0.0]},
            priority=22,
        ),
        "surprised": _clip(
            1000, "surprised",
            {"root.ty": [0.0, -11.5, 0.0], "root.sy": [1.0, 1.042, 1.0], "head.rot": [0.0, -4.0, 3.0, 0.0]},
            priority=24, easing="ease_out_back",
        ),
        "shy": _clip(
            1600, "shy",
            {"root.sx": [1.0, 0.975, 0.98, 1.0], "body.rot": [0.0, -2.5, 2.2, -1.8, 0.0], "head.rot": [0.0, -9.5, -7.8, 0.0], "head.ty": [0.0, 1.8, 1.5, 0.0]},
            priority=22,
        ),
    }

    return (
        RedesignRigConfig(
            character_id="shinobu",
            display_name="Shinobu",
            description="Quiet, composed, and gently observant companion with graceful butterfly poise.",
            tagline="Composed, gentle companion offering steady focus beside your screen.",
            base_profile_id="calm_companion",
            fallback_python_profile_id="default_buddy",
            universe="demon_slayer",
            species_or_form="butterfly_swordswoman_chibi",
            visual_traits=("violet_eyes", "purple_tips", "butterfly_kanzashi", "butterfly_haori"),
            expr_transform=(0.625, 95.72, 27.0),
            christmas_dx=18,
            animation_profile={
                "preset": "composed_grace",
                "blink_interval_ms": [3200, 5600],
                "blink_duration_ms": 150,
                "breath_period_ms": 3000,
                "idle_amplitude": 0.72,
                "bounce_scale": 0.58,
                "motion_smoothing_ms": 170,
                "idle_continuous": False,
                "idle_pulse_interval_ms": 4800,
                "clips": shinobu_clips,
            },
        ),
        RedesignRigConfig(
            character_id="mitsuri",
            display_name="Mitsuri",
            description="Bright, affectionate, and boundlessly warm companion overflowing with upbeat cheer.",
            tagline="Warmhearted, bubbly companion spreading cheerful energy beside you.",
            base_profile_id="affectionate",
            fallback_python_profile_id="bubbles",
            universe="demon_slayer",
            species_or_form="love_pillar_chibi",
            visual_traits=("sakura_green_braids", "jade_eyes", "beauty_marks", "white_haori"),
            expr_transform=(0.6325, 93.72, 28.0),
            christmas_dx=-13,
            animation_profile={
                "preset": "bouncy_chibi",
                "blink_interval_ms": [2400, 4400],
                "blink_duration_ms": 130,
                "breath_period_ms": 2100,
                "idle_amplitude": 1.18,
                "bounce_scale": 1.38,
                "motion_smoothing_ms": 140,
                "idle_continuous": False,
                "idle_pulse_interval_ms": 3600,
                "clips": mitsuri_clips,
            },
        ),
        RedesignRigConfig(
            character_id="nezuko",
            display_name="Nezuko",
            description="Sweet, fiercely protective, and playfully affectionate companion with expressive eyes.",
            tagline="Gentle, devoted companion cheering you on with warm hops and head tilts.",
            base_profile_id="affectionate",
            fallback_python_profile_id="cutie_gadhi",
            universe="demon_slayer",
            species_or_form="bamboo_muzzle_chibi",
            visual_traits=("bamboo_muzzle", "pink_ribbon", "magenta_eyes", "asanoha_kimono"),
            expr_transform=(0.6175, 97.78, 28.5),
            christmas_dx=1,
            animation_profile={
                "preset": "default_gentle",
                "blink_interval_ms": [2200, 4000],
                "blink_duration_ms": 135,
                "breath_period_ms": 2300,
                "idle_amplitude": 1.05,
                "bounce_scale": 1.15,
                "motion_smoothing_ms": 150,
                "idle_continuous": False,
                "idle_pulse_interval_ms": 3900,
                "clips": nezuko_clips,
            },
        ),
    )


def generate_rig_pack(cfg: RedesignRigConfig) -> Path:
    """Derive a complete Schema V2 animated 2.5D rig pack into ``assets/redesign_rigs/<cid>/``."""
    cid = cfg.character_id
    proto_dir = PROTO_ROOT / cid
    out_dir = RIG_ROOT / cid
    parts_dir = out_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    n_img = _load_rgba(proto_dir / "neutral.png")
    nb = _buf(n_img)
    xmas_img = _load_rgba(proto_dir / "christmas_idle.png")

    shadow = _make_shadow()
    keyboard_img = _draw_mini_keyboard()
    t_hand_l, t_hand_r = _draw_typing_hands(cid)
    sliced = _slice_body_head(cid, n_img)
    faces = _extract_faces(cid, proto_dir, n_img, cfg.expr_transform)
    hat = _extract_christmas_hat(cid, nb, xmas_img, cfg.christmas_dx)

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

    head_pivot = (256.0, 256.0) if cid != "nezuko" else (256.0, 245.0)
    hair_back_sp = _save_tight_crop(sliced["hair_back"], parts_dir / "hair_back.png", logical_pivot=head_pivot)
    if hair_back_sp is not None:
        parts_spec["hair_back"] = {
            "image": "parts/hair_back.png",
            "z": 12,
            "parent": "head",
            "pivot": list(head_pivot),
            "sprite_pivot": list(hair_back_sp),
            "slot": "hair_back",
            "swing_lag": 0.25,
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

    arm_l_pivot = (182.0, 372.0)
    arm_l_sp = _save_tight_crop(sliced["arm_rest_left"], parts_dir / "arm_rest_left.png", logical_pivot=arm_l_pivot)
    parts_spec["arm_rest_left"] = {
        "image": "parts/arm_rest_left.png",
        "z": 31,
        "parent": "body",
        "pivot": list(arm_l_pivot),
        "sprite_pivot": list(arm_l_sp or arm_l_pivot),
        "slot": "arm_left",
    }

    arm_r_pivot = (330.0, 372.0)
    arm_r_sp = _save_tight_crop(sliced["arm_rest_right"], parts_dir / "arm_rest_right.png", logical_pivot=arm_r_pivot)
    parts_spec["arm_rest_right"] = {
        "image": "parts/arm_rest_right.png",
        "z": 31,
        "parent": "body",
        "pivot": list(arm_r_pivot),
        "sprite_pivot": list(arm_r_sp or arm_r_pivot),
        "slot": "arm_right",
    }

    head_sp = _save_tight_crop(sliced["head"], parts_dir / "head.png", logical_pivot=head_pivot)
    parts_spec["head"] = {
        "image": "parts/head.png",
        "z": 50,
        "parent": "body",
        "pivot": list(head_pivot),
        "sprite_pivot": list(head_sp or head_pivot),
        "slot": "head",
    }

    face_sp = [round(head_pivot[0] - 196.0, 2), round(head_pivot[1] - 152.0, 2)]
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

    # Miniature typing keyboard & hands: hidden cleanly (`visible: False`) unless active clip drives them!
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

    hat_sp = _save_tight_crop(hat, parts_dir / "christmas_hat.png", logical_pivot=head_pivot)

    animations_cfg: dict[str, Any] = {}
    for st in ALL_INTERACTION_STATES:
        clip = cfg.animation_profile["clips"][st]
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
        "display_name": cfg.display_name,
        "description": cfg.description,
        "tagline": cfg.tagline,
        "author": "Desktop Buddy (Redesigned Chibi 2.5D Rig)",
        "art_style": "nendoroid_anime_chibi_2_5d",
        "asset_version": "2.0.0",
        "canvas_width": 256,
        "canvas_height": 256,
        "default_scale": 1.0,
        "default_animation": "idle",
        "preview": "preview.png",
        "character_category": "anime",
        "identity": {
            "universe": cfg.universe,
            "species_or_form": cfg.species_or_form,
            "visual_traits": list(cfg.visual_traits),
        },
        "personality": {
            "base_profile_id": cfg.base_profile_id,
            "fallback_python_profile_id": cfg.fallback_python_profile_id,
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
                "display_label": "Christmas Holiday Hat",
                "particle_preset": "snowflakes",
                "attachments": {
                    "christmas_hat": {
                        "image": "parts/christmas_hat.png",
                        "parent": "head",
                        "z": 85,
                        "pivot": list(head_pivot),
                        "sprite_pivot": list(hat_sp or head_pivot),
                        "swing_lag": 0.0,
                    }
                },
            }
        },
        "animation_profile": cfg.animation_profile,
        "supported_states": list(ALL_INTERACTION_STATES),
        "animations": animations_cfg,
    }

    (out_dir / "character.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out_dir


def main() -> None:
    """Generate derived 2.5D animated rigs for requested remaining batches (preserving approved first three)."""
    import argparse
    import sys

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from scripts.redesign_10_configs import build_specs_for_batch
    from scripts.redesign_rig_builder import generate_rig_pack_v2

    parser = argparse.ArgumentParser(description="Build derived 2.5D redesigned rig packs.")
    parser.add_argument("--batch", choices=("1", "2", "3", "remaining"), default="remaining")
    args = parser.parse_args()

    batches = (1, 2, 3) if args.batch == "remaining" else (int(args.batch),)
    for batch_num in batches:
        for spec in build_specs_for_batch(batch_num):
            out_dir = generate_rig_pack_v2(spec)
            print(f"Generated redesigned rig pack (batch {batch_num}): {out_dir}")


if __name__ == "__main__":
    main()
