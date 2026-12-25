"""Offline per-character Windows voice synthesis package."""

from desktop_buddy.voice.backend import InstalledVoiceInfo, QtTextToSpeechBackend
from desktop_buddy.voice.manager import (
    MAX_SPEECH_QUEUE_SIZE,
    ResolvedVoiceParams,
    SpeechRequest,
    VoiceBackendProtocol,
    VoiceSpeechManager,
)
from desktop_buddy.voice.profiles import (
    CHARACTER_VOICE_PROFILES,
    DEFAULT_VOICE_SPEECH_MODE,
    DEFAULT_VOICE_VOLUME,
    MAX_VOICE_PITCH,
    MAX_VOICE_RATE,
    MIN_VOICE_PITCH,
    MIN_VOICE_RATE,
    SUPPORTED_VOICE_SPEECH_MODES,
    CharacterVoiceProfile,
    clamp_pitch,
    clamp_rate,
    clamp_volume,
    get_character_voice_profile,
    sanitize_speech_text,
)

__all__ = [
    "CHARACTER_VOICE_PROFILES",
    "DEFAULT_VOICE_SPEECH_MODE",
    "DEFAULT_VOICE_VOLUME",
    "MAX_SPEECH_QUEUE_SIZE",
    "MAX_VOICE_PITCH",
    "MAX_VOICE_RATE",
    "MIN_VOICE_PITCH",
    "MIN_VOICE_RATE",
    "SUPPORTED_VOICE_SPEECH_MODES",
    "CharacterVoiceProfile",
    "InstalledVoiceInfo",
    "QtTextToSpeechBackend",
    "ResolvedVoiceParams",
    "SpeechRequest",
    "VoiceBackendProtocol",
    "VoiceSpeechManager",
    "clamp_pitch",
    "clamp_rate",
    "clamp_volume",
    "get_character_voice_profile",
    "sanitize_speech_text",
]
