"""Offline Windows TTS backend wrapping PySide6.QtTextToSpeech with graceful fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from desktop_buddy.voice.profiles import clamp_pitch, clamp_rate, clamp_volume

logger = logging.getLogger("desktop_buddy.voice.backend")

try:
    from PySide6.QtTextToSpeech import QTextToSpeech, QVoice

    _HAS_QT_TTS = True
except (ImportError, OSError):  # pragma: no cover - defensive when QtTextToSpeech addon unavailable
    QTextToSpeech = None  # type: ignore[assignment,misc]
    QVoice = None  # type: ignore[assignment,misc]
    _HAS_QT_TTS = False


@dataclass(frozen=True)
class InstalledVoiceInfo:
    """Metadata describing an installed offline OS speech voice."""

    voice_id: str
    name: str
    locale: str
    gender: str


def _gender_label(raw_gender: object) -> str:
    txt = str(raw_gender or "").strip().lower()
    if "female" in txt:
        return "female"
    if "male" in txt:
        return "male"
    return "neutral"


class QtTextToSpeechBackend(QObject):
    """Non-blocking offline voice synthesizer backed by PySide6.QtTextToSpeech.

    Tries native offline Windows engines in order (`winrt`, `sapi`) unless an
    explicit engine name (such as `mock` in automated tests) is supplied.
    Never downloads cloud models, makes network requests, or raises on failure.
    """

    speech_started = Signal(int)
    speech_completed = Signal(int)
    speech_failed = Signal(int, str)

    def __init__(
        self,
        *,
        engine_preference: str = "auto",
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._engine_preference = str(engine_preference or "auto").strip().lower()
        self._tts: QTextToSpeech | None = None  # type: ignore[valid-type]
        self._engine_name: str = "unavailable"
        self._unavailable_reason: str = ""
        self._qvoices: dict[str, object] = {}
        self._voices: list[InstalledVoiceInfo] = []
        self._active_token: int = 0
        self._speaking_token: int = 0
        self._token_seq: int = 0
        self._signals_connected: bool = False
        self._initialize_engine()

    def _initialize_engine(self) -> None:
        if not _HAS_QT_TTS or QTextToSpeech is None:
            self._unavailable_reason = "PySide6.QtTextToSpeech module is not installed."
            return

        try:
            installed_engines = [str(e) for e in QTextToSpeech.availableEngines()]
        except (RuntimeError, OSError, TypeError) as exc:
            self._unavailable_reason = f"Could not query speech engines ({type(exc).__name__})."
            return

        if self._engine_preference == "none":
            self._unavailable_reason = "Voice backend disabled."
            return

        if self._engine_preference == "auto":
            candidates = [e for e in ("winrt", "sapi") if e in installed_engines]
            if not candidates:
                candidates = [e for e in installed_engines if e != "mock"]
        else:
            candidates = [self._engine_preference] if self._engine_preference in installed_engines else []

        if not candidates:
            self._unavailable_reason = "No compatible offline Windows speech engine is available."
            return

        for eng in candidates:
            try:
                tts = QTextToSpeech(eng, self)
                state = tts.state()
                if state == QTextToSpeech.State.Error:
                    tts.deleteLater()
                    continue
                qvoices = list(tts.availableVoices())
                if not qvoices:
                    tts.deleteLater()
                    continue
                self._tts = tts
                self._engine_name = eng
                self._unavailable_reason = ""
                self._qvoices.clear()
                self._voices.clear()
                for qv in qvoices:
                    name = str(qv.name()).strip()
                    if not name:
                        continue
                    key = name.casefold()
                    if key in self._qvoices:
                        continue
                    self._qvoices[key] = qv
                    loc = str(qv.locale().name()) if qv.locale() is not None else ""
                    self._voices.append(
                        InstalledVoiceInfo(
                            voice_id=name,
                            name=name,
                            locale=loc,
                            gender=_gender_label(qv.gender()),
                        )
                    )
                tts.stateChanged.connect(self._on_tts_state_changed)
                tts.errorOccurred.connect(self._on_tts_error)
                self._signals_connected = True
                logger.info(
                    "Initialized offline TTS engine '%s' with %d installed voice(s).",
                    self._engine_name,
                    len(self._voices),
                )
                return
            except (RuntimeError, OSError, TypeError, ValueError) as exc:
                logger.warning("Failed initializing TTS engine '%s' (%s).", eng, type(exc).__name__)

        self._unavailable_reason = "No installed offline system speech voices found on this device."

    def is_available(self) -> bool:
        return self._tts is not None and bool(self._voices)

    def engine_name(self) -> str:
        return self._engine_name

    def unavailable_reason(self) -> str:
        return self._unavailable_reason

    def available_voices(self) -> list[InstalledVoiceInfo]:
        return list(self._voices)

    def _resolve_qvoice(
        self,
        *,
        voice_name: str | None,
        preferred_gender: str,
        preferred_hints: tuple[str, ...],
    ) -> object | None:
        if voice_name:
            direct = self._qvoices.get(voice_name.strip().casefold())
            if direct is not None:
                return direct
        for hint in preferred_hints:
            h = hint.casefold()
            for info in self._voices:
                if h in info.name.casefold():
                    return self._qvoices.get(info.name.casefold())
        for info in self._voices:
            if info.gender == preferred_gender:
                return self._qvoices.get(info.name.casefold())
        if self._voices:
            return self._qvoices.get(self._voices[0].name.casefold())
        return None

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
        """Start synthesizing ``text`` asynchronously; returns >0 token or 0 on failure."""
        if self._tts is None or QTextToSpeech is None:
            return 0
        clean = str(text or "").strip()
        if not clean:
            return 0

        self.stop()
        self._token_seq += 1
        token = self._token_seq
        self._active_token = token
        self._speaking_token = 0

        try:
            qvoice = self._resolve_qvoice(
                voice_name=voice_name,
                preferred_gender=preferred_gender,
                preferred_hints=preferred_hints,
            )
            if qvoice is not None:
                self._tts.setVoice(qvoice)  # type: ignore[arg-type]
            self._tts.setVolume(clamp_volume(volume))
            self._tts.setPitch(clamp_pitch(pitch))
            self._tts.setRate(clamp_rate(rate))
            self._tts.say(clean)
            # If the backend entered Speaking synchronously inside say(), ensure token tracking reflects it.
            if self._tts.state() == QTextToSpeech.State.Speaking and self._speaking_token != token:
                self._speaking_token = token
                self.speech_started.emit(token)
            return token
        except (RuntimeError, OSError, TypeError, ValueError) as exc:
            self._active_token = 0
            self._speaking_token = 0
            self.speech_failed.emit(token, f"Speech synthesis failed ({type(exc).__name__}).")
            return 0

    def stop(self) -> None:
        """Stop active utterance cleanly without leaking signals to upcoming speech."""
        self._active_token = 0
        self._speaking_token = 0
        if self._tts is None or QTextToSpeech is None:
            return
        try:
            if self._tts.state() in (QTextToSpeech.State.Speaking, QTextToSpeech.State.Paused):
                self._tts.stop(QTextToSpeech.BoundaryHint.Immediate)
        except (RuntimeError, OSError, TypeError):
            pass

    def shutdown(self) -> None:
        """Stop synthesis and detach signals cleanly on application exit."""
        self.stop()
        if self._tts is not None and self._signals_connected:
            self._signals_connected = False
            try:
                self._tts.stateChanged.disconnect(self._on_tts_state_changed)
            except (RuntimeError, TypeError):
                pass
            try:
                self._tts.errorOccurred.disconnect(self._on_tts_error)
            except (RuntimeError, TypeError):
                pass

    def _on_tts_state_changed(self, state: object) -> None:
        if QTextToSpeech is None:
            return
        token = self._active_token
        if token <= 0:
            return
        if state == QTextToSpeech.State.Speaking:
            if self._speaking_token != token:
                self._speaking_token = token
                self.speech_started.emit(token)
        elif state == QTextToSpeech.State.Ready:
            if self._speaking_token == token:
                self._active_token = 0
                self._speaking_token = 0
                self.speech_completed.emit(token)
        elif state == QTextToSpeech.State.Error:
            self._active_token = 0
            self._speaking_token = 0
            self.speech_failed.emit(token, "Audio speech engine reported an error.")

    def _on_tts_error(self, _reason: object, error_string: str) -> None:
        token = self._active_token
        if token <= 0:
            return
        self._active_token = 0
        self._speaking_token = 0
        self.speech_failed.emit(token, str(error_string or "Offline speech playback failed."))
