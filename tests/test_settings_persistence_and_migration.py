"""Tests for Phase 09 settings defaults, validation, schema migration, and atomic safety."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from desktop_buddy.config import (
    SettingsManager,
    migrate_settings_dict,
    parse_appearance_preferences,
    parse_general_preferences,
    parse_interaction_preferences,
    parse_privacy_preferences,
    section_default_updates,
    validate_settings_dict,
)
from desktop_buddy.core.constants import DEFAULT_BUDDY_DISPLAY_NAME, DEFAULT_SETTINGS, SETTINGS_SCHEMA_VERSION


def test_fresh_defaults_and_typed_parsers(tmp_path: Path) -> None:
    """Fresh installation creates v2 defaults and parses cleanly into typed dataclasses."""
    manager = SettingsManager(app_data_dir=tmp_path)
    loaded = manager.load()

    assert loaded["schema_version"] == SETTINGS_SCHEMA_VERSION == 2
    assert loaded == DEFAULT_SETTINGS
    assert parse_general_preferences(loaded).character_display_name == DEFAULT_BUDDY_DISPLAY_NAME
    assert parse_appearance_preferences(loaded).buddy_opacity == 1.0
    assert parse_interaction_preferences(loaded).suppress_proactive_during_focus is True
    assert parse_privacy_preferences(loaded).conversation_history_enabled is True


def test_invalid_values_clamp_and_recover_safely(tmp_path: Path) -> None:
    """Out-of-range and wrong-type settings values are clamped cleanly without crashing."""
    raw = {
        "schema_version": 2,
        "buddy_size_scale": 9.9,
        "animation_speed": -5.0,
        "buddy_opacity": 0.01,
        "interaction_cooldown_scale": float("nan"),
        "conversation_history_retention_days": 500,
        "interaction_preference": "ultra-chaos",
        "speech_bubbles_enabled": "not-a-bool",
        "character_display_name": "   \x00   ",
        "log_level": "VERBOSE_99",
        "custom_extra_key": "preserve-me",
    }
    validated = validate_settings_dict(raw)

    assert validated["buddy_size_scale"] == 1.5
    assert validated["animation_speed"] == 0.5
    assert validated["buddy_opacity"] == 0.6
    assert validated["interaction_cooldown_scale"] == 1.0
    assert validated["conversation_history_retention_days"] == 90
    assert validated["interaction_preference"] == "balanced"
    assert validated["speech_bubbles_enabled"] is True
    assert validated["character_display_name"] == DEFAULT_BUDDY_DISPLAY_NAME
    assert validated["log_level"] == "INFO"
    assert validated["custom_extra_key"] == "preserve-me"


def test_v0_and_v1_schema_migrations_preserve_user_data_and_backup(tmp_path: Path) -> None:
    """Older v0 and v1 configs migrate cleanly, preserve custom keys, and back up before upgrade."""
    # Unversioned legacy dict with alias keys
    v0_data, from_v0, future_v0 = migrate_settings_dict(
        {"alwaysOnTop": False, "buddyName": "Pebble", "custom_legacy": 42}
    )
    assert from_v0 == 0
    assert future_v0 is None
    assert v0_data["schema_version"] == 2
    assert v0_data["always_on_top"] is False
    assert v0_data["character_display_name"] == "Pebble"
    assert v0_data["custom_legacy"] == 42

    # On-disk v1 file does not rewrite during pure load, but backs up cleanly on migrate/update.
    manager = SettingsManager(app_data_dir=tmp_path)
    v1_payload = json.dumps({"schema_version": 1, "user_name": "Rishi", "always_on_top": False}) + "\n"
    manager.config_path.write_text(v1_payload, encoding="utf-8")

    loaded = manager.load()
    assert loaded["schema_version"] == 2
    assert loaded["user_name"] == "Rishi"
    assert loaded["always_on_top"] is False
    assert manager.last_migrated_from == 1
    assert manager.config_path.read_text(encoding="utf-8") == v1_payload

    assert manager.migrate_on_disk() is True
    bak_path = manager.config_path.with_suffix(".json.v1.bak")
    assert bak_path.read_text(encoding="utf-8") == v1_payload
    upgraded_disk = json.loads(manager.config_path.read_text(encoding="utf-8"))
    assert upgraded_disk["schema_version"] == 2
    assert upgraded_disk["user_name"] == "Rishi"


def test_unsupported_future_schema_does_not_overwrite_and_backs_up_on_save(tmp_path: Path) -> None:
    """Newer future schema files warn cleanly without discarding disk data on load."""
    manager = SettingsManager(app_data_dir=tmp_path)
    future_raw = json.dumps({"schema_version": 99, "user_name": "FutureUser"}) + "\n"
    manager.config_path.write_text(future_raw, encoding="utf-8")

    loaded = manager.load()
    assert manager.unsupported_future_version == 99
    assert loaded["user_name"] == "FutureUser"
    assert loaded["schema_version"] == SETTINGS_SCHEMA_VERSION
    assert manager.config_path.read_text(encoding="utf-8") == future_raw

    # Explicit save backs up future file cleanly first.
    manager.set("user_name", "CurrentUser")
    future_bak = manager.config_path.with_suffix(".json.v99.future.bak")
    assert future_bak.read_text(encoding="utf-8") == future_raw


def test_interrupted_atomic_write_leaves_existing_settings_intact(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """If atomic replace fails mid-write, existing settings.json survives untouched and tmp cleans up."""
    manager = SettingsManager(app_data_dir=tmp_path)
    manager.save({"user_name": "SafeName", "always_on_top": True}, validate=True)
    before = manager.config_path.read_text(encoding="utf-8")

    def _boom_replace(_src: object, _dst: object) -> None:
        raise OSError("Simulated disk replace interruption")

    monkeypatch.setattr("desktop_buddy.config.settings.os.replace", _boom_replace)
    with pytest.raises(OSError):
        manager.update({"user_name": "BrokenWrite"})

    assert manager.config_path.read_text(encoding="utf-8") == before
    assert list(tmp_path.glob(".settings-*.tmp")) == []


def test_section_default_updates_cover_all_editable_categories() -> None:
    """Per-section reset keys resolve cleanly without touching identity onboarding flags."""
    for key in ("general", "appearance", "interaction", "activity", "notifications", "privacy"):
        defaults = section_default_updates(key)
        assert defaults
        assert "onboarding_completed" not in defaults
