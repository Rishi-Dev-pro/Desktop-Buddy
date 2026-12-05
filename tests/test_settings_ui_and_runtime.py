"""Integration & UI tests for Companion Settings, Privacy Control Center, and live runtime sync."""

from __future__ import annotations

import zipfile
from pathlib import Path

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QRect, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import BUDDY_DEFAULT_WIDTH, DEFAULT_CHARACTER_ID
from desktop_buddy.interaction import InteractionCategory, InteractionEvent, InteractionSource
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
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Jordan",
            "character_id": DEFAULT_CHARACTER_ID,
            "character_display_name": "Mochi",
            "interaction_preference": "balanced",
            **overrides,
        }
    )


def _make_custom_pack_zip(zip_path: Path, character_id: str = "sprout", display_name: str = "Sprout") -> None:
    import json

    img = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(74, 222, 128, 255))
    qbuf = QBuffer()
    qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.save(qbuf, "PNG")
    png_data = bytes(qbuf.data())
    qbuf.close()

    anims = {
        st: {
            "frames": [f"{st}/frame_001.png"],
            "frame_duration_ms": 200,
            "loop": st not in {"happy", "excited"},
            "next_state": "idle" if st in {"happy", "excited"} else None,
        }
        for st in MANDATORY_CHARACTER_STATES
    }
    manifest = {
        "schema_version": 1,
        "character_id": character_id,
        "display_name": display_name,
        "description": "Custom green sprout pack.",
        "author": "Gardener",
        "asset_version": "1.0.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": anims,
    }
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{character_id}/character.json", json.dumps(manifest))
        for st in MANDATORY_CHARACTER_STATES:
            zf.writestr(f"{character_id}/{st}/frame_001.png", png_data)


def test_settings_window_opens_renders_all_tabs_and_persists_runtime_appearance(tmp_path: Path) -> None:
    """Menu opens BuddySettingsWindow cleanly, renders every section, and persists appearance changes."""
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
        sw = context.settings_window
        assert menu is not None and sw is not None

        context.open_interaction_menu()
        menu._utility_buttons["settings"].click()
        QApplication.processEvents()
        assert sw.isVisible()

        for tab in ("general", "appearance", "interaction", "activity", "notifications", "privacy", "about"):
            sw.select_tab(tab)
            QApplication.processEvents()
            assert sw.pages_stack.currentIndex() >= 0

        # General identity update + invalid rejection
        sw.select_tab("general")
        sw.buddy_name_edit.setText("   ")
        sw._apply_general_names()
        assert sw.general_name_error.isVisible() is True
        assert context.buddy_window.buddy_display_name == "Mochi"

        sw.user_name_edit.setText("Alex")
        sw.buddy_name_edit.setText("Mocha")
        sw._apply_general_names()
        assert sw.general_name_error.isVisible() is False
        assert context.buddy_window.buddy_display_name == "Mocha"

        # Appearance changes: size preserves aspect ratio, speed, opacity, reduced effects
        sw.select_tab("appearance")
        sw.size_slider.setValue(125)
        sw.speed_slider.setValue(140)
        sw.opacity_slider.setValue(80)
        sw.reduced_effects_cb.setChecked(True)
        QApplication.processEvents()

        assert context.buddy_window.width() == round(BUDDY_DEFAULT_WIDTH * 1.25)
        assert context.buddy_window.width() == context.buddy_window.height()
        assert context.animation_controller.player.speed_multiplier == 1.4
        assert context.buddy_window.buddy_opacity == 0.8
        assert context.speech_bubble.animations_enabled is False

        # Escape dismisses cleanly without closing buddy
        esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(sw, esc)
        assert not sw.isVisible()
        assert context.buddy_window.isVisible()
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()

    # Restart -> appearance & identity persisted cleanly
    context2 = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        assert context2.settings["user_name"] == "Alex"
        assert context2.buddy_window.buddy_display_name == "Mocha"
        assert context2.buddy_window.width() == round(BUDDY_DEFAULT_WIDTH * 1.25)
        assert context2.animation_controller.player.speed_multiplier == 1.4
        assert context2.buddy_window.buddy_opacity == 0.8
        assert context2.speech_bubble.animations_enabled is False
    finally:
        context2.close_buddy()
        context2.main_window.close()
        shutdown_logging()


