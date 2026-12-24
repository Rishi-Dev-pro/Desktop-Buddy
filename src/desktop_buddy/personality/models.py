"""Structured, UI-independent personality profile schemas."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ConversationChoice:
    """Compact companion-oriented conversation topic offered in the Talk strip."""

    choice_id: str
    label: str
    interaction_category: str
    prompt_tag: str = ""


@dataclass(frozen=True)
class PersonalityProfile:
    """Immutable character personality definition decoupled from UI and Qt timers."""

    character_id: str
    default_display_name: str
    traits: tuple[str, ...]
    tone_summary: str
    responses_by_category: Mapping[str, tuple[str, ...]]
    conversation_choices: tuple[ConversationChoice, ...] = ()
    emotion_overrides: Mapping[str, str] = field(default_factory=dict)
    proactive_frequency_multiplier: float = 1.0

    def templates_for(self, category: str) -> tuple[str, ...]:
        """Return candidate message templates for ``category``, falling back to general friendly lines."""
        normalized = str(category).strip().lower()
        direct = self.responses_by_category.get(normalized)
        if direct:
            return tuple(direct)
        for fallback_key in ("encouragement", "greeting", "click"):
            fallback = self.responses_by_category.get(fallback_key)
            if fallback:
                return tuple(fallback)
        return ("Hi {user_or_friend}! I'm {buddy_name}.",)


@dataclass(frozen=True)
class TypeScriptPersonalityMeta:
    """UI-safe descriptive metadata and deterministic preview sample for a TypeScript personality."""

    profile_id: str
    display_name: str
    label: str
    summary: str
    tone: str
    sample_preview: str


@dataclass(frozen=True)
class ResolvedPersonalityRouting:
    """Authoritative separation of visual character, TypeScript profile, and Python fallback."""

    visual_character_id: str
    configured_setting: str
    manifest_profile_id: str | None
    resolved_ts_profile_id: str | None
    python_profile: PersonalityProfile
    resolution_source: str
    character_identity: Mapping[str, object] = field(default_factory=dict)

    @property
    def uses_ts_engine(self) -> bool:
        """Return True when a validated TypeScript personality profile is targeted."""
        return self.resolved_ts_profile_id is not None
