"""Bounded speech queue, per-character voice configuration, and lifecycle synchronization."""

from __future__ import annotations

import logging
import uuid
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from PySide6.QtCore import QObject, QTimer, Signal

from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.voice.backend import InstalledVoiceInfo, QtTextToSpeechBackend
from desktop_buddy.voice.profiles import (
    DEFAULT_VOICE_SPEECH_MODE,
    DEFAULT_VOICE_VOLUME,
    SUPPORTED_VOICE_SPEECH_MODES,
    clamp_pitch,
    clamp_rate,
    clamp_volume,
    get_character_voice_profile,
    sanitize_speech_text,
)

logger = logging.getLogger("desktop_buddy.voice.manager")

MAX_SPEECH_QUEUE_SIZE: int = 5


class VoiceBackendProtocol(Protocol):
    """Testable backend abstraction for offline TTS synthesis."""

    speech_started: Any
    speech_completed: Any
    speech_failed: Any

    def is_available(self) -> bool: ...
    def engine_name(self) -> str: ...
    def unavailable_reason(self) -> str: ...
    def available_voices(self) -> list[InstalledVoiceInfo]: ...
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
    ) -> int: ...
    def stop(self) -> None: ...
    def shutdown(self) -> None: ...


@dataclass(frozen=True)
class SpeechRequest:
    """Single queued or active offline speech utterance."""

    request_id: str
    raw_text: str
    spoken_text: str
    character_id: str
    source: str  # "manual" | "auto" | "preview"
    voice_name: str | None = None
    pitch: float | None = None
    rate: float | None = None


@dataclass(frozen=True)
class ResolvedVoiceParams:
    """Resolved effective TTS voice, pitch, rate, and volume for a character."""

    character_id: str
    voice_name: str | None
    preferred_gender: str
    preferred_hints: tuple[str, ...]
    pitch: float
    rate: float
    volume: float
    style_label: str


