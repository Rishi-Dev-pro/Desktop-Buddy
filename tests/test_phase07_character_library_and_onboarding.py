"""Phase 07 end-to-end tests: 18-character Library, discovery, switching safety, Onboarding & seasonal UI."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from desktop_buddy.characters import CharacterRegistry
from desktop_buddy.config import (
    SettingsManager,
    create_backup_archive,
    restore_backup_archive,
)
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import (
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality.conversation import ConversationReply
from desktop_buddy.ui.positioning import ScreenBounds


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _get_working_set_mb() -> float:
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(_ProcessMemoryCounters)
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
    proc = kernel32.GetCurrentProcess()
    k32_fn = getattr(kernel32, "K32GetProcessMemoryInfo", None) or ctypes.windll.psapi.GetProcessMemoryInfo
    k32_fn.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.POINTER(_ProcessMemoryCounters),
        ctypes.wintypes.DWORD,
    ]
    k32_fn.restype = ctypes.wintypes.BOOL
    if k32_fn(proc, ctypes.byref(counters), counters.cb):
        return counters.WorkingSetSize / (1024 * 1024)
    return 0.0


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
            "character_display_name": DEFAULT_BUDDY_DISPLAY_NAME,
            "interaction_preference": "balanced",
            **overrides,
        }
    )


def test_phase07_all_18_characters_discovered_categorized_search_and_favourites(tmp_path: Path) -> None:
    """All 18 built-in + expansion companions are discoverable, categorized, searchable, and favourited."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _setup_onboarded_user(tmp_path)
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        lib = ctx.character_library
        assert lib is not None
        assert ctx.character_registry is not None and ctx.character_registry.include_expansion is True
        summaries = ctx.character_registry.list_characters()
        assert len(summaries) == 18

        expected_original = {"default_buddy", "byte", "bubbles", "boo", "cutie_gadhi"}
        expected_anime = {"shinobu", "mitsuri", "obanai", "giyu", "tanjiro", "nezuko"}
        expected_christmas_orig = {
            "snowman",
            "minecraft_steve",
            "yuki",
            "ginger",
            "peppermint",
            "lumi",
            "holly",
        }
        assert {s.character_id for s in summaries if s.collection_key == "original_companions"} == expected_original
        assert {s.character_id for s in summaries if s.collection_key == "demon_slayer"} == expected_anime
        assert {s.character_id for s in summaries if s.collection_key == "christmas_original"} == expected_christmas_orig

        ctx.open_character_library()
        QApplication.processEvents()
        assert len(lib._summaries) == 18
        assert "18 companions" in lib.count_badge.text()

        # Every card must load an actual non-null preview asset
        for s in summaries:
            assert s.preview_path is not None and s.preview_path.is_file()
            assert s.behaviour_summary

        # Category filtering works and invalid categories fail cleanly without crashing
        lib.set_category_filter("demon_slayer")
        assert set(lib._summaries) == expected_anime
        lib.set_category_filter("christmas_original")
        assert set(lib._summaries) == expected_christmas_orig
        lib.set_category_filter("original_companions")
        assert set(lib._summaries) == expected_original
        lib.set_category_filter("bogus_nonexistent_category")
        assert len(lib._summaries) == 0
        lib.set_category_filter("all")
        assert len(lib._summaries) == 18

        # Case-insensitive search including name & aliases ("snowman" -> Snowball)
        lib.set_search_query("SHINOBU")
        assert set(lib._summaries) == {"shinobu"}
        lib.set_search_query("snowman")
        assert "snowman" in lib._summaries
        lib.set_search_query("nobody_matches_xyz")
        assert len(lib._summaries) == 0
        lib.set_search_query("")
        assert len(lib._summaries) == 18

        # Favourite toggling persists and filters cleanly
        assert lib.toggle_favourite("lumi") is True
        assert lib.toggle_favourite("shinobu") is True
        assert ctx.settings["favourite_characters"] == ["lumi", "shinobu"]
        lib.favourites_filter_btn.setChecked(True)
        assert set(lib._summaries) == {"lumi", "shinobu"}
        lib.favourites_filter_btn.setChecked(False)
        assert len(lib._summaries) == 18
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()

    # Restart preserves favourites
    ctx2 = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        assert ctx2.character_library is not None
        assert ctx2.character_library.favourite_characters == ("lumi", "shinobu")
    finally:
        ctx2.close_buddy()
        ctx2.main_window.close()
        shutdown_logging()


