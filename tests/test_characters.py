"""Tests for character manifest validation, asset loading, caching, and discovery."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.manifest import load_character_manifest
from desktop_buddy.characters.models import CharacterValidationError
from desktop_buddy.characters.registry import discover_character_manifests, load_character_by_id


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _write_png(path: Path, width: int = 128, height: int = 128, color: QColor | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    if color is not None:
        image.setPixelColor(width // 2, height // 2, color)
    assert image.save(str(path), "PNG")


def _base_manifest_dict() -> dict:
    return {
        "schema_version": 1,
        "character_id": "test_buddy",
        "display_name": "Test Buddy",
        "asset_version": "0.1.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": ["idle", "happy"],
        "animations": {
            "idle": {
                "frames": ["idle/frame_001.png", "idle/frame_002.png"],
                "frame_duration_ms": 200,
                "loop": True,
                "priority": 0,
                "next_state": None,
            },
            "happy": {
                "frames": ["happy/frame_001.png"],
                "frame_duration_ms": 150,
                "loop": False,
                "priority": 20,
                "next_state": "idle",
            },
        },
    }


def test_valid_character_manifest_loads(tmp_path: Path) -> None:
    """Valid character.json loads and validates paths cleanly."""
    _ensure_qt_app()
    char_dir = tmp_path / "test_buddy"
    _write_png(char_dir / "idle" / "frame_001.png", color=QColor(10, 20, 30, 255))
    _write_png(char_dir / "idle" / "frame_002.png", color=QColor(20, 30, 40, 255))
    _write_png(char_dir / "happy" / "frame_001.png", color=QColor(30, 40, 50, 255))
    manifest_path = char_dir / "character.json"
    manifest_path.write_text(json.dumps(_base_manifest_dict()), encoding="utf-8")

    manifest = load_character_manifest(manifest_path, verify_files_exist=True)

    assert manifest.character_id == "test_buddy"
    assert manifest.display_name == "Test Buddy"
    assert manifest.canvas_width == 128
    assert manifest.canvas_height == 128
    assert manifest.default_animation == "idle"
    assert manifest.supported_states == ("idle", "happy")
    assert len(manifest.animations["idle"].frame_paths) == 2
    assert manifest.animations["happy"].next_state == "idle"


def test_manifest_rejects_invalid_json_missing_fields_and_bad_definitions(tmp_path: Path) -> None:
    """Malformed JSON, missing fields, invalid durations, and bad canvas sizes are rejected."""
    char_dir = tmp_path / "broken"
    char_dir.mkdir(parents=True)
    manifest_path = char_dir / "character.json"

    # Missing file
    with pytest.raises(CharacterValidationError, match="not found"):
        load_character_manifest(manifest_path)

    # Malformed JSON
    manifest_path.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(CharacterValidationError, match="Unable to parse"):
        load_character_manifest(manifest_path)

    # Non-object JSON
    manifest_path.write_text("[]", encoding="utf-8")
    with pytest.raises(CharacterValidationError, match="JSON object"):
        load_character_manifest(manifest_path)

    # Missing required field
    bad = _base_manifest_dict()
    del bad["display_name"]
    manifest_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(CharacterValidationError, match="display_name"):
        load_character_manifest(manifest_path)

    # Invalid canvas dimensions
    bad = _base_manifest_dict()
    bad["canvas_width"] = 0
    manifest_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(CharacterValidationError, match="canvas_width"):
        load_character_manifest(manifest_path)

    # Invalid frame duration
    bad = _base_manifest_dict()
    bad["animations"]["idle"]["frame_duration_ms"] = -100
    manifest_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(CharacterValidationError, match="frame_duration_ms"):
        load_character_manifest(manifest_path)

    # Empty frames list
    bad = _base_manifest_dict()
    bad["animations"]["idle"]["frames"] = []
    manifest_path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(CharacterValidationError, match="non-empty 'frames'"):
        load_character_manifest(manifest_path)


def test_manifest_rejects_traversal_non_png_and_script_paths(tmp_path: Path) -> None:
    """Manifest rejects directory traversal, absolute paths, and non-PNG extensions."""
    char_dir = tmp_path / "unsafe"
    char_dir.mkdir(parents=True)
    manifest_path = char_dir / "character.json"

    for bad_path in ["../outside.png", "/abs/frame.png", "idle/run.py", "idle/script.sh"]:
        bad = _base_manifest_dict()
        bad["animations"]["idle"]["frames"] = [bad_path]
        manifest_path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(CharacterValidationError):
            load_character_manifest(manifest_path)


def test_asset_loader_loads_valid_png_caches_and_handles_missing_corrupt_and_wrong_size(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """AssetLoader caches frames lazily and skips/logs missing, corrupt, or wrong-sized PNGs."""
    _ensure_qt_app()
    char_dir = tmp_path / "test_buddy"
    _write_png(char_dir / "idle" / "frame_001.png", width=128, height=128, color=QColor(50, 100, 150, 255))
    _write_png(char_dir / "idle" / "frame_002.png", width=128, height=128, color=QColor(60, 110, 160, 255))
    # Corrupt PNG & wrong dimensions for 'happy'
    (char_dir / "happy").mkdir(parents=True, exist_ok=True)
    (char_dir / "happy" / "corrupt.png").write_bytes(b"not-a-png")
    _write_png(char_dir / "happy" / "wrong_size.png", width=64, height=64, color=QColor(1, 2, 3, 255))

    manifest_data = _base_manifest_dict()
    manifest_data["supported_states"] = ["idle", "happy"]
    manifest_data["animations"]["happy"]["frames"] = [
        "happy/missing.png",
        "happy/corrupt.png",
        "happy/wrong_size.png",
    ]
    manifest_path = char_dir / "character.json"
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")
    manifest = load_character_manifest(manifest_path)

    loader = CharacterAssetLoader()

    # Lazy: nothing cached before loading
    assert loader.cached_states() == ()

    # First idle load misses cache once per frame; second load hits clip cache.
    clip1 = loader.load_animation(manifest, "idle")
    assert clip1 is not None
    assert clip1.frame_count == 2
    assert loader.cached_states("test_buddy") == ("idle",)
    hits_before = loader.cache_hits

    clip2 = loader.load_animation(manifest, "idle")
    assert clip2 is clip1
    assert loader.cache_hits == hits_before + 1

    # Corrupt, missing, and wrong-size frames are rejected & logged cleanly without crashing.
    with caplog.at_level(logging.WARNING, logger="desktop_buddy.characters.assets"):
        bad_clip = loader.load_animation(manifest, "happy")

    assert bad_clip is None
    messages = "\n".join(rec.message for rec in caplog.records)
    assert "Missing character frame file" in messages
    assert "Corrupt or unreadable character image" in messages
    assert "Frame dimension mismatch" in messages

    loader.clear_cache()
    assert loader.cached_states() == ()


def test_registry_discovers_and_loads_character_safely(tmp_path: Path) -> None:
    """Registry discovers character directories and returns None safely for invalid ones."""
    _ensure_qt_app()
    valid_dir = tmp_path / "mochi"
    _write_png(valid_dir / "idle" / "frame_001.png")
    data = _base_manifest_dict()
    data["character_id"] = "mochi"
    data["animations"] = {
        "idle": {
            "frames": ["idle/frame_001.png"],
            "frame_duration_ms": 200,
            "loop": True,
        }
    }
    data["supported_states"] = ["idle"]
    (valid_dir / "character.json").write_text(json.dumps(data), encoding="utf-8")

    broken_dir = tmp_path / "broken"
    broken_dir.mkdir()
    (broken_dir / "character.json").write_text("{bad", encoding="utf-8")

    discovered = discover_character_manifests(tmp_path)
    assert set(discovered.keys()) == {"mochi", "broken"}

    loaded_valid = load_character_by_id("mochi", characters_dir=tmp_path)
    assert loaded_valid is not None
    assert loaded_valid.display_name == "Test Buddy"

    assert load_character_by_id("broken", characters_dir=tmp_path) is None
    assert load_character_by_id("nonexistent", characters_dir=tmp_path) is None


def test_default_mochi_character_assets_and_all_seven_states_validate() -> None:
    """Built-in Mochi character pack passes full validation across all 7 required states."""
    _ensure_qt_app()
    from desktop_buddy.animation.animation_state import AnimationState
    from desktop_buddy.characters.registry import load_default_character

    manifest = load_default_character()
    assert manifest is not None
    assert manifest.character_id == "default_buddy"
    assert manifest.display_name == "Mochi"
    assert manifest.default_animation == "idle"

    expected_states = {
        AnimationState.IDLE.value,
        AnimationState.HAPPY.value,
        AnimationState.SAD.value,
        AnimationState.THINKING.value,
        AnimationState.SLEEPING.value,
        AnimationState.EXCITED.value,
        AnimationState.TALKING.value,
    }
    assert expected_states.issubset(set(manifest.supported_states))

    loader = CharacterAssetLoader()
    for state in expected_states:
        clip = loader.load_animation(manifest, state)
        assert clip is not None, f"Failed to load Mochi state '{state}'"
        assert clip.frame_count >= 2
        for frame in clip.frames:
            assert frame.width() == manifest.canvas_width
            assert frame.height() == manifest.canvas_height
    loader.clear_cache()
