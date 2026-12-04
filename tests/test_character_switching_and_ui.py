"""Integration & UI tests for Character Library, runtime switching, onboarding, and recovery."""

from __future__ import annotations

import json
import zipfile
from io import BytesIO
from pathlib import Path

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QRect, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.logging.logger import shutdown_logging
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
    data: dict[str, object] = {
        "onboarding_completed": True,
        "user_name": "Jordan",
        "character_id": DEFAULT_CHARACTER_ID,
        "character_display_name": "Mochi",
        "interaction_preference": "balanced",
        **overrides,
    }
    SettingsManager(app_data_dir=tmp_path).update(data)


def _make_custom_pack_zip(zip_path: Path, character_id: str = "sprout", display_name: str = "Sprout") -> None:
    img = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    for x in range(32, 96):
        for y in range(32, 96):
            img.setPixelColor(x, y, QColor(74, 222, 128, 255))
    qbuf = QBuffer()
    qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.save(qbuf, "PNG")
    png_data = bytes(qbuf.data())
    qbuf.close()
    _ = BytesIO

    anims = {}
    for st in MANDATORY_CHARACTER_STATES:
        anims[st] = {
            "frames": [f"{st}/frame_001.png"],
            "frame_duration_ms": 200,
            "loop": st not in {"happy", "excited"},
            "priority": 20 if st in {"happy", "excited"} else 0,
            "interruptible": st != "excited",
            "next_state": "idle" if st in {"happy", "excited"} else None,
        }

    manifest = {
        "schema_version": 1,
        "character_id": character_id,
        "display_name": display_name,
        "description": "Custom little green sprout buddy.",
        "author": "Gardener",
        "asset_version": "1.0.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": anims,
        "personality": {
            "traits": ["leafy", "gentle"],
            "tone_summary": "Fresh garden calm.",
            "responses": {"pet": ["Leaf wiggle! Thanks, {user_or_friend}!"]},
        },
    }
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{character_id}/buddy.json", json.dumps(manifest))
        for st in MANDATORY_CHARACTER_STATES:
            zf.writestr(f"{character_id}/{st}/frame_001.png", png_data)


def test_runtime_switching_across_all_four_buddies_visible_hidden_and_relaunch(tmp_path: Path) -> None:
    """Runtime switching across Mochi->Byte->Bubbles->Boo->Mochi works cleanly and persists."""
    _setup_onboarded_user(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        assert context.task_manager is not None
        kept_task = context.task_manager.add_task("Keep me during character swap")

        # Trigger mid-animation & speech bubble, then switch Mochi -> Byte cleanly
        assert context.set_animation_state("excited", force=True) is True
        context.trigger_user_interaction("pet", force=True)
        assert context.speech_bubble is not None and context.speech_bubble.isVisible()

        assert context.switch_character("byte") is True
        assert context.animation_controller.manifest.character_id == "byte"
        assert context.current_animation_state() == "idle"
        assert not context.speech_bubble.isVisible()
        assert context.buddy_window.buddy_display_name == "Byte"
        assert context.buddy_window.toolTip() == "Byte"
        assert context.buddy_window.accessibleName() == "Byte"
        assert context.buddy_window.surface.has_character_frame() is True
        assert context.interaction_controller.profile.character_id == "byte"
        assert context.interaction_menu.choice_buttons["good_news"].text() == "Shipped a win!"
        assert context.animation_controller.asset_loader.cached_states("default_buddy") == ()

        # Switch Byte -> Bubbles -> Boo
        assert context.switch_character("bubbles") is True
        assert context.animation_controller.manifest.character_id == "bubbles"
        assert context.buddy_window.buddy_display_name == "Bubbles"
        assert context.switch_character("boo") is True
        assert context.animation_controller.manifest.character_id == "boo"
        assert context.buddy_window.buddy_display_name == "Boo"

        # Switching while BuddyWindow is hidden must NOT start idle timer prematurely
        context.hide_buddy()
        assert context.switch_character("default_buddy") is True
        assert context.animation_controller.manifest.character_id == "default_buddy"
        assert context.animation_controller.player.timer_active is False
        assert context.animation_controller.player.is_paused is True

        # Switch to byte before restart & check preserved task + user name
        context.show_buddy()
        assert context.switch_character("byte") is True
        assert context.task_manager.get_task(kept_task.task_id) is not None
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()

    # Restart -> Byte persists automatically with saved tasks & settings intact
    context2 = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        assert context2.animation_controller.manifest is not None
        assert context2.animation_controller.manifest.character_id == "byte"
        assert context2.interaction_controller.profile.character_id == "byte"
        assert context2.buddy_window.buddy_display_name == "Byte"
        assert context2.task_manager.get_task(kept_task.task_id) is not None
    finally:
        context2.close_buddy()
        context2.main_window.close()
        shutdown_logging()


def test_switching_preserves_custom_display_name_and_missing_custom_recovers_to_mochi(
    tmp_path: Path,
) -> None:
    """User nicknames survive switching and deleted custom characters fall back safely to Mochi."""
    _setup_onboarded_user(tmp_path, character_display_name="Pebble")
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        assert context.switch_character("byte") is True
        assert context.buddy_window.buddy_display_name == "Pebble"
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()

    # Simulate deleted custom character ID saved in settings.json
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "character_id": "deleted_custom_pack",
            "user_name": "Jordan",
            "utility_dnd_enabled": True,
        }
    )
    recovered = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        assert recovered.animation_controller.manifest is not None
        assert recovered.animation_controller.manifest.character_id == DEFAULT_CHARACTER_ID
        assert recovered.settings["user_name"] == "Jordan"
        assert recovered.settings["utility_dnd_enabled"] is True
        assert recovered.utility_settings is not None and recovered.utility_settings.dnd_enabled is True
    finally:
        recovered.close_buddy()
        recovered.main_window.close()
        shutdown_logging()


