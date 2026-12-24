"""Structured interaction event models and reaction payloads."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class InteractionCategory(StrEnum):
    """Canonical companion interaction categories."""

    GREETING = "greeting"
    PET = "pet"
    HUG = "hug"
    PLAY = "play"
    CLICK = "click"
    COMPLIMENT = "compliment"
    CONVERSATION_START = "conversation_start"
    CONVERSATION_REPLY = "conversation_reply"
    POSITIVE_SHARE = "positive_share"
    NEGATIVE_SHARE = "negative_share"
    ENCOURAGEMENT = "encouragement"
    BUDDY_INITIATED = "buddy_initiated"
    UNANSWERED_PROMPT = "unanswered_prompt"
    BUSY_CONFIRMED = "busy_confirmed"
    ACTIVITY_SLEEP = "activity_sleep"
    USER_RETURNED = "user_returned"
    UTILITY_TIMER_START = "utility_timer_start"
    UTILITY_TIMER_DONE = "utility_timer_done"
    UTILITY_ALARM_DONE = "utility_alarm_done"
    UTILITY_FOCUS_START = "utility_focus_start"
    UTILITY_FOCUS_DONE = "utility_focus_done"
    UTILITY_BREAK_START = "utility_break_start"
    UTILITY_BREAK_DONE = "utility_break_done"
    UTILITY_BREAK_REMINDER = "utility_break_reminder"
    UTILITY_TASK_COMPLETE = "utility_task_complete"
    DISMISS = "dismiss"


class InteractionSource(StrEnum):
    """Origin of an interaction event."""

    USER = "user"
    BUDDY = "buddy"
    SYSTEM = "system"


def normalize_interaction_category(value: str | InteractionCategory) -> InteractionCategory | None:
    """Safely parse an interaction category string; return None when unsupported."""
    if isinstance(value, InteractionCategory):
        return value
    cleaned = str(value).strip().lower()
    for member in InteractionCategory:
        if member.value == cleaned:
            return member
    return None


@dataclass(frozen=True)
class InteractionEvent:
    """Structured representation of something happening between user and buddy."""

    category: str | InteractionCategory
    source: InteractionSource = InteractionSource.USER
    topic_tag: str = ""
    dismissed_category: str = ""
    force: bool = False
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class InteractionReaction:
    """Outcome calculated by the interaction engine for a single event."""

    accepted: bool
    category: str = ""
    rejection_reason: str = ""
    animation_state: str = ""
    animation_accepted: bool = False
    followup_state: str | None = None
    bubble_text: str = ""
    bubble_duration_ms: int = 0
    show_bubble: bool = False
    cooldown_seconds: float = 0.0
    record_history: bool = False
    visual_feedback: str = ""
    engine_source: str = ""
    fallback_reason: str = ""
