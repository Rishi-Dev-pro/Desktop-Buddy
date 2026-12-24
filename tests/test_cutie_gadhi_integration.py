"""End-to-end integration tests for cutie gadhi: personality, onboarding, switching, & backup."""

from __future__ import annotations

import logging
import random
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from desktop_buddy.config.backup import create_backup_archive, restore_backup_archive
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import (
    InteractionCategory,
    InteractionContextManager,
    InteractionController,
    InteractionEvent,
    InteractionSource,
    resolve_emotion_and_state,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import (
    CUTIE_GADHI_PERSONALITY_PROFILE,
    ResponseSelector,
    load_personality_profile,
)
from desktop_buddy.ui.positioning import ScreenBounds


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _setup_onboarded_user(tmp_path: Path, **overrides: object) -> None:
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Alex",
            "character_id": "default_buddy",
            "character_display_name": "Mochi",
            "interaction_preference": "balanced",
            **overrides,
        }
    )


def test_cutie_gadhi_personality_empathy_and_dnd_compliance() -> None:
    """cutie gadhi speaks in her gentle octopus voice, maps sad/hug cleanly, and obeys DND."""
    profile = load_personality_profile("cutie_gadhi")
    assert profile is CUTIE_GADHI_PERSONALITY_PROFILE
    assert profile.default_display_name == "cutie gadhi"
    assert 0.7 <= profile.proactive_frequency_multiplier <= 1.0
    assert len(profile.conversation_choices) == 4

    selector = ResponseSelector(rng=random.Random(17))
    replies = {
        selector.select_response(profile, cat, user_name="Alex", buddy_display_name="cutie gadhi")
        for cat in (
            "greeting",
            "pet",
            "hug",
            "positive_share",
            "negative_share",
            "utility_timer_done",
            "utility_focus_done",
            "utility_task_complete",
        )
    }
    assert len(replies) == 8

    # Verify emotional state mapping triggers genuine sprite states (hugging, sad, excited, listening, talking)
    from desktop_buddy.characters.registry import CharacterRegistry

    manifest = CharacterRegistry().load_manifest("cutie_gadhi")
    assert manifest is not None
    assert resolve_emotion_and_state(InteractionCategory.HUG, manifest.supported_states)[0] == "hugging"
    assert resolve_emotion_and_state(InteractionCategory.NEGATIVE_SHARE, manifest.supported_states)[0] == "sad"
    assert resolve_emotion_and_state(InteractionCategory.POSITIVE_SHARE, manifest.supported_states)[0] == "excited"
    assert resolve_emotion_and_state(InteractionCategory.CONVERSATION_START, manifest.supported_states)[0] == "listening"
    assert resolve_emotion_and_state(InteractionCategory.CONVERSATION_REPLY, manifest.supported_states)[0] == "talking"

    ctx = InteractionContextManager(user_name="Alex", buddy_display_name="cutie gadhi", interaction_preference="quiet")
    ctx.set_utility_notification_policy(dnd_enabled=True)
    from desktop_buddy.animation.animation_controller import AnimationController

    anim = AnimationController(manifest)
    anim.start()
    ctrl = InteractionController(anim, personality_profile=profile, context_manager=ctx, enable_proactive_timer=True)
    try:
        ctrl.start()
        assert ctrl._proactive_timer.interval() >= ctx.policy.proactive_startup_delay_ms
        dnd_res = ctrl.handle_event(
            InteractionEvent(category=InteractionCategory.BUDDY_INITIATED, source=InteractionSource.BUDDY)
        )
        assert dnd_res.accepted is False
        assert dnd_res.rejection_reason == "dnd"

        ctx.set_utility_notification_policy(dnd_enabled=False)
        sad_res = ctrl.handle_event(
            InteractionEvent(category=InteractionCategory.NEGATIVE_SHARE, source=InteractionSource.USER)
        )
        assert sad_res.accepted is True
        assert sad_res.animation_state == "sad"
        assert anim.current_state == "sad"
    finally:
        ctrl.shutdown()


