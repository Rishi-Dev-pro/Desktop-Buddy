"""Phase 18.1 tests: Shinobu/Mitsuri/Nezuko voice & dialogue authenticity, speech modes, and menu/bubble non-overlap."""

from __future__ import annotations

import warnings
from pathlib import Path

from PySide6.QtCore import QRect, QSize
from PySide6.QtTest import QSignalSpy

from desktop_buddy.config import SettingsManager, validate_settings_dict
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import DEFAULT_SETTINGS
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality.node_bridge import (
    NodeBridgeConfig,
    NodePersonalityBridge,
)
from desktop_buddy.personality.profiles import resolve_personality_routing
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    find_non_overlapping_popup_position,
)
from desktop_buddy.ui.speech_bubble import SpeechBubble
from desktop_buddy.voice import (
    SUPPORTED_VOICE_SPEECH_MODES,
    QtTextToSpeechBackend,
    get_character_voice_profile,
    sanitize_speech_text,
)
from tests.test_phase18_offline_voice import FakeVoiceBackend


def _screens_1280() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def test_phase18_1_voice_profiles_sanitization_and_speech_mode_validation() -> None:
    """Priority trio voice profiles, stage-action stripping, phonetic cues, and mode validation work cleanly."""
    assert DEFAULT_SETTINGS["voice_speech_mode"] == "off"
    assert DEFAULT_SETTINGS["voice_auto_speak_replies"] is False
    assert set(SUPPORTED_VOICE_SPEECH_MODES) == {"off", "replies_only", "all"}

    shinobu = get_character_voice_profile("shinobu")
    mitsuri = get_character_voice_profile("mitsuri")
    nezuko = get_character_voice_profile("nezuko")
    assert shinobu.preferred_gender == "female"
    assert mitsuri.preferred_gender == "female"
    assert nezuko.preferred_gender == "female"
    assert shinobu.default_pitch < mitsuri.default_pitch <= nezuko.default_pitch
    assert shinobu.default_rate < mitsuri.default_rate

    # Written stage actions inside asterisks must be stripped completely from TTS input
    assert sanitize_speech_text("Mmh! *happy hop* Right beside you, Rishi!") == "mm-hm! Right beside you, Rishi!"
    assert "happy hop" not in sanitize_speech_text("Mmh! *happy hop* Right here!")
    # Expressive interjections are softened phonetically only for synthesis
    assert "ah-rah" in sanitize_speech_text("Ara ara~ still pushing through today?").lower()

    # Settings validation covers all modes + legacy upgrade
    assert validate_settings_dict({"voice_speech_mode": "all"})["voice_speech_mode"] == "all"
    assert validate_settings_dict({"voice_speech_mode": "all"})["voice_auto_speak_replies"] is True
    assert validate_settings_dict({"voice_speech_mode": "invalid"})["voice_speech_mode"] == "off"
    legacy_up = validate_settings_dict({"voice_auto_speak_replies": True})
    assert legacy_up["voice_speech_mode"] == "replies_only"


def test_phase18_1_shinobu_mitsuri_nezuko_dialogue_authenticity(tmp_path: Path) -> None:
    """Shinobu, Mitsuri, and Nezuko deliver authentic, intelligible, speakable lines across TS & events."""
    bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            relationship_state_path=tmp_path / "rel.json",
            companion_memory_path=tmp_path / "mem.json",
        )
    )
    assert bridge.is_available
    try:
        # Shinobu: composed grace + occasional Ara/Ara ara~ across teasing/greeting/play
        shinobu_route = resolve_personality_routing("shinobu")
        shinobu_texts: list[str] = []
        for idx, msg in enumerate(("Hello Shinobu!", "You're making me smile today", "Tease me gently")):
            r = bridge.generate_reply(
                msg,
                profile_id=shinobu_route.resolved_ts_profile_id,
                character_id="shinobu",
                user_name="Rishi",
                buddy_display_name="Shinobu",
                character_identity=shinobu_route.character_identity,
            )
            assert r is not None
            shinobu_texts.append(r.text)
            assert "octopus" not in r.text.lower()
        for evt in ("click", "repeated_click", "play", "spontaneous_curious", "spontaneous_playful"):
            ev = bridge.generate_interaction_reaction(
                evt,
                profile_id=shinobu_route.resolved_ts_profile_id,
                character_id="shinobu",
                user_name="Rishi",
                buddy_display_name="Shinobu",
                character_identity=shinobu_route.character_identity,
            )
            assert ev is not None
            shinobu_texts.append(ev.text)
        assert any("ara" in txt.lower() for txt in shinobu_texts)

        # Mitsuri: radiant affectionate encouragement & warmth
        mitsuri_route = resolve_personality_routing("mitsuri")
        mitsuri_reply = bridge.generate_reply(
            "Yay! I finished my tough project today!",
            profile_id=mitsuri_route.resolved_ts_profile_id,
            character_id="mitsuri",
            user_name="Rishi",
            buddy_display_name="Mitsuri",
            character_identity=mitsuri_route.character_identity,
        )
        assert mitsuri_reply is not None
        assert len(sanitize_speech_text(mitsuri_reply.text)) >= 12
        assert "octopus" not in mitsuri_reply.text.lower()

        # Nezuko: expressive short intelligible dialogue that always remains speakable after sanitization
        nezuko_route = resolve_personality_routing("nezuko")
        for evt in ("click", "pet_gentle", "hug", "play", "motion_pickup", "motion_recovery"):
            ev = bridge.generate_interaction_reaction(
                evt,
                profile_id=nezuko_route.resolved_ts_profile_id,
                character_id="nezuko",
                user_name="Rishi",
                buddy_display_name="Nezuko",
                character_identity=nezuko_route.character_identity,
            )
            assert ev is not None
            spoken = sanitize_speech_text(ev.text)
            assert len(spoken.split()) >= 3, f"Expected intelligible Nezuko speech for {evt}: {ev.text!r}"
    finally:
        bridge.shutdown()


