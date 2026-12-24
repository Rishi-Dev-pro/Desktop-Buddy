"""Validated consumer and mapping for Phase 03 CharacterResponseMetadata."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from desktop_buddy.animation.animation_state import AnimationState

VALID_EMOTIONS: frozenset[str] = frozenset(
    {
        "happy",
        "excited",
        "calm",
        "curious",
        "shy",
        "embarrassed",
        "sad",
        "concerned",
        "frustrated",
        "surprised",
        "sleepy",
        "playful",
    }
)

VALID_REACTION_EVENTS: frozenset[str] = frozenset(
    {
        "happy_greeting",
        "warm_wave",
        "excited_cheer",
        "gentle_empathy",
        "calm_listen",
        "curious_tilt",
        "shy_blush",
        "playful_smirk",
        "dry_glare",
        "sleepy_blink",
        "proud_nod",
        "affection_sparkle",
        "mischievous_grin",
        "clumsy_stumble",
        "quiet_presence",
        "safety_stepback",
    }
)

_EXPRESSION_ALIAS_MAP: dict[str, str] = {
    "happy": "happy",
    "excited": "excited",
    "calm": "calm",
    "curious": "curious",
    "shy": "shy",
    "embarrassed": "embarrassed",
    "sad": "sad",
    "concerned": "comforting",
    "comforting": "comforting",
    "frustrated": "frustrated",
    "angry": "frustrated",
    "surprised": "surprised",
    "sleepy": "sleepy",
    "playful": "playful",
    "teasing": "playful",
    "wry": "playful",
    "warm": "happy",
    "proud": "happy",
    "neutral": "calm",
}

_REACTION_TO_RIG_STATE: dict[str, tuple[str, str]] = {
    "happy_greeting": (AnimationState.HAPPY.value, "warm_wave"),
    "warm_wave": ("waving", "warm_wave"),
    "excited_cheer": (AnimationState.EXCITED.value, "celebrate"),
    "gentle_empathy": ("comforting", ""),
    "calm_listen": (AnimationState.LISTENING.value, ""),
    "curious_tilt": ("head_tilt", ""),
    "shy_blush": ("shy", "happy_blush"),
    "playful_smirk": ("head_tilt", ""),
    "dry_glare": ("frustrated", ""),
    "sleepy_blink": (AnimationState.SLEEPING.value, ""),
    "proud_nod": ("nodding", ""),
    "affection_sparkle": (AnimationState.HAPPY.value, "happy_blush"),
    "mischievous_grin": (AnimationState.HAPPY.value, "playful_hop"),
    "clumsy_stumble": ("hopping", "playful_hop"),
    "quiet_presence": (AnimationState.IDLE.value, ""),
    "safety_stepback": ("calm", ""),
}

_EMOTION_TO_FALLBACK_STATE: dict[str, str] = {
    "happy": AnimationState.HAPPY.value,
    "excited": AnimationState.EXCITED.value,
    "calm": "calm",
    "curious": "curious",
    "shy": "shy",
    "embarrassed": "embarrassed",
    "sad": AnimationState.SAD.value,
    "concerned": "comforting",
    "frustrated": "frustrated",
    "surprised": "surprised",
    "sleepy": AnimationState.SLEEPING.value,
    "playful": "head_tilt",
}


@dataclass(frozen=True)
class ValidatedResponseMetadata:
    """Sanitized Phase 03 response metadata bound strictly to one active character."""

    character_id: str
    emotion: str
    expression: str
    intensity: float
    reaction: str
    reaction_tag: str = ""

    @property
    def dedupe_key(self) -> tuple[str, str, str, str]:
        """Return compact signature used to suppress redundant back-to-back repeats."""
        return (self.character_id, self.emotion, self.expression, self.reaction)


@dataclass(frozen=True)
class MappedMetadataVisualReaction:
    """Concrete visual instruction resolved from validated Phase 03 metadata."""

    rig_state: str
    expression: str
    intensity: float
    visual_feedback: str
    signature: tuple[str, str, str, str]


def validate_response_metadata(
    raw_metadata: Any,
    *,
    active_character_id: str | None,
) -> ValidatedResponseMetadata | None:
    """Validate incoming Phase 03 metadata strictly; return None if invalid or for another character."""
    if not isinstance(raw_metadata, Mapping):
        return None
    active_id = str(active_character_id or "").strip().lower()
    char_id = str(raw_metadata.get("characterId") or "").strip().lower()
    if not active_id or not char_id or char_id != active_id:
        return None

    emotion = str(raw_metadata.get("emotion") or "").strip().lower()
    reaction = str(raw_metadata.get("reaction") or "").strip().lower()
    if emotion not in VALID_EMOTIONS or reaction not in VALID_REACTION_EVENTS:
        return None

    raw_intensity = raw_metadata.get("intensity", 0.5)
    if isinstance(raw_intensity, bool) or not isinstance(raw_intensity, (int, float)):
        return None
    intensity = float(raw_intensity)
    if not math.isfinite(intensity) or intensity < 0.0 or intensity > 1.0:
        return None

    raw_expr = str(raw_metadata.get("expression") or "").strip().lower()
    if len(raw_expr) > 48:
        raw_expr = raw_expr[:48]
    raw_tag = str(raw_metadata.get("reactionTag") or "").strip()
    if len(raw_tag) > 64 or any(ord(ch) < 32 for ch in raw_tag):
        return None

    normalized_expr = _EXPRESSION_ALIAS_MAP.get(raw_expr, _EXPRESSION_ALIAS_MAP.get(emotion, "calm"))
    return ValidatedResponseMetadata(
        character_id=char_id,
        emotion=emotion,
        expression=normalized_expr,
        intensity=max(0.1, min(1.0, intensity)),
        reaction=reaction,
        reaction_tag=raw_tag,
    )


def map_metadata_to_rig_reaction(metadata: ValidatedResponseMetadata) -> MappedMetadataVisualReaction:
    """Convert validated Phase 03 metadata onto a rig state, expression, and micro-effect."""
    tag = metadata.reaction_tag.lower()
    if any(token in tag for token in ("laugh", "giggle", "chuckle")):
        rig_state, feedback = ("laughing", "celebrate")
    else:
        rig_state, feedback = _REACTION_TO_RIG_STATE.get(
            metadata.reaction,
            (_EMOTION_TO_FALLBACK_STATE.get(metadata.emotion, AnimationState.IDLE.value), ""),
        )
    return MappedMetadataVisualReaction(
        rig_state=rig_state,
        expression=metadata.expression,
        intensity=metadata.intensity,
        visual_feedback=feedback,
        signature=metadata.dedupe_key,
    )
