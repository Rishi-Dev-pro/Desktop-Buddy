"""Generate Desktop Buddy multi-resolution Windows .ico and .png app icons cleanly."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPixmap

ICON_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)


def _render_icon_frame(sprite: QImage, size: int) -> QImage:
    canvas = QImage(size, size, QImage.Format.Format_ARGB32)
    canvas.fill(Qt.GlobalColor.transparent)

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    pad = max(1, round(size * 0.05))
    diameter = size - (pad * 2)
    painter.setBrush(QColor("#FFF8EE"))
    border_w = max(1.0, size * 0.06)
    painter.setPen(QPen(QColor("#F48FB1"), border_w))
    painter.drawEllipse(pad, pad, diameter, diameter)

    inner_margin = max(2, round(size * 0.14))
    target = max(8, size - (inner_margin * 2))
    if not sprite.isNull():
        scaled = sprite.scaled(
            target,
            target,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        draw_x = (size - scaled.width()) // 2
        draw_y = (size - scaled.height()) // 2
        painter.drawImage(draw_x, draw_y, scaled)
    else:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F48FB1"))
        eye_r = max(2, size // 9)
        painter.drawEllipse(int(size * 0.34), int(size * 0.42), eye_r, eye_r)
        painter.drawEllipse(int(size * 0.56), int(size * 0.42), eye_r, eye_r)

    painter.end()
    return canvas


def _encode_png_bytes(image: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buf, "PNG"):
        raise RuntimeError("Failed encoding icon frame as PNG.")
    data = bytes(buf.data())
    buf.close()
    return data


def _encode_bmp_dib_payload(image: QImage) -> bytes:
    """Encode 32bpp bottom-up BGRA DIB + 1bpp AND mask cleanly for small Windows icon sizes."""
    argb = image.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = argb.width(), argb.height()
    xor_rows = bytearray()
    for y in range(h - 1, -1, -1):
        line = bytes(argb.constScanLine(y))[: w * 4]
        xor_rows.extend(line)

    and_stride = ((w + 31) // 32) * 4
    and_mask = bytearray()
    for y in range(h - 1, -1, -1):
        row = bytearray(and_stride)
        for x in range(w):
            alpha = argb.pixelColor(x, y).alpha()
            if alpha == 0:
                row[x // 8] |= 1 << (7 - (x % 8))
        and_mask.extend(row)

    bih = struct.pack(
        "<IIIHHIIIIII",
        40,  # biSize
        w,
        h * 2,  # XOR + AND masks combined height
        1,  # biPlanes
        32,  # biBitCount
        0,  # BI_RGB
        len(xor_rows) + len(and_mask),
        0,
        0,
        0,
        0,
    )
    return bih + bytes(xor_rows) + bytes(and_mask)


def pack_ico_bytes(frames_by_size: dict[int, QImage]) -> bytes:
    """Pack multiple QImage sizes into a multi-resolution Windows .ico container."""
    ordered = sorted(frames_by_size.items(), key=lambda kv: kv[0])
    header = struct.pack("<HHH", 0, 1, len(ordered))
    dir_entries = bytearray()
    payloads = bytearray()
    offset = 6 + (16 * len(ordered))

    for size, img in ordered:
        payload = _encode_png_bytes(img) if size >= 64 else _encode_bmp_dib_payload(img)
        w_byte = 0 if size >= 256 else size
        h_byte = 0 if size >= 256 else size
        entry = struct.pack(
            "<BBBBHHII",
            w_byte,
            h_byte,
            0,
            0,
            1,
            32,
            len(payload),
            offset,
        )
        dir_entries.extend(entry)
        payloads.extend(payload)
        offset += len(payload)

    return header + bytes(dir_entries) + bytes(payloads)


def generate_icons(repo_root: Path | None = None) -> tuple[Path, Path]:
    """Generate ``assets/icons/desktop_buddy.{ico,png}`` cleanly from Mochi idle frame."""
    root = repo_root or Path(__file__).resolve().parents[1]
    sprite_path = root / "assets" / "characters" / "default_buddy" / "idle" / "frame_001.png"
    sprite = QImage(str(sprite_path)) if sprite_path.is_file() else QImage()

    frames = {sz: _render_icon_frame(sprite, sz) for sz in ICON_SIZES}
    ico_dir = root / "assets" / "icons"
    ico_dir.mkdir(parents=True, exist_ok=True)
    ico_path = ico_dir / "desktop_buddy.ico"
    png_path = ico_dir / "desktop_buddy.png"

    ico_path.write_bytes(pack_ico_bytes(frames))
    if not frames[256].save(str(png_path), "PNG"):
        raise RuntimeError(f"Failed saving PNG app icon at {png_path}")

    # Verify Qt can load the generated .ico back cleanly.
    check_pm = QPixmap(str(ico_path))
    if check_pm.isNull():
        raise RuntimeError(f"Generated icon {ico_path} failed QPixmap reload check.")
    return ico_path, png_path


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    _ = app
    ico_path, png_path = generate_icons()
    print(f"Generated {ico_path} ({ico_path.stat().st_size} bytes)")
    print(f"Generated {png_path} ({png_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
