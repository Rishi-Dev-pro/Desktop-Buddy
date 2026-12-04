"""Extract and build 256x256 RGBA sprite assets and character.json for cutie gadhi.

Reads the untouched original sprite sheet from
``assets/source_art/cutie_gadhi/cutie_gadhi_sprite_sheet.jpg``, cleanly removes
the exterior black backdrop via border floodfill + 1-2px color-decontaminated
alpha feathering (preserving interior black bead eyes, stitch crevices, and
floating symbols such as ?, !, zZ, and motion sparks), aligns every pose on a
consistent 256x256 transparent canvas, writes multi-frame PNG animations across
all 12 canonical states plus preview.png, and writes character.json.
"""

from __future__ import annotations

import json
import os
from collections import deque
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

CANVAS_SIZE = 256
UNIFORM_SCALE = 0.84
ANCHOR_CENTER_X = 128.0
ANCHOR_BASELINE_Y = 216.0

# Grid dividers measured along pure-black gutters of the 1024x1012 sprite sheet.
Y_CUTS = (0, 253, 509, 755, 1012)
X_CUTS = (0, 254, 512, 768, 1024)

BG_LUMA_MAX = 14
MIN_COMPONENT_PIXELS = 25

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_SHEET_PATH = REPO_ROOT / "assets" / "source_art" / "cutie_gadhi" / "cutie_gadhi_sprite_sheet.jpg"
CHAR_ROOT = REPO_ROOT / "assets" / "characters" / "cutie_gadhi"


@dataclass(frozen=True)
class CleanedCell:
    """Cleaned transparent cell plus split main octopus vs floating accessory layers."""

    full_image: QImage
    body_image: QImage
    extras_image: QImage
    left_extras: QImage
    right_extras: QImage
    body_mid_x: float
    body_top_y: int
    body_bottom_y: int
    cell_width: int
    cell_height: int