def test_phase07_detail_preview_states_cleanup_and_corrupt_pack_isolation(tmp_path: Path) -> None:
    """Preview pane supports Idle/Happy/Waving/Thinking/Surprised, stops timers on close, and skips broken packs."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    # Install a broken expansion pack inside isolated expansion copy
    exp_copy = tmp_path / "exp_copy"
    bad_dir = exp_copy / "broken_buddy"
    bad_dir.mkdir(parents=True)
    (bad_dir / "character.json").write_text("{corrupt-json", encoding="utf-8")

    isolated_reg = CharacterRegistry(
        app_data_dir=tmp_path / "app_data",
        expansion_dir=exp_copy,
        include_expansion=True,
    )
    built_ins = isolated_reg.list_characters()
    assert {s.character_id for s in built_ins} == {"default_buddy", "byte", "bubbles", "boo", "cutie_gadhi"}
    assert "broken_buddy" not in {s.character_id for s in built_ins}

    _setup_onboarded_user(tmp_path / "live_app")
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path / "live_app",
        screens_provider=_primary_screens,
    )
    try:
        ctx.open_character_library()
        lib = ctx.character_library
        assert lib is not None

        # Preview built-in and 2.5D rig characters across requested states without mutating active buddy
        lib.preview_character("shinobu")
        assert ctx.animation_controller.manifest.character_id == DEFAULT_CHARACTER_ID
        assert lib.preview_surface.has_layered_rig() is True
        for state_key in ("idle", "happy", "waving", "thinking", "surprised"):
            lib.set_preview_state(state_key)
            QApplication.processEvents()
            assert lib.preview_surface.has_layered_rig() is True
        assert "profile_id" not in lib.personality_label.text().lower()
        assert "calm_companion" not in lib.personality_label.text().lower()

        lib.dismiss()
        assert not lib.isVisible()
        assert lib.preview_player.timer_active is False
        assert lib.preview_player.is_playing is False
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()


def test_phase07_expansion_switching_state_isolation_and_pending_chat_safety(tmp_path: Path) -> None:
    """Switching across all 13 expansion characters keeps state isolated and blocks delayed old replies."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _setup_onboarded_user(tmp_path)
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        ctx.show_buddy()
        lib = ctx.character_library
        assert lib is not None
        assert ctx.interaction_controller is not None
        assert ctx.chat_window is not None

        expansion_ids = (
            "snowman",
            "minecraft_steve",
            "shinobu",
            "mitsuri",
            "obanai",
            "giyu",
            "tanjiro",
            "nezuko",
            "yuki",
            "ginger",
            "peppermint",
            "lumi",
            "holly",
        )
        ctx.open_character_library()
        for cid in expansion_ids:
            lib.preview_character(cid)
            lib.use_btn.click()
            QApplication.processEvents()
            assert ctx.animation_controller.manifest is not None
            assert ctx.animation_controller.manifest.character_id == cid
            assert ctx.interaction_controller.active_character_id == cid
            assert ctx.buddy_window.surface.has_layered_rig() is True

        # Switch to Tanjiro with simulated chat reply timer, send message, switch immediately to Lumi
        assert ctx.switch_character("tanjiro") is True
        ctx.chat_window.set_reply_delay_ms(180)
        ctx.chat_window.input_edit.setText("Hello Tanjiro, ready to work!")
        ctx.chat_window.send_current_input()
        assert ctx.chat_window._reply_timer.isActive() is True

        # Switch before delay completes -> old pending bubble must NOT land in Lumi's chat
        assert ctx.switch_character("lumi") is True
        assert ctx.chat_window.message_count == 0
        assert ctx.chat_window._reply_timer.isActive() is False

        # Test async request sequence guard + user turn preservation
        assert ctx.switch_character("shinobu") is True
        ctx.interaction_controller._async_req_seq = 42
        ctx.interaction_controller._async_req_character_id = "shinobu"
        ctx.interaction_controller._pending_async_user_turn = ("shinobu", "Quiet test note")
        assert ctx.switch_character("obanai") is True
        # Late arrival from stale seq 42 for Shinobu must be ignored cleanly
        ctx.interaction_controller._on_async_online_reply_received(
            42,
            "Quiet test note",
            False,
            ConversationReply(
                text="Stale reply from Shinobu!",
                category="conversation_reply",
                preferred_animation="talking",
                intent_tag="greeting",
            ),
        )
        assert ctx.chat_window.message_count == 0
        shinobu_history = ctx.interaction_controller.history_store.load(character_id="shinobu")
        assert any(rec.message == "Quiet test note" and rec.speaker == "user" for rec in shinobu_history)
        tanjiro_history = ctx.interaction_controller.history_store.load(character_id="tanjiro")
        assert any("Hello Tanjiro" in rec.message for rec in tanjiro_history)
        lumi_history = ctx.interaction_controller.history_store.load(character_id="lumi")
        assert not any("Hello Tanjiro" in rec.message for rec in lumi_history)
        assert not any("Stale reply from Shinobu!" in rec.message for rec in lumi_history)

        # Verify mood, memory, and personality routing isolation across expansion characters
        ctx.interaction_controller.context.mood_engine.sync_external_mood(
            "excited",
            reason="phase07_test",
            source="test",
        )
        obanai_mem_reply = ctx.interaction_controller.send_user_chat_message(
            "I'm building Project Serpent."
        )
        assert obanai_mem_reply.accepted is True
        assert ctx.switch_character("mitsuri") is True
        assert ctx.interaction_controller.current_mood.mood != "excited"
        mitsuri_recall = ctx.interaction_controller.send_user_chat_message(
            "What project am I working on?"
        )
        assert "Serpent" not in mitsuri_recall.bubble_text
        mitsuri_items = ctx.list_companion_memory_items()
        assert not any("Serpent" in item.value for item in mitsuri_items)
        assert ctx.switch_character("obanai") is True
        obanai_items = ctx.list_companion_memory_items()
        assert any("Serpent" in item.value for item in obanai_items)
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()


