"""Phase 8.2 Multi-Character Personality Integration tests (40-combination matrix, custom packs, UI, isolation)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QRect
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.characters.registry import BUILTIN_ORDER
from desktop_buddy.config import (
    SettingsManager,
    create_backup_archive,
    migrate_settings_dict,
    restore_backup_archive,
    validate_settings_dict,
)
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import (
    DEFAULT_PERSONALITY_PROFILE,
    PERSONALITY_PROFILE_OPTIONS,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import (
    NODE_ENGINE_PROFILE_IDS,
    RELATIONSHIP_STATE_FILENAME,
    NodeBridgeConfig,
    NodePersonalityBridge,
    format_personality_preview_sample,
    resolve_personality_routing,
)
from desktop_buddy.ui.positioning import ScreenBounds


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="PRIMARY",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _seed_onboarding(app_dir: Path, character_id: str = "default_buddy", display_name: str = "Mochi") -> None:
    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": character_id,
            "character_display_name": display_name,
            "startup_greeting_enabled": False,
            "proactive_interactions_enabled": False,
        }
    )


def _install_custom_pack(
    app_dir: Path,
    char_id: str,
    display_name: str,
    *,
    manifest_extra: dict[str, object] | None = None,
) -> Path:
    pack_dir = app_dir / "characters" / char_id
    img = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(96, 165, 250, 255))
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.save(buf, "PNG")
    png_bytes = bytes(buf.data())
    buf.close()

    anims: dict[str, object] = {}
    for st in MANDATORY_CHARACTER_STATES:
        sdir = pack_dir / st
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "frame_001.png").write_bytes(png_bytes)
        anims[st] = {
            "frames": [f"{st}/frame_001.png"],
            "frame_duration_ms": 200,
            "loop": st not in {"happy", "excited"},
            "next_state": "idle" if st in {"happy", "excited"} else None,
        }
    manifest: dict[str, object] = {
        "schema_version": 1,
        "character_id": char_id,
        "display_name": display_name,
        "description": f"Custom pack for {display_name}.",
        "author": "Tester",
        "asset_version": "1.0.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": anims,
    }
    if manifest_extra:
        manifest.update(manifest_extra)
    (pack_dir / "character.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return pack_dir


def test_settings_personality_profile_validation_and_migration() -> None:
    """Missing, legacy, and invalid personality_profile values normalize safely to auto."""
    migrated, from_ver, _future = migrate_settings_dict({"schema_version": 1, "character_id": "byte"})
    assert from_ver == 1
    assert migrated["personality_profile"] == DEFAULT_PERSONALITY_PROFILE == "auto"
    assert migrated["character_id"] == "byte"

    normalized_dash = validate_settings_dict({"personality_profile": "Calm-Companion"})
    assert normalized_dash["personality_profile"] == "calm_companion"

    invalid_fallback = validate_settings_dict({"personality_profile": "not_a_real_profile"})
    assert invalid_fallback["personality_profile"] == "auto"


def test_all_40_character_personality_combinations_and_auto_matrix(tmp_path: Path) -> None:
    """Every built-in visual character (5) works with Auto AND all 8 TypeScript personalities (40 combos)."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _seed_onboarding(tmp_path, "default_buddy", "Mochi")

    ts_profiles = tuple(p for p in PERSONALITY_PROFILE_OPTIONS if p != "auto")
    assert len(BUILTIN_ORDER) == 5
    assert len(ts_profiles) == 8

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None
        assert ic.node_bridge is not None and ic.node_bridge.is_available

        node_pids: set[int] = set()

        # 1. Auto mode preserves existing defaults cleanly
        for char_id in BUILTIN_ORDER:
            assert ctx.set_personality_profile("auto", persist=True)["personality_profile"] == "auto"
            assert ctx.switch_character(char_id, persist=True)
            expected_source = "node_ts_engine" if char_id == "cutie_gadhi" else "python_offline_engine"
            reply = ic.send_user_chat_message(f"Hello during auto test for {char_id}!")
            assert reply.accepted
            assert reply.engine_source == expected_source
            assert ctx.animation_controller.manifest is not None
            assert ctx.animation_controller.manifest.character_id == char_id

        # 2. Full 5 x 8 = 40 matrix routes every pair cleanly to Node TypeScript with 1 child process
        seen_pid_sample_replies: dict[str, set[str]] = {pid: set() for pid in ts_profiles}
        for char_id in BUILTIN_ORDER:
            assert ctx.switch_character(char_id, persist=True)
            for pid in ts_profiles:
                updated = ctx.set_personality_profile(pid, persist=True)
                assert updated["personality_profile"] == pid
                assert updated["character_id"] == char_id
                assert ctx.animation_controller.manifest is not None
                assert ctx.animation_controller.manifest.character_id == char_id
                assert ic.active_ts_profile_id == pid
                assert ic.active_conversation_engine == "node_ts_engine"

                reply = ic.send_user_chat_message(f"Good morning! Working on {char_id} {pid} project notes today.")
                assert reply.accepted
                assert reply.engine_source == "node_ts_engine"
                assert reply.bubble_text.strip()
                seen_pid_sample_replies[pid].add(reply.bubble_text)
                if ic.node_bridge._proc is not None and ic.node_bridge.is_running:
                    node_pids.add(ic.node_bridge._proc.pid)

        assert len(node_pids) == 1
        state_snap = ic.node_bridge.request("get_state", {})
        assert state_snap["activeProfileId"] == ts_profiles[-1]

        # Switching character must never overwrite explicit personality setting
        ctx.set_personality_profile("tsundere", persist=True)
        assert ctx.switch_character("byte", persist=True)
        assert ctx.settings["character_id"] == "byte"
        assert ctx.settings["personality_profile"] == "tsundere"
        assert ic.active_ts_profile_id == "tsundere"
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()

    # Check relationship file uses v2 per-character keys independently without raw message text
    rel_data = json.loads((tmp_path / RELATIONSHIP_STATE_FILENAME).read_text(encoding="utf-8"))
    assert rel_data["schemaVersion"] == 2
    for cid in BUILTIN_ORDER:
        assert cid in rel_data["characters"]
    assert not (set(ts_profiles) - {"cutie_gadhi"}) & set(rel_data["characters"].keys())
    assert "Working on byte tsundere project notes" not in json.dumps(rel_data)


