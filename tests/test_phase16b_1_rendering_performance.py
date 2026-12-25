"""Phase 16B.1 regression tests for zero-syscall RigAssetBundle lookup & controlled render performance."""

from __future__ import annotations

import gc
import os
import statistics
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters import CharacterAssetLoader, load_prototype_character
from desktop_buddy.characters.registry import load_redesigned_character

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_rig_renderer_performs_zero_path_resolve_syscalls_after_warmup() -> None:
    _app()
    shinobu = load_prototype_character("shinobu")
    assert shinobu is not None
    loader = CharacterAssetLoader()
    ctrl = AnimationController(shinobu, asset_loader=loader)
    try:
        ctrl.start()
        bundle = ctrl.active_rig_bundle()
        assert bundle is not None

        # Precompute z-order returns identical cached tuple identity across calls
        assert bundle.rig.parts_by_z() is bundle.rig.parts_by_z()

        canvas = QImage(256, 256, QImage.Format.Format_ARGB32_Premultiplied)
        painter = QPainter(canvas)
        try:
            ctrl.request_state("excited", force=True)
            warm_pose = ctrl.rig_player.advance_ms(33.0)
            assert warm_pose is not None
            drawn_base = RigRenderer.render(painter, target_rect=QRect(0, 0, 256, 256), bundle=bundle, pose=warm_pose)
            assert drawn_base == 15

            # Warm seasonal Christmas accessory path once as well
            ctrl.set_seasonal_theme("christmas")
            warm_xmas = ctrl.rig_player.advance_ms(33.0)
            assert warm_xmas is not None
            drawn_xmas = RigRenderer.render(painter, target_rect=QRect(0, 0, 256, 256), bundle=bundle, pose=warm_xmas)
            assert drawn_xmas == 16

            # Hot render frames after cache warm must NEVER invoke filesystem Path.resolve()!
            with patch.object(Path, "resolve", side_effect=AssertionError("Unexpected Path.resolve() in render loop")):
                ctrl.set_seasonal_theme("none")
                for _ in range(30):
                    p_none = ctrl.rig_player.advance_ms(33.0)
                    assert p_none is not None
                    assert RigRenderer.render(painter, target_rect=QRect(0, 0, 256, 256), bundle=bundle, pose=p_none) == 15

                ctrl.set_seasonal_theme("christmas")
                for _ in range(30):
                    p_xmas = ctrl.rig_player.advance_ms(33.0)
                    assert p_xmas is not None
                    assert RigRenderer.render(painter, target_rect=QRect(0, 0, 256, 256), bundle=bundle, pose=p_xmas) == 16
        finally:
            painter.end()
    finally:
        ctrl.shutdown()
        loader.clear_cache()


def test_controlled_rig_render_and_advance_budgets_across_rigs() -> None:
    _app()
    loader = CharacterAssetLoader()
    try:
        for cid in ("shinobu", "yuki", "obanai", "lumi"):
            manifest = load_redesigned_character(cid)
            assert manifest is not None
            ctrl = AnimationController(manifest, asset_loader=loader)
            try:
                ctrl.start()
                bundle = ctrl.active_rig_bundle()
                assert bundle is not None
                ctrl.request_state("motion_pickup_graceful" if cid in {"shinobu", "lumi"} else "motion_pickup_shy", force=True)

                canvas = QImage(256, 256, QImage.Format.Format_ARGB32_Premultiplied)
                painter = QPainter(canvas)
                try:
                    # Warmup frame outside measured interval
                    p0 = ctrl.rig_player.advance_ms(33.0)
                    assert p0 is not None
                    RigRenderer.render(painter, target_rect=QRect(0, 0, 256, 256), bundle=bundle, pose=p0)

                    gc.collect()
                    adv_ms: list[float] = []
                    ren_ms: list[float] = []
                    for _ in range(80):
                        t0 = time.perf_counter_ns()
                        pose = ctrl.rig_player.advance_ms(33.0)
                        t1 = time.perf_counter_ns()
                        assert pose is not None
                        RigRenderer.render(painter, target_rect=QRect(0, 0, 256, 256), bundle=bundle, pose=pose)
                        t2 = time.perf_counter_ns()
                        adv_ms.append((t1 - t0) / 1_000_000.0)
                        ren_ms.append((t2 - t1) / 1_000_000.0)

                    assert statistics.median(adv_ms) < 1.5, f"{cid} advance median too slow: {statistics.median(adv_ms):.3f}ms"
                    assert statistics.median(ren_ms) < 6.0, f"{cid} render median too slow: {statistics.median(ren_ms):.3f}ms"
                finally:
                    painter.end()
            finally:
                ctrl.shutdown()
    finally:
        loader.clear_cache()
