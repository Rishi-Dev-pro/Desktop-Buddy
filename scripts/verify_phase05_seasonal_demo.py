"""Phase 05 visual verification and benchmark harness for Seasonal Appearance & Christmas Effects.

Renders Christmas OFF -> Christmas ON -> Snowfall ON -> Character Switch while
Christmas ON -> Christmas OFF Restored through the real `AnimationController`
and `BuddySurface` `QPainter` compositor, plus measures 5-minute snowfall simulation.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters import CharacterAssetLoader, load_prototype_character
from desktop_buddy.ui.buddy_surface import BuddySurface


def _frame_digest(img: QImage) -> bytes:
    if img.format() != QImage.Format.Format_ARGB32_Premultiplied:
        img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    return bytes(img.constBits())


def _snapshot(surface: BuddySurface) -> QImage:
    img = QImage(surface.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    surface.render(img)
    return img


def run_seasonal_verification(
    *,
    output_dir: Path | None = None,
    save_strip: bool = False,
) -> dict[str, object]:
    """Verify Christmas OFF/ON/Snowfall/Switch/Restore and 5-minute snowfall budget."""
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication([])

    snowman = load_prototype_character("snowman")
    shinobu = load_prototype_character("shinobu")
    if snowman is None or shinobu is None:
        raise RuntimeError("Phase 04 prototype characters required for Phase 05 demo are missing.")

    loader = CharacterAssetLoader()
    ctrl = AnimationController(snowman, asset_loader=loader)
    surface = BuddySurface()
    surface.resize(QSize(256, 256))
    ctrl.rig_bundle_changed.connect(surface.set_rig_bundle)
    ctrl.pose_ready.connect(surface.set_rig_pose)
    ctrl.seasonal_effect_changed.connect(surface.set_seasonal_effect_config)
    ctrl.start()

    # 1. Christmas OFF baseline (Snowman)
    img_snow_off = _snapshot(surface)
    digest_snow_off = _frame_digest(img_snow_off)

    # 2. Enable Christmas ON (Snowman, Snowfall OFF)
    ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=False, smooth=False)
    img_snow_xmas = _snapshot(surface)
    digest_snow_xmas = _frame_digest(img_snow_xmas)

    # 3. Enable Snowfall ON + advance 10 frames so snowflakes fall naturally
    ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=True, smooth=False)
    for _ in range(10):
        surface.seasonal_effects_engine.step(33.0)
    img_snow_xmas_snowfall = _snapshot(surface)
    digest_snow_snowfall = _frame_digest(img_snow_xmas_snowfall)

    # 4. Switch to Shinobu while Christmas + Snowfall remain active
    ctrl.switch_character(shinobu)
    for _ in range(10):
        surface.seasonal_effects_engine.step(33.0)
    img_shi_xmas_snowfall = _snapshot(surface)
    digest_shi_snowfall = _frame_digest(img_shi_xmas_snowfall)

    # 5. Disable Christmas mode cleanly -> Shinobu permanent appearance restored, zero snow particles
    ctrl.configure_seasonal(enabled=False, theme_id="none", snowfall_enabled=False, smooth=False)
    img_shi_restored = _snapshot(surface)
    digest_shi_restored = _frame_digest(img_shi_restored)

    # Compare against clean Shinobu baseline without Christmas
    ctrl_clean = AnimationController(shinobu, asset_loader=loader)
    surf_clean = BuddySurface()
    surf_clean.resize(QSize(256, 256))
    ctrl_clean.rig_bundle_changed.connect(surf_clean.set_rig_bundle)
    ctrl_clean.pose_ready.connect(surf_clean.set_rig_pose)
    ctrl_clean.start()
    digest_shi_pure = _frame_digest(_snapshot(surf_clean))
    ctrl_clean.shutdown()

    # 6. Return to Snowman & disable -> verify exact byte-for-byte restoration to Snowman OFF baseline!
    ctrl.switch_character(snowman)
    img_snow_restored = _snapshot(surface)
    digest_snow_restored = _frame_digest(img_snow_restored)

    assert digest_snow_xmas != digest_snow_off
    assert digest_snow_snowfall != digest_snow_xmas
    assert digest_shi_snowfall != digest_shi_restored
    assert digest_shi_restored == digest_shi_pure
    assert digest_snow_restored == digest_snow_off

    if save_strip and output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        panels = [
            img_snow_off,
            img_snow_xmas,
            img_snow_xmas_snowfall,
            img_shi_xmas_snowfall,
            img_shi_restored,
            img_snow_restored,
        ]
        strip = QImage(256 * len(panels), 256, QImage.Format.Format_ARGB32_Premultiplied)
        strip.fill(QColor(30, 41, 59, 255))
        painter = QPainter(strip)
        for idx, panel in enumerate(panels):
            painter.drawImage(idx * 256, 0, panel)
        painter.end()
        strip.save(str(output_dir / "phase05_seasonal_strip.png"), "PNG")

    # 7. Simulated 5-minute (300s = 9091 ticks @ 33ms) snowfall + QPainter overlay benchmark
    ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=True, smooth=False)
    engine = surface.seasonal_effects_engine
    canvas = QImage(160, 160, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(canvas)
    step_times_ms: list[float] = []
    for i in range(9091):
        t0 = time.perf_counter()
        engine.step(33.0)
        if i % 30 == 0:
            engine.paint(painter)
        step_times_ms.append((time.perf_counter() - t0) * 1000.0)
    painter.end()

    report = {
        "ok": True,
        "snowman_off_vs_xmas_changed": digest_snow_xmas != digest_snow_off,
        "snowman_snowfall_changed": digest_snow_snowfall != digest_snow_xmas,
        "shinobu_xmas_snowfall_changed": digest_shi_snowfall != digest_shi_restored,
        "shinobu_clean_restore_exact_match": digest_shi_restored == digest_shi_pure,
        "snowman_clean_restore_exact_match": digest_snow_restored == digest_snow_off,
        "particle_count_after_5min": engine.particle_count,
        "snowfall_5min_ticks": 9091,
        "snowfall_step_median_ms": round(statistics.median(step_times_ms), 4),
        "snowfall_step_p95_ms": round(sorted(step_times_ms)[int(0.95 * len(step_times_ms))], 4),
    }

    ctrl.shutdown()
    loader.clear_cache()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 05 seasonal & Christmas visual verification")
    parser.add_argument("--save-strip", action="store_true", help="Write PNG visual verification strip")
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    report = run_seasonal_verification(
        output_dir=REPO_ROOT / "screenshots" / "phase05_demo",
        save_strip=args.save_strip,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