def test_phase07_compact_onboarding_starter_trio_skip_seasonal_and_existing_user_safe(
    tmp_path: Path,
) -> None:
    """New users get starter trio (Snowball, Shinobu, Lumi) + optional Christmas + Skip; existing users untouched."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

    # 1. New user flow selecting Lumi + enabling optional Christmas mode
    new_dir = tmp_path / "new_user"
    ctx_new = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=new_dir,
        screens_provider=_primary_screens,
    )
    onboarding = ctx_new.create_onboarding_window(enable_transitions=False)
    try:
        assert ctx_new.needs_onboarding() is True
        starter_ids = [opt.character_id for opt in onboarding.controller.available_characters()]
        assert starter_ids == ["snowman", "shinobu", "lumi"]

        onboarding.show()
        onboarding.handle_next()  # Welcome -> UserName
        onboarding.user_name_screen.name_input.setText("Aria")
        onboarding.handle_next()  # UserName -> ChooseBuddy
        onboarding.choose_buddy_screen._option_buttons["lumi"].click()
        assert onboarding.choose_buddy_screen.selected_id() == "lumi"
        onboarding.handle_next()  # ChooseBuddy -> NameBuddy
        onboarding.handle_next()  # NameBuddy -> Preferences
        assert onboarding.preferences_screen.seasonal_appearance_cb.isChecked() is False
        onboarding.preferences_screen.seasonal_appearance_cb.setChecked(True)
        onboarding.handle_next()  # Preferences -> MeetBuddy
        onboarding.handle_next()  # Finish

        assert ctx_new.animation_controller.manifest.character_id == "lumi"
        assert ctx_new.settings["seasonal_appearance_enabled"] is True
        assert ctx_new.animation_controller.seasonal_state.is_christmas_active is True
    finally:
        if onboarding.isVisible():
            onboarding.close()
        ctx_new.close_buddy()
        ctx_new.main_window.close()
        shutdown_logging()

    # 2. Skip onboarding keeps default companion Mochi & seasonal OFF
    skip_dir = tmp_path / "skip_user"
    ctx_skip = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=skip_dir,
        screens_provider=_primary_screens,
    )
    ob_skip = ctx_skip.create_onboarding_window(enable_transitions=False)
    try:
        ob_skip.show()
        ob_skip.handle_skip()
        assert ob_skip.controller.completed is True
        assert ob_skip.controller.skipped is True
        assert ctx_skip.animation_controller.manifest.character_id == DEFAULT_CHARACTER_ID
        assert ctx_skip.settings["seasonal_appearance_enabled"] is False
    finally:
        if ob_skip.isVisible():
            ob_skip.close()
        ctx_skip.close_buddy()
        ctx_skip.main_window.close()
        shutdown_logging()

    # 3. Existing user migration: never forced into onboarding again, preserves active buddy
    existing_dir = tmp_path / "existing_user"
    SettingsManager(app_data_dir=existing_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Sam",
            "character_id": "giyu",
            "character_display_name": "Giyu",
            "seasonal_appearance_enabled": False,
        }
    )
    ctx_existing = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=existing_dir,
        screens_provider=_primary_screens,
    )
    try:
        assert ctx_existing.needs_onboarding() is False
        assert ctx_existing.animation_controller.manifest.character_id == "giyu"
        assert ctx_existing.buddy_window.buddy_display_name == "Giyu"
        assert ctx_existing.settings["seasonal_appearance_enabled"] is False
    finally:
        ctx_existing.close_buddy()
        ctx_existing.main_window.close()
        shutdown_logging()


def test_phase07_seasonal_library_sync_persistence_backup_and_library_rss_stability(
    tmp_path: Path,
) -> None:
    """Seasonal stays OFF for Christmas chars by default, syncs with backup/restore, and library RSS stays bounded."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app_dir = tmp_path / "app_data"
    _setup_onboarded_user(app_dir, character_id="holly", character_display_name="Holly")
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=app_dir,
        screens_provider=_primary_screens,
    )
    try:
        # Belonging to Christmas collection does NOT auto-enable seasonal appearance
        assert ctx.settings["seasonal_appearance_enabled"] is False
        assert ctx.animation_controller.seasonal_state.is_christmas_active is False

        lib = ctx.character_library
        sw = ctx.settings_window
        assert lib is not None and sw is not None

        # Toggle Christmas ON from Character Library -> updates buddy, SettingsWindow, and settings.json
        ctx.open_character_library()
        lib.seasonal_checkbox.setChecked(True)
        QApplication.processEvents()
        assert ctx.settings["seasonal_appearance_enabled"] is True
        assert sw.christmas_mode_cb.isChecked() is True
        assert ctx.animation_controller.seasonal_state.is_christmas_active is True

        # Switch characters while seasonal ON -> preserves mode cleanly; disable restores base look
        assert ctx.switch_character("ginger", persist=True) is True
        assert ctx.animation_controller.seasonal_state.is_christmas_active is True

        backup_zip = tmp_path / "phase07_backup.zip"
        create_backup_archive(backup_zip, app_data_dir=app_dir)

        lib.seasonal_checkbox.setChecked(False)
        QApplication.processEvents()
        assert ctx.settings["seasonal_appearance_enabled"] is False
        assert len(ctx.animation_controller.active_rig_pose().active_accessories) == 0

        # Restore brings back ginger + seasonal ON
        restore_backup_archive(backup_zip, app_data_dir=app_dir)
        ctx._resync_runtime_after_storage_change()
        assert ctx.animation_controller.manifest.character_id == "ginger"
        assert ctx.settings["seasonal_appearance_enabled"] is True
        assert lib.seasonal_checkbox.isChecked() is True

        # Repeated open/close cycles and RSS stability check
        rss_before = _get_working_set_mb()
        for cid in ("default_buddy", "shinobu", "mitsuri", "lumi", "snowman", "obanai"):
            ctx.open_character_library()
            lib.preview_character(cid)
            QApplication.processEvents()
            lib.dismiss()
            QApplication.processEvents()
            assert lib.preview_player.timer_active is False
        rss_after = _get_working_set_mb()
        assert rss_before > 0.0
        assert (rss_after - rss_before) < 64.0
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()


