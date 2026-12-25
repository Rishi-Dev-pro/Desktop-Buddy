"""Phase 18 tests for offline character voices, speech queue, animation sync, settings & UI."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QPushButton

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.config import SettingsManager, validate_settings_dict
from desktop_buddy.core.application import (
    _get_or_create_qt_application,
    initialize_application,
)
from desktop_buddy.core.constants import DEFAULT_SETTINGS, ONLINE_INTELLIGENCE_ENABLED
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.voice import (
    CHARACTER_VOICE_PROFILES,
    InstalledVoiceInfo,
    QtTextToSpeechBackend,
    VoiceSpeechManager,
    get_character_voice_profile,
    sanitize_speech_text,
)


class FakeVoiceBackend(QObject):
    """Deterministic controllable fake backend simulating async Windows TTS."""

    speech_started = Signal(int)
    speech_completed = Signal(int)
    speech_failed = Signal(int, str)

    def __init__(self, *, available: bool = True, fail_next: bool = False) -> None:
        super().__init__()
        self.available = available
        self.fail_next = fail_next
        self.token_seq = 0
        self.active_token = 0
        self.calls: list[dict[str, object]] = []
        self.stop_calls = 0
        self.shutdown_calls = 0
        self._voices = (
            [
                InstalledVoiceInfo("Microsoft Zira", "Microsoft Zira", "en_US", "female"),
                InstalledVoiceInfo("Microsoft David", "Microsoft David", "en_US", "male"),
            ]
            if available
            else []
        )

    def is_available(self) -> bool:
        return self.available and bool(self._voices)

    def engine_name(self) -> str:
        return "fake_offline" if self.available else "unavailable"

    def unavailable_reason(self) -> str:
        return "" if self.available else "Simulated missing TTS engine"

    def available_voices(self) -> list[InstalledVoiceInfo]:
        return list(self._voices)

    def speak(
        self,
        text: str,
        *,
        voice_name: str | None = None,
        preferred_gender: str = "neutral",
        preferred_hints: tuple[str, ...] = (),
        pitch: float = 0.0,
        rate: float = 0.0,
        volume: float = 0.85,
    ) -> int:
        if not self.is_available() or self.fail_next:
            self.fail_next = False
            return 0
        self.token_seq += 1
        token = self.token_seq
        self.active_token = token
        self.calls.append(
            {
                "token": token,
                "text": text,
                "voice_name": voice_name,
                "preferred_gender": preferred_gender,
                "preferred_hints": preferred_hints,
                "pitch": pitch,
                "rate": rate,
                "volume": volume,
            }
        )
        self.speech_started.emit(token)
        return token

    def finish_current(self) -> None:
        if self.active_token > 0:
            tok = self.active_token
            self.active_token = 0
            self.speech_completed.emit(tok)

    def fail_current(self, reason: str = "Simulated audio error") -> None:
        if self.active_token > 0:
            tok = self.active_token
            self.active_token = 0
            self.speech_failed.emit(tok, reason)

    def stop(self) -> None:
        self.stop_calls += 1
        self.active_token = 0

    def shutdown(self) -> None:
        self.shutdown_calls += 1
        self.stop()


def test_all_18_characters_have_distinct_profiles_and_clean_text_sanitization() -> None:
    """All 18 companions have independent voice settings without voice-actor cloning."""
    expected_ids = {
        "default_buddy", "byte", "bubbles", "boo", "cutie_gadhi",
        "shinobu", "mitsuri", "nezuko", "giyu", "tanjiro", "obanai",
        "snowman", "minecraft_steve", "yuki", "ginger", "peppermint", "lumi", "holly",
    }
    assert expected_ids.issubset(set(CHARACTER_VOICE_PROFILES.keys()))

    signatures: set[tuple[str, float, float]] = set()
    for cid in expected_ids:
        prof = get_character_voice_profile(cid)
        assert -0.5 <= prof.default_pitch <= 0.5
        assert -0.5 <= prof.default_rate <= 0.5
        assert prof.sample_line.strip()
        signatures.add((prof.preferred_gender, prof.default_pitch, prof.default_rate))
    assert len(signatures) == len(expected_ids)

    cleaned = sanitize_speech_text("**Hello** ~~~~ (`world`) 😊!!!")
    assert "*" not in cleaned
    assert "`" not in cleaned
    assert "😊" not in cleaned
    assert "Hello" in cleaned and "world" in cleaned


def test_voice_manager_queue_dupes_interruption_bounds_and_failure_recovery() -> None:
    """Speech queue preserves FIFO order, deduplicates, enforces bounds, interrupts, and recovers."""
    qt_app = _get_or_create_qt_application([])
    backend = FakeVoiceBackend(available=True)
    mgr = VoiceSpeechManager(backend=backend, max_queue_size=3)

    # Bounded FIFO queue & duplicate prevention
    assert mgr.speak("First line", character_id="shinobu", source="auto", interrupt=False) is False
    # Auto-speech is OFF by default!
    assert DEFAULT_SETTINGS["voice_auto_speak_replies"] is False

    mgr.apply_settings({"voice_enabled": True, "voice_auto_speak_replies": True, "voice_volume": 0.7})
    assert mgr.speak("First line", character_id="shinobu", source="auto", interrupt=False) is True
    assert mgr.speak("First line", character_id="shinobu", source="auto", interrupt=False) is False  # dupe active
    assert mgr.speak("Second line", character_id="shinobu", source="auto", interrupt=False) is True
    assert mgr.speak("Second line", character_id="shinobu", source="auto", interrupt=False) is False  # dupe queued
    assert mgr.speak("Third line", character_id="shinobu", source="auto", interrupt=False) is True
    assert mgr.speak("Fourth line", character_id="shinobu", source="auto", interrupt=False) is True
    assert mgr.speak("Fifth line", character_id="shinobu", source="auto", interrupt=False) is True  # evicts "Second"
    assert mgr.queued_count == 3

    # Finish first -> drains Third line sequentially cleanly
    backend.finish_current()
    qt_app.processEvents()
    assert backend.calls[-1]["text"] == "Third line"

    # Error on current utterance emits signal cleanly and advances to Fourth line
    errors: list[str] = []
    mgr.speech_error.connect(errors.append)
    backend.fail_current("Audio device unplugged")
    qt_app.processEvents()
    assert errors == ["Audio device unplugged"]
    assert backend.calls[-1]["text"] == "Fourth line"

    # Manual interrupt flushes queue & stops current immediately
    assert mgr.speak("Manual urgent line", character_id="giyu", source="manual", interrupt=True) is True
    assert backend.calls[-1]["text"] == "Manual urgent line"
    assert mgr.queued_count == 0
    assert backend.calls[-1]["preferred_gender"] == "male"
    assert backend.calls[-1]["pitch"] == get_character_voice_profile("giyu").default_pitch

    mgr.shutdown()
    assert backend.shutdown_calls == 1


def test_voice_manager_graceful_fallback_when_unavailable_and_policy_guards() -> None:
    """Missing TTS engine never raises and auto-speech strictly obeys Quiet/Busy/DND/Hidden."""
    _get_or_create_qt_application([])
    disabled_backend = QtTextToSpeechBackend(engine_preference="none")
    assert disabled_backend.is_available() is False
    mgr_off = VoiceSpeechManager(backend=disabled_backend)
    assert mgr_off.is_available is False
    assert "Unavailable" in mgr_off.availability_summary()
    assert mgr_off.speak("Should not crash", character_id="default_buddy") is False
    mgr_off.shutdown()

    fake = FakeVoiceBackend(available=True)
    mgr = VoiceSpeechManager(backend=fake)
    mgr.apply_settings({"voice_enabled": True, "voice_auto_speak_replies": True})
    assert mgr.allows_auto_speech() is True

    for flag in ("quiet_mode", "busy_mode", "dnd_enabled", "in_quiet_hours", "companion_paused"):
        mgr.update_runtime_policy(**{flag: True})
        assert mgr.allows_auto_speech() is False
        assert mgr.speak_auto_reply("Suppressed", character_id="default_buddy") is False
        mgr.update_runtime_policy(**{flag: False})

    mgr.update_runtime_policy(buddy_visible=False)
    assert mgr.allows_auto_speech() is False
    mgr.update_runtime_policy(buddy_visible=True)
    assert mgr.allows_auto_speech() is True
    mgr.shutdown()


def test_end_to_end_voice_ui_animation_sync_switching_and_settings_persistence(
    tmp_path: Path,
) -> None:
    """Chat manual/auto speech syncs talking animation, stops on switch/hide, and persists settings."""
    assert ONLINE_INTELLIGENCE_ENABLED is False
    fake_backend = FakeVoiceBackend(available=True)
    ctx = initialize_application(
        argv=[],
        app_data_dir=tmp_path,
        character_id="shinobu",
        voice_backend=fake_backend,
    )
    try:
        ctx.show_buddy()
        ctx.open_chat_window()
        assert ctx.voice_manager is not None
        assert ctx.chat_window is not None
        assert ctx.settings_window is not None
        assert ctx.interaction_controller is not None

        # 1. Auto-speak starts OFF by default on reply
        t0 = time.perf_counter()
        ctx._on_chat_message_submitted("Hello Shinobu!")
        ctx.qt_app.processEvents()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert elapsed_ms < 2000.0
        assert len(fake_backend.calls) == 0

        # 2. Manual Speak button on companion bubble starts async speech & TALKING animation
        ctx.chat_window._flush_pending_reply()
        ctx.qt_app.processEvents()
        speak_btns = ctx.chat_window.findChildren(QPushButton, "bubbleSpeakBtn")
        assert len(speak_btns) >= 1

        speak_btns[-1].click()
        ctx.qt_app.processEvents()
        assert len(fake_backend.calls) == 1
        assert ctx.voice_manager.is_speaking is True
        assert ctx.chat_window.stop_speech_btn.isVisibleTo(ctx.chat_window) is True
        assert ctx.animation_controller.current_state == AnimationState.TALKING.value

        # Simulated natural speech finish restores IDLE smoothly
        fake_backend.finish_current()
        ctx.qt_app.processEvents()
        assert ctx.voice_manager.is_speaking is False
        assert ctx.chat_window.stop_speech_btn.isVisibleTo(ctx.chat_window) is False
        assert ctx.animation_controller.current_state == AnimationState.IDLE.value

        # 3. Settings Voice tab controls + per-character override persistence + Preview
        ctx.open_settings_dialog("voice")
        sw = ctx.settings_window
        ctx.qt_app.processEvents()
        assert sw.voice_char_combo.currentData() == "shinobu"
        sw.voice_auto_speak_cb.setChecked(True)
        sw.voice_volume_slider.setValue(60)
        sw.voice_pitch_slider.setValue(25)
        sw.voice_rate_slider.setValue(-15)
        ctx.qt_app.processEvents()

        # Verify persisted to disk cleanly
        reloaded = SettingsManager(app_data_dir=tmp_path).load()
        assert reloaded["voice_auto_speak_replies"] is True
        assert reloaded["voice_volume"] == 0.6
        assert reloaded["voice_character_overrides"]["shinobu"]["pitch"] == 0.25
        assert reloaded["voice_character_overrides"]["shinobu"]["rate"] == -0.15

        # Auto-speak reply now speaks asynchronously without blocking UI
        ctx._on_chat_message_submitted("How are you today?")
        ctx.qt_app.processEvents()
        assert len(fake_backend.calls) == 2
        assert fake_backend.calls[-1]["pitch"] == 0.25
        assert fake_backend.calls[-1]["volume"] == 0.6

        # 4. Character switching stops active speech cleanly instead of leaking voice
        assert ctx.voice_manager.is_speaking is True
        assert ctx.switch_character("giyu") is True
        assert ctx.voice_manager.is_speaking is False
        assert fake_backend.stop_calls >= 1

        # 5. Manual speak for Giyu uses Giyu's independent profile, and hide_buddy stops it cleanly
        assert ctx.speak_message_for_active_character("Stay focused.") is True
        assert ctx.voice_manager.is_speaking is True
        assert fake_backend.calls[-1]["preferred_gender"] == "male"
        ctx.hide_buddy()
        assert ctx.voice_manager.is_speaking is False
        assert ctx.chat_window.isVisible() is False

        # Validate Settings validate_settings_dict preserves valid voice defaults cleanly
        clean = validate_settings_dict({"voice_volume": 9.0, "voice_character_overrides": "bad"})
        assert clean["voice_volume"] == 1.0
        assert clean["voice_character_overrides"] == {}
    finally:
        ctx._shutdown_runtime_components()
        shutdown_logging()
        assert fake_backend.shutdown_calls >= 1
