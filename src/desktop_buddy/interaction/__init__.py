"""Structured companion interaction events, emotion mapping, context, and controller."""

from desktop_buddy.interaction.context import (
    InteractionContextManager,
    PreferencePolicy,
    get_preference_policy,
)
from desktop_buddy.interaction.controller import InteractionController
from desktop_buddy.interaction.emotions import (
    EMOTION_MAPPINGS,
    EmotionSpec,
    resolve_emotion_and_state,
)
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
from desktop_buddy.interaction.interaction_memory import (
    InteractionMemorySnapshot,
    InteractionMemoryTracker,
)
from desktop_buddy.interaction.mood import (
    CompanionMood,
    MoodEngine,
    MoodSnapshot,
    MoodTendency,
    normalize_mood_sensitivity,
    tendency_for_character,
)
from desktop_buddy.interaction.motion_planner import (
    MOTION_REACTION_STATES,
    MotionReactionPlanner,
)
from desktop_buddy.interaction.motion_profiles import (
    EXPANSION_MOTION_PROFILES,
    CharacterMotionProfile,
    get_character_motion_profile,
    get_neutral_motion_profile,
    list_expansion_motion_profiles,
)
from desktop_buddy.interaction.motion_reaction import (
    MotionBehaviorHook,
    MotionReactionDecision,
    MotionReactionInterface,
)
from desktop_buddy.interaction.motion_tracker import (
    DesktopMotionTracker,
    MotionClassifierConfig,
    MotionDirection,
    MotionEvent,
    MotionEventType,
)
from desktop_buddy.interaction.screen_position import (
    PositionEvaluation,
    ScreenPositionContext,
    analyze_screen_position,
    evaluate_position_comfort,
)
from desktop_buddy.interaction.tracker import (
    SUPPORTED_BUSY_DURATIONS_MINUTES,
    BusyModeManager,
    BusyStatus,
    UnansweredTracker,
)

__all__ = [
    "EMOTION_MAPPINGS",
    "EXPANSION_MOTION_PROFILES",
    "MOTION_REACTION_STATES",
    "SUPPORTED_BUSY_DURATIONS_MINUTES",
    "BusyModeManager",
    "BusyStatus",
    "CharacterMotionProfile",
    "CompanionMood",
    "ConversationHistoryStore",
    "DesktopMotionTracker",
    "EmotionSpec",
    "InteractionCategory",
    "InteractionContextManager",
    "InteractionController",
    "InteractionEvent",
    "InteractionMemorySnapshot",
    "InteractionMemoryTracker",
    "InteractionReaction",
    "InteractionRecord",
    "InteractionSource",
    "MoodEngine",
    "MoodSnapshot",
    "MoodTendency",
    "MotionBehaviorHook",
    "MotionClassifierConfig",
    "MotionDirection",
    "MotionEvent",
    "MotionEventType",
    "MotionReactionDecision",
    "MotionReactionInterface",
    "MotionReactionPlanner",
    "PositionEvaluation",
    "PreferencePolicy",
    "ScreenPositionContext",
    "UnansweredTracker",
    "analyze_screen_position",
    "evaluate_position_comfort",
    "get_character_motion_profile",
    "get_neutral_motion_profile",
    "get_preference_policy",
    "list_expansion_motion_profiles",
    "normalize_interaction_category",
    "normalize_mood_sensitivity",
    "resolve_emotion_and_state",
    "should_record_interaction",
    "tendency_for_character",
]
