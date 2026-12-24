"""Offline, context-aware conversational reply & proactive variety engine."""

from __future__ import annotations

import random
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.interaction.events import InteractionCategory
from desktop_buddy.personality.models import PersonalityProfile
from desktop_buddy.personality.selector import ResponseSelector

if TYPE_CHECKING:
    from desktop_buddy.interaction.mood import CompanionMood

_WORD_RE = re.compile(r"[a-z0-9']+")

PROACTIVE_SUBCATEGORIES: tuple[str, ...] = (
    "proactive_curiosity",
    "proactive_affection",
    "proactive_play_invite",
    "proactive_checkin",
    "proactive_focus_cheer",
    "proactive_sleep_reminder",
    "proactive_quiet_company",
    "proactive_followup",
    "buddy_initiated",
)


@dataclass(frozen=True)
class ConversationReply:
    """Structured offline companion response with mood and animation guidance."""

    text: str
    category: InteractionCategory
    preferred_animation: str
    intent_tag: str
    visual_feedback: str = ""
    engine_mood: str = ""
    engine_source: str = ""
    relationship_tier: str = ""
    fallback_reason: str = ""
    response_metadata: Mapping[str, Any] | None = None


def time_of_day_bucket(now_local: datetime | None = None) -> str:
    """Return coarse wall-clock time bucket without telemetry."""
    hour = (now_local or datetime.now()).hour
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "late_night"


def _extract_tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def classify_user_intent(message: str) -> tuple[str, InteractionCategory, str, str]:
    """Classify user chat message locally into intent, category, animation, and visual effect."""
    cleaned = message.strip().lower()
    tokens = _extract_tokens(cleaned)

    # Multi-word & emotional priority matching before generic fallbacks.
    if any(p in cleaned for p in ("how are you", "how r u", "your mood", "feeling today", "what are you doing", "whatcha doing")):
        return "mood_status", InteractionCategory.CONVERSATION_REPLY, AnimationState.TALKING.value, "warm_wave"

    if tokens & {"bye", "goodnight", "sleepy", "exhausted", "nap", "bedtime", "sleep"}:
        return "sleepy_chat", InteractionCategory.CONVERSATION_REPLY, AnimationState.SLEEPING.value, ""

    if tokens & {"sad", "stressed", "anxious", "upset", "lonely", "down", "rough", "cry", "overwhelmed", "tired", "bad"} or any(
        p in cleaned for p in ("hard day", "bad day", "not okay", "feel awful")
    ):
        return "comfort", InteractionCategory.NEGATIVE_SHARE, AnimationState.SAD.value, "empathy"

    if tokens & {"hug", "huggy", "cuddle", "squeeze", "squish"} or any(
        p in cleaned for p in ("love you", "love u", "miss you", "missed you")
    ):
        return "affection_hug", InteractionCategory.HUG, AnimationState.HUGGING.value, "warm_hug"

    if tokens & {"pet", "pat", "boop", "headpat"}:
        return "affection_pet", InteractionCategory.PET, AnimationState.HAPPY.value, "blush_pet"

    if tokens & {"cute", "adorable", "pretty", "sweet", "cutie", "awesome", "smart", "best"} and "i " not in f" {cleaned}":
        return "compliment", InteractionCategory.COMPLIMENT, AnimationState.LISTENING.value, "happy_blush"

    if tokens & {"yay", "woohoo", "passed", "won", "finished", "done", "completed", "celebrate", "victory"} or any(
        p in cleaned for p in ("good news", "got the job", "nailed it")
    ):
        return "celebrate", InteractionCategory.POSITIVE_SHARE, AnimationState.EXCITED.value, "celebrate"

    if tokens & {"play", "game", "bored", "fun", "joke", "entertain"}:
        return "playful", InteractionCategory.PLAY, AnimationState.EXCITED.value, "playful_hop"

    if tokens & {"study", "studying", "work", "working", "coding", "code", "homework", "focus", "busy", "meeting", "deadline"}:
        return "focus_work", InteractionCategory.ENCOURAGEMENT, AnimationState.WATCHING.value, ""

    if tokens & {"thanks", "thank", "ty", "thx"}:
        return "gratitude", InteractionCategory.COMPLIMENT, AnimationState.HAPPY.value, "happy_blush"

    if tokens & {"hi", "hello", "hey", "heyy", "heyyy", "yo", "hola", "morning", "afternoon", "evening"} and len(tokens) <= 4:
        return "greeting", InteractionCategory.GREETING, AnimationState.TALKING.value, "warm_wave"

    if "?" in cleaned or (tokens & {"what", "why", "how", "when", "where", "tell", "think"}):
        return "curious_question", InteractionCategory.CONVERSATION_REPLY, AnimationState.THINKING.value, ""

    return "general_chat", InteractionCategory.CONVERSATION_REPLY, AnimationState.TALKING.value, ""


