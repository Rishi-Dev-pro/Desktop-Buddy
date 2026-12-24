"""Phase 04 visual verification and demo harness for 2.5D character rigs.

Renders Snowman and Shinobu side-by-side through the real `AnimationController`
and `BuddySurface` `QPainter` compositor across states, expressions, and the
optional Christmas hat attachment—without requiring the full desktop app.
Supports `--headless-verify` (used in automated/offscreen checks) and optional
interactive GUI preview (`--show`).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters import (
    CharacterAssetLoader,
    load_prototype_character,
)
from desktop_buddy.ui.buddy_surface import BuddySurface


def _frame_digest(image: QImage) -> bytes:
    fmt = image.convertToFormat(QImage.Format.Format_ARGB32)
    return bytes(fmt.constBits())


def render_surface_snapshot(surface: BuddySurface) -> QImage:
    """Render ``surface`` onto an ARGB32 QImage using the real Qt paint pipeline."""
    img = QImage(surface.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    surface.render(img)
    return img


def run_demo_verification(
    *,
    output_dir: Path | None = None,
    save_strip: bool = False,
) -> dict[str, object]:
    """Exercise Snowman and Shinobu through identical reusable 2.5D rig components."""
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication([])

    results: dict[str, object] = {}
    loader = CharacterAssetLoader()

    for char_id in ("snowman", "shinobu"):
        manifest = load_prototype_character(char_id)
        if manifest is None:
            raise RuntimeError(f"Prototype character '{char_id}' missing.")

        controller = AnimationController(manifest, asset_loader=loader)
        surface = BuddySurface()
        surface.resize(QSize(256, 256))
        controller.rig_bundle_changed.connect(surface.set_rig_bundle)
        controller.pose_ready.connect(surface.set_rig_pose)

        assert controller.start() is True
        assert controller.is_layered_rig_active() is True
        assert surface.has_layered_rig() is True

        # 1. Idle baseline (Christmas OFF by default)
        idle_img = render_surface_snapshot(surface)
        digests = {"idle": _frame_digest(idle_img)}

        # 2. Animated Wave + Excited + Surprised expression + Blink
        controller.request_state("waving", force=True)
        controller.rig_player.advance_ms(320)
        wave_img = render_surface_snapshot(surface)
        digests["waving"] = _frame_digest(wave_img)

        controller.request_state("excited", force=True)
        controller.rig_player.advance_ms(300)
        excited_img = render_surface_snapshot(surface)
        digests["excited"] = _frame_digest(excited_img)

        controller.apply_response_metadata(
            {
                "characterId": char_id,
                "emotion": "shy" if char_id == "shinobu" else "happy",
                "expression": "shy" if char_id == "shinobu" else "happy",
                "intensity": 0.85,
                "reaction": "shy_blush" if char_id == "shinobu" else "excited_cheer",
            }
        )
        controller.rig_player.advance_ms(220)
        meta_img = render_surface_snapshot(surface)
        digests["metadata_reaction"] = _frame_digest(meta_img)

        controller.request_state("idle", force=True)
        controller.rig_player.trigger_blink()
        blink_img = render_surface_snapshot(surface)
        digests["blink"] = _frame_digest(blink_img)

        # 3. Seasonal Christmas hat attachment test
        controller.set_seasonal_theme("christmas")
        hat_img = render_surface_snapshot(surface)
        digests["christmas_hat"] = _frame_digest(hat_img)
        controller.set_seasonal_theme("none")

        unique_frames = len(set(digests.values()))
        assert unique_frames >= 5, f"{char_id} rendered insufficient distinct frames ({unique_frames})"

        if save_strip and output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
            panels = [idle_img, wave_img, excited_img, meta_img, hat_img]
            strip = QImage(256 * len(panels), 256, QImage.Format.Format_ARGB32_Premultiplied)
            strip.fill(QColor(246, 248, 252, 255))
            painter = QPainter(strip)
            for idx, panel in enumerate(panels):
                painter.drawImage(idx * 256, 0, panel)
            painter.end()
            strip.save(str(output_dir / f"{char_id}_phase04_strip.png"), "PNG")

        results[char_id] = {
            "render_mode": manifest.rig_meta.get("render_mode") if manifest.rig_meta else "",
            "unique_rendered_poses": unique_frames,
            "total_poses_checked": len(digests),
            "christmas_hat_changed_pixels": digests["christmas_hat"] != digests["idle"],
            "wave_changed_pixels": digests["waving"] != digests["idle"],
            "metadata_changed_pixels": digests["metadata_reaction"] != digests["idle"],
        }
        controller.shutdown()

    loader.clear_cache()
    return {"ok": True, "prototypes": results}


def _launch_interactive_window() -> int:
    app = QApplication([])
    loader = CharacterAssetLoader()
    root = QWidget()
    root.setWindowTitle("Desktop Buddy — Phase 04 2.5D Rig Demo (Snowman & Shinobu)")
    row = QHBoxLayout(root)
    controllers: list[AnimationController] = []

    for cid in ("snowman", "shinobu"):
        manifest = load_prototype_character(cid)
        if manifest is None:
            continue
        ctrl = AnimationController(manifest, asset_loader=loader)
        ctrl.set_seasonal_theme("christmas")
        surface = BuddySurface()
        surface.resize(256, 256)
        ctrl.rig_bundle_changed.connect(surface.set_rig_bundle)
        ctrl.pose_ready.connect(surface.set_rig_pose)
        ctrl.start()
        ctrl.request_state("waving", force=True)
        col = QVBoxLayout()
        col.addWidget(QLabel(f"{manifest.display_name} ({cid})"))
        col.addWidget(surface)
        row.addLayout(col)
        controllers.append(ctrl)

    root.show()
    code = app.exec()
    for ctrl in controllers:
        ctrl.shutdown()
    loader.clear_cache()
    return code


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 04 2.5D character rig demo & verification")
    parser.add_argument("--show", action="store_true", help="Open interactive Qt preview window")
    parser.add_argument("--save-strip", action="store_true", help="Write PNG strip snapshots")
    args = parser.parse_args()

    if args.show:
        raise SystemExit(_launch_interactive_window())

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    strip_dir = REPO_ROOT / "screenshots" / "phase04_demo"
    report = run_demo_verification(output_dir=strip_dir, save_strip=args.save_strip)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
