"""Structured companion interaction events, emotion mapping, context, and controller."""

from desktop_buddy.interaction.context import (
    InteractionContextManager,
    PreferencePolicy,
    get_preference_policy,
)
from desktop_buddy.interaction.controller import InteractionController
from desktop_buddy.interaction.emotions import EMOTION_MAPPINGS, EmotionSpec, resolve_emotion_and_state
from desktop_buddy.interaction.events import (
    InteractionCategory,
    InteractionEvent,
    InteractionReaction,
    InteractionSource,
    normalize_interaction_category,
)
from desktop_buddy.interaction.history import (
    ConversationHistoryStore,
    InteractionRecord,
    should_record_interaction,
)

__all__ = [
    "ConversationHistoryStore",
    "EMOTION_MAPPINGS",
    "EmotionSpec",
    "InteractionCategory",
    "InteractionContextManager",
    "InteractionController",
    "InteractionEvent",
    "InteractionReaction",
    "InteractionRecord",
    "InteractionSource",
    "PreferencePolicy",
    "get_preference_policy",
    "normalize_interaction_category",
    "resolve_emotion_and_state",
    "should_record_interaction",
]
