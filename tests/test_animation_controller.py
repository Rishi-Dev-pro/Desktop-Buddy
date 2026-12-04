"""Tests for AnimationController state management, priorities, and error fallbacks."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.manifest import load_character_manifest


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _write_png(path: Path, color: QColor) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    img.setPixelColor(32, 32, color)
    assert img.save(str(path), "PNG")


def _build_character(tmp_path: Path) -> Path:
    char_dir = tmp_path / "mochi_test"
    _write_png(char_dir / "idle" / "f1.png", QColor(10, 20, 30, 255))
    _write_png(char_dir / "idle" / "f2.png", QColor(20, 30, 40, 255))
    _write_png(char_dir / "thinking" / "f1.png", QColor(30, 40, 50, 255))
    _write_png(char_dir / "thinking" / "f2.png", QColor(40, 50, 60, 255))
    _write_png(char_dir / "happy" / "f1.png", QColor(50, 60, 70, 255))
    _write_png(char_dir / "happy" / "f2.png", QColor(60, 70, 80, 255))
    _write_png(char_dir / "excited" / "f1.png", QColor(70, 80, 90, 255))
    _write_png(char_dir / "excited" / "f2.png", QColor(80, 90, 100, 255))

    manifest = {
        "schema_version": 1,
        "character_id": "mochi_test",
        "display_name": "Mochi Test",
        "asset_version": "0.1.0",
        "canvas_width": 64,
        "canvas_height": 64,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": ["idle", "thinking", "happy", "excited", "broken"],
        "animations": {
            "idle": {
                "frames": ["idle/f1.png", "idle/f2.png"],
                "frame_duration_ms": 200,
                "loop": True,
                "priority": 0,
                "interruptible": True,
            },
            "thinking": {
                "frames": ["thinking/f1.png", "thinking/f2.png"],
                "frame_duration_ms": 200,
                "loop": True,
                "priority": 10,
                "interruptible": True,
            },
            "happy": {
                "frames": ["happy/f1.png", "happy/f2.png"],
                "frame_duration_ms": 150,
                "loop": False,
                "priority": 20,
                "interruptible": True,
                "next_state": "idle",
            },
            "excited": {
                "frames": ["excited/f1.png", "excited/f2.png"],
                "frame_duration_ms": 120,
                "loop": False,
                "priority": 30,
                "interruptible": False,
                "next_state": "idle",
            },
            "broken": {
                "frames": ["broken/missing.png"],
                "frame_duration_ms": 150,
                "loop": True,
                "priority": 5,
            },
        },
    }
    manifest_path = char_dir / "character.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path


def test_controller_starts_in_idle_and_avoids_redundant_restart(tmp_path: Path) -> None:
    """Idle is the default state and requesting the already active state does not restart."""
    _ensure_qt_app()
    manifest = load_character_manifest(_build_character(tmp_path))
    controller = AnimationController(manifest)
    restarts: list[str] = []
    controller.player.state_restarted.connect(restarts.append)

    try:
        assert controller.start() is True
        assert controller.current_state == AnimationState.IDLE
        assert controller.player.current_frame_index == 0

        controller.player.advance_frame()
        assert controller.player.current_frame_index == 1

        # Re-requesting idle must keep frame 1 playing without restarting to 0.
        assert controller.request_state("idle") is True
        assert controller.player.current_frame_index == 1
        assert restarts == []
    finally:
        controller.shutdown()


def test_temporary_non_looping_animation_returns_to_idle(tmp_path: Path) -> None:
    """When a temporary non-looping state finishes, controller transitions back to idle."""
    _ensure_qt_app()
    manifest = load_character_manifest(_build_character(tmp_path))
    controller = AnimationController(manifest)
    states: list[str] = []
    controller.state_changed.connect(states.append)

    try:
        controller.start()
        assert controller.request_state(AnimationState.HAPPY) is True
        assert controller.current_state == "happy"

        controller.player.advance_frame()  # -> frame 1
        controller.player.advance_frame()  # -> finishes happy, triggers next_state=idle

        assert controller.current_state == "idle"
        assert states == ["idle", "happy", "idle"]
    finally:
        controller.shutdown()


def test_priority_and_interruption_rules(tmp_path: Path) -> None:
    """Uninterruptible high-priority states block lower-priority transitions until finished or forced."""
    _ensure_qt_app()
    manifest = load_character_manifest(_build_character(tmp_path))
    controller = AnimationController(manifest)

    try:
        controller.start()
        assert controller.request_state("excited") is True
        assert controller.current_state == "excited"

        # Lower-priority thinking cannot interrupt uninterruptible excited mid-playback.
        assert controller.request_state("thinking") is False
        assert controller.current_state == "excited"

        # Forced transition overrides interruption lock.
        assert controller.request_state("thinking", force=True) is True
        assert controller.current_state == "thinking"

        # Interruptible looping thinking returns cleanly to idle.
        assert controller.request_state("idle") is True
        assert controller.current_state == "idle"
    finally:
        controller.shutdown()


def test_unsupported_state_and_missing_frames_fallback_safely(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Unsupported or broken states log warnings and fall back cleanly without crashing."""
    _ensure_qt_app()
    manifest = load_character_manifest(_build_character(tmp_path))
    controller = AnimationController(manifest, asset_loader=CharacterAssetLoader())

    try:
        controller.start()
        with caplog.at_level(logging.WARNING):
            assert controller.request_state("nonexistent") is False
            assert controller.current_state == "idle"

            assert controller.request_state("thinking") is True
            # Transitioning to broken animation falls back to idle cleanly.
            assert controller.request_state("broken") is False
            assert controller.current_state == "idle"

        messages = "\n".join(rec.message for rec in caplog.records)
        assert "Unsupported animation state" in messages
        assert "Unable to play state 'broken'" in messages
    finally:
        controller.shutdown()


def test_controller_without_manifest_degrades_safely() -> None:
    """Controller handles None manifest without crashing and emits None frame."""
    _ensure_qt_app()
    controller = AnimationController(None)
    frames: list[object] = []
    controller.frame_ready.connect(frames.append)

    try:
        assert controller.start() is False
        assert controller.current_state == "idle"
        assert controller.available_states == ()
        assert controller.request_state("happy") is False
        assert frames == [None]
    finally:
        controller.shutdown()
