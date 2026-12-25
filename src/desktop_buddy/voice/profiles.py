"""Per-character offline voice profiles and natural speech text sanitization."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from desktop_buddy.characters.catalog import normalize_character_id

MIN_VOICE_PITCH: float = -0.50
MAX_VOICE_PITCH: float = 0.50
MIN_VOICE_RATE: float = -0.50
MAX_VOICE_RATE: float = 0.50
DEFAULT_VOICE_VOLUME: float = 0.85
MAX_SPOKEN_CHARS: int = 600
DEFAULT_VOICE_SPEECH_MODE: str = "off"
SUPPORTED_VOICE_SPEECH_MODES: tuple[str, ...] = ("off", "replies_only", "all")

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_STAGE_ACTION_RE = re.compile(r"(?<!\*)\*(?!\*)([^*\r\n\s][^*\r\n]{0,88}?)(?<!\*)\*(?!\*)")
_MARKDOWN_DECORATION_RE = re.compile(r"[`*_#>|]+")
_EMOJI_SYMBOLS_RE = re.compile(r"[\U00010000-\U0010FFFF\u2600-\u27BF]+")
_KAOMOJI_PAREN_RE = re.compile(r"\([^\w\s]{2,14}\)")
_TILDE_RUN_RE = re.compile(r"~+")
_MULTI_PUNCT_RE = re.compile(r"([!?.,])\1{2,}")
_PUNCT_COMMA_BEFORE_END_RE = re.compile(r",\s*([!?.,])")
_WHITESPACE_RE = re.compile(r"\s+")

_PHONETIC_CUE_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bara\s+ara\b[~!.]*", re.IGNORECASE), "ah-rah ah-rah,"),
    (re.compile(r"\bara\b~+", re.IGNORECASE), "ah-rah,"),
    (re.compile(r"\bmm-hm+\b", re.IGNORECASE), "mm-hm"),
    (re.compile(r"\bmmph\b", re.IGNORECASE), "mm-hm"),
    (re.compile(r"\bm+h+\b", re.IGNORECASE), "mm-hm"),
    (re.compile(r"\bhmm-hmm\b", re.IGNORECASE), "mm-hm"),
    (re.compile(r"\bhmm+\b", re.IGNORECASE), "hm"),
    (re.compile(r"\bkyaa+\b", re.IGNORECASE), "kya"),
    (re.compile(r"\bwaaa+\b", re.IGNORECASE), "wah"),
)


@dataclass(frozen=True)
class CharacterVoiceProfile:
    """Personality-aligned offline speech synthesis profile for a companion."""

    character_id: str
    preferred_gender: str  # "female" | "male" | "neutral"
    preferred_voice_hints: tuple[str, ...]
    default_pitch: float
    default_rate: float
    style_label: str
    sample_line: str


def clamp_pitch(value: float, *, default: float = 0.0) -> float:
    """Clamp pitch offset cleanly into [-0.50, 0.50]."""
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(MIN_VOICE_PITCH, min(MAX_VOICE_PITCH, round(num, 2)))


def clamp_rate(value: float, *, default: float = 0.0) -> float:
    """Clamp speaking rate offset cleanly into [-0.50, 0.50]."""
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(MIN_VOICE_RATE, min(MAX_VOICE_RATE, round(num, 2)))


def clamp_volume(value: float, *, default: float = DEFAULT_VOICE_VOLUME) -> float:
    """Clamp speech playback volume cleanly into [0.0, 1.0]."""
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(0.0, min(1.0, round(num, 2)))


def sanitize_speech_text(text: str) -> str:
    """Clean companion dialogue into natural, speakable plain text for offline TTS.

    Strips inline stage actions like ``*happy hop*`` rather than reading them aloud,
    and softens expressive interjections phonetically only for synthesis.
    """
    cleaned = _CONTROL_CHARS_RE.sub(" ", str(text or ""))
    cleaned = _EMOJI_SYMBOLS_RE.sub(" ", cleaned)
    cleaned = _KAOMOJI_PAREN_RE.sub(" ", cleaned)
    cleaned = _STAGE_ACTION_RE.sub(" ", cleaned)
    cleaned = _MARKDOWN_DECORATION_RE.sub(" ", cleaned)
    for pattern, repl in _PHONETIC_CUE_REPLACEMENTS:
        cleaned = pattern.sub(repl, cleaned)
    cleaned = _TILDE_RUN_RE.sub(",", cleaned)
    cleaned = _MULTI_PUNCT_RE.sub(r"\1", cleaned)
    cleaned = _PUNCT_COMMA_BEFORE_END_RE.sub(r"\1", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" ,")
    if len(cleaned) > MAX_SPOKEN_CHARS:
        cutoff = cleaned.rfind(" ", 0, MAX_SPOKEN_CHARS)
        cleaned = (cleaned[:cutoff] if cutoff > 80 else cleaned[:MAX_SPOKEN_CHARS]).rstrip(" ,;") + "."
    return cleaned


CHARACTER_VOICE_PROFILES: dict[str, CharacterVoiceProfile] = {
    "default_buddy": CharacterVoiceProfile(
        character_id="default_buddy",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Eva", "Samantha", "Anne"),
        default_pitch=0.22,
        default_rate=0.04,
        style_label="Warm, bright, friendly cadence",
        sample_line="Hi there! I am right beside you whenever you want a cozy chat or focus sprint.",
    ),
    "byte": CharacterVoiceProfile(
        character_id="byte",
        preferred_gender="male",
        preferred_voice_hints=("Mark", "David", "George", "Bob"),
        default_pitch=0.08,
        default_rate=0.14,
        style_label="Crisp, brisk, attentive cadence",
        sample_line="Systems nominal and standing by. Let us tackle our next goal cleanly.",
    ),
    "bubbles": CharacterVoiceProfile(
        character_id="bubbles",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.34,
        default_rate=0.12,
        style_label="Upbeat, bubbly, enthusiastic cadence",
        sample_line="Yay! Everything feels bouncy today. Want to celebrate a small win together?",
    ),
    "boo": CharacterVoiceProfile(
        character_id="boo",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.12,
        default_rate=-0.16,
        style_label="Soft, gentle, unhurried cadence",
        sample_line="I am floating quietly right here with you. Take all the time you need.",
    ),
    "cutie_gadhi": CharacterVoiceProfile(
        character_id="cutie_gadhi",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.28,
        default_rate=-0.04,
        style_label="Affectionate, shy-warm cadence",
        sample_line="Oh, hello! I am really glad we get to spend some quiet time together today.",
    ),
    "shinobu": CharacterVoiceProfile(
        character_id="shinobu",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Susan", "Catherine", "Eva", "Anne"),
        default_pitch=0.18,
        default_rate=-0.08,
        style_label="Poised, graceful, softly amused and observant cadence",
        sample_line="Ara ara~ still pushing earnestly through your tasks? A steady breath keeps everything graceful.",
    ),
    "mitsuri": CharacterVoiceProfile(
        character_id="mitsuri",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Eva", "Anne"),
        default_pitch=0.32,
        default_rate=0.08,
        style_label="Radiant, heartfelt, lively affectionate cadence",
        sample_line="Oh yay! You are doing so wonderfully today, and I am cheering for you with my whole heart!",
    ),
    "nezuko": CharacterVoiceProfile(
        character_id="nezuko",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Eva", "Anne"),
        default_pitch=0.36,
        default_rate=-0.06,
        style_label="Sweet, tender, expressive and protective cadence",
        sample_line="Mmh! Right beside you! Stay warm, take a little breather, and let us keep going together!",
    ),
    "giyu": CharacterVoiceProfile(
        character_id="giyu",
        preferred_gender="male",
        preferred_voice_hints=("David", "Mark", "George", "Bob"),
        default_pitch=-0.22,
        default_rate=-0.12,
        style_label="Low, quiet, steady cadence",
        sample_line="Focus on the next clear step. I will stay quietly nearby.",
    ),
    "tanjiro": CharacterVoiceProfile(
        character_id="tanjiro",
        preferred_gender="male",
        preferred_voice_hints=("Mark", "David", "Bob"),
        default_pitch=-0.04,
        default_rate=0.02,
        style_label="Earnest, warm, encouraging cadence",
        sample_line="Do not rush yourself too hard. One honest step at a time is plenty.",
    ),
    "obanai": CharacterVoiceProfile(
        character_id="obanai",
        preferred_gender="male",
        preferred_voice_hints=("David", "Mark", "Bob"),
        default_pitch=-0.14,
        default_rate=-0.04,
        style_label="Reserved, sharp, deliberate cadence",
        sample_line="Stay sharp and avoid careless distractions. Still, do not skip your rest.",
    ),
    "snowman": CharacterVoiceProfile(
        character_id="snowman",
        preferred_gender="male",
        preferred_voice_hints=("Mark", "David", "Bob"),
        default_pitch=0.16,
        default_rate=0.08,
        style_label="Lighthearted, friendly, upbeat cadence",
        sample_line="Snowy greetings! Ready for a bright, frosty sprint together?",
    ),
    "minecraft_steve": CharacterVoiceProfile(
        character_id="minecraft_steve",
        preferred_gender="male",
        preferred_voice_hints=("David", "Mark", "Bob"),
        default_pitch=-0.12,
        default_rate=0.00,
        style_label="Grounded, practical, steady cadence",
        sample_line="Inventory checked and tools ready. Let us build through the task list step by step.",
    ),
    "yuki": CharacterVoiceProfile(
        character_id="yuki",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.24,
        default_rate=-0.12,
        style_label="Tranquil, airy, unhurried winter cadence",
        sample_line="The quiet snowfall slows the whole room down. Let us breathe and begin gently.",
    ),
    "ginger": CharacterVoiceProfile(
        character_id="ginger",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.30,
        default_rate=0.16,
        style_label="Peppy, playful, quick cadence",
        sample_line="Fresh out of the bakery and ready to roll! What fun thing are we tackling next?",
    ),
    "peppermint": CharacterVoiceProfile(
        character_id="peppermint",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.20,
        default_rate=0.14,
        style_label="Brisk, lively, confident cadence",
        sample_line="Crisp focus and clean timing! Say the word whenever you want a break check.",
    ),
    "lumi": CharacterVoiceProfile(
        character_id="lumi",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.10,
        default_rate=-0.14,
        style_label="Serene, soothing, soft cadence",
        sample_line="Soft lantern light for a calm desk session. I am listening whenever you speak.",
    ),
    "holly": CharacterVoiceProfile(
        character_id="holly",
        preferred_gender="female",
        preferred_voice_hints=("Zira", "Hazel", "Anne"),
        default_pitch=0.18,
        default_rate=-0.02,
        style_label="Warm, cozy, welcoming cadence",
        sample_line="Cozy and steady makes every hour warmer. Glad to keep you company.",
    ),
}


def get_character_voice_profile(character_id: str | None) -> CharacterVoiceProfile:
    """Return curated CharacterVoiceProfile or a clean fallback for custom packs."""
    norm = normalize_character_id(character_id) or "default_buddy"
    existing = CHARACTER_VOICE_PROFILES.get(norm)
    if existing is not None:
        return existing
    return CharacterVoiceProfile(
        character_id=norm,
        preferred_gender="female",
        preferred_voice_hints=("Zira", "David", "Mark"),
        default_pitch=0.08,
        default_rate=0.00,
        style_label="Balanced offline companion voice",
        sample_line="Hello! I am glad to keep you company here on your desktop.",
    )