class VoiceSpeechManager(QObject):
    """Coordinates per-character voice settings, queue/interruption, and safety guards."""

    speech_started = Signal(str, str)  # request_id, character_id
    speech_finished = Signal(str, str)  # request_id, character_id
    playback_state_changed = Signal(bool, str, int)  # is_speaking, active_text, queued_count
    speech_error = Signal(str)

    def __init__(
        self,
        *,
        backend: VoiceBackendProtocol | None = None,
        engine_preference: str = "auto",
        max_queue_size: int = MAX_SPEECH_QUEUE_SIZE,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._backend: VoiceBackendProtocol = backend or QtTextToSpeechBackend(
            engine_preference=engine_preference,
            parent=self,
        )
        self._max_queue_size = max(1, int(max_queue_size))
        self._queue: deque[SpeechRequest] = deque()
        self._active_request: SpeechRequest | None = None
        self._active_token: int = 0
        self._shutting_down: bool = False
        self._dispatching: bool = False
        self._sync_completed_token: int = 0
        self._sync_failed: tuple[int, str] | None = None

        # Runtime settings & policy gates
        self._voice_enabled: bool = True
        self._auto_speak_replies: bool = False
        self._speech_mode: str = DEFAULT_VOICE_SPEECH_MODE
        self._volume: float = DEFAULT_VOICE_VOLUME
        self._character_overrides: dict[str, dict[str, Any]] = {}

        self._quiet_mode: bool = False
        self._busy_mode: bool = False
        self._dnd_enabled: bool = False
        self._in_quiet_hours: bool = False
        self._companion_paused: bool = False
        self._buddy_visible: bool = True

        self._drain_timer = QTimer(self)
        self._drain_timer.setSingleShot(True)
        self._drain_timer.setInterval(0)
        self._drain_timer.timeout.connect(self._start_next_from_queue)

        self._backend.speech_started.connect(self._on_backend_started)
        self._backend.speech_completed.connect(self._on_backend_completed)
        self._backend.speech_failed.connect(self._on_backend_failed)

    # ------------------------------------------------------------------ Introspection
    @property
    def is_available(self) -> bool:
        return bool(self._backend.is_available())

    @property
    def engine_name(self) -> str:
        return self._backend.engine_name()

    @property
    def unavailable_reason(self) -> str:
        return self._backend.unavailable_reason()

    @property
    def voice_enabled(self) -> bool:
        return self._voice_enabled

    @property
    def auto_speak_replies(self) -> bool:
        return self._auto_speak_replies

    @property
    def speech_mode(self) -> str:
        return self._speech_mode

    @property
    def volume(self) -> float:
        return self._volume

    @property
    def is_speaking(self) -> bool:
        return self._active_request is not None

    @property
    def active_request(self) -> SpeechRequest | None:
        return self._active_request

    @property
    def queued_count(self) -> int:
        return len(self._queue)

    def available_voices(self) -> list[InstalledVoiceInfo]:
        return self._backend.available_voices()

    def availability_summary(self) -> str:
        if not self.is_available:
            reason = self.unavailable_reason or "Offline TTS unavailable."
            return f"Unavailable ({reason}) — Text chat continues normally."
        voices = self.available_voices()
        eng = "Windows OneCore" if self.engine_name == "winrt" else (
            "Windows SAPI5" if self.engine_name == "sapi" else self.engine_name
        )
        return f"Ready: {eng} ({len(voices)} offline voice{'s' if len(voices) != 1 else ''})"

    # ------------------------------------------------------------------ Configuration
    def apply_settings(self, settings: Mapping[str, Any]) -> None:
        self._voice_enabled = bool(settings.get("voice_enabled", True))
        raw_auto = bool(settings.get("voice_auto_speak_replies", False))
        raw_mode = str(settings.get("voice_speech_mode", "") or "").strip().lower()
        if raw_mode not in SUPPORTED_VOICE_SPEECH_MODES:
            resolved_mode = "replies_only" if raw_auto else "off"
        elif raw_mode == "off" and raw_auto and "voice_speech_mode" not in settings:
            resolved_mode = "replies_only"
        else:
            resolved_mode = raw_mode
        self._speech_mode = resolved_mode
        self._auto_speak_replies = bool(raw_auto or resolved_mode != "off") if resolved_mode != "off" else False
        self._volume = clamp_volume(settings.get("voice_volume", DEFAULT_VOICE_VOLUME))
        raw_overrides = settings.get("voice_character_overrides")
        clean_overrides: dict[str, dict[str, Any]] = {}
        if isinstance(raw_overrides, Mapping):
            for cid, entry in raw_overrides.items():
                norm_cid = normalize_character_id(str(cid))
                if not norm_cid or not isinstance(entry, Mapping):
                    continue
                prof = get_character_voice_profile(norm_cid)
                vname = entry.get("voice_name")
                clean_vname = str(vname).strip() if isinstance(vname, str) and vname.strip() else None
                clean_overrides[norm_cid] = {
                    "voice_name": clean_vname,
                    "pitch": clamp_pitch(entry.get("pitch", prof.default_pitch), default=prof.default_pitch),
                    "rate": clamp_rate(entry.get("rate", prof.default_rate), default=prof.default_rate),
                }
        self._character_overrides = clean_overrides
        if not self._voice_enabled and self.is_speaking:
            self.stop_and_clear()

    def update_runtime_policy(
        self,
        *,
        quiet_mode: bool | None = None,
        busy_mode: bool | None = None,
        dnd_enabled: bool | None = None,
        in_quiet_hours: bool | None = None,
        companion_paused: bool | None = None,
        buddy_visible: bool | None = None,
    ) -> None:
        if quiet_mode is not None:
            self._quiet_mode = bool(quiet_mode)
        if busy_mode is not None:
            self._busy_mode = bool(busy_mode)
        if dnd_enabled is not None:
            self._dnd_enabled = bool(dnd_enabled)
        if in_quiet_hours is not None:
            self._in_quiet_hours = bool(in_quiet_hours)
        if companion_paused is not None:
            self._companion_paused = bool(companion_paused)
        if buddy_visible is not None:
            self._buddy_visible = bool(buddy_visible)

        if (self._companion_paused or not self._buddy_visible) and (
            self.is_speaking or self._queue
        ):
            self.stop_and_clear()

    def resolve_voice_params(
        self,
        character_id: str | None,
        *,
        override_voice_name: str | None = None,
        override_pitch: float | None = None,
        override_rate: float | None = None,
    ) -> ResolvedVoiceParams:
        norm_cid = normalize_character_id(character_id) or "default_buddy"
        profile = get_character_voice_profile(norm_cid)
        saved = self._character_overrides.get(norm_cid, {})
        voice_name = (
            override_voice_name
            if override_voice_name is not None
            else saved.get("voice_name")
        )
        pitch = clamp_pitch(
            override_pitch if override_pitch is not None else saved.get("pitch", profile.default_pitch),
            default=profile.default_pitch,
        )
        rate = clamp_rate(
            override_rate if override_rate is not None else saved.get("rate", profile.default_rate),
            default=profile.default_rate,
        )
        return ResolvedVoiceParams(
            character_id=norm_cid,
            voice_name=voice_name,
            preferred_gender=profile.preferred_gender,
            preferred_hints=profile.preferred_voice_hints,
            pitch=pitch,
            rate=rate,
            volume=self._volume,
            style_label=profile.style_label,
        )

    # ------------------------------------------------------------------ Speech Dispatch
    def allows_auto_speech(self) -> bool:
        return (
            not self._shutting_down
            and self.is_available
            and self._voice_enabled
            and (self._speech_mode in {"replies_only", "all"} or self._auto_speak_replies)
            and not self._quiet_mode
            and not self._busy_mode
            and not self._dnd_enabled
            and not self._in_quiet_hours
            and not self._companion_paused
            and self._buddy_visible
        )

    def allows_proactive_speech(self) -> bool:
        return self.allows_auto_speech() and self._speech_mode == "all"

    def speak(
        self,
        text: str,
        *,
        character_id: str = "default_buddy",
        source: str = "manual",
        interrupt: bool | None = None,
        voice_name: str | None = None,
        pitch: float | None = None,
        rate: float | None = None,
    ) -> bool:
        """Queue or immediately speak ``text`` for ``character_id`` asynchronously."""
        if self._shutting_down or not self._voice_enabled or not self.is_available:
            return False
        if source == "auto" and not self.allows_auto_speech():
            return False
        if source == "proactive" and not self.allows_proactive_speech():
            return False

        spoken = sanitize_speech_text(text)
        if not spoken:
            return False

        norm_cid = normalize_character_id(character_id) or "default_buddy"
        should_interrupt = source in {"manual", "preview"} if interrupt is None else bool(interrupt)

        # Duplicate prevention across active & queued speech
        dedupe_key = (norm_cid, spoken.casefold())
        if not should_interrupt:
            if (
                self._active_request is not None
                and (self._active_request.character_id, self._active_request.spoken_text.casefold()) == dedupe_key
            ):
                return False
            for queued in self._queue:
                if (queued.character_id, queued.spoken_text.casefold()) == dedupe_key:
                    return False

        req = SpeechRequest(
            request_id=uuid.uuid4().hex[:10],
            raw_text=str(text),
            spoken_text=spoken,
            character_id=norm_cid,
            source=source,
            voice_name=voice_name,
            pitch=pitch,
            rate=rate,
        )

        if should_interrupt:
            self._queue.clear()
            if self._active_request is not None:
                self._finish_active_without_drain()
                self._backend.stop()
            self._queue.appendleft(req)
            return self._start_next_from_queue()

        # Bounded FIFO queue: drop oldest queued item cleanly if saturated.
        while len(self._queue) >= self._max_queue_size:
            self._queue.popleft()
        self._queue.append(req)
        self._emit_state()

        if self._active_request is None:
            return self._start_next_from_queue()
        return True

    def speak_auto_reply(self, text: str, *, character_id: str) -> bool:
        """Speak an automatic chat reply only when all user-policy gates allow."""
        return self.speak(text, character_id=character_id, source="auto", interrupt=False)

    def speak_proactive(self, text: str, *, character_id: str, category: str = "") -> bool:
        """Speak a proactive companion bubble/poke/greeting only in ``all`` speech mode."""
        del category
        return self.speak(text, character_id=character_id, source="proactive", interrupt=False)

    def preview_character_voice(
        self,
        character_id: str,
        *,
        voice_name: str | None = None,
        pitch: float | None = None,
        rate: float | None = None,
    ) -> bool:
        """Speak the curated sample line for ``character_id`` with optional temporary overrides."""
        profile = get_character_voice_profile(character_id)
        return self.speak(
            profile.sample_line,
            character_id=profile.character_id,
            source="preview",
            interrupt=True,
            voice_name=voice_name,
            pitch=pitch,
            rate=rate,
        )

    def stop(self) -> None:
        """Stop currently playing speech immediately (preserving queued state? No, user Stop halts playback)."""
        self.stop_and_clear()

    def stop_and_clear(self) -> None:
        """Stop active playback immediately, flush queue cleanly, and notify listeners."""
        self._drain_timer.stop()
        self._queue.clear()
        had_active = self._active_request is not None
        self._finish_active_without_drain()
        self._backend.stop()
        if not had_active:
            self._emit_state()

    def handle_character_switched(self, _new_character_id: str) -> None:
        """Stop any previous character's speech cleanly during companion switch."""
        if self.is_speaking or self._queue:
            self.stop_and_clear()

    def shutdown(self) -> None:
        """Release backend audio handles and timers cleanly on exit."""
        self._shutting_down = True
        self.stop_and_clear()
        self._backend.shutdown()

    # ------------------------------------------------------------------ Internals
    def _emit_state(self) -> None:
        active_txt = self._active_request.raw_text if self._active_request is not None else ""
        self.playback_state_changed.emit(self.is_speaking, active_txt, len(self._queue))

    def _finish_active_without_drain(self) -> None:
        prev = self._active_request
        self._active_request = None
        self._active_token = 0
        if prev is not None:
            self.speech_finished.emit(prev.request_id, prev.character_id)
            self._emit_state()

    def _start_next_from_queue(self) -> bool:
        if self._shutting_down or not self._voice_enabled or self._active_request is not None:
            return False
        if not self._queue:
            self._emit_state()
            return False

        req = self._queue.popleft()
        params = self.resolve_voice_params(
            req.character_id,
            override_voice_name=req.voice_name,
            override_pitch=req.pitch,
            override_rate=req.rate,
        )
        self._active_request = req
        self._dispatching = True
        self._sync_completed_token = 0
        self._sync_failed = None
        try:
            token = self._backend.speak(
                req.spoken_text,
                voice_name=params.voice_name,
                preferred_gender=params.preferred_gender,
                preferred_hints=params.preferred_hints,
                pitch=params.pitch,
                rate=params.rate,
                volume=params.volume,
            )
        finally:
            self._dispatching = False
        if token <= 0:
            self._active_request = None
            self._active_token = 0
            self.speech_error.emit(self.unavailable_reason or "Offline speech unavailable.")
            self._emit_state()
            return False

        self._active_token = token
        self.speech_started.emit(req.request_id, req.character_id)
        self._emit_state()
        if self._sync_failed is not None and self._sync_failed[0] == token:
            reason = self._sync_failed[1]
            self._sync_failed = None
            self._on_backend_failed(token, reason)
        elif self._sync_completed_token == token:
            self._sync_completed_token = 0
            self._on_backend_completed(token)
        return True

    def _on_backend_started(self, token: int) -> None:
        if token != self._active_token or self._active_request is None:
            return
        self._emit_state()

    def _on_backend_completed(self, token: int) -> None:
        if self._dispatching and token > 0:
            self._sync_completed_token = token
            return
        if token != self._active_token or self._active_request is None:
            return
        self._finish_active_without_drain()
        if not self._shutting_down and self._queue:
            self._drain_timer.start()

    def _on_backend_failed(self, token: int, reason: str) -> None:
        if self._dispatching and token > 0:
            self._sync_failed = (token, reason)
            return
        if token != self._active_token or self._active_request is None:
            return
        self._finish_active_without_drain()
        self.speech_error.emit(reason)
        if not self._shutting_down and self._queue:
            self._drain_timer.start()