class OfflineConversationEngine:
    """Context-aware offline dialogue & weighted proactive message coordinator."""

    def __init__(self, selector: ResponseSelector | None = None, rng: random.Random | None = None) -> None:
        self._selector = selector or ResponseSelector(rng=rng)
        self._rng = rng or self._selector._rng

    def select_proactive_category_and_text(
        self,
        profile: PersonalityProfile,
        *,
        mood: CompanionMood | str,
        user_name: str,
        buddy_display_name: str,
        user_activity_state: str,
        is_typing: bool = False,
        is_focus_active: bool = False,
        recent_messages: Sequence[str] = (),
        recent_categories: Sequence[str] = (),
        now_local: datetime | None = None,
    ) -> tuple[str, str]:
        """Choose a weighted, non-repetitive proactive category & line matching live context."""
        mood_val = str(getattr(mood, "value", mood) or "calm").strip().lower()
        tod = time_of_day_bucket(now_local)
        weights: dict[str, float] = {
            "proactive_curiosity": 1.6,
            "proactive_affection": 1.4,
            "proactive_play_invite": 1.1,
            "proactive_checkin": 1.5,
            "proactive_quiet_company": 1.2,
            "proactive_followup": 1.1,
            "proactive_focus_cheer": 0.4,
            "proactive_sleep_reminder": 0.3,
            "buddy_initiated": 0.8,
        }

        if tod == "morning":
            weights["proactive_checkin"] += 1.4
            weights["greeting"] = 1.1
        elif tod == "late_night":
            weights["proactive_sleep_reminder"] += 2.6
            weights["proactive_quiet_company"] += 1.8
            weights["proactive_play_invite"] *= 0.35
        elif tod == "evening":
            weights["proactive_quiet_company"] += 1.2
            weights["proactive_affection"] += 1.0

        if mood_val == "sleepy":
            weights["proactive_sleep_reminder"] += 2.2
            weights["proactive_quiet_company"] += 2.0
            weights["proactive_play_invite"] *= 0.3
        elif mood_val in {"bored", "playful"}:
            weights["proactive_play_invite"] += 2.2
            weights["proactive_curiosity"] += 1.4
        elif mood_val == "curious":
            weights["proactive_curiosity"] += 2.2
            weights["proactive_followup"] += 1.4
        elif mood_val in {"shy", "happy", "excited"}:
            weights["proactive_affection"] += 1.8
        elif mood_val in {"sad", "frustrated"}:
            weights["proactive_quiet_company"] += 2.0
            weights["proactive_play_invite"] *= 0.4

        if is_focus_active or is_typing or user_activity_state == "active_working":
            weights["proactive_focus_cheer"] += 1.6 if is_focus_active or is_typing else 0.7
            weights["proactive_quiet_company"] += 1.1

        # Strongly downweight any proactive category already shown in last 3 bubbles.
        recent_tail = set(recent_categories[-3:])
        eligible: list[tuple[str, float]] = []
        for cat, base_w in weights.items():
            if cat not in profile.responses_by_category and cat != "buddy_initiated":
                continue
            w = base_w * (0.12 if cat in recent_tail else 1.0)
            if w > 0:
                eligible.append((cat, w))

        if not eligible:
            chosen_cat = "buddy_initiated"
        else:
            cats = [c for c, _ in eligible]
            probs = [w for _, w in eligible]
            chosen_cat = self._rng.choices(cats, weights=probs, k=1)[0]

        line = self._selector.select_response(
            profile,
            chosen_cat,
            user_name=user_name,
            buddy_display_name=buddy_display_name,
            recent_messages=recent_messages,
            mood=mood_val,
            time_of_day=tod,
        )
        return chosen_cat, line

    def generate_reply(
        self,
        user_message: str,
        profile: PersonalityProfile,
        *,
        mood: CompanionMood | str,
        user_name: str,
        buddy_display_name: str,
        recent_messages: Sequence[str] = (),
        recent_user_messages: Sequence[str] = (),
        had_unanswered: bool = False,
        is_busy: bool = False,
        now_local: datetime | None = None,
    ) -> ConversationReply:
        """Produce a grounded, varied offline reply shaped by intent, mood, and character."""
        mood_val = str(getattr(mood, "value", mood) or "calm").strip().lower()
        intent_tag, category, anim_state, visual_fx = classify_user_intent(user_message)
        tod = time_of_day_bucket(now_local)

        if had_unanswered and "reconnected" in profile.responses_by_category:
            line = self._selector.select_response(
                profile,
                "reconnected",
                user_name=user_name,
                buddy_display_name=buddy_display_name,
                recent_messages=recent_messages,
                mood=mood_val,
                time_of_day=tod,
            )
            return ConversationReply(
                text=line,
                category=InteractionCategory.GREETING,
                preferred_animation=AnimationState.HAPPY.value,
                intent_tag="reconnected",
                visual_feedback="warm_wave",
            )

        if intent_tag == "mood_status":
            mood_line = self._mood_status_reply(profile, mood_val, user_name=user_name, buddy_display_name=buddy_display_name, recent_messages=recent_messages, tod=tod)
            return ConversationReply(
                text=mood_line,
                category=category,
                preferred_animation=anim_state,
                intent_tag=intent_tag,
                visual_feedback=visual_fx,
            )

        if intent_tag == "sleepy_chat" and "chat_sleepy" in profile.responses_by_category:
            cat_key = "chat_sleepy"
        elif intent_tag == "gratitude" and "chat_thanks" in profile.responses_by_category:
            cat_key = "chat_thanks"
        elif intent_tag == "curious_question" and "chat_curious_reply" in profile.responses_by_category:
            cat_key = "chat_curious_reply"
        elif intent_tag == "general_chat":
            if is_busy and "busy_confirmed" in profile.responses_by_category:
                cat_key = "busy_confirmed"
            elif recent_user_messages and "proactive_followup" in profile.responses_by_category and len(recent_messages) % 3 == 1:
                cat_key = "proactive_followup"
            else:
                cat_key = category.value
        else:
            cat_key = category.value

        line = self._selector.select_response(
            profile,
            cat_key,
            user_name=user_name,
            buddy_display_name=buddy_display_name,
            recent_messages=recent_messages,
            mood=mood_val,
            time_of_day=tod,
        )
        return ConversationReply(
            text=line,
            category=category,
            preferred_animation=anim_state,
            intent_tag=intent_tag,
            visual_feedback=visual_fx,
        )

    def _mood_status_reply(
        self,
        profile: PersonalityProfile,
        mood_val: str,
        *,
        user_name: str,
        buddy_display_name: str,
        recent_messages: Sequence[str],
        tod: str,
    ) -> str:
        specific_key = f"chat_mood_{mood_val}"
        if specific_key in profile.responses_by_category:
            return self._selector.select_response(
                profile,
                specific_key,
                user_name=user_name,
                buddy_display_name=buddy_display_name,
                recent_messages=recent_messages,
                mood=mood_val,
                time_of_day=tod,
            )
        if "chat_mood_status" in profile.responses_by_category:
            return self._selector.select_response(
                profile,
                "chat_mood_status",
                user_name=user_name,
                buddy_display_name=buddy_display_name,
                recent_messages=recent_messages,
                mood=mood_val,
                time_of_day=tod,
            )
        clean_user = user_name.strip() or "friend"
        return f"Right now I'm feeling {mood_val} hanging out with you, {clean_user}!"