def test_phase07_1_zero_widget_leak_registry_cache_invalidation_and_switch_speed(
    tmp_path: Path,
) -> None:
    """Pooled cards/menus prevent widget leaks; registry cache invalidates on missing files; switches stay fast."""
    import shutil
    import time

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    # 1. Registry manifest cache invalidates immediately when a referenced frame PNG disappears
    exp_copy = tmp_path / "exp_copy"
    snowman_src = Path("assets/expansion/snowman")
    snowman_copy = exp_copy / "snowman"
    shutil.copytree(snowman_src, snowman_copy)

    reg = CharacterRegistry(app_data_dir=tmp_path / "reg_data", expansion_dir=exp_copy, include_expansion=True)
    m1 = reg.load_manifest("snowman")
    m2 = reg.load_manifest("snowman")
    assert m1 is not None and m1 is m2
    (snowman_copy / "parts" / "body.png").unlink()
    assert reg.load_manifest("snowman") is None

    # 2. Pooled library cards, interaction menu choices, and warm switch speed stay bounded & leak-free
    app_dir = tmp_path / "app_data"
    _setup_onboarded_user(app_dir, character_id="default_buddy", character_display_name="Mochi")
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=app_dir,
        screens_provider=_primary_screens,
    )
    try:
        ctx.show_buddy()
        lib = ctx.character_library
        assert lib is not None
        ctx.open_character_library()
        lib.preview_character("shinobu")
        QApplication.processEvents()
        lib.dismiss()
        QApplication.processEvents()
        widgets_baseline = len(QApplication.allWidgets())

        for cid in ("snowman", "shinobu", "lumi", "obanai", "default_buddy", "byte", "mitsuri"):
            ctx.open_character_library()
            lib.preview_character(cid)
            QApplication.processEvents()
            lib.dismiss()
            QApplication.processEvents()
            assert lib.preview_player.timer_active is False
            assert len(lib._preview_loader._rig_cache) == 0

        switch_times_ms: list[float] = []
        for cid in ("snowman", "shinobu", "lumi", "obanai", "giyu", "mitsuri", "default_buddy"):
            t0 = time.perf_counter()
            assert ctx.switch_character(cid) is True
            QApplication.processEvents()
            switch_times_ms.append((time.perf_counter() - t0) * 1000.0)
            assert not (ctx.animation_controller.player.timer_active and ctx.animation_controller.rig_player.timer_active)
            assert ctx.buddy_window.surface._env_fx_timer.isActive() is False

        assert max(switch_times_ms) < 400.0
        assert (sum(switch_times_ms) / len(switch_times_ms)) < 300.0
        assert len(QApplication.allWidgets()) <= widgets_baseline + 2
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()