def test_privacy_interaction_and_activity_toggles_enforce_runtime_policies(tmp_path: Path) -> None:
    """Privacy, proactive, focus-suppression, affection, history, and activity toggles work live without duplicate timers."""
    _setup_onboarded_user(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
        idle_seconds_provider=lambda: 0.5,
    )
    try:
        context.show_buddy()
        sw = context.settings_window
        ic = context.interaction_controller
        am = context.activity_monitor
        fm = context.focus_manager
        assert sw is not None and ic is not None and am is not None and fm is not None
        assert am.is_running is True

        # 1. Disable activity awareness repeatedly -> polling timer stops cleanly without duplicates
        sw.open_tab("privacy")
        for _ in range(3):
            sw.privacy_activity_cb.setChecked(False)
            QApplication.processEvents()
            assert am.is_running is False
            sw.privacy_activity_cb.setChecked(True)
            QApplication.processEvents()
            assert am.is_running is True

        # 2. Disable proactive check-ins -> timer stops & BUDDY_INITIATED rejected
        sw.select_tab("interaction")
        sw.proactive_cb.setChecked(False)
        QApplication.processEvents()
        assert not ic.proactive_timer_active
        proactive_res = ic.try_buddy_initiated_interaction(force=True)
        assert proactive_res.accepted is False
        assert proactive_res.rejection_reason == "proactive_disabled"

        # 3. Re-enable proactive + suppress during Focus -> blocks check-ins during Focus without resetting session!
        sw.proactive_cb.setChecked(True)
        fm.start_session("classic")
        assert fm.is_in_focus_work is True
        sw.select_tab("activity")
        sw.break_interval_spin.setValue(45)
        assert fm.is_in_focus_work is True  # Changing focus/break defaults must NOT reset active Focus round

        focus_blocked = ic.handle_event(
            InteractionEvent(category=InteractionCategory.BUDDY_INITIATED, source=InteractionSource.BUDDY)
        )
        assert focus_blocked.accepted is False
        assert focus_blocked.rejection_reason == "focus_active"
        fm.end_early()
        assert context.speech_bubble is not None
        context.speech_bubble.hide_bubble(animated=False)

        # 4. Affection bubbles off -> pet animates silently with zero bubble
        sw.select_tab("interaction")
        sw.affection_bubbles_cb.setChecked(False)
        pet_res = ic.pet(force=True)
        assert pet_res.accepted is True
        assert pet_res.animation_accepted is True
        assert pet_res.show_bubble is False
        assert not context.speech_bubble.isVisible()

        # 5. History toggle off prevents appending; turning on allows recording, then clear removes entries
        sw.select_tab("privacy")
        sw.history_enabled_cb.setChecked(False)
        chat_res = ic.handle_event(
            InteractionEvent(category=InteractionCategory.CONVERSATION_REPLY, source=InteractionSource.USER, force=True)
        )
        assert chat_res.record_history is False
        assert ic.history_store is not None and ic.history_store.record_count() == 0

        sw.history_enabled_cb.setChecked(True)
        chat_res2 = ic.handle_event(
            InteractionEvent(category=InteractionCategory.CONVERSATION_REPLY, source=InteractionSource.USER, force=True)
        )
        assert chat_res2.record_history is True
        assert ic.history_store.record_count() == 1

        # 6. UtilityPanel & SettingsWindow stay synced on DND without recursion
        assert context.utility_panel is not None
        sw.select_tab("notifications")
        sw.dnd_cb.setChecked(True)
        QApplication.processEvents()
        assert context.utility_panel._dnd_cb.isChecked() is True

        # Quiet hours rejects malformed HH:MM safely
        sw.qh_start_edit.setText("99:99")
        sw._on_quiet_hours_changed()
        assert sw.qh_error_label.isVisible() is True
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()

    assert not ic.proactive_timer_active
    assert not am.is_running