def test_phase18_1_proactive_speech_modes_and_ui_controls(tmp_path: Path) -> None:
    """Speech modes ('off', 'replies_only', 'all') synchronize Chat, Settings, proactive speech, and policy gates."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "character_id": "shinobu",
            "character_display_name": "Shinobu",
            "user_name": "Rishi",
            "speech_bubbles_enabled": True,
        }
    )
    fake_backend = FakeVoiceBackend(available=True)
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens_1280,
        voice_backend=fake_backend,
    )
    try:
        ctx.show_buddy()
        ctx.open_chat_window()
        cw = ctx.chat_window
        vm = ctx.voice_manager
        assert cw is not None and vm is not None

        # 1. Default mode is "off": proactive pokes AND auto-replies stay silent
        assert vm.speech_mode == "off"
        assert cw.voice_mode_btn.text() == "Voice: Off"
        ctx.trigger_user_interaction("pet")
        assert len(fake_backend.calls) == 0

        # 2. Switch Chat UI chip -> "replies_only": chat reply speaks, poke still stays silent
        cw.voice_mode_btn.click()
        ctx.qt_app.processEvents()
        assert vm.speech_mode == "replies_only"
        assert cw.voice_mode_btn.text() == "Voice: Replies"
        ctx.trigger_user_interaction("pet")
        assert len(fake_backend.calls) == 0

        ctx._on_chat_message_submitted("Hello Shinobu!")
        ctx.qt_app.processEvents()
        assert len(fake_backend.calls) == 1
        spoken_reply = str(fake_backend.calls[-1]["text"])
        assert len(spoken_reply) > 0
        fake_backend.finish_current()
        ctx.qt_app.processEvents()

        # 3. Switch Chat UI chip -> "all": Settings stays synced AND proactive pokes/greetings speak!
        cw.voice_mode_btn.click()
        ctx.qt_app.processEvents()
        assert vm.speech_mode == "all"
        assert cw.voice_mode_btn.text() == "Voice: All"
        reloaded = SettingsManager(app_data_dir=tmp_path).load()
        assert reloaded["voice_speech_mode"] == "all"
        assert reloaded["voice_auto_speak_replies"] is True

        ctx.open_settings_dialog("voice")
        assert ctx.settings_window is not None
        assert ctx.settings_window.voice_speech_mode_combo.currentData() == "all"
        assert ctx.settings_window.voice_auto_speak_cb.isChecked() is True

        # Trigger poke -> speaks the exact bubble message (sanitized for speech)!
        calls_before = len(fake_backend.calls)
        ctx.trigger_user_interaction("hug")
        ctx.qt_app.processEvents()
        assert len(fake_backend.calls) == calls_before + 1
        bubble_text = ctx.speech_bubble.message_label.text()
        assert fake_backend.calls[-1]["text"] == sanitize_speech_text(bubble_text)
        fake_backend.finish_current()
        ctx.qt_app.processEvents()

        # 4. Suppress proactive/all speech cleanly under Quiet, Busy, DND, or Paused states
        ctx.apply_settings_updates({"utility_dnd_enabled": True}, persist=False)
        calls_before = len(fake_backend.calls)
        ctx._show_speech_bubble("Should stay silent in DND.", 2000, "greeting")
        assert len(fake_backend.calls) == calls_before
        ctx.apply_settings_updates({"utility_dnd_enabled": False}, persist=False)

        ctx.apply_settings_updates({"interaction_preference": "quiet"}, persist=False)
        ctx._show_speech_bubble("Should stay silent in Quiet mode.", 2000, "greeting")
        assert len(fake_backend.calls) == calls_before
        ctx.apply_settings_updates({"interaction_preference": "balanced"}, persist=False)

        # Switching via Settings combo back to Off persists cleanly to Chat button too
        idx_off = ctx.settings_window.voice_speech_mode_combo.findData("off")
        ctx.settings_window.voice_speech_mode_combo.setCurrentIndex(idx_off)
        ctx.qt_app.processEvents()
        assert vm.speech_mode == "off"
        assert cw.voice_mode_btn.text() == "Voice: Off"
    finally:
        ctx._shutdown_runtime_components()
        shutdown_logging()


def test_phase18_1_menu_and_speech_bubble_never_overlap_across_positions_and_tight_screens(tmp_path: Path) -> None:
    """SpeechBubble relocates clear of BuddyInteractionMenu across open, subview, move, and tight-screen states."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "character_id": "mitsuri",
            "character_display_name": "Mitsuri",
            "user_name": "Rishi",
            "speech_bubbles_enabled": True,
        }
    )
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens_1280,
    )
    try:
        ctx.show_buddy()
        assert ctx.interaction_menu is not None and ctx.speech_bubble is not None
        menu = ctx.interaction_menu
        bubble = ctx.speech_bubble

        # Place Buddy near bottom-right corner and open bubble first, then click Buddy to open menu
        ctx.buddy_window.move(1060, 480)
        ctx.qt_app.processEvents()
        ctx._show_speech_bubble(
            "Yay Rishi! You're making awesome progress right beside me today!",
            5000,
            "encouragement",
        )
        assert bubble.isVisible() is True

        ctx.open_interaction_menu()
        ctx.qt_app.processEvents()
        assert menu.isVisible() is True
        assert not menu.geometry().intersects(ctx.buddy_window.geometry())
        if bubble.isVisible():
            assert not menu.geometry().intersects(bubble.geometry())
            assert not bubble.geometry().intersects(ctx.buddy_window.geometry())
            assert _screens_1280()[0].available_geometry.contains(bubble.geometry())

        # Switching to Quick Chat subview resizes menu -> bubble recalculates with zero overlap
        menu.action_buttons["talk"].click()
        ctx.qt_app.processEvents()
        assert menu.isVisible() is True
        if bubble.isVisible():
            assert not menu.geometry().intersects(bubble.geometry())

        # Return to main actions & move Buddy to bottom-left corner -> bubble flips cleanly to right/above
        menu.back_to_actions_btn.click()
        ctx.buddy_window.move(24, 480)
        ctx.qt_app.processEvents()
        assert _screens_1280()[0].available_geometry.contains(menu.geometry())
        if bubble.isVisible():
            assert not menu.geometry().intersects(bubble.geometry())
            assert _screens_1280()[0].available_geometry.contains(bubble.geometry())

        # Tight viewport where menu + bubble cannot both avoid overlap: bubble hides temporarily & restores on close
        tight_screen = [
            ScreenBounds(
                name="TIGHT",
                geometry=QRect(0, 0, 360, 420),
                available_geometry=QRect(0, 0, 360, 400),
                is_primary=True,
            )
        ]
        tight_bubble = SpeechBubble(screens_provider=lambda: tight_screen, enable_animations=False)
        blocking_menu_rect = QRect(40, 10, 260, 240)
        anchor = QRect(90, 260, 160, 130)
        tight_bubble.set_avoid_rects_provider(lambda: [blocking_menu_rect])
        try:
            tight_bubble.show_message("Cozy check-in!", anchor, duration_ms=5000, category="greeting")
            assert tight_bubble.hidden_for_overlap is True
            assert tight_bubble.isVisible() is False

            # Closing blocker menu restores bubble cleanly
            tight_bubble.set_avoid_rects_provider(list)
            tight_bubble.restore_after_overlap_or_reposition(anchor)
            assert tight_bubble.hidden_for_overlap is False
            assert tight_bubble.isVisible() is True
            assert not tight_bubble.geometry().intersects(anchor)

            # Expired temporary-hidden bubble must NOT resurrect when blocker closes!
            tight_bubble.set_avoid_rects_provider(lambda: [blocking_menu_rect])
            expired_spy = QSignalSpy(tight_bubble.expired)
            tight_bubble.show_message("Brief note!", anchor, duration_ms=30, category="greeting")
            assert tight_bubble.hidden_for_overlap is True
            if expired_spy.count() == 0:
                assert expired_spy.wait(1000) is True
            tight_bubble.set_avoid_rects_provider(list)
            tight_bubble.restore_after_overlap_or_reposition(anchor)
            assert tight_bubble.isVisible() is False
        finally:
            tight_bubble.close()
            tight_bubble.deleteLater()

        # Pure positioning test: side placement avoids top menu obstacle
        _, _, side, fits = find_non_overlapping_popup_position(
            QRect(600, 460, 160, 160),
            QSize(250, 74),
            _screens_1280(),
            avoid_rects=[QRect(560, 120, 240, 332)],
            preferred_sides=("right", "left", "below", "above"),
            gap=6,
            margin=8,
        )
        assert fits is True
        assert side in {"right", "left"}
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()


def test_phase18_1_double_shutdown_emits_no_runtime_warning() -> None:
    """Calling QtTextToSpeechBackend.shutdown() multiple times produces no RuntimeWarning."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        backend = QtTextToSpeechBackend(engine_preference="mock")
        backend.shutdown()
        backend.shutdown()
    rt_warnings = [w for w in caught if issubclass(w.category, RuntimeWarning)]
    assert rt_warnings == []