def test_character_library_preview_import_removal_escape_and_utility_coexistence(tmp_path: Path) -> None:
    """Character Library previews without mutating buddy, imports ZIPs cleanly, rejects invalid packs, and removes cleanly."""
    _setup_onboarded_user(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        QApplication.processEvents()
        menu = context.interaction_menu
        library = context.character_library
        assert menu is not None and library is not None

        # Open library cleanly via BuddyInteractionMenu button
        context.open_interaction_menu()
        menu._utility_buttons["characters"].click()
        QApplication.processEvents()

        assert not menu.isVisible()
        assert library.isVisible()
        assert _primary_screens()[0].available_geometry.contains(library.geometry())

        # Previewing Byte updates preview pane ONLY — active desktop buddy stays Mochi!
        library.preview_character("byte")
        QApplication.processEvents()
        assert library.selected_preview_id == "byte"
        assert library.preview_surface.has_character_frame() is True
        assert context.animation_controller.manifest.character_id == DEFAULT_CHARACTER_ID
        assert library.remove_btn.isEnabled() is False

        # Clicking Use Character switches desktop buddy cleanly
        library.use_btn.click()
        QApplication.processEvents()
        assert context.animation_controller.manifest.character_id == "byte"
        assert library.use_btn.isEnabled() is False

        # Corrupt ZIP import displays understandable feedback without tracebacks
        bad_zip = tmp_path / "broken.zip"
        bad_zip.write_bytes(b"bad-zip-data")
        assert library.import_zip_path(bad_zip) is None
        assert library.feedback_label.isVisible() is True
        assert "Traceback" not in library.feedback_label.text()

        # Valid ZIP import installs into tmp_path/characters and previews immediately
        good_zip = tmp_path / "sprout.zip"
        _make_custom_pack_zip(good_zip, character_id="sprout", display_name="Sprout")
        summary = library.import_zip_path(good_zip)
        assert summary is not None
        assert summary.character_id == "sprout"
        assert library.selected_preview_id == "sprout"
        assert library.remove_btn.isEnabled() is True

        # Activate Sprout -> cannot remove active custom character -> switch to Mochi -> remove succeeds
        library.use_btn.click()
        assert context.animation_controller.manifest.character_id == "sprout"
        assert library.remove_btn.isEnabled() is False

        library.preview_character("default_buddy")
        library.use_btn.click()
        assert context.animation_controller.manifest.character_id == "default_buddy"

        library.preview_character("sprout")
        assert library.remove_selected_custom_character() is True
        assert not (tmp_path / "characters" / "sprout").exists()

        # Utility panel still opens cleanly & stops library cleanly
        context.open_utility_panel("timer")
        QApplication.processEvents()
        assert context.utility_panel.isVisible() is True
        assert not library.isVisible()
        assert library.preview_player.timer_active is False

        # Reopen and test Escape stops preview timer
        context.open_character_library()
        assert library.isVisible()
        esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(library, esc)
        assert not library.isVisible()
        assert library.preview_player.timer_active is False
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()


def test_onboarding_uses_dynamic_registry_collection_and_selects_new_character(tmp_path: Path) -> None:
    """First-launch onboarding discovers all 5 built-ins dynamically and launches picked buddy cleanly."""
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    onboarding = context.create_onboarding_window(enable_transitions=False)
    try:
        options = [opt.character_id for opt in onboarding.controller.available_characters()]
        assert options == ["default_buddy", "byte", "bubbles", "boo", "cutie_gadhi"]

        onboarding.show()
        onboarding.handle_next()  # Welcome -> UserName
        onboarding.user_name_screen.name_input.setText("Taylor")
        onboarding.handle_next()  # UserName -> ChooseBuddy

        # Pick Bubbles on Screen 3
        onboarding.choose_buddy_screen._option_buttons["bubbles"].click()
        assert onboarding.choose_buddy_screen.selected_id() == "bubbles"
        assert context.animation_controller.manifest.character_id == "bubbles"
        assert onboarding.name_buddy_screen.value() == "Bubbles"

        onboarding.handle_next()  # ChooseBuddy -> NameBuddy
        onboarding.handle_next()  # NameBuddy -> Preferences (keep 'Bubbles')
        onboarding.handle_next()  # Preferences -> MeetBuddy
        onboarding.handle_next()  # Finish

        assert context.buddy_window.isVisible() is True
        assert context.animation_controller.manifest.character_id == "bubbles"
        assert context.buddy_window.buddy_display_name == "Bubbles"
        assert context.interaction_controller.profile.character_id == "bubbles"
        saved = SettingsManager(app_data_dir=tmp_path).load()
        assert saved["character_id"] == "bubbles"
        assert saved["character_display_name"] == "Bubbles"
    finally:
        if onboarding.isVisible():
            onboarding.close()
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()
