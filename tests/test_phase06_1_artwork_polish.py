"""Phase 06.1 verification tests: all 13 production characters, joint repairs & motion strips."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.rig_animations import build_animation_profile_from_manifest
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters import (
    EXPANSION_CHARACTER_DEFINITIONS,
    CharacterAssetLoader,
    load_expansion_character,
)
from scripts.verify_phase06_1_motion import (
    MOTION_FRAME_SPECS,
    run_motion_and_memory_verification,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPANSION_ROOT = REPO_ROOT / "assets" / "expansion"


def _ensure_qt() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def test_all_13_expansion_characters_are_production_ready() -> None:
    """Zero placeholder manifests remain and all 13 expansion characters pass style checks."""
    _ensure_qt()
    ids = [spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS]
    assert len(ids) == 13
    for cid in ids:
        manifest = load_expansion_character(cid)
        assert manifest is not None, f"Failed to load {cid}"
        assert manifest.art_style == "hybrid_2_5d_chibi", f"{cid} still uses {manifest.art_style}"
        assert "Placeholder" not in manifest.author


def test_untouched_baseline_four_characters_remain_intact() -> None:
    """Existing production packs (snowman, shinobu, tanjiro, giyu) remain intact with expected rigs."""
    _ensure_qt()
    loader = CharacterAssetLoader()
    expected_parts = {"snowman": 10, "shinobu": 15, "tanjiro": 11, "giyu": 11}
    for cid, part_count in expected_parts.items():
        manifest = load_expansion_character(cid)
        assert manifest is not None
        bundle = loader.load_rig_bundle(manifest)
        assert bundle is not None
        assert len(bundle.rig.parts) == part_count
        assert manifest.author == "Desktop Buddy (Phase 06 Production Art)"
    loader.clear_cache()


def test_repaired_three_characters_joint_cleanliness_and_multi_pose_renders() -> None:
    """Mitsuri, Nezuko, and Yuki repairs preserve limb separation without seam artifacts."""
    _ensure_qt()
    loader = CharacterAssetLoader()

    # Nezuko sleeves must not retain orange flame hair curls from original flattened cuts
    for side in ("arm_left.png", "arm_right.png"):
        arm_img = QImage(str(EXPANSION_ROOT / "nezuko" / "parts" / side))
        assert not arm_img.isNull()
        orange_spill_pixels = 0
        for y in range(int(arm_img.height() * 0.45), arm_img.height()):
            for x in range(arm_img.width()):
                c = arm_img.pixelColor(x, y)
                if c.alpha() > 40 and c.red() > 215 and 80 <= c.green() <= 165 and c.blue() < 85:
                    orange_spill_pixels += 1
        assert orange_spill_pixels <= 5, f"Found {orange_spill_pixels} orange hair pixels in nezuko/{side}"

    # Mitsuri back braids remain solid across both sides behind shoulders
    braid_img = QImage(str(EXPANSION_ROOT / "mitsuri" / "parts" / "back_hair.png"))
    assert not braid_img.isNull()
    left_alpha = any(braid_img.pixelColor(x, 128).alpha() > 50 for x in range(60, 108))
    right_alpha = any(braid_img.pixelColor(x, 128).alpha() > 50 for x in range(148, 196))
    assert left_alpha and right_alpha

    # Multi-pose RigRenderer renders must produce valid distinct silhouettes for all three repaired characters
    for cid in ("mitsuri", "nezuko", "yuki"):
        manifest = load_expansion_character(cid)
        assert manifest is not None
        bundle = loader.load_rig_bundle(manifest)
        assert bundle is not None
        player = RigAnimationPlayer(bundle.rig, build_animation_profile_from_manifest(manifest.animation_profile_meta))
        hashes: set[bytes] = set()
        for state, ms, expr in (("idle", 0.0, "calm"), ("surprised", 280.0, "surprised"), ("waving", 380.0, "happy"), ("sad", 750.0, "sad")):
            player.play_state(state, force=True, expression_override=expr)
            if ms > 0:
                player.advance_ms(ms)
            pm = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(192, 192))
            img = pm.toImage()
            assert not img.isNull()
            hashes.add(bytes(img.constBits()))
        assert len(hashes) >= 4
        player.cleanup()
    loader.clear_cache()


def test_six_upgraded_modular_characters_and_structural_parts() -> None:
    """Steve, Obanai, Ginger, Peppermint, Lumi, and Holly use clean modular parts & overlays."""
    _ensure_qt()
    # Holly separated ears/antlers in head_decoration and no stale provisional tail
    assert (EXPANSION_ROOT / "holly" / "parts" / "head_decoration.png").is_file()
    assert not (EXPANSION_ROOT / "holly" / "parts" / "back_accessories.png").exists()
    # Lumi & Peppermint separated wings in back_accessories
    assert (EXPANSION_ROOT / "lumi" / "parts" / "back_accessories.png").is_file()
    assert (EXPANSION_ROOT / "peppermint" / "parts" / "back_accessories.png").is_file()
    # Obanai heterochromia eyes, bandaged mouth, and Kaburamaru snake accessory
    assert (EXPANSION_ROOT / "obanai" / "parts" / "back_snake.png").is_file()
    assert (EXPANSION_ROOT / "obanai" / "parts" / "mouth_neutral.png").is_file()
    # Steve articulated arms & festive voxel Santa hat + holly badge
    assert (EXPANSION_ROOT / "minecraft_steve" / "parts" / "arm_left.png").is_file()
    assert (EXPANSION_ROOT / "minecraft_steve" / "seasonal" / "christmas" / "voxel_santa_hat.png").is_file()
    assert (EXPANSION_ROOT / "minecraft_steve" / "seasonal" / "christmas" / "holly_badge.png").is_file()
    # Ginger back braids & icing beanie
    assert (EXPANSION_ROOT / "ginger" / "parts" / "back_hair.png").is_file()
    assert (EXPANSION_ROOT / "ginger" / "seasonal" / "christmas" / "icing_beanie.png").is_file()

    loader = CharacterAssetLoader()
    for cid in ("minecraft_steve", "obanai", "ginger", "peppermint", "lumi", "holly"):
        manifest = load_expansion_character(cid)
        assert manifest is not None
        assert manifest.seasonal_appearance_meta is not None
        christmas_cfg = manifest.seasonal_appearance_meta.get("christmas", {})
        assert len(christmas_cfg.get("attachments", {})) >= 1
        bundle = loader.load_rig_bundle(manifest)
        assert bundle is not None
        player = RigAnimationPlayer(bundle.rig, build_animation_profile_from_manifest(manifest.animation_profile_meta))
        player.play_state("idle", force=True)
        base = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(160, 160)).toImage()
        player.set_seasonal_theme("christmas", smooth=False)
        xmas = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(160, 160)).toImage()
        assert bytes(base.constBits()) != bytes(xmas.constBits()), f"Seasonal overlay had no effect for {cid}"
        player.cleanup()
    loader.clear_cache()


def test_motion_strips_latency_and_switching_memory_budget() -> None:
    """Motion strips generate cleanly with < 25 ms render latency and bounded switching RSS."""
    report = run_motion_and_memory_verification()
    assert report["ok"] is True
    assert len(report["motion_strips_generated"]) == len(MOTION_FRAME_SPECS)
    assert report["max_render_160_ms"] < 25.0
    assert report["rss_start_mb"] > 0.0
    assert report["rss_retained_after_clear_mb"] < 32.0
    assert report["rss_delta_mb"] < 140.0