def test_onboarding_selects_cutie_gadhi_with_exact_display_name(tmp_path: Path) -> None:
    """Built-in registry onboarding lists cutie gadhi with thumbnail and launches her cleanly."""
    from desktop_buddy.characters.registry import CharacterRegistry

    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    onboarding = context.create_onboarding_window(
        enable_transitions=False,
        character_registry=CharacterRegistry(app_data_dir=tmp_path, include_expansion=False),
    )
    try:
        onboarding.show()
        onboarding.handle_next()  # Welcome -> UserName
        onboarding.user_name_screen.name_input.setText("Riya")
        onboarding.handle_next()  # UserName -> ChooseBuddy

        btn = onboarding.choose_buddy_screen._option_buttons["cutie_gadhi"]
        thumb_pm = onboarding.choose_buddy_screen._thumbnail_labels["cutie_gadhi"].pixmap()
        assert thumb_pm is not None and not thumb_pm.isNull()
        btn.click()

        assert onboarding.choose_buddy_screen.selected_id() == "cutie_gadhi"
        assert onboarding.name_buddy_screen.value() == "cutie gadhi"
        assert context.animation_controller.manifest.character_id == "cutie_gadhi"

        onboarding.handle_next()  # ChooseBuddy -> NameBuddy
        onboarding.handle_next()  # NameBuddy -> Preferences
        onboarding.handle_next()  # Preferences -> MeetBuddy
        onboarding.handle_next()  # Finish

        assert context.buddy_window.isVisible() is True
        assert context.buddy_window.buddy_display_name == "cutie gadhi"
        assert context.interaction_controller.profile.character_id == "cutie_gadhi"
        saved = SettingsManager(app_data_dir=tmp_path).load()
        assert saved["character_id"] == "cutie_gadhi"
        assert saved["character_display_name"] == "cutie gadhi"
    finally:
        if onboarding.isVisible():
            onboarding.close()
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()


def test_character_library_switch_to_cutie_gadhi_preserves_tasks_settings_and_backup(
    tmp_path: Path,
    caplog,
) -> None:
    """Switching Mochi <-> cutie gadhi <-> Byte preserves tasks, settings, logs privacy, and backups."""
    _setup_onboarded_user(tmp_path)
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        context.show_buddy(persist=False)
        assert context.task_manager is not None
        task = context.task_manager.add_task("Drink tea quietly")
        assert context.utility_timer is not None
        context.utility_timer.start(120, label="Tea")

        context.open_character_library()
        library = context.character_library
        assert library is not None
        library.preview_character("cutie_gadhi")
        assert library.detail_name_label.text() == "cutie gadhi"
        assert library.preview_player.is_playing is True

        # Switch live buddy to cutie gadhi via Use button
        library.use_btn.click()
        library.hide()
        assert context.animation_controller.manifest.character_id == "cutie_gadhi"
        assert context.buddy_window.buddy_display_name == "cutie gadhi"
        assert context.interaction_controller.profile.character_id == "cutie_gadhi"

        # Active timer and tasks remain completely intact across character switches
        assert context.utility_timer.state.value == "running"
        assert [t.title for t in context.task_manager.all_tasks()] == ["Drink tea quietly"]
        assert task.task_id

        # Trigger hug, typing, sleep protection, and sleeping cleanly without logging task text
        with caplog.at_level(logging.INFO, logger="desktop_buddy"):
            res_hug = context.interaction_controller.hug()
            assert res_hug.accepted is True
            assert context.animation_controller.current_state == "hugging"

            assert context.animation_controller.request_state("typing", force=True) is True
            assert context.animation_controller.current_state == "typing"

            # Active speech bubble protects against premature auto-sleep
            busy_sleep = context.interaction_controller.handle_activity_sleep()
            assert busy_sleep.accepted is False
            assert busy_sleep.rejection_reason == "user_busy"

            # Once bubble clears and buddy returns idle, extended inactivity sleeps smoothly
            if context.speech_bubble is not None and context.speech_bubble.isVisible():
                context.speech_bubble.hide_bubble(animated=False)
            context.interaction_controller.context.clear_active_bubble()
            assert context.animation_controller.request_state("idle", force=True) is True
            res_sleep = context.interaction_controller.handle_activity_sleep()
            assert res_sleep.accepted is True
            assert context.animation_controller.current_state == "sleeping"
            QApplication.processEvents()

        log_blob = "\n".join(caplog.messages)
        assert "Drink tea quietly" not in log_blob

        # Switch to Byte and back to cutie gadhi cleanly
        assert context.switch_character("byte") is True
        assert context.animation_controller.manifest.character_id == "byte"
        assert context.switch_character("cutie_gadhi") is True
        assert context.buddy_window.buddy_display_name == "cutie gadhi"

        # Verify backup archive & restore round-trip keeps active cutie_gadhi cleanly
        backup_zip = tmp_path / "cutie_backup.zip"
        create_backup_archive(backup_zip, app_data_dir=tmp_path)
        restore_target = tmp_path / "restored"
        result = restore_backup_archive(backup_zip, app_data_dir=restore_target)
        assert result.restored_files_count >= 1
        restored_settings = SettingsManager(app_data_dir=restore_target).load()
        assert restored_settings["character_id"] == "cutie_gadhi"
        assert restored_settings["character_display_name"] == "cutie gadhi"
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()