def _extract_cell(src_buf: bytes, sheet_w: int, row: int, col: int) -> CleanedCell:
    y0, y1 = Y_CUTS[row], Y_CUTS[row + 1]
    x0, x1 = X_CUTS[col], X_CUTS[col + 1]
    cw, ch = x1 - x0, y1 - y0
    n_px = cw * ch

    pix: list[tuple[int, int, int]] = [(0, 0, 0)] * n_px
    lum: list[int] = [0] * n_px
    for ly in range(ch):
        src_row = (y0 + ly) * sheet_w + x0
        dst_row = ly * cw
        for lx in range(cw):
            i = (src_row + lx) * 4
            r, g, b = src_buf[i], src_buf[i + 1], src_buf[i + 2]
            idx = dst_row + lx
            pix[idx] = (r, g, b)
            lum[idx] = max(r, g, b)

    # 1. Exterior floodfill starting on outer rectangle corners/edges so enclosed
    # shiny black bead eyes and deep yarn shadows remain 100% intact.
    ext_bg = [False] * n_px
    q: deque[int] = deque()
    for lx in range(cw):
        for ly in (0, ch - 1):
            idx = ly * cw + lx
            if lum[idx] <= BG_LUMA_MAX and not ext_bg[idx]:
                ext_bg[idx] = True
                q.append(idx)
    for ly in range(ch):
        for lx in (0, cw - 1):
            idx = ly * cw + lx
            if lum[idx] <= BG_LUMA_MAX and not ext_bg[idx]:
                ext_bg[idx] = True
                q.append(idx)
    while q:
        idx = q.popleft()
        lx, ly = idx % cw, idx // cw
        for nb in (
            idx - 1 if lx > 0 else -1,
            idx + 1 if lx + 1 < cw else -1,
            idx - cw if ly > 0 else -1,
            idx + cw if ly + 1 < ch else -1,
        ):
            if nb >= 0 and not ext_bg[nb] and lum[nb] <= BG_LUMA_MAX:
                ext_bg[nb] = True
                q.append(nb)

    # 2. Connected components of remaining foreground to discard < 25px JPEG dust
    # and identify the main crocheted octopus body vs floating symbols.
    vis = [False] * n_px
    comps: list[list[int]] = []
    for idx in range(n_px):
        if not ext_bg[idx] and not vis[idx]:
            vis[idx] = True
            cq = deque([idx])
            pts: list[int] = []
            while cq:
                cur = cq.popleft()
                pts.append(cur)
                cx, cy = cur % cw, cur // cw
                for nb in (
                    cur - 1 if cx > 0 else -1,
                    cur + 1 if cx + 1 < cw else -1,
                    cur - cw if cy > 0 else -1,
                    cur + cw if cy + 1 < ch else -1,
                ):
                    if nb >= 0 and not ext_bg[nb] and not vis[nb]:
                        vis[nb] = True
                        cq.append(nb)
            if len(pts) < MIN_COMPONENT_PIXELS:
                for p in pts:
                    ext_bg[p] = True
            else:
                comps.append(pts)

    comps.sort(key=len, reverse=True)
    main_set = set(comps[0]) if comps else set()

    # Main component horizontal midline & vertical bounds (for rock-steady centering)
    if comps:
        xs = [p % cw for p in comps[0]]
        ys = [p // cw for p in comps[0]]
        body_mid_x = (min(xs) + max(xs)) / 2.0
        body_top_y = min(ys)
        body_bottom_y = max(ys)
    else:
        body_mid_x = cw / 2.0
        body_top_y = 0
        body_bottom_y = ch - 1

    # 3. Edge distance map from ext_bg (1..3 pixels) for black-backdrop de-haloing
    dist = [99] * n_px
    dq: deque[int] = deque()
    for idx, is_bg in enumerate(ext_bg):
        if is_bg:
            dist[idx] = 0
            dq.append(idx)
    while dq:
        cur = dq.popleft()
        d = dist[cur]
        if d >= 3:
            continue
        cx, cy = cur % cw, cur // cw
        for oy in (-1, 0, 1):
            ny = cy + oy
            if ny < 0 or ny >= ch:
                continue
            for ox in (-1, 0, 1):
                if ox == 0 and oy == 0:
                    continue
                nx = cx + ox
                if 0 <= nx < cw:
                    nb = ny * cw + nx
                    if dist[nb] > d + 1:
                        dist[nb] = d + 1
                        dq.append(nb)

    full_buf = bytearray(n_px * 4)
    body_buf = bytearray(n_px * 4)
    extra_buf = bytearray(n_px * 4)
    left_buf = bytearray(n_px * 4)
    right_buf = bytearray(n_px * 4)

    for ly in range(ch):
        for lx in range(cw):
            idx = ly * cw + lx
            if ext_bg[idx]:
                continue
            r, g, b = pix[idx]
            d = dist[idx]
            luma = lum[idx]
            alpha_byte = 255

            if d == 1 or (d == 2 and luma < 115):
                best_l = 0
                best_rgb = (r, g, b)
                for rad in (1, 2, 3):
                    for dy in range(-rad, rad + 1):
                        ny = ly + dy
                        if ny < 0 or ny >= ch:
                            continue
                        for dx in range(-rad, rad + 1):
                            nx = lx + dx
                            if nx < 0 or nx >= cw:
                                continue
                            nidx = ny * cw + nx
                            if not ext_bg[nidx] and dist[nidx] >= max(d + 1, 2):
                                nl = lum[nidx]
                                if nl > best_l:
                                    best_l = nl
                                    best_rgb = pix[nidx]
                threshold_ratio = 0.94 if d == 1 else 0.72
                if best_l > 40 and luma < best_l * threshold_ratio:
                    noise = 6.0
                    alpha_f = max(0.0, min(1.0, (luma - noise) / max(best_l - noise, 45.0)))
                    if alpha_f < 0.06:
                        continue
                    if alpha_f >= 0.55:
                        ur = min(255, int(round(r / alpha_f)))
                        ug = min(255, int(round(g / alpha_f)))
                        ub = min(255, int(round(b / alpha_f)))
                        w_ref = max(0.0, (0.85 - alpha_f) / 0.30) * 0.55
                        r = int(round(ur * (1.0 - w_ref) + best_rgb[0] * w_ref))
                        g = int(round(ug * (1.0 - w_ref) + best_rgb[1] * w_ref))
                        b = int(round(ub * (1.0 - w_ref) + best_rgb[2] * w_ref))
                    else:
                        r, g, b = best_rgb
                    alpha_byte = max(1, min(255, int(round(alpha_f * 255))))

            o = idx * 4
            rgba = bytes((r, g, b, alpha_byte))
            full_buf[o : o + 4] = rgba
            if idx in main_set:
                body_buf[o : o + 4] = rgba
            else:
                extra_buf[o : o + 4] = rgba
                if lx < body_mid_x:
                    left_buf[o : o + 4] = rgba
                else:
                    right_buf[o : o + 4] = rgba

    def _to_img(raw: bytearray) -> QImage:
        img = QImage(cw, ch, QImage.Format.Format_RGBA8888)
        ptr = img.bits()
        ptr[:] = raw
        # Convert to premultiplied ARGB32 before SmoothTransformation scaling so
        # transparent exterior pixels (0,0,0,0) never bleed dark halos onto edges.
        return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

    return CleanedCell(
        full_image=_to_img(full_buf),
        body_image=_to_img(body_buf),
        extras_image=_to_img(extra_buf),
        left_extras=_to_img(left_buf),
        right_extras=_to_img(right_buf),
        body_mid_x=body_mid_x,
        body_top_y=body_top_y,
        body_bottom_y=body_bottom_y,
        cell_width=cw,
        cell_height=ch,
    )


def _scale_layer(img: QImage, scale: float) -> QImage:
    nw = max(1, int(round(img.width() * scale)))
    nh = max(1, int(round(img.height() * scale)))
    return img.scaled(nw, nh, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _render_canvas(
    layers: list[tuple[QImage, float, float, float]],
    base_ox: float,
    base_oy: float,
) -> QImage:
    """Compose pre-scaled layers onto a transparent 256x256 ARGB32 canvas."""
    out = QImage(CANVAS_SIZE, CANVAS_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    for img, dx, dy, opacity in layers:
        p.setOpacity(opacity)
        p.drawImage(int(round(base_ox + dx)), int(round(base_oy + dy)), img)
    p.end()
    return out


def _compose_cell_layers(
    cell: CleanedCell,
    *,
    dx: float = 0.0,
    dy: float = 0.0,
    extra_dx: float = 0.0,
    extra_dy: float = 0.0,
    extra_opacity: float = 1.0,
    left_dx: float = 0.0,
    left_dy: float = 0.0,
    left_opacity: float = 1.0,
    right_dx: float = 0.0,
    right_dy: float = 0.0,
    right_opacity: float = 1.0,
    split_sides: bool = False,
    baseline_y: float = ANCHOR_BASELINE_Y,
) -> QImage:
    scale = UNIFORM_SCALE
    # Anchor horizontally by body midline and vertically by bottom baseline of body
    # (for typing cell (3,1) keyboard extends ~12px below paws, handled via baseline_y).
    base_ox = ANCHOR_CENTER_X - cell.body_mid_x * scale
    base_oy = baseline_y - cell.body_bottom_y * scale

    layers: list[tuple[QImage, float, float, float]] = [
        (_scale_layer(cell.body_image, scale), dx, dy, 1.0),
    ]
    if split_sides:
        layers.append((_scale_layer(cell.left_extras, scale), dx + left_dx, dy + left_dy, left_opacity))
        layers.append((_scale_layer(cell.right_extras, scale), dx + right_dx, dy + right_dy, right_opacity))
    else:
        layers.append((_scale_layer(cell.extras_image, scale), dx + extra_dx, dy + extra_dy, extra_opacity))
    return _render_canvas(layers, base_ox, base_oy)


def build_cutie_gadhi_assets(source_sheet: Path = SOURCE_SHEET_PATH, out_root: Path = CHAR_ROOT) -> None:
    """Slice, clean background, generate 12-state animations + preview.png, and write character.json."""
    _app = QApplication.instance() or QApplication([])
    src = QImage(str(source_sheet)).convertToFormat(QImage.Format.Format_RGBA8888)
    if src.isNull():
        raise FileNotFoundError(f"Could not open source sprite sheet: {source_sheet}")

    sheet_w = src.width()
    src_buf = bytes(memoryview(src.constBits()))

    cells = {
        (r + 1, c + 1): _extract_cell(src_buf, sheet_w, r, c)
        for r in range(4)
        for c in range(4)
    }

    animations_frames: dict[str, list[QImage]] = {
        "idle": [
            _compose_cell_layers(cells[(1, 1)], dy=0),
            _compose_cell_layers(cells[(1, 2)], dy=-1),
            _compose_cell_layers(cells[(1, 4)], dy=0),
            _compose_cell_layers(cells[(1, 1)], dy=0),
            _compose_cell_layers(cells[(1, 3)], dy=1),
            _compose_cell_layers(cells[(1, 1)], dy=0),
        ],
        "happy": [
            _compose_cell_layers(cells[(2, 1)], dy=0),
            _compose_cell_layers(cells[(2, 3)], dy=-2),
            _compose_cell_layers(cells[(2, 4)], dy=-3, extra_dy=-1),
            _compose_cell_layers(cells[(2, 1)], dy=0),
        ],
        "excited": [
            _compose_cell_layers(cells[(2, 2)], dy=-5, extra_dy=-1),
            _compose_cell_layers(cells[(2, 4)], dy=-3, extra_dy=-1),
            _compose_cell_layers(cells[(2, 2)], dy=-7, extra_dy=-3),
            _compose_cell_layers(cells[(2, 3)], dy=-2),
        ],
        "sad": [
            _compose_cell_layers(cells[(3, 1)], dy=0),
            _compose_cell_layers(cells[(3, 2)], dy=1),
            _compose_cell_layers(cells[(3, 3)], dy=2),
            _compose_cell_layers(cells[(3, 2)], dy=1),
        ],
        "thinking": [
            _compose_cell_layers(cells[(4, 1)], dy=0, extra_dx=0, extra_dy=0),
            _compose_cell_layers(cells[(4, 1)], dy=-1, extra_dx=1, extra_dy=-3),
            _compose_cell_layers(cells[(4, 1)], dy=-1, extra_dx=0, extra_dy=-5),
            _compose_cell_layers(cells[(4, 1)], dy=0, extra_dx=-1, extra_dy=-2),
        ],
        "sleeping": [
            _compose_cell_layers(cells[(4, 4)], dy=0, extra_dx=0, extra_dy=0, extra_opacity=0.95),
            _compose_cell_layers(cells[(4, 4)], dy=-1, extra_dx=2, extra_dy=-3, extra_opacity=1.0),
            _compose_cell_layers(cells[(4, 4)], dy=-1, extra_dx=4, extra_dy=-6, extra_opacity=0.92),
            _compose_cell_layers(cells[(4, 4)], dy=0, extra_dx=2, extra_dy=-2, extra_opacity=0.88),
        ],
        "talking": [
            _compose_cell_layers(cells[(2, 1)], dy=0),
            _compose_cell_layers(cells[(1, 4)], dy=0),
            _compose_cell_layers(cells[(2, 3)], dy=-1),
            _compose_cell_layers(cells[(1, 1)], dy=0),
        ],
        "typing": [
            _compose_cell_layers(
                cells[(4, 2)],
                dy=0,
                split_sides=True,
                left_dy=-1,
                left_opacity=1.0,
                right_opacity=0.72,
                baseline_y=224.0,
            ),
            _compose_cell_layers(
                cells[(4, 2)],
                dx=-1,
                dy=1,
                split_sides=True,
                left_opacity=0.75,
                right_dx=1,
                right_dy=-2,
                right_opacity=1.0,
                baseline_y=224.0,
            ),
            _compose_cell_layers(
                cells[(4, 2)],
                dx=1,
                dy=0,
                split_sides=True,
                left_dx=-1,
                left_dy=-2,
                left_opacity=1.0,
                right_opacity=0.90,
                baseline_y=224.0,
            ),
            _compose_cell_layers(
                cells[(4, 2)],
                dy=1,
                split_sides=True,
                left_opacity=0.82,
                right_dy=-1,
                right_opacity=1.0,
                baseline_y=224.0,
            ),
        ],
        "watching": [
            _compose_cell_layers(cells[(4, 3)], dy=0, extra_dx=0, extra_dy=0),
            _compose_cell_layers(cells[(4, 3)], dy=-1, extra_dx=2, extra_dy=-2),
            _compose_cell_layers(cells[(1, 2)], dy=0),
            _compose_cell_layers(cells[(4, 3)], dy=0, extra_dx=0, extra_dy=0),
        ],
        "listening": [
            _compose_cell_layers(cells[(3, 4)], dy=0),
            _compose_cell_layers(cells[(3, 4)], dy=-1),
            _compose_cell_layers(cells[(1, 3)], dy=1),
            _compose_cell_layers(cells[(3, 4)], dy=0),
        ],
        "hugging": [
            _compose_cell_layers(cells[(2, 4)], dy=-2, extra_opacity=0.95),
            _compose_cell_layers(cells[(3, 4)], dy=0),
            _compose_cell_layers(cells[(2, 4)], dy=-3, extra_dy=-1, extra_opacity=1.0),
            _compose_cell_layers(cells[(2, 1)], dy=0),
        ],
        "walking": [
            _compose_cell_layers(cells[(1, 1)], dx=-2, dy=0),
            _compose_cell_layers(cells[(1, 2)], dx=0, dy=-4),
            _compose_cell_layers(cells[(1, 4)], dx=2, dy=0),
            _compose_cell_layers(cells[(1, 2)], dx=0, dy=-3),
        ],
    }

    out_root.mkdir(parents=True, exist_ok=True)
    # Save preview.png using warm smiling crochet octopus (cell (2,1))
    preview_img = _compose_cell_layers(cells[(2, 1)], dy=0)
    preview_img.save(str(out_root / "preview.png"), "PNG")

    state_meta = {
        "idle": (280, True, 0, True, None),
        "happy": (200, False, 20, True, "idle"),
        "excited": (150, False, 30, True, "idle"),
        "sad": (300, False, 20, True, "idle"),
        "thinking": (290, True, 15, True, None),
        "sleeping": (360, True, 5, True, None),
        "talking": (190, True, 25, True, None),
        "typing": (190, True, 12, True, None),
        "watching": (280, True, 10, True, None),
        "listening": (300, True, 18, True, None),
        "hugging": (240, False, 25, True, "idle"),
        "walking": (210, True, 8, True, None),
    }

    anim_json: dict[str, dict[str, object]] = {}
    for state, frames in animations_frames.items():
        state_dir = out_root / state
        state_dir.mkdir(parents=True, exist_ok=True)
        rel_paths: list[str] = []
        for idx, frame in enumerate(frames, start=1):
            rel = f"{state}/frame_{idx:03d}.png"
            frame.save(str(out_root / rel), "PNG")
            rel_paths.append(rel)
        dur, loop, prio, intr, nxt = state_meta[state]
        anim_json[state] = {
            "frames": rel_paths,
            "frame_duration_ms": dur,
            "loop": loop,
            "priority": prio,
            "interruptible": intr,
            "next_state": nxt,
        }

    manifest_payload = {
        "schema_version": 1,
        "character_id": "cutie_gadhi",
        "display_name": "cutie gadhi",
        "description": "Gentle handmade crocheted pink octopus companion with cozy expressions and soft yarn charm.",
        "tagline": "Gentle handmade crocheted pink octopus companion.",
        "author": "Desktop Buddy",
        "art_style": "crocheted_plush_sprite",
        "asset_version": "0.1.0",
        "canvas_width": CANVAS_SIZE,
        "canvas_height": CANVAS_SIZE,
        "default_scale": 1.0,
        "default_animation": "idle",
        "preview": "preview.png",
        "personality_profile": "cutie_gadhi",
        "state_fallbacks": {},
        "supported_states": list(animations_frames.keys()),
        "animations": anim_json,
    }
    (out_root / "character.json").write_text(
        json.dumps(manifest_payload, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Built cutie_gadhi assets cleanly at {out_root} ({len(anim_json)} states).")


if __name__ == "__main__":
    build_cutie_gadhi_assets()
