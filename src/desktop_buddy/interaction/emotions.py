"""Explicit mapping from interaction categories to character emotional states."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from desktop_buddy.animation.animation_state import (
    AnimationState,
    normalize_animation_state,
    resolve_fallback_state,
)
from desktop_buddy.interaction.events import InteractionCategory


@dataclass(frozen=True)
class EmotionSpec:
    """Emotion transition and bubble timing rules for an interaction category."""

    preferred_state: AnimationState
    fallback_state: AnimationState = AnimationState.IDLE
    restore_to_idle_after_ms: int | None = None
    bubble_duration_ms: int = 3600
    visual_feedback: str = ""


EMOTION_MAPPINGS: dict[InteractionCategory, EmotionSpec] = {
    InteractionCategory.GREETING: EmotionSpec(
        preferred_state=AnimationState.TALKING,
        fallback_state=AnimationState.HAPPY,
        restore_to_idle_after_ms=2600,
        bubble_duration_ms=3600,
        visual_feedback="warm_wave",
    ),
    InteractionCategory.PET: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=2600,
        bubble_duration_ms=3600,
        visual_feedback="blush_pet",
    ),
    InteractionCategory.HUG: EmotionSpec(
        preferred_state=AnimationState.HUGGING,
        fallback_state=AnimationState.EXCITED,
        restore_to_idle_after_ms=2800,
        bubble_duration_ms=4000,
        visual_feedback="warm_hug",
    ),
    InteractionCategory.PLAY: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.EXCITED,
        restore_to_idle_after_ms=2600,
        bubble_duration_ms=3600,
        visual_feedback="playful_hop",
    ),
    InteractionCategory.CLICK: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=2800,
        visual_feedback="perk_up",
    ),
    InteractionCategory.COMPLIMENT: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=3800,
        visual_feedback="happy_blush",
    ),
    InteractionCategory.CONVERSATION_START: EmotionSpec(
        preferred_state=AnimationState.LISTENING,
        fallback_state=AnimationState.THINKING,
        restore_to_idle_after_ms=12000,
        bubble_duration_ms=0,
        visual_feedback="listening",
    ),
    InteractionCategory.CONVERSATION_REPLY: EmotionSpec(
        preferred_state=AnimationState.TALKING,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=3800,
        bubble_duration_ms=4200,
        visual_feedback="chatting",
    ),
    InteractionCategory.POSITIVE_SHARE: EmotionSpec(
        preferred_state=AnimationState.EXCITED,
        fallback_state=AnimationState.HAPPY,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=4200,
        visual_feedback="celebrate",
    ),
    InteractionCategory.NEGATIVE_SHARE: EmotionSpec(
        preferred_state=AnimationState.SAD,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=4200,
        bubble_duration_ms=4400,
        visual_feedback="empathy",
    ),
    InteractionCategory.ENCOURAGEMENT: EmotionSpec(
        preferred_state=AnimationState.TALKING,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=3600,
        bubble_duration_ms=4200,
        visual_feedback="cheering",
    ),
    InteractionCategory.BUDDY_INITIATED: EmotionSpec(
        preferred_state=AnimationState.TALKING,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=3400,
        bubble_duration_ms=4000,
        visual_feedback="friendly_checkin",
    ),
    InteractionCategory.UNANSWERED_PROMPT: EmotionSpec(
        preferred_state=AnimationState.SAD,
        fallback_state=AnimationState.THINKING,
        restore_to_idle_after_ms=4000,
        bubble_duration_ms=4600,
        visual_feedback="empathy",
    ),
    InteractionCategory.BUSY_CONFIRMED: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=2200,
        bubble_duration_ms=3400,
        visual_feedback="warm_wave",
    ),
    InteractionCategory.ACTIVITY_SLEEP: EmotionSpec(
        preferred_state=AnimationState.SLEEPING,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=0,
        visual_feedback="sleeping",
    ),
    InteractionCategory.USER_RETURNED: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=3400,
        visual_feedback="wake_greeting",
    ),
    InteractionCategory.UTILITY_TIMER_START: EmotionSpec(
        preferred_state=AnimationState.TALKING,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=3200,
        bubble_duration_ms=3400,
        visual_feedback="timer_set",
    ),
    InteractionCategory.UTILITY_TIMER_DONE: EmotionSpec(
        preferred_state=AnimationState.EXCITED,
        fallback_state=AnimationState.HAPPY,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=4800,
        visual_feedback="timer_done",
    ),
    InteractionCategory.UTILITY_ALARM_DONE: EmotionSpec(
        preferred_state=AnimationState.EXCITED,
        fallback_state=AnimationState.HAPPY,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=4800,
        visual_feedback="alarm_done",
    ),
    InteractionCategory.UTILITY_FOCUS_START: EmotionSpec(
        preferred_state=AnimationState.THINKING,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=4500,
        bubble_duration_ms=3400,
        visual_feedback="focus_start",
    ),
    InteractionCategory.UTILITY_FOCUS_DONE: EmotionSpec(
        preferred_state=AnimationState.EXCITED,
        fallback_state=AnimationState.HAPPY,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=4500,
        visual_feedback="focus_done",
    ),
    InteractionCategory.UTILITY_BREAK_START: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=3800,
        visual_feedback="break_start",
    ),
    InteractionCategory.UTILITY_BREAK_DONE: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=4200,
        visual_feedback="break_done",
    ),
    InteractionCategory.UTILITY_BREAK_REMINDER: EmotionSpec(
        preferred_state=AnimationState.TALKING,
        fallback_state=AnimationState.HAPPY,
        restore_to_idle_after_ms=4000,
        bubble_duration_ms=5200,
        visual_feedback="break_reminder",
    ),
    InteractionCategory.UTILITY_TASK_COMPLETE: EmotionSpec(
        preferred_state=AnimationState.HAPPY,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=3600,
        visual_feedback="task_done",
    ),
    InteractionCategory.DISMISS: EmotionSpec(
        preferred_state=AnimationState.IDLE,
        fallback_state=AnimationState.IDLE,
        restore_to_idle_after_ms=None,
        bubble_duration_ms=0,
        visual_feedback="",
    ),
}


_RIG_NATIVE_CATEGORY_STATES: dict[InteractionCategory, str] = {
    InteractionCategory.PET: "petting",
    InteractionCategory.PLAY: "playing",
    InteractionCategory.GREETING: "waving",
}


def resolve_emotion_and_state(
    category: InteractionCategory,
    supported_states: Sequence[str],
    *,
    profile_overrides: Mapping[str, str] | None = None,
) -> tuple[str, EmotionSpec]:
    """Select an approved character animation state respecting manifest capabilities."""
    spec = EMOTION_MAPPINGS.get(category, EMOTION_MAPPINGS[InteractionCategory.GREETING])
    supported_set = {normalize_animation_state(state) for state in supported_states}

    candidates: list[str] = []
    if profile_overrides:
        override = profile_overrides.get(category.value)
        if override:
            candidates.append(normalize_animation_state(override))
    rig_native = _RIG_NATIVE_CATEGORY_STATES.get(category)
    if rig_native and rig_native in supported_set:
        candidates.append(rig_native)
    candidates.append(spec.preferred_state.value)
    candidates.append(spec.fallback_state.value)
    candidates.append(AnimationState.IDLE.value)

    if not supported_set:
        return spec.preferred_state.value, spec

    for candidate in candidates:
        resolved = resolve_fallback_state(candidate, supported_set)
        if resolved is not None:
            return resolved, spec

    return next(iter(supported_set)), spec
