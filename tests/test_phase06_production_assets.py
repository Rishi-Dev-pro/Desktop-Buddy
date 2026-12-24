"""Phase 06 automated tests: all 13 layered expansion packs, alpha/QA, RigRenderer & compatibility."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation import AnimationController
from desktop_buddy.animation.rig_animations import (
    EXPRESSION_PRESETS,
    build_animation_profile_from_manifest,
)
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters import (
    BUILTIN_ORDER,
    EXPANSION_CHARACTER_DEFINITIONS,
    CharacterAssetLoader,
    CharacterRegistry,
    CharacterValidationError,
    inspect_media_file,
    load_character_manifest,
    load_expansion_character,
    load_prototype_character,
)
from scripts.verify_phase06_assets import run_phase06_verification


def _ensure_qt() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def test_all_13_expansion_manifests_assets_and_registry_isolation() -> None:
    """All 13 expansion packs validate cleanly while keeping built-ins and default registry isolated."""
    _ensure_qt()
    expected_ids = [spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS]
    assert len(expected_ids) == 13

    reg_default = CharacterRegistry()
    assert tuple(c.character_id for c in reg_default.list_characters(builtin_only=True)) == BUILTIN_ORDER
    for cid in expected_ids:
        assert cid not in reg_default.discover_manifests()

    reg_exp = CharacterRegistry(include_expansion=True)
    discovered = reg_exp.discover_manifests()
    for cid in expected_ids:
        manifest = load_expansion_character(cid)
        assert manifest is not None
        assert cid in discovered
        assert manifest.schema_version == 2
        assert manifest.rig_meta is not None
        assert manifest.rig_meta["render_mode"] == "layered_2_5d"
        assert tuple(manifest.rig_meta["anchor_ground"]) == (128.0, 232.0)

        # Every PNG in the pack must load cleanly with RGBA alpha and transparent corners
        for pf in manifest.root_dir.rglob("*.png"):
            ok, reason, meta = inspect_media_file(pf, min_dim=8, max_dim=512)
            assert ok, f"{pf}: {reason}"
            assert meta[0] <= 512 and meta[1] <= 512
            img = QImage(str(pf)).convertToFormat(QImage.Format.Format_RGBA8888)
            assert img.hasAlphaChannel()
            buf = memoryview(img.constBits())
            w, h = img.width(), img.height()
            for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
                assert buf[(cy * w + cx) * 4 + 3] == 0, f"Opaque background corner at {pf}"


def test_phase06_qpainter_expressions_seasonal_and_cache_across_all_13() -> None:
    """Every expansion character renders distinct expressions, Christmas overlays, and caches cleanly."""
    _ensure_qt()
    loader = CharacterAssetLoader()
    required_exprs = (
        "neutral", "happy", "sad", "surprised", "frustrated",
        "curious", "sleepy", "embarrassed", "calm", "excited", "comforting",
    )

    for spec in EXPANSION_CHARACTER_DEFINITIONS:
        manifest = load_expansion_character(spec.character_id)
        assert manifest is not None
        bundle = loader.load_rig_bundle(manifest)
        assert bundle is not None

        profile = build_animation_profile_from_manifest(manifest.animation_profile_meta)
        player = RigAnimationPlayer(bundle.rig, profile)
        player.play_state("idle", force=True)
        base_img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
        base_bytes = bytes(base_img.constBits())

        digests = set()
        for expr in required_exprs:
            assert expr in EXPRESSION_PRESETS
            player.set_expression(expr)
            img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
            digests.add(bytes(img.constBits()))
        assert len(digests) >= 5, f"Too few visual expression states rendered for {spec.character_id}"

        player.set_expression(None)
        player.play_state("idle", force=True)
        player.set_seasonal_theme("christmas", smooth=False)
        assert player.current_pose is not None and len(player.current_pose.active_accessories) >= 1
        xmas_img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
        assert bytes(xmas_img.constBits()) != base_bytes

        player.set_seasonal_theme("none", smooth=False)
        restored_img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
        assert bytes(restored_img.constBits()) == base_bytes
        player.cleanup()

    hits_before = loader.cache_hits
    snow_m = load_expansion_character("snowman")
    assert snow_m is not None
    assert loader.load_rig_bundle(snow_m) is not None
    assert loader.cache_hits > hits_before
    loader.evict_character("snowman")
    loader.clear_cache()


def test_phase06_missing_corrupt_detection_and_character_switching(tmp_path: Path) -> None:
    """Missing/corrupt images are rejected cleanly while switching expansion/prototype/built-in packs stays stable."""
    _ensure_qt()
    # 1. Missing referenced file fails manifest load cleanly
    broken_dir = tmp_path / "broken_pack"
    shutil.copytree(Path("assets/expansion/shinobu"), broken_dir)
    (broken_dir / "parts" / "body.png").unlink()
    try:
        load_character_manifest(broken_dir / "character.json", verify_files_exist=True, is_builtin=False)
    except CharacterValidationError:
        pass
    else:
        raise AssertionError("Expected CharacterValidationError for missing body.png")

    # 2. Corrupt optional accessory image does not crash RigAssetBundle
    corrupt_dir = tmp_path / "corrupt_opt"
    shutil.copytree(Path("assets/expansion/shinobu"), corrupt_dir)
    (corrupt_dir / "parts" / "kanzashi.png").write_bytes(b"corrupt")
    m_corrupt = load_character_manifest(corrupt_dir / "character.json", verify_files_exist=True, is_builtin=False)
    loader = CharacterAssetLoader()
    ok_corrupt, _, _ = inspect_media_file(corrupt_dir / "parts" / "kanzashi.png")
    assert ok_corrupt is False
    assert loader.load_rig_bundle(m_corrupt) is not None

    # 3. Runtime switching across built-in flat, Phase 04 prototype, and Phase 06 expansion packs
    reg = CharacterRegistry(include_expansion=True)
    mochi = reg.load_manifest("default_buddy")
    exp_snowman = load_expansion_character("snowman")
    exp_tanjiro = load_expansion_character("tanjiro")
    proto_shinobu = load_prototype_character("shinobu")
    assert mochi is not None and exp_snowman is not None and exp_tanjiro is not None and proto_shinobu is not None

    ctrl = AnimationController(exp_snowman, asset_loader=loader)
    assert ctrl.start() is True
    assert ctrl.is_layered_rig_active() is True
    assert ctrl.switch_character(exp_tanjiro) is True
    assert ctrl.is_layered_rig_active() is True
    assert ctrl.switch_character(proto_shinobu) is True
    assert ctrl.is_layered_rig_active() is True
    assert ctrl.switch_character(mochi) is True
    assert ctrl.is_layered_rig_active() is False
    ctrl.shutdown()
    loader.clear_cache()


def test_phase06_verification_harness_report() -> None:
    """Complete automated Phase 06 visual QA and render benchmark harness passes cleanly."""
    report = run_phase06_verification()
    assert report["ok"] is True
    assert report["character_count"] == 13
    assert float(report["median_render_160_ms"]) < 25.0
