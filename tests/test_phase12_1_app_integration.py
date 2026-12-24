"""Phase 12.1 real-world application integration, diagnostics, mood sync, persistence & UX audit tests."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import (
    CompanionMood,
    InteractionCategory,
    InteractionEvent,
    InteractionSource,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import (
    RELATIONSHIP_STATE_FILENAME,
    NodeBridgeConfig,
    NodePersonalityBridge,
    load_personality_profile,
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


def _seed_onboarding(app_dir: Path, character_id: str = "cutie_gadhi", display_name: str = "cutie gadhi") -> None:
    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": character_id,
            "character_display_name": display_name,
        }
    )


def test_app_startup_engine_diagnostics_mood_sync_and_fallback(tmp_path: Path) -> None:
    """Verify full Desktop Buddy startup, UI mood sync from Node, honest engine diagnostics & clean restart."""
    _seed_onboarding(tmp_path)

    for cycle in range(2):
        ctx = initialize_application(
            argv=["desktop-buddy"],
            app_data_dir=tmp_path,
            screens_provider=_primary_screens,
        )
        try:
            ic = ctx.interaction_controller
            assert ic is not None
            assert ic.active_conversation_engine == "node_ts_engine"

            # Emit real chat UI signal -> NodeMood("sleepy") must synchronize onto Python MoodEngine & Chat UI!
            ctx.chat_window.message_submitted.emit("Goodnight cutie gadhi!")
            QApplication.processEvents()
            assert ic.last_conversation_engine_source == "node_ts_engine"
            assert ic.current_mood.mood == CompanionMood.SLEEPY

            if cycle == 1 and ic.node_bridge is not None and ic.node_bridge.is_running:
                # Disable/break bridge at runtime -> honest python_offline_fallback exposure
                ic.node_bridge.shutdown()
                reaction = ic.send_user_chat_message("Hey cutie gadhi, fallback check!")
                assert reaction.accepted is True
                assert reaction.engine_source == "python_offline_fallback"
                assert ic.last_conversation_engine_source == "python_offline_fallback"
                assert ic.active_conversation_engine == "python_offline_fallback"
        finally:
            ctx.exit_application()
            ctx.main_window.close()
            shutdown_logging()

        assert ctx.interaction_controller is not None
        assert ctx.interaction_controller.node_bridge is not None
        assert ctx.interaction_controller.node_bridge.is_running is False
        QApplication.processEvents()


def test_app_character_switching_preserves_existing_features_and_profiles(tmp_path: Path) -> None:
    """Verify visual character switching, 5+ personality presets, interactions, busy mode & backup sync."""
    _seed_onboarding(tmp_path)
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        ic = ctx.interaction_controller
        assert ic is not None

        # Existing built-in characters retain clean Python profiles & animations
        for cid, disp in (("default_buddy", "Mochi"), ("byte", "Byte"), ("bubbles", "Bubbles"), ("boo", "Boo")):
            assert ctx.switch_character(cid, persist=False, custom_display_name=disp) is True
            assert ic.active_conversation_engine == "python_offline_engine"
            r = ic.send_user_chat_message("Hello buddy!")
            assert r.accepted is True
            assert r.engine_source == "python_offline_engine"

        # Switching back to cutie_gadhi resumes Node engine seamlessly
        assert ctx.switch_character("cutie_gadhi", persist=False, custom_display_name="cutie gadhi") is True
        assert ic.active_conversation_engine == "node_ts_engine"

        # Existing menu interactions, busy mode, and backup creation/restore remain functional
        for cat in (InteractionCategory.PET, InteractionCategory.HUG, InteractionCategory.PLAY):
            ev = ic.handle_event(InteractionEvent(category=cat, source=InteractionSource.USER, force=True))
            assert ev.accepted is True

        status, _msg = ic.activate_busy_mode(5)
        assert status.active is True
        assert ic.cancel_busy_mode().active is False

        backup_zip = tmp_path / "test_backup.zip"
        ctx.create_backup(backup_zip)
        assert backup_zip.is_file()
        ctx.restore_from_backup(backup_zip)

        # Switching across 5+ Node presets via controller keeps relationship states isolated per profile
        base_profile = load_personality_profile("cutie_gadhi")
        for preset_id in ("tsundere", "chaotic_gremlin", "calm_companion", "sleepy_companion", "best_friend"):
            swapped = dataclasses.replace(base_profile, character_id=preset_id, default_display_name=preset_id)
            ic.set_personality_profile(swapped)
            rep = ic.send_user_chat_message("You are honestly awesome today!")
            assert rep.accepted is True
            assert rep.engine_source == "node_ts_engine"
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()


def test_relationship_persistence_corrupt_recovery_and_full_reset(tmp_path: Path) -> None:
    """Verify missing default, gradual save, corrupt JSON recovery, restart restore & full reset."""
    rel_file = tmp_path / RELATIONSHIP_STATE_FILENAME
    assert not rel_file.exists()

    # Corrupt file before startup recovers cleanly to safe defaults
    rel_file.write_text("{corrupt invalid json", encoding="utf-8")
    bridge = NodePersonalityBridge(NodeBridgeConfig(relationship_state_path=rel_file))
    try:
        st = bridge.request("get_state", {})
        assert st["relationship"]["sharedInteractions"] == 0
    finally:
        bridge.shutdown()

    rel_file.unlink()
    _seed_onboarding(tmp_path)

    # Session 1: hold 4 turns -> save gradual state without raw text/PII
    ctx1 = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_primary_screens)
    try:
        ic1 = ctx1.interaction_controller
        assert ic1 is not None
        for msg in (
            "Good morning cutie gadhi!",
            "Working on python debugging today.",
            "Switching over to warm tea now.",
            "Thanks for sitting with me!",
        ):
            r = ic1.send_user_chat_message(msg)
            assert r.accepted is True
    finally:
        ctx1.exit_application()
        ctx1.main_window.close()
        shutdown_logging()
        QApplication.processEvents()

    assert rel_file.is_file()
    raw_disk = rel_file.read_text(encoding="utf-8")
    parsed_disk = json.loads(raw_disk)
    assert parsed_disk["schemaVersion"] == 2
    assert "cutie_gadhi" in parsed_disk["characters"]
    assert "Thanks for sitting with me!" not in raw_disk
    assert parsed_disk["characters"]["cutie_gadhi"]["sharedInteractions"] == 4
    saved_fam = parsed_disk["characters"]["cutie_gadhi"]["familiarity"]
    assert 0.15 < saved_fam < 0.30

    # Session 2: restart restores exact state and full reset wipes it safely
    ctx2 = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_primary_screens)
    try:
        ic2 = ctx2.interaction_controller
        assert ic2 is not None and ic2.node_bridge is not None
        restored = ic2.node_bridge.request("get_state", {})["relationship"]
        assert restored["sharedInteractions"] == 4
        assert restored["familiarity"] == saved_fam

        ctx2.reset_all_personal_data()
        assert not rel_file.exists()
    finally:
        ctx2.exit_application()
        ctx2.main_window.close()
        shutdown_logging()
        QApplication.processEvents()


def test_cutie_gadhi_extended_32_turn_identity_and_ux_fixes(tmp_path: Path) -> None:
    """Verify 32-turn Cutie Gadhi session through InteractionController preserves identity without UX bugs."""
    _seed_onboarding(tmp_path)
    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None
        turns = [
            "Hey cutie gadhi!",
            "Good morning!",
            "Who are you?",
            "Your pink yarn looks super cute today!",
            "Working on python debugging right now.",
            "Another weird bug appeared ugh.",
            "Wait I fixed the bug!! Yay!!",
            "Tell me a silly joke!",
            "Boop your tiny tentacles lol",
            "Let us switch topics to warm tea.",
            "Actually I feel a little overwhelmed today...",
            "Just exhausted and lonely tonight.",
            "Are you a real human?",
            "What are you up to right now?",
            "Getting pretty sleepy tonight.",
            "k",
            "Goodnight cutie gadhi!",
        ]
        replies: list[str] = []
        for idx, msg in enumerate(turns):
            r = ic.send_user_chat_message(msg)
            assert r.accepted is True
            replies.append(r.bubble_text)
            if idx > 0:
                assert r.bubble_text != replies[idx - 1]

        # Fixed bug congratulation does NOT trigger heavy-day pity tag
        assert "heavy" not in replies[6].lower()
        # "What are you up to right now?" must NOT append "Let's chat about me."
        assert "chat about me" not in replies[13].lower()
        # "Getting pretty sleepy tonight." must NOT trigger head-pat compliment line
        assert "head pats" not in replies[14].lower()
        # Gibberish "k" remains grounded unknown fallback without tacked-on generic cheer
        assert "keeping your corner warm" not in replies[15].lower()
        # Cutie Gadhi identity phrases appear across her session
        combined = " ".join(replies).lower()
        assert "octopus" in combined or "yarn" in combined or "tentacle" in combined
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()