def test_settings_ui_backup_restore_and_safe_reset_with_custom_character(tmp_path: Path) -> None:
    """UI backup, restore with custom buddy preservation, safe custom removal, and full reset work cleanly."""
    app_dir = tmp_path / "appdata"
    opened_paths: list[Path] = []
    _setup_onboarded_user(app_dir)

    sprout_zip = tmp_path / "sprout.zip"
    _make_custom_pack_zip(sprout_zip, character_id="sprout", display_name="Sprout")

    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=app_dir,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        assert context.character_library is not None
        summary = context.character_library.import_zip_path(sprout_zip)
        assert summary is not None
        assert context.switch_character("sprout") is True
        assert context.task_manager is not None
        context.task_manager.add_task("Keep across backup")

        # Confirm helper always returns True inside this test's controlled flow
        from desktop_buddy.ui.settings_window import BuddySettingsWindow

        sw = BuddySettingsWindow(
            context,
            open_folder_fn=lambda p: opened_paths.append(p) or True,
            confirm_fn=lambda _p, _t, _m, _d: True,
        )
        sw.show()
        sw.select_tab("privacy")
        sw._on_open_folder_clicked()
        assert opened_paths == [app_dir]

        backup_file = tmp_path / "ui_backup.zip"
        assert sw.create_backup_to_path(backup_file) == backup_file

        # Invalid backup rejection displays feedback without modifying live state
        bad_zip = tmp_path / "not_a_backup.zip"
        bad_zip.write_bytes(b"corrupt")
        assert sw.restore_backup_from_path(bad_zip) is False
        assert sw.backup_feedback_label.isVisible() is True

        # Clear tasks & remove custom characters -> active custom buddy falls back cleanly to Mochi first!
        sw._on_clear_tasks_clicked()
        assert len(context.task_manager.all_tasks()) == 0
        sw._on_remove_custom_chars_clicked()
        assert context.animation_controller.manifest.character_id == DEFAULT_CHARACTER_ID
        assert not (app_dir / "characters" / "sprout").exists()

        # Restore backup -> brings back 'sprout' custom buddy AND saved task seamlessly!
        assert sw.restore_backup_from_path(backup_file) is True
        assert context.animation_controller.manifest.character_id == "sprout"
        assert len(context.task_manager.all_tasks()) == 1

        # Full reset wipes personal stores cleanly and falls back to Mochi
        sw._on_reset_all_data_clicked()
        assert context.animation_controller.manifest.character_id == DEFAULT_CHARACTER_ID
        assert len(context.task_manager.all_tasks()) == 0
        assert not (app_dir / "characters" / "sprout").exists()
        assert SettingsManager(app_data_dir=app_dir).load()["onboarding_completed"] is False
    finally:
        sw.close()
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()


