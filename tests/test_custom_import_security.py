"""Adversarial ZIP & media security tests for Phase 08 custom character imports."""

from __future__ import annotations

import json
import stat
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.characters import importer as importer_mod
from desktop_buddy.characters.importer import (
    CharacterImportCanceled,
    CharacterImportError,
    import_character_zip,
)
from desktop_buddy.characters.registry import CharacterRegistry


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _png_bytes(width: int = 128, height: int = 128, color: QColor | None = None) -> bytes:
    _ensure_qt_app()
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    c = color or QColor(80, 140, 240, 255)
    for x in range(width // 4, 3 * width // 4):
        for y in range(height // 4, 3 * height // 4):
            img.setPixelColor(x, y, c)
    buf = BytesIO()
    from PySide6.QtCore import QBuffer, QIODevice

    qbuf = QBuffer()
    qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.save(qbuf, "PNG")
    data = bytes(qbuf.data())
    qbuf.close()
    _ = buf
    return data


def _valid_manifest_dict(character_id: str = "star_cat", display_name: str = "Star Cat") -> dict:
    animations = {}
    for state in MANDATORY_CHARACTER_STATES:
        animations[state] = {
            "frames": [f"assets/{state}/frame_001.png"],
            "frame_duration_ms": 200,
            "loop": state not in {"happy", "excited"},
            "priority": 20 if state in {"happy", "excited"} else 0,
            "interruptible": state != "excited",
            "next_state": "idle" if state in {"happy", "excited"} else None,
        }
    return {
        "schema_version": 1,
        "character_id": character_id,
        "display_name": display_name,
        "description": "Custom imported buddy.",
        "author": "Community Artist",
        "art_style": "pixel_cute",
        "asset_version": "1.0.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": animations,
        "personality": {
            "traits": ["sweet", "bright"],
            "tone_summary": "Gentle custom companion.",
            "proactive_frequency_multiplier": 0.9,
            "responses": {
                "greeting": ["Hello from custom star buddy, {user_or_friend}!"],
            },
        },
    }


def _build_valid_zip(
    zip_path: Path,
    *,
    prefix: str = "star_cat/",
    manifest_name: str = "buddy.json",
    manifest_override: dict | None = None,
    extra_entries: list[tuple[str, bytes]] = (),
    image_bytes_override: dict[str, bytes] | None = None,
) -> None:
    manifest = manifest_override if manifest_override is not None else _valid_manifest_dict()
    default_png = _png_bytes(128, 128)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{prefix}{manifest_name}", json.dumps(manifest, indent=2))
        for state in MANDATORY_CHARACTER_STATES:
            rel = f"assets/{state}/frame_001.png"
            data = (image_bytes_override or {}).get(rel, default_png)
            zf.writestr(f"{prefix}{rel}", data)
        for name, data in extra_entries:
            zf.writestr(name, data)


def test_valid_custom_zip_imports_cleanly_and_loads_inline_personality(tmp_path: Path) -> None:
    """Valid custom buddy.json pack imports atomically into isolated storage and loads cleanly."""
    app_data = tmp_path / "app_data"
    custom_dir = app_data / "characters"
    zip_path = tmp_path / "star_cat.zip"
    _build_valid_zip(zip_path)

    summary = import_character_zip(zip_path, custom_dir=custom_dir)
    assert summary.character_id == "star_cat"
    assert summary.display_name == "Star Cat"
    assert summary.is_builtin is False
    assert (custom_dir / "star_cat" / "buddy.json").is_file()

    # Duplicate custom ID install must be cleanly refused without corrupting existing pack.
    with pytest.raises(CharacterImportError, match="already exists"):
        import_character_zip(zip_path, custom_dir=custom_dir)

    # Reject duplicate colliding with built-in ID ('byte')
    builtin_dup_zip = tmp_path / "fake_byte.zip"
    _build_valid_zip(builtin_dup_zip, manifest_override=_valid_manifest_dict(character_id="byte"))
    with pytest.raises(CharacterImportError, match="already exists"):
        import_character_zip(builtin_dup_zip, custom_dir=custom_dir)

    # No orphaned staging dirs remain in app_data
    staging_leftovers = [p for p in app_data.iterdir() if p.name.startswith(".import_stage_")]
    assert staging_leftovers == []

    # Registry loads inline personality safely
    reg = CharacterRegistry(custom_dir=custom_dir)
    assert "Gentle custom companion" in reg.get_summary("star_cat").personality_summary


@pytest.mark.parametrize(
    ("bad_name", "expected_match"),
    [
        ("../escape.png", "unsafe"),
        ("star_cat/../../escape.png", "unsafe"),
        ("/etc/passwd.png", "unsafe"),
        ("\\Windows\\win.ini", "unsafe"),
        ("C:\\evil\\file.png", "unsafe"),
        ("\\\\server\\share\\file.png", "unsafe"),
    ],
)
def test_import_rejects_traversal_absolute_drive_and_unc_paths(
    tmp_path: Path,
    bad_name: str,
    expected_match: str,
) -> None:
    """Malicious archive entry paths cannot escape staging or target directories."""
    app_data = tmp_path / "app_data"
    custom_dir = app_data / "characters"
    zip_path = tmp_path / "malicious_path.zip"
    _build_valid_zip(zip_path, extra_entries=[(bad_name, _png_bytes())])

    with pytest.raises(CharacterImportError, match=expected_match):
        import_character_zip(zip_path, custom_dir=custom_dir)

    assert not (tmp_path / "escape.png").exists()
    assert not any(p.name.startswith(".import_stage_") for p in app_data.iterdir())


def test_import_rejects_symlink_duplicates_and_case_collisions(tmp_path: Path) -> None:
    """ZIP security blocks symlinks, duplicate entries, and case-colliding member paths."""
    app_data = tmp_path / "app_data"
    custom_dir = app_data / "characters"

    # 1. Symlink entry
    sym_zip = tmp_path / "symlink.zip"
    _build_valid_zip(sym_zip)
    with zipfile.ZipFile(sym_zip, "a") as zf:
        zi = zipfile.ZipInfo("star_cat/assets/link.png")
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(zi, b"/etc/passwd")
    with pytest.raises(CharacterImportError, match="symlink"):
        import_character_zip(sym_zip, custom_dir=custom_dir)

    # 2. Exact duplicate filename & case collision
    dup_zip = tmp_path / "dup.zip"
    _build_valid_zip(dup_zip, extra_entries=[("star_cat/assets/idle/Frame_001.png", _png_bytes())])
    with pytest.raises(CharacterImportError, match="duplicate|case-colliding"):
        import_character_zip(dup_zip, custom_dir=custom_dir)


def test_import_rejects_bombs_limits_corrupt_zips_and_cancellation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Importer defeats decompression bombs, oversized archives, high file counts, corrupt ZIPs, and cancels cleanly."""
    app_data = tmp_path / "app_data"
    custom_dir = app_data / "characters"

    # 1. Corrupt ZIP
    corrupt_zip = tmp_path / "corrupt.zip"
    corrupt_zip.write_bytes(b"definitely-not-a-zip")
    with pytest.raises(CharacterImportError, match="not a valid ZIP"):
        import_character_zip(corrupt_zip, custom_dir=custom_dir)

    # 2. High compression ratio bomb (>100x on compressed entry)
    bomb_zip = tmp_path / "bomb.zip"
    _build_valid_zip(
        bomb_zip,
        extra_entries=[("star_cat/assets/bomb.png", b"\x00" * (2 * 1024 * 1024))],
    )
    with pytest.raises(CharacterImportError, match="compression ratio|size limit"):
        import_character_zip(bomb_zip, custom_dir=custom_dir)

    # 3. Excessive archive byte size limit
    small_zip = tmp_path / "too_big.zip"
    _build_valid_zip(small_zip)
    monkeypatch.setattr(importer_mod, "MAX_ARCHIVE_BYTES", 512)
    with pytest.raises(CharacterImportError, match="exceeds"):
        import_character_zip(small_zip, custom_dir=custom_dir)
    monkeypatch.undo()

    # 4. Excessive cumulative uncompressed bytes limit
    monkeypatch.setattr(importer_mod, "MAX_UNCOMPRESSED_BYTES", 500)
    with pytest.raises(CharacterImportError, match="exceeds limit"):
        import_character_zip(small_zip, custom_dir=custom_dir)
    monkeypatch.undo()

    # 5. Excessive entry count
    monkeypatch.setattr(importer_mod, "MAX_ARCHIVE_FILES", 4)
    with pytest.raises(CharacterImportError, match="too many entries"):
        import_character_zip(small_zip, custom_dir=custom_dir)
    monkeypatch.undo()

    # 6. Cancellation cleans up staging & leaves target uninstalled
    with pytest.raises(CharacterImportCanceled, match="canceled"):
        import_character_zip(small_zip, custom_dir=custom_dir, cancel_check=lambda: True)
    assert not (custom_dir / "star_cat").exists()
    assert not any(p.name.startswith(".import_stage_") for p in app_data.iterdir())


def test_import_rejects_disguised_exe_corrupt_images_missing_states_and_scripts(tmp_path: Path) -> None:
    """Media magic-byte & extension checks reject fake EXE/corrupt PNGs, scripts, stray files, & incomplete packs."""
    app_data = tmp_path / "app_data"
    custom_dir = app_data / "characters"

    # 1. Disguised Windows PE executable renamed to .png
    exe_zip = tmp_path / "exe_disguise.zip"
    _build_valid_zip(
        exe_zip,
        image_bytes_override={"assets/idle/frame_001.png": b"MZ\x90\x00\x03\x00\x00\x00FAKE_PE_BINARY"},
    )
    with pytest.raises(CharacterImportError, match="Invalid animation image"):
        import_character_zip(exe_zip, custom_dir=custom_dir)

    # 2. Wrong image dimensions (mismatching 128x128 manifest)
    wrong_dim_zip = tmp_path / "wrong_dim.zip"
    _build_valid_zip(
        wrong_dim_zip,
        image_bytes_override={"assets/idle/frame_001.png": _png_bytes(64, 64)},
    )
    with pytest.raises(CharacterImportError, match="dimension mismatch"):
        import_character_zip(wrong_dim_zip, custom_dir=custom_dir)

    # 3. Executable Python script inside pack
    script_zip = tmp_path / "with_script.zip"
    _build_valid_zip(script_zip, extra_entries=[("star_cat/payload.py", b"print('pwn')")])
    with pytest.raises(CharacterImportError, match="Unsupported file type"):
        import_character_zip(script_zip, custom_dir=custom_dir)

    # 4. Unreferenced stray image inside archive
    stray_zip = tmp_path / "with_stray.zip"
    _build_valid_zip(stray_zip, extra_entries=[("star_cat/assets/unused.png", _png_bytes())])
    with pytest.raises(CharacterImportError, match="unexpected unreferenced"):
        import_character_zip(stray_zip, custom_dir=custom_dir)

    # 5. Missing mandatory animation state (omit 'sleeping')
    incomplete_manifest = _valid_manifest_dict()
    del incomplete_manifest["animations"]["sleeping"]
    incomplete_manifest["supported_states"] = [s for s in MANDATORY_CHARACTER_STATES if s != "sleeping"]
    incomplete_zip = tmp_path / "incomplete.zip"
    _build_valid_zip(incomplete_zip, manifest_override=incomplete_manifest)
    with pytest.raises(CharacterImportError, match="missing required animation state"):
        import_character_zip(incomplete_zip, custom_dir=custom_dir)

    assert not (custom_dir / "star_cat").exists()
    assert not any(p.name.startswith(".import_stage_") for p in app_data.iterdir())


@pytest.mark.parametrize(
    ("bad_name", "expected_match"),
    [
        ("CON", "reserved Windows DOS device name"),
        ("star_cat/CON.png", "reserved Windows DOS device name"),
        ("star_cat/com1.png", "reserved Windows DOS device name"),
        ("star_cat/LPT9.png", "reserved Windows DOS device name"),
        ("star_cat/NUL/frame.png", "reserved Windows DOS device name"),
        ("star_cat/assets/idle/frame.png.", "trailing space/dot"),
        ("star_cat/assets/idle/frame.png ", "trailing space/dot"),
        ("star_cat/assets ./frame.png", "trailing space/dot"),
        ("star_cat/assets/bad<name>.png", "disallowed Windows filename"),
    ],
)
def test_import_rejects_windows_reserved_device_names_trailing_dots_and_alias_collisions(
    tmp_path: Path,
    bad_name: str,
    expected_match: str,
) -> None:
    """F-HIGH-05: ZIP validator rejects Windows reserved DOS device names, trailing dot/space, and alias collisions."""
    app_data = tmp_path / "app_data"
    custom_dir = app_data / "characters"
    bad_zip = tmp_path / "win_bad.zip"
    _build_valid_zip(bad_zip, extra_entries=[(bad_name, _png_bytes())])

    with pytest.raises(CharacterImportError, match=expected_match):
        import_character_zip(bad_zip, custom_dir=custom_dir)

    # File vs directory collision: file "star_cat/assets" alongside "star_cat/assets/idle/frame_001.png"
    dir_file_zip = tmp_path / "dir_file_conflict.zip"
    _build_valid_zip(dir_file_zip, extra_entries=[("star_cat/assets", _png_bytes())])
    with pytest.raises(CharacterImportError, match="file/directory path collision"):
        import_character_zip(dir_file_zip, custom_dir=custom_dir)


def test_custom_pack_supports_phase10_categories_emotion_overrides_and_safe_templates(
    tmp_path: Path,
) -> None:
    """F-HIGH-06 & F-MED-03: Custom packs accept Phase 10.0 categories, apply emotion_overrides, and block format traversal."""
    import random

    from desktop_buddy.characters.manifest import (
        _ALLOWED_EMOTION_OVERRIDE_KEYS,
        _ALLOWED_PERSONALITY_CATEGORIES,
    )
    from desktop_buddy.interaction.events import InteractionCategory
    from desktop_buddy.interaction.mood import CompanionMood
    from desktop_buddy.personality.profiles import _PERSONALITY_REGISTRY, load_personality_profile
    from desktop_buddy.personality.selector import ResponseSelector

    # Verify manifest schema stays synchronized with all built-in profiles and InteractionCategory/Mood enums
    for profile in _PERSONALITY_REGISTRY.values():
        assert set(profile.responses_by_category.keys()) <= _ALLOWED_PERSONALITY_CATEGORIES
    for mood in CompanionMood:
        assert f"chat_mood_{mood.value}" in _ALLOWED_PERSONALITY_CATEGORIES
    assert {c.value for c in InteractionCategory if c != InteractionCategory.DISMISS} <= _ALLOWED_EMOTION_OVERRIDE_KEYS

    manifest = _valid_manifest_dict(character_id="living_custom", display_name="Living Custom")
    manifest["personality"] = {
        "traits": ["sweet", "bright"],
        "tone_summary": "Living custom companion.",
        "proactive_frequency_multiplier": 0.9,
        "emotion_overrides": {
            "hug": "excited",
            "pet": "happy",
        },
        "responses": {
            "greeting": ["Hi {user_or_friend}! From {buddy_name}."],
            "proactive_curiosity": ["What are you making, {user_name}?"],
            "proactive_affection": ["Sending yarn hugs!"],
            "unanswered_1": ["Still around when you want to chat!"],
            "reconnected": ["So glad you talked to me again, {user_or_friend}!"],
            "busy_confirmed": ["Staying quiet until you're free!"],
            "busy_ended": ["Welcome back from focus mode!"],
            "chat_sleepy": ["Sleep well tonight, {user_or_friend}."],
            "chat_thanks": ["Anytime, {user_or_friend}!"],
            "chat_curious_reply": ["Ooh, tell me more!"],
            "chat_mood_status": ["Feeling {mood} this {time_of_day}!"],
            "chat_mood_happy": [
                "{user_name.__class__.__init__} {buddy_name[0]} {unknown_token} {unclosed Hello {user_or_friend}!"
            ],
        },
    }

    custom_dir = tmp_path / "app_data" / "characters"
    zip_path = tmp_path / "living_custom.zip"
    _build_valid_zip(zip_path, prefix="living_custom/", manifest_override=manifest)

    summary = import_character_zip(zip_path, custom_dir=custom_dir)
    assert summary.character_id == "living_custom"

    reg = CharacterRegistry(custom_dir=custom_dir)
    loaded_manifest = reg.load_manifest("living_custom", allow_fallback_to_default=False)
    assert loaded_manifest is not None
    profile = load_personality_profile("living_custom", manifest=loaded_manifest)
    assert profile.emotion_overrides["hug"] == "excited"
    assert "proactive_curiosity" in profile.responses_by_category
    assert "chat_mood_happy" in profile.responses_by_category

    # ResponseSelector must NOT evaluate Python internals or crash on malformed braces
    selector = ResponseSelector(rng=random.Random(7))
    rendered = selector.select_response(
        profile,
        "chat_mood_happy",
        user_name="Neha",
        buddy_display_name="Living Custom",
    )
    assert "{user_name.__class__.__init__}" in rendered
    assert "{buddy_name[0]}" in rendered
    assert "{unknown_token}" in rendered
    assert "<class 'str'>" not in rendered
    assert "Neha!" in rendered

    # Reject invalid emotion_overrides state or category
    bad_override_manifest = _valid_manifest_dict(character_id="bad_override")
    bad_override_manifest["personality"]["emotion_overrides"] = {"hug": "not_a_real_state"}
    bad_override_zip = tmp_path / "bad_override.zip"
    _build_valid_zip(bad_override_zip, manifest_override=bad_override_manifest)
    with pytest.raises(CharacterImportError, match="emotion_overrides"):
        import_character_zip(bad_override_zip, custom_dir=custom_dir)