def test_custom_character_manifest_personality_routing_and_override(tmp_path: Path) -> None:
    """Custom packs resolve valid personality_profile_id, safely ignore invalid IDs, and honor user overrides."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _seed_onboarding(tmp_path, "default_buddy", "Mochi")
    _install_custom_pack(
        tmp_path,
        "custom_fox",
        "Kitsune",
        manifest_extra={"personality_profile_id": "tsundere"},
    )
    _install_custom_pack(
        tmp_path,
        "custom_owl",
        "Owlet",
        manifest_extra={"personality_profile_id": "invalid_unknown_persona"},
    )

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None

        # Auto + valid custom manifest preference -> Node TS tsundere while visual stays custom_fox
        assert ctx.switch_character("custom_fox", persist=True)
        assert ctx.animation_controller.manifest is not None
        assert ctx.animation_controller.manifest.character_id == "custom_fox"
        assert ic.active_ts_profile_id == "tsundere"
        reply = ic.send_user_chat_message("Good morning Kitsune! Writing Python code today.")
        assert reply.engine_source == "node_ts_engine"

        # Explicit user selection overrides manifest preference
        ctx.set_personality_profile("calm_companion", persist=True)
        assert ic.active_ts_profile_id == "calm_companion"
        r2 = ic.send_user_chat_message("What project or mood am I in?")
        assert r2.engine_source == "node_ts_engine"
        assert ctx.animation_controller.manifest.character_id == "custom_fox"

        # Back to auto + invalid custom manifest preference -> safe Python generic fallback without crash
        ctx.set_personality_profile("auto", persist=True)
        assert ctx.switch_character("custom_owl", persist=True)
        assert ic.active_ts_profile_id is None
        assert ic.active_conversation_engine == "python_offline_engine"
        r_owl = ic.send_user_chat_message("Hello Owlet!")
        assert r_owl.accepted and r_owl.engine_source == "python_offline_engine"
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()

    # Pure unit resolution verify
    invalid_route = resolve_personality_routing("custom_owl", configured_personality_profile="not_valid")
    assert invalid_route.configured_setting == "auto"
    assert invalid_route.resolved_ts_profile_id is None


def test_ui_selector_side_effect_free_preview_restart_fallback_and_backup(tmp_path: Path) -> None:
    """Settings UI switches personality without changing visual character, previews cleanly, and survives restart & backup."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _seed_onboarding(tmp_path, "byte", "Byte")

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None
        assert ctx.settings_window is not None
        sw = ctx.settings_window

        sw.sync_from_settings(ctx.settings)
        rel_path = tmp_path / RELATIONSHIP_STATE_FILENAME
        assert not rel_path.exists()

        # Preview helper and UI selection have zero conversation/relationship/history side effects
        sample_tsun = format_personality_preview_sample("tsundere", character_id="byte", user_name="Rishi")
        assert "Rishi" in sample_tsun
        idx = sw.personality_profile_combo.findData("tsundere")
        assert idx > 0
        sw.personality_profile_combo.setCurrentIndex(idx)
        assert "Tsun" in sw.personality_summary_label.text()
        assert "Sample preview:" in sw.personality_sample_label.text()
        assert not rel_path.exists()
        assert len(ic.history_store.load()) == 0  # type: ignore[union-attr]
        assert ctx.settings["character_id"] == "byte"
        assert ctx.settings["personality_profile"] == "tsundere"
        assert ic.active_ts_profile_id == "tsundere"

        # Real turn writes Byte + Tsundere interaction into TS engine & relationship state
        r = ic.send_user_chat_message("Hey Byte! Testing green tea timer scripts today.")
        assert r.engine_source == "node_ts_engine"

        # Missing-Node fallback keeps visual buddy working cleanly and preserves tsundere setting
        orig_bridge = ic._node_bridge
        broken_bridge = NodePersonalityBridge(
            NodeBridgeConfig(node_executable="nonexistent_node_xyz", entrypoint=tmp_path / "missing.js")
        )
        ic._node_bridge = broken_bridge
        assert ic.active_conversation_engine == "python_offline_fallback"
        r_fb = ic.send_user_chat_message("Still chatting safely!")
        assert r_fb.accepted and r_fb.engine_source == "python_offline_fallback"
        assert ctx.settings["personality_profile"] == "tsundere"
        ic._node_bridge = orig_bridge
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()

    # Backup before switching away, verify clean restart + backup restore preserves both character & personality
    backup_zip = tmp_path / "p82_backup.zip"
    create_backup_archive(backup_zip, app_data_dir=tmp_path)

    ctx2 = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_primary_screens)
    try:
        assert ctx2.animation_controller.manifest is not None
        assert ctx2.animation_controller.manifest.character_id == "byte"
        assert ctx2.settings["personality_profile"] == "tsundere"
        assert ctx2.interaction_controller is not None
        assert ctx2.interaction_controller.active_ts_profile_id == "tsundere"
        assert set(NODE_ENGINE_PROFILE_IDS) == {p for p in PERSONALITY_PROFILE_OPTIONS if p != "auto"}
    finally:
        ctx2.exit_application()
        ctx2.main_window.close()
        shutdown_logging()
        QApplication.processEvents()

    restore_dir = tmp_path / "restored"
    restore_backup_archive(backup_zip, app_data_dir=restore_dir)
    restored_settings = SettingsManager(app_data_dir=restore_dir).load()
    assert restored_settings["character_id"] == "byte"
    assert restored_settings["personality_profile"] == "tsundere"
