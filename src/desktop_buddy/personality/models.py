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
