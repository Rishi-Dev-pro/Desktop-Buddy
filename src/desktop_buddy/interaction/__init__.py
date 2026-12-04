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
from desktop_buddy.interaction.mood import (
    CompanionMood,
    MoodEngine,
    MoodSnapshot,
    MoodTendency,
    normalize_mood_sensitivity,
    tendency_for_character,
)
from desktop_buddy.interaction.tracker import (
    SUPPORTED_BUSY_DURATIONS_MINUTES,
    BusyModeManager,
    BusyStatus,
    UnansweredTracker,
)

__all__ = [
    "BusyModeManager",
    "BusyStatus",
    "CompanionMood",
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
    "MoodEngine",
    "MoodSnapshot",
    "MoodTendency",
    "PreferencePolicy",
    "SUPPORTED_BUSY_DURATIONS_MINUTES",
    "UnansweredTracker",
    "get_preference_policy",
    "normalize_interaction_category",
    "normalize_mood_sensitivity",
    "resolve_emotion_and_state",
    "should_record_interaction",
    "tendency_for_character",
]
