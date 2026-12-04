"""Character registration, manifest, and visual alpha/asset integrity tests for cutie gadhi."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import BUILTIN_ORDER, CharacterRegistry


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_cutie_gadhi_registration_metadata_and_source_isolation() -> None:
    """cutie gadhi registers cleanly in BUILTIN_ORDER with exact lowercase display name."""
    _ensure_qt_app()
    assert "cutie_gadhi" in BUILTIN_ORDER

    registry = CharacterRegistry()
    summaries = registry.list_characters(builtin_only=True)
    by_id = {s.character_id: s for s in summaries}
    assert "cutie_gadhi" in by_id

    summary = by_id["cutie_gadhi"]
    assert summary.display_name == "cutie gadhi"
    assert summary.is_builtin is True
    assert summary.preview_path is not None and summary.preview_path.name == "preview.png"

    manifest = registry.load_manifest("cutie_gadhi", allow_fallback_to_default=False)
    assert manifest is not None
    assert manifest.character_id == "cutie_gadhi"
    assert manifest.display_name == "cutie gadhi"
    assert manifest.canvas_width == 256
    assert manifest.canvas_height == 256
    assert manifest.personality_profile_id == "cutie_gadhi"

    # Original reference sprite sheet must live cleanly in source_art, excluded from character discovery
    repo_root = Path(__file__).resolve().parents[1]
    source_art = repo_root / "assets" / "source_art" / "cutie_gadhi" / "cutie_gadhi_sprite_sheet.jpg"
    assert source_art.is_file()
    assert source_art.stat().st_size > 100_000
    assert "source_art" not in by_id


def test_cutie_gadhi_sprites_have_transparent_edges_and_solid_bead_eyes() -> None:
    """Extracted PNG sprites preserve clean transparent backgrounds and opaque interior bead eyes."""
    _ensure_qt_app()
    registry = CharacterRegistry()
    manifest = registry.load_manifest("cutie_gadhi", allow_fallback_to_default=False)
    assert manifest is not None

    preview_img = QImage(str(manifest.preview_path)).convertToFormat(QImage.Format.Format_RGBA8888)
    assert not preview_img.isNull()
    assert preview_img.width() == 256 and preview_img.height() == 256
    for cx, cy in ((0, 0), (255, 0), (0, 255), (255, 255)):
        assert preview_img.pixelColor(cx, cy).alpha() == 0

    loader = CharacterAssetLoader()
    try:
        for state in AnimationState:
            assert state.value in manifest.supported_states
            anim_def = manifest.animations[state.value]
            assert len(anim_def.frame_paths) >= 4
            for fp in anim_def.frame_paths:
                assert fp.is_file()
                assert fp.stat().st_size > 0
            clip = loader.load_animation(manifest, state.value)
            assert clip is not None
            frame0 = clip.frames[0].toImage().convertToFormat(QImage.Format.Format_RGBA8888)
            assert frame0.width() == 256 and frame0.height() == 256
            # Transparent outer corners & opaque center interior (no inverted alpha knockout)
            assert frame0.pixelColor(0, 0).alpha() == 0
            assert frame0.pixelColor(255, 255).alpha() == 0
            assert frame0.pixelColor(128, 140).alpha() == 255

        # Specifically check shiny black bead eyes on idle/frame_001 remain solidly opaque (~alpha 255)
        idle_img = loader.load_animation(manifest, "idle").frames[0].toImage().convertToFormat(
            QImage.Format.Format_RGBA8888
        )
        dark_opaque_eye_pixels = 0
        for y in range(110, 175):
            for x in range(75, 185):
                col = idle_img.pixelColor(x, y)
                if max(col.red(), col.green(), col.blue()) < 45 and col.alpha() >= 250:
                    dark_opaque_eye_pixels += 1
        assert dark_opaque_eye_pixels >= 120
    finally:
        loader.clear_cache()