def test_privacy_copy_discloses_raw_input_and_disable_stops_detector(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """F-HIGH-01: Privacy text explains GetLastInputInfo + Raw Input accurately and disabling stops monitoring."""
    import sys

    _setup_onboarded_user(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
        idle_seconds_provider=lambda: 0.2,
    )
    try:
        context.show_buddy()
        sw = context.settings_window
        am = context.activity_monitor
        assert sw is not None and am is not None

        sw.select_tab("privacy")
        labels_text = "\n".join(lbl.text() for lbl in sw.findChildren(__import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel))
        assert "GetLastInputInfo" in labels_text
        assert "Raw Input" in labels_text
        assert "GetLastInputInfo) only" not in labels_text
        assert "NEVER captures key codes" in labels_text

        remove_calls: list[int] = []
        if sys.platform == "win32":
            import ctypes

            from desktop_buddy.activity import keyboard_input as ki

            am._native_detector._native_active = True
            monkeypatch.setattr(
                ki._user32,
                "RegisterRawInputDevices",
                lambda dev_ptr, _count, _cb: remove_calls.append(
                    int(ctypes.cast(dev_ptr, ctypes.POINTER(ki._RAWINPUTDEVICE)).contents.dwFlags)
                )
                or 1,
            )

        sw.privacy_activity_cb.setChecked(False)
        QApplication.processEvents()
        assert am.enabled is False
        assert am.is_running is False
        assert am._native_detector.is_listening is False
        assert am.is_raw_input_active is False
        if sys.platform == "win32":
            assert ki._RIDEV_REMOVE in remove_calls
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()


def test_clear_restore_and_reset_synchronize_chat_busy_unanswered_and_overview(tmp_path: Path) -> None:
    """F-HIGH-03: Clearing history, restoring backup, and full reset sync chat UI, busy state, and overview."""
    from datetime import datetime, timedelta, timezone

    _setup_onboarded_user(tmp_path, buddy_display_name="Mochi")
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        context.open_chat_window()
        ic = context.interaction_controller
        cw = context.chat_window
        sw = context.settings_window
        assert ic is not None and cw is not None and sw is not None

        # Seed chat message + busy status, then take clean backup
        ic.send_user_chat_message("Hello Mochi!")
        QApplication.processEvents()
        cw.load_history_records(ic.history_store.load())
        assert cw.message_count >= 1
        backup_zip = tmp_path / "sync_backup.zip"
        context.create_backup(backup_zip)

        # Mutate chat, activate Busy mode, and arm unanswered tracker
        ic.send_user_chat_message("Extra post-backup message")
        cw.load_history_records(ic.history_store.load())
        post_backup_count = cw.message_count
        status, _ = ic.activate_busy_mode(15)
        context._on_busy_state_changed(status)
        assert cw.busy_banner.isVisible() is True
        assert "Quietly waiting" in context.buddy_window.toolTip()

        # 1. Clear conversation history syncs chat UI, unanswered tracker, and settings overview
        ic.context.unanswered_tracker._pending_invitation = True
        context.clear_conversation_history()
        assert cw.message_count == 0
        assert ic.context.unanswered_tracker.has_pending_invitation is False
        assert "0 item(s)" in sw.overview_label.text()

        # 2. Restoring backup brings back archived history and clears post-backup Busy mode
        context.restore_from_backup(backup_zip)
        assert ic.context.is_busy_mode_active() is False
        assert cw.busy_banner.isVisible() is False
        assert "Quietly waiting" not in context.buddy_window.toolTip()
        assert 0 < cw.message_count < post_backup_count
        assert "Conversation History (App-managed): 0 item(s)" not in sw.overview_label.text()
        assert "Conversation History (App-managed): None yet" not in sw.overview_label.text()

        # 3. Full personal reset clears chat UI, busy state, unanswered tracker, and overview
        status2, _ = ic.activate_busy_mode(30)
        context._on_busy_state_changed(status2)
        context.reset_all_personal_data()
        assert cw.message_count == 0
        assert ic.context.is_busy_mode_active() is False
        assert cw.busy_banner.isVisible() is False
        assert "Quietly waiting" not in context.buddy_window.toolTip()
        assert "Conversation History (App-managed): None yet" in sw.overview_label.text()

        # 4. Restoring a backup whose timed busy_until_utc already elapsed clears expired busy state cleanly
        expired_dir = tmp_path / "expired_busy_src"
        _setup_onboarded_user(
            expired_dir,
            busy_mode_active=True,
            busy_until_utc=(datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(),
        )
        expired_zip = tmp_path / "expired_busy.zip"
        from desktop_buddy.config.backup import create_backup_archive

        create_backup_archive(expired_zip, app_data_dir=expired_dir)
        context.restore_from_backup(expired_zip)
        assert ic.context.is_busy_mode_active() is False
        assert SettingsManager(app_data_dir=tmp_path).load()["busy_mode_active"] is False
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()
