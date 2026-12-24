"""Generate the 4 visual verification sheets for the 13-character typing animation redesign."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.catalog import EXPANSION_CHARACTER_DEFINITIONS
from desktop_buddy.characters.registry import load_redesigned_character

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "screenshots" / "redesign_animation_review"

ALL_13_IDS: tuple[str, ...] = tuple(spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS)

CHARACTER_LABELS: dict[str, str] = {
    "shinobu": "Shinobu Kocho (Butterfly Haori)",
    "mitsuri": "Mitsuri Kanroji (Pink/Green Braids)",
    "nezuko": "Nezuko Kamado (Bamboo Muzzle + Kimono)",
    "tanjiro": "Tanjiro Kamado (Checkered Haori)",
    "giyu": "Giyu Tomioka (Dual-Pattern Haori)",
    "obanai": "Obanai Iguro (Striped Haori + Kaburamaru)",
    "snowman": "Snowball (Brown Twig Arms + Carrot Nose)",
    "minecraft_steve": "Minecraft Steve (Voxel Arms + Cube Deck)",
    "yuki": "Yuki (Snow Fox Ears + Fluffy Tail)",
    "ginger": "Ginger (Gingerbread Sleeves + Icing)",
    "peppermint": "Peppermint (Candy Twintails + Mint Wings)",
    "lumi": "Lumi (Halo + Angel Wings)",
    "holly": "Holly (Antlers + Red Velvet)",
}


def _init_font() -> str:
    fid = QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\segoeui.ttf")
    fams = QFontDatabase.applicationFontFamilies(fid)
    return fams[0] if fams else "SansSerif"


def _render_state(
    loader: CharacterAssetLoader,
    cid: str,
    *,
    state: str,
    frac: float | None = None,
    size: int = 240,
    christmas: bool = False,
) -> QImage:
    manifest = load_redesigned_character(cid)
    assert manifest is not None, f"Missing character manifest for {cid}"
    bundle = loader.load_rig_bundle(manifest)
    assert bundle is not None, f"Missing rig bundle for {cid}"
    ctrl = AnimationController(manifest, asset_loader=loader)
    ctrl.start()
    if christmas:
        ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=False, smooth=False)
    ctrl.request_state(state, force=True)
    player = ctrl._rig_player
    assert player is not None
    player.advance_ms(220.0)
    if frac is not None:
        clip = player.profile.get_clip(state)
        assert clip is not None
        player._clip_elapsed_ms = clip.duration_ms * frac
        player._emit_current_pose()
    pose = ctrl.active_rig_pose()
    assert pose is not None
    img = RigRenderer.render_to_pixmap(bundle, pose, size=QSize(size, size)).toImage()
    player.stop()
    return img


def _render_return_to_idle(loader: CharacterAssetLoader, cid: str, *, size: int = 220) -> QImage:
    manifest = load_redesigned_character(cid)
    assert manifest is not None
    bundle = loader.load_rig_bundle(manifest)
    assert bundle is not None
    ctrl = AnimationController(manifest, asset_loader=loader)
    ctrl.start()
    ctrl.request_state("typing", force=True)
    ctrl._rig_player.advance_ms(320.0)
    ctrl.request_state("idle", force=True)
    ctrl._rig_player.advance_ms(260.0)
    pose = ctrl.active_rig_pose()
    assert pose is not None
    img = RigRenderer.render_to_pixmap(bundle, pose, size=QSize(size, size)).toImage()
    ctrl._rig_player.stop()
    return img


def build_idle_vs_active_sheet(loader: CharacterAssetLoader, font_name: str) -> Path:
    cols = 4
    pairs_per_row = cols  # 4 characters across -> 8 subcells (Idle | Typing)
    cell_w, cell_h = 370, 225
    rows = (len(ALL_13_IDS) + pairs_per_row - 1) // pairs_per_row
    header_h = 46
    canvas = QImage(cell_w * pairs_per_row, header_h + cell_h * rows, QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 244, 250))

    p = QPainter(canvas)
    p.setFont(QFont(font_name, 14, QFont.Weight.Bold))
    p.setPen(QColor(40, 32, 54))
    p.drawText(
        QRectF(12, 8, canvas.width() - 24, 30),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        "Desktop Buddy — All 13 Companions: Idle Resting Arms vs. Focused Active Typing",
    )

    for idx, cid in enumerate(ALL_13_IDS):
        r, c = divmod(idx, pairs_per_row)
        x0 = c * cell_w + 8
        y0 = header_h + r * cell_h + 6
        w_box, h_box = cell_w - 16, cell_h - 12

        p.setPen(QPen(QColor(214, 208, 228), 1.5))
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(QRectF(x0, y0, w_box, h_box), 8.0, 8.0)

        p.setPen(QColor(48, 38, 66))
        p.setFont(QFont(font_name, 9, QFont.Weight.Bold))
        p.drawText(QRectF(x0 + 10, y0 + 6, w_box - 20, 18), Qt.AlignmentFlag.AlignLeft, CHARACTER_LABELS[cid])

        idle_img = _render_state(loader, cid, state="idle", size=176)
        act_img = _render_state(loader, cid, state="typing", frac=0.18, size=176)
        p.drawImage(QRectF(x0 + 4, y0 + 26, 174, 174), idle_img)
        p.drawImage(QRectF(x0 + 178, y0 + 26, 174, 174), act_img)

        p.setFont(QFont(font_name, 8))
        p.setPen(QColor(102, 94, 120))
        p.drawText(QRectF(x0 + 4, y0 + h_box - 17, 174, 14), Qt.AlignmentFlag.AlignCenter, "Idle (resting)")
        p.drawText(QRectF(x0 + 178, y0 + h_box - 17, 174, 14), Qt.AlignmentFlag.AlignCenter, "Typing (L-press + focus)")

    p.end()
    out_path = OUT_DIR / "typing_all_13_idle_vs_active.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_path))
    return out_path


def build_hand_pose_comparison_sheet(loader: CharacterAssetLoader, font_name: str) -> Path:
    """Render zoomed upper-body/arm/keyboard focus for all 13 characters across 5 distinct hand poses."""
    poses = (
        ("Hover Ready (0.04)", 0.04),
        ("Left Press (0.18)", 0.18),
        ("Right Press (0.44)", 0.44),
        ("L-Reach ESC + R (0.64)", 0.64),
        ("Chord / Spacebar (0.78)", 0.78),
    )
    name_w = 185
    col_w = 188
    row_h = 152
    header_h = 48
    canvas = QImage(name_w + col_w * len(poses), header_h + row_h * len(ALL_13_IDS), QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 244, 250))

    p = QPainter(canvas)
    p.setFont(QFont(font_name, 13, QFont.Weight.Bold))
    p.setPen(QColor(40, 32, 54))
    p.drawText(
        QRectF(12, 6, canvas.width() - 24, 22),
        Qt.AlignmentFlag.AlignLeft,
        "All 13 Characters — Articulated Arm, Wrist & 5-Pose Key Interaction Zoom",
    )
    p.setFont(QFont(font_name, 9, QFont.Weight.Bold))
    p.setPen(QColor(72, 60, 96))
    for ci, (label, _) in enumerate(poses):
        p.drawText(QRectF(name_w + ci * col_w, 27, col_w, 18), Qt.AlignmentFlag.AlignCenter, label)

    # Crop torso/arms/keyboard band (y=245..425, x=116..396 on 512x512 render)
    src_rect = QRectF(116.0, 240.0, 280.0, 188.0)

    for ri, cid in enumerate(ALL_13_IDS):
        y0 = header_h + ri * row_h
        bg = QColor(255, 255, 255) if ri % 2 == 0 else QColor(250, 248, 254)
        p.setPen(QPen(QColor(224, 218, 234), 1.0))
        p.setBrush(bg)
        p.drawRect(QRectF(0, y0, canvas.width(), row_h))

        p.setFont(QFont(font_name, 9, QFont.Weight.Bold))
        p.setPen(QColor(44, 34, 62))
        p.drawText(QRectF(12, y0 + 12, name_w - 20, row_h - 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, CHARACTER_LABELS[cid])

        for ci, (_, frac) in enumerate(poses):
            full_img = _render_state(loader, cid, state="typing", frac=frac, size=512)
            dst_rect = QRectF(name_w + ci * col_w + 10, y0 + 8, col_w - 20, row_h - 16)
            p.drawImage(dst_rect, full_img, src_rect)
            p.setPen(QPen(QColor(226, 222, 236), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(dst_rect)

    p.end()
    out_path = OUT_DIR / "typing_all_13_hand_pose_comparison.png"
    canvas.save(str(out_path))
    return out_path


def build_frame_sequences_sheet(loader: CharacterAssetLoader, font_name: str) -> Path:
    steps = (
        ("1. Idle", "idle", None),
        ("2. Approach / Hover", "typing", 0.04),
        ("3. Left Strike", "typing", 0.18),
        ("4. Right Strike", "typing", 0.44),
        ("5. L-Reach + R-Press", "typing", 0.64),
        ("6. Chord / Spacebar", "typing", 0.78),
        ("7. Return Idle", "return", None),
    )
    name_w = 158
    col_w = 166
    row_h = 168
    header_h = 46
    canvas = QImage(name_w + col_w * len(steps), header_h + row_h * len(ALL_13_IDS), QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 244, 250))

    p = QPainter(canvas)
    p.setFont(QFont(font_name, 13, QFont.Weight.Bold))
    p.setPen(QColor(40, 32, 54))
    p.drawText(
        QRectF(12, 6, canvas.width() - 24, 20),
        Qt.AlignmentFlag.AlignLeft,
        "All 13 Characters — Complete Frame Sequence (Idle -> Typing Loop -> Clean Return to Idle)",
    )
    p.setFont(QFont(font_name, 9, QFont.Weight.Bold))
    p.setPen(QColor(72, 60, 96))
    for ci, (label, _, _) in enumerate(steps):
        p.drawText(QRectF(name_w + ci * col_w, 25, col_w, 18), Qt.AlignmentFlag.AlignCenter, label)

    for ri, cid in enumerate(ALL_13_IDS):
        y0 = header_h + ri * row_h
        p.setPen(QPen(QColor(224, 218, 234), 1.0))
        p.setBrush(QColor(255, 255, 255) if ri % 2 == 0 else QColor(250, 248, 254))
        p.drawRect(QRectF(0, y0, canvas.width(), row_h))

        p.setFont(QFont(font_name, 9, QFont.Weight.Bold))
        p.setPen(QColor(44, 34, 62))
        p.drawText(QRectF(10, y0 + 10, name_w - 16, row_h - 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, CHARACTER_LABELS[cid])

        for ci, (_, st, frac) in enumerate(steps):
            if st == "return":
                img = _render_return_to_idle(loader, cid, size=154)
            elif st == "idle":
                img = _render_state(loader, cid, state="idle", size=154)
            else:
                img = _render_state(loader, cid, state="typing", frac=frac, size=154)
            dst = QRectF(name_w + ci * col_w + 6, y0 + 7, 154, 154)
            p.drawImage(dst, img)

    p.end()
    out_path = OUT_DIR / "typing_all_13_frame_sequences.png"
    canvas.save(str(out_path))
    return out_path


def build_character_specific_review_sheet(loader: CharacterAssetLoader, font_name: str) -> Path:
    """Detailed character-specific identity & Christmas-mode verification cards for all 13 companions."""
    cards: tuple[tuple[str, float, bool, str], ...] = (
        ("peppermint", 0.18, False, "Peppermint: Twintails & mint wings preserved + striped sleeves typing"),
        ("lumi", 0.44, False, "Lumi: Halo floating & angel wings preserved + soft sleeves"),
        ("holly", 0.18, True, "Holly (Xmas): Antlers/ears/bell intact + festive sleeves"),
        ("yuki", 0.44, False, "Yuki: Fox ears + tail wagging dynamically while typing"),
        ("minecraft_steve", 0.18, False, "Steve: Boxy cyan/tan voxel arms + cube keyboard keys"),
        ("snowman", 0.64, True, "Snowball (Xmas): Forked brown twigs (no human hands) + carrot nose"),
        ("obanai", 0.18, False, "Obanai: Heterochromia eyes, mouth bandages & Kaburamaru preserved"),
        ("nezuko", 0.44, True, "Nezuko (Xmas): Bamboo muzzle + dark/peach sleeves & long curls"),
        ("tanjiro", 0.18, False, "Tanjiro: Checkered green-black haori sleeves match torso"),
        ("giyu", 0.64, False, "Giyu: Half-maroon / half-diamond asymmetric sleeves preserved"),
        ("ginger", 0.44, False, "Ginger: Icing trim cuffs + gingerbread sleeve styling"),
        ("shinobu", 0.18, False, "Shinobu: Butterfly haori wings + butterfly cuff pattern"),
        ("mitsuri", 0.78, True, "Mitsuri (Xmas): Pink/green braids & crisp black-cuff sleeves"),
    )
    cols = 4
    rows = (len(cards) + cols - 1) // cols
    cell_w, cell_h = 335, 290
    header_h = 46
    canvas = QImage(cell_w * cols, header_h + cell_h * rows, QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 244, 250))

    p = QPainter(canvas)
    p.setFont(QFont(font_name, 13, QFont.Weight.Bold))
    p.setPen(QColor(40, 32, 54))
    p.drawText(
        QRectF(12, 8, canvas.width() - 24, 30),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        "Character-Specific Identity, Outfit, Anatomy & Christmas Mode Typing Verification",
    )

    for idx, (cid, frac, xmas, note) in enumerate(cards):
        r, c = divmod(idx, cols)
        x0 = c * cell_w + 8
        y0 = header_h + r * cell_h + 6
        bw, bh = cell_w - 16, cell_h - 12

        p.setPen(QPen(QColor(212, 206, 226), 1.5))
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(QRectF(x0, y0, bw, bh), 8.0, 8.0)

        img = _render_state(loader, cid, state="typing", frac=frac, size=228, christmas=xmas)
        p.drawImage(QRectF(x0 + (bw - 224) / 2, y0 + 8, 224, 224), img)

        p.setFont(QFont(font_name, 8, QFont.Weight.Bold))
        p.setPen(QColor(46, 36, 66))
        p.drawText(
            QRectF(x0 + 10, y0 + 234, bw - 20, 38),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            note,
        )

    p.end()
    out_path = OUT_DIR / "typing_character_specific_review.png"
    canvas.save(str(out_path))
    return out_path


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    font_name = _init_font()
    loader = CharacterAssetLoader()
    paths = (
        build_idle_vs_active_sheet(loader, font_name),
        build_hand_pose_comparison_sheet(loader, font_name),
        build_frame_sequences_sheet(loader, font_name),
        build_character_specific_review_sheet(loader, font_name),
    )
    for path in paths:
        print(f"Saved: {path}")


if __name__ == "__main__":
    main()
