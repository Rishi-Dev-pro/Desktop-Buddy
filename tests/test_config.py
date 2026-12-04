"""Tests for JSON configuration management and platform-aware paths."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.constants import APP_DATA_DIR_NAME, DEFAULT_SETTINGS
from desktop_buddy.utils.paths import get_app_data_dir, get_config_file_path


def test_paths_resolve_windows_localappdata(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """On Windows, configuration resolves under %LOCALAPPDATA%/DesktopBuddy."""
    monkeypatch.setattr("desktop_buddy.utils.paths.sys.platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    app_dir = get_app_data_dir()
    assert app_dir == tmp_path / APP_DATA_DIR_NAME
    assert get_config_file_path() == tmp_path / APP_DATA_DIR_NAME / "settings.json"


def test_paths_resolve_posix_xdg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """On Linux/POSIX, configuration resolves under XDG_DATA_HOME/DesktopBuddy."""
    monkeypatch.setattr("desktop_buddy.utils.paths.sys.platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    assert get_app_data_dir() == tmp_path / APP_DATA_DIR_NAME


def test_config_file_created_with_defaults_when_missing(tmp_path: Path) -> None:
    """Loading missing configuration creates settings.json with default values."""
    manager = SettingsManager(app_data_dir=tmp_path)
    assert not manager.config_path.exists()

    loaded = manager.load()

    assert manager.config_path.is_file()
    assert loaded == DEFAULT_SETTINGS
    on_disk = json.loads(manager.config_path.read_text(encoding="utf-8"))
    assert on_disk == DEFAULT_SETTINGS


def test_existing_valid_config_is_not_overwritten_on_read(tmp_path: Path) -> None:
    """Valid existing configuration files are preserved without unnecessary rewrites."""
    manager = SettingsManager(app_data_dir=tmp_path)
    manager.config_path.parent.mkdir(parents=True, exist_ok=True)
    original_raw = '{"window_width": 640, "custom_flag": true}\n'
    manager.config_path.write_text(original_raw, encoding="utf-8")

    loaded = manager.load()

    assert loaded["window_width"] == 640
    assert loaded["custom_flag"] is True
    assert loaded["window_height"] == DEFAULT_SETTINGS["window_height"]
    assert manager.config_path.read_text(encoding="utf-8") == original_raw


def test_update_and_set_modify_individual_settings_safely(tmp_path: Path) -> None:
    """Updating one setting preserves all other existing and default settings."""
    manager = SettingsManager(app_data_dir=tmp_path)
    manager.save({"window_width": 600, "custom_note": "keep-me"})

    updated = manager.set("log_level", "DEBUG")

    assert updated["log_level"] == "DEBUG"
    assert updated["window_width"] == 600
    assert updated["custom_note"] == "keep-me"
    assert manager.get("log_level") == "DEBUG"
    assert manager.get("missing_key", "fallback") == "fallback"


def test_malformed_json_returns_defaults_and_preserves_unreadable_file(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Malformed JSON degrades cleanly to defaults without crashing."""
    manager = SettingsManager(app_data_dir=tmp_path)
    manager.config_path.parent.mkdir(parents=True, exist_ok=True)
    corrupt_payload = "{not valid json"
    manager.config_path.write_text(corrupt_payload, encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="desktop_buddy.config"):
        loaded = manager.load()

    assert loaded == DEFAULT_SETTINGS
    assert manager.last_load_recovered is True
    assert manager.config_path.read_text(encoding="utf-8") == corrupt_payload
    assert any("Malformed or unreadable settings file" in rec.message for rec in caplog.records)

    # Subsequent safe write backs up the corrupt file before writing clean JSON.
    updated = manager.set("window_width", 520)
    assert updated["window_width"] == 520
    backup_path = manager.config_path.with_suffix(".json.corrupt")
    assert backup_path.read_text(encoding="utf-8") == corrupt_payload


def test_non_object_json_falls_back_to_defaults(tmp_path: Path) -> None:
    """A JSON file containing a list/scalar instead of an object falls back to defaults."""
    manager = SettingsManager(app_data_dir=tmp_path)
    manager.config_path.parent.mkdir(parents=True, exist_ok=True)
    manager.config_path.write_text('["not", "an", "object"]', encoding="utf-8")

    loaded = manager.load()

    assert loaded == DEFAULT_SETTINGS
    assert manager.last_load_recovered is True
