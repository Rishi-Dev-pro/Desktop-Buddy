"""Extracted dialogue resolution, bubble timing, lifecycle mood, and history helpers for InteractionController (P9-A)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.interaction.emotions import EmotionSpec
from desktop_buddy.interaction.events import (
    InteractionCategory,
    InteractionEvent,
    InteractionReaction,
)
from desktop_buddy.interaction.history import (
    ConversationHistoryStore,
    should_record_interaction,
)
from desktop_buddy.interaction.mood import MoodSnapshot
from desktop_buddy.personality.conversation import (
    ConversationReply,
    OfflineConversationEngine,
)
from desktop_buddy.personality.models import PersonalityProfile
from desktop_buddy.personality.selector import ResponseSelector

if TYPE_CHECKING:
    from desktop_buddy.animation.animation_controller import AnimationController
    from desktop_buddy.interaction.context import InteractionContextManager
    from desktop_buddy.personality.node_bridge import NodePersonalityBridge

logger = logging.getLogger("desktop_buddy.interaction.chat_pipeline")

_TYPING_BLOCKED_STATES: frozenset[str] = frozenset(
    {
        AnimationState.SLEEPING.value,
        AnimationState.HUGGING.value,
        AnimationState.EXCITED.value,
        AnimationState.HAPPY.value,
        AnimationState.SAD.value,
        AnimationState.LISTENING.value,
        AnimationState.THINKING.value,
    }
)


def compute_bubble_timing(
    category: InteractionCategory,
    spec: EmotionSpec,
    context: InteractionContextManager,
) -> tuple[bool, int]:
    """Compute whether a reaction bubble should display and its duration in milliseconds."""
    if category == InteractionCategory.USER_RETURNED:
        show = context.can_show_return_greeting()
    else:
        duration_candidate = round(spec.bubble_duration_ms * context.policy.bubble_duration_multiplier)
        show = duration_candidate > 0 and context.allows_utility_bubble(category)
    duration_ms = round(spec.bubble_duration_ms * context.policy.bubble_duration_multiplier) if show else 0
    return show, max(0, duration_ms)


def resolve_event_presentation(
    category: InteractionCategory,
    target_state: str,
    spec: EmotionSpec,
    context: InteractionContextManager,
    animation_controller: AnimationController,
) -> tuple[str, bool, int]:
    """Resolve final animation state (respecting quiet/very_interactive wake policy) and bubble timing."""
    resolved_state = target_state
    if category == InteractionCategory.USER_RETURNED:
        if context.interaction_preference == "quiet":
            resolved_state = AnimationState.IDLE.value
        elif (
            context.interaction_preference == "very_interactive"
            and AnimationState.EXCITED.value in animation_controller.available_states
        ):
            resolved_state = AnimationState.EXCITED.value
    show_bubble, duration_ms = compute_bubble_timing(category, spec, context)
    return resolved_state, show_bubble, duration_ms


def resolve_followup_restore_ms(
    animation_accepted: bool,
    spec: EmotionSpec,
    category: InteractionCategory,
    target_state: str,
    animation_controller: AnimationController,
) -> int | None:
    """Resolve temporary emotion restore-to-idle duration when looping states need auto-reset."""
    if not animation_accepted or category == InteractionCategory.ACTIVITY_SLEEP:
        return None
    restore_ms = spec.restore_to_idle_after_ms
    if restore_ms is None:
        manifest = animation_controller.manifest
        anim_def = manifest.get_animation(target_state) if manifest is not None else None
        if anim_def is not None and anim_def.loop and target_state != AnimationState.IDLE.value:
            restore_ms = 2600
    return restore_ms if restore_ms is not None and restore_ms > 0 else None


def should_enter_typing_animation(
    *,
    context: InteractionContextManager,
    followup_active: bool,
    current_state: str,
) -> bool:
    """Return True when entering typing animation will not interrupt an active interaction/sleeping state."""
    return not (
        context.is_interaction_busy()
        or followup_active
        or current_state in _TYPING_BLOCKED_STATES
    )


def evaluate_mood_snapshot(
    context: InteractionContextManager,
    animation_controller: AnimationController,
    *,
    is_busy: bool,
    is_user_active: bool,
) -> MoodSnapshot:
    """Evaluate baseline mood drift against current activity and busy state."""
    return context.mood_engine.evaluate(
        is_busy=is_busy,
        is_dnd=context.dnd_enabled,
        is_focus_active=context.is_focus_active(),
        is_sleeping=(animation_controller.current_state == AnimationState.SLEEPING.value),
        is_typing=context.typing_active,
        is_user_active=is_user_active,
    )


def maybe_select_busy_ended_greeting(
    *,
    active: bool,
    context: InteractionContextManager,
    profile: PersonalityProfile,
    selector: ResponseSelector,
) -> str | None:
    """Select one polite post-busy greeting when quiet hours/DND allow it."""
    if not (
        active
        and not context.dnd_enabled
        and not context.is_in_quiet_hours()
        and context.interaction_preference != "quiet"
        and context.speech_bubbles_enabled
        and not context.is_speaking()
        and not context.chat_open
        and "busy_ended" in profile.responses_by_category
    ):
        return None
    return selector.select_response(
        profile,
        "busy_ended",
        user_name=context.user_name,
        buddy_display_name=context.buddy_display_name,
        recent_messages=context.recent_messages,
    )


def select_event_bubble_text(
    *,
    category: InteractionCategory,
    event: InteractionEvent,
    had_unanswered: bool,
    profile: PersonalityProfile,
    context: InteractionContextManager,
    selector: ResponseSelector,
    conversation_engine: OfflineConversationEngine,
) -> tuple[str, str]:
    """Select event bubble text and optional proactive subcategory from offline Python helpers."""
    if category == InteractionCategory.BUDDY_INITIATED:
        return conversation_engine.select_proactive_category_and_text(
            profile,
            mood=context.current_mood,
            user_name=context.user_name,
            buddy_display_name=context.buddy_display_name,
            user_activity_state=context.user_activity_state,
            is_typing=context.typing_active,
            is_focus_active=context.is_focus_active(),
            recent_messages=context.recent_messages,
            recent_categories=context.recent_categories,
        )
    if category == InteractionCategory.UNANSWERED_PROMPT:
        stage = int(event.metadata.get("stage", 1))
        stage_cat = f"unanswered_{min(3, max(1, stage))}"
        text = selector.select_response(
            profile,
            stage_cat if stage_cat in profile.responses_by_category else "buddy_initiated",
            user_name=context.user_name,
            buddy_display_name=context.buddy_display_name,
            recent_messages=context.recent_messages,
            mood=context.current_mood.value,
        )
        return "", text
    if had_unanswered and category == InteractionCategory.GREETING and "reconnected" in profile.responses_by_category:
        text = selector.select_response(
            profile,
            "reconnected",
            user_name=context.user_name,
            buddy_display_name=context.buddy_display_name,
            recent_messages=context.recent_messages,
            mood=context.current_mood.value,
        )
        return "", text
    text = selector.select_response(
        profile,
        category.value,
        user_name=context.user_name,
        buddy_display_name=context.buddy_display_name,
        recent_messages=context.recent_messages,
        mood=context.current_mood.value,
    )
    return "", text


def fetch_node_chat_reply(
    *,
    node_bridge: NodePersonalityBridge | None,
    used_node_eligible: bool,
    ts_profile_id: str | None,
    cleaned: str,
    context: InteractionContextManager,
    character_identity: Mapping[str, object],
    had_unanswered: bool,
    conversation_mode: str,
    character_id: str | None = None,
) -> ConversationReply | None:
    """Request a reply from the persistent Node TypeScript engine when eligible."""
    if not (used_node_eligible and ts_profile_id is not None and node_bridge is not None):
        return None
    effective_cid = normalize_character_id(character_id) or context.active_character_id
    return node_bridge.generate_reply(
        cleaned,
        profile_id=ts_profile_id,
        character_id=effective_cid,
        user_name=context.user_name,
        buddy_display_name=context.buddy_display_name,
        character_identity=character_identity,
        recent_messages=context.recent_messages,
        had_unanswered=had_unanswered,
        is_busy=context.is_busy_mode_active(),
        conversation_mode=conversation_mode,
        persist_memory=context.conversation_history_enabled,
    )


def dispatch_async_chat_worker(
    *,
    bridge: NodePersonalityBridge | None,
    req_seq: int,
    cleaned: str,
    profile_id: str,
    user_name: str,
    buddy_name: str,
    character_identity: Mapping[str, object],
    recent_messages: tuple[str, ...],
    had_unanswered: bool,
    is_busy: bool,
    on_complete: Callable[[int, str, bool, object], None],
    character_id: str | None = None,
) -> None:
    """Run async chat request on a daemon thread and invoke Qt signal callback on completion."""

    def _worker() -> None:
        reply = None
        if bridge is not None:
            reply = bridge.generate_reply(
                cleaned,
                profile_id=profile_id,
                character_id=character_id,
                user_name=user_name,
                buddy_display_name=buddy_name,
                character_identity=character_identity,
                recent_messages=recent_messages,
                had_unanswered=had_unanswered,
                is_busy=is_busy,
                conversation_mode="online",
            )
        on_complete(req_seq, cleaned, had_unanswered, reply)

    threading.Thread(target=_worker, name="desktop-buddy-online-chat", daemon=True).start()


def resolve_user_chat_reply(
    *,
    cleaned: str,
    had_unanswered: bool,
    reply: ConversationReply | None,
    used_node_eligible: bool,
    mode_wanted_online: bool,
    profile: PersonalityProfile,
    context: InteractionContextManager,
    conversation_engine: OfflineConversationEngine,
    node_bridge: NodePersonalityBridge | None,
    recent_user_messages: Sequence[str],
) -> tuple[ConversationReply, str, str, MoodSnapshot]:
    """Finalize either a TypeScript reply or Python offline fallback with synced mood snapshot."""
    fallback_reason = ""
    if reply is None:
        engine_source = "python_offline_fallback" if used_node_eligible else "python_offline_engine"
        if used_node_eligible:
            fallback_reason = (
                str(node_bridge.last_error or "node_sidecar_unavailable")
                if node_bridge is not None
                else "node_sidecar_unavailable"
            )
            logger.info(
                "Using Python offline fallback for '%s' (%s).",
                profile.character_id,
                fallback_reason,
            )
        typed_reply = conversation_engine.generate_reply(
            cleaned,
            profile,
            mood=context.current_mood,
            user_name=context.user_name,
            buddy_display_name=context.buddy_display_name,
            recent_messages=context.recent_messages,
            recent_user_messages=tuple(recent_user_messages),
            had_unanswered=had_unanswered,
            is_busy=context.is_busy_mode_active(),
        )
        snap = context.mood_engine.record_interaction(typed_reply.category, is_chat=True)
        return typed_reply, engine_source, fallback_reason, snap

    engine_source = reply.engine_source or "node_ts_engine"
    fallback_reason = reply.fallback_reason
    if mode_wanted_online and engine_source != "groq_online" and fallback_reason:
        logger.info("Groq unavailable (%s); fell back cleanly to local TypeScript engine.", fallback_reason)
    snap = context.mood_engine.sync_external_mood(
        reply.engine_mood,
        reason=reply.intent_tag,
        source=engine_source,
    )
    return reply, engine_source, fallback_reason, snap


def record_single_buddy_record(
    history_store: ConversationHistoryStore | None,
    *,
    enabled: bool,
    category: str,
    message: str,
    topic_tag: str = "",
    character_id: str = "",
) -> bool:
    """Persist one buddy event entry atomically (scoped by character_id) when history is enabled."""
    if history_store is None or not enabled:
        return False
    try:
        history_store.append(
            category=category,
            message=message,
            speaker="buddy",
            topic_tag=topic_tag,
            character_id=character_id,
        )
        return True
    except (OSError, ValueError) as exc:
        logger.warning("Failed to store conversation history (%s).", type(exc).__name__)
        return False


def record_chat_history_pair(
    history_store: ConversationHistoryStore | None,
    *,
    enabled: bool,
    cleaned_user_text: str,
    reply: ConversationReply,
    character_id: str = "",
) -> bool:
    """Persist one user + buddy chat turn atomically (scoped by character_id) when history is enabled."""
    if history_store is None or not enabled:
        return False
    try:
        history_store.append(
            category="user_chat",
            message=cleaned_user_text,
            speaker="user",
            topic_tag=reply.intent_tag,
            character_id=character_id,
        )
        history_store.append(
            category=reply.category.value,
            message=reply.text,
            speaker="buddy",
            topic_tag=reply.intent_tag,
            character_id=character_id,
        )
        return True
    except (OSError, ValueError) as exc:
        logger.warning("Failed to store chat conversation history (%s).", type(exc).__name__)
        return False


def build_and_emit_event_reaction(
    *,
    category: InteractionCategory,
    event: InteractionEvent,
    target_state: str,
    animation_accepted: bool,
    show_bubble: bool,
    duration_ms: int,
    had_unanswered: bool,
    cooldown_s: float,
    visual_feedback: str,
    profile: PersonalityProfile,
    context: InteractionContextManager,
    selector: ResponseSelector,
    conversation_engine: OfflineConversationEngine,
    history_store: ConversationHistoryStore | None,
    on_history_updated: Callable[[], None],
    on_visual_feedback: Callable[[str, int], None],
    on_bubble: Callable[[str, int, str], None],
    on_reaction: Callable[[InteractionReaction], None],
) -> InteractionReaction:
    """Select event text, update context/history, build InteractionReaction, and emit signals."""
    proactive_subcat = ""
    if not show_bubble:
        message = ""
    else:
        proactive_subcat, message = select_event_bubble_text(
            category=category,
            event=event,
            had_unanswered=had_unanswered,
            profile=profile,
            context=context,
            selector=selector,
            conversation_engine=conversation_engine,
        )

    if category == InteractionCategory.USER_RETURNED and show_bubble:
        context.record_return_greeting()

    context.record_reaction(
        category,
        bubble_text=message if show_bubble else "",
        bubble_duration_ms=duration_ms if show_bubble else 0,
    )
    if proactive_subcat:
        context._recent_categories.append(proactive_subcat)
    if category == InteractionCategory.BUDDY_INITIATED and show_bubble and not context.is_protected_for_unanswered():
        context.unanswered_tracker.mark_invitation_sent()

    recorded = record_single_buddy_record(
        history_store,
        enabled=(context.conversation_history_enabled and should_record_interaction(category.value)),
        category=category.value,
        message=message,
        topic_tag=event.topic_tag,
        character_id=context.active_character_id or profile.character_id,
    )
    if recorded:
        on_history_updated()

    reaction = InteractionReaction(
        accepted=True,
        category=category.value,
        animation_state=target_state,
        animation_accepted=animation_accepted,
        followup_state=AnimationState.IDLE.value,
        bubble_text=message,
        bubble_duration_ms=duration_ms,
        show_bubble=show_bubble,
        cooldown_seconds=cooldown_s,
        record_history=recorded,
        visual_feedback=visual_feedback,
    )
    if visual_feedback and animation_accepted and not context.dnd_enabled:
        on_visual_feedback(visual_feedback, 1650)
    if show_bubble:
        on_bubble(message, duration_ms, category.value)
    on_reaction(reaction)
    return reaction


def build_and_emit_chat_reaction(
    *,
    cleaned_user_text: str,
    typed_reply: ConversationReply,
    engine_source: str,
    fallback_reason: str,
    animation_state: str,
    animation_accepted: bool,
    context: InteractionContextManager,
    history_store: ConversationHistoryStore | None,
    on_history_updated: Callable[[], None],
    on_visual_feedback: Callable[[str, int], None],
    on_bubble: Callable[[str, int, str], None],
    on_chat_reply: Callable[[InteractionReaction], None],
    on_reaction: Callable[[InteractionReaction], None],
) -> InteractionReaction:
    """Record user/buddy chat pair, assemble InteractionReaction, and emit UI signals."""
    duration_ms = 0 if context.chat_open else 3800
    context.record_reaction(typed_reply.category, bubble_text=typed_reply.text, bubble_duration_ms=duration_ms)
    recorded = record_chat_history_pair(
        history_store,
        enabled=context.conversation_history_enabled,
        cleaned_user_text=cleaned_user_text,
        reply=typed_reply,
        character_id=context.active_character_id,
    )
    if recorded:
        on_history_updated()

    show_bubble = not context.chat_open and context.speech_bubbles_enabled
    reaction = InteractionReaction(
        accepted=True,
        category=typed_reply.category.value,
        animation_state=animation_state,
        animation_accepted=animation_accepted,
        followup_state=AnimationState.IDLE.value,
        bubble_text=typed_reply.text,
        bubble_duration_ms=duration_ms,
        show_bubble=show_bubble,
        record_history=recorded,
        visual_feedback=typed_reply.visual_feedback,
        engine_source=engine_source,
        fallback_reason=fallback_reason,
    )
    if typed_reply.visual_feedback and animation_accepted and not context.dnd_enabled:
        on_visual_feedback(typed_reply.visual_feedback, 1550)
    if show_bubble:
        on_bubble(typed_reply.text, 3800, typed_reply.category.value)
    on_chat_reply(reaction)
    on_reaction(reaction)
    return reaction


def compute_proactive_interval_ms(
    context: InteractionContextManager,
    profile: PersonalityProfile,
    *,
    startup_phase_pending: bool,
) -> int | None:
    """Compute bounded proactive tick delay in milliseconds, or None when paused/disabled."""
    policy = context.policy
    if not policy.proactive_enabled or not context.proactive_interactions_enabled:
        return None
    multiplier = max(0.25, min(1.5, float(profile.proactive_frequency_multiplier)))
    if policy.preference == "quiet":
        # Personality never increases proactive interruptions when user chose quiet mode.
        multiplier = min(1.0, multiplier)
    base_ms = policy.proactive_startup_delay_ms if startup_phase_pending else policy.proactive_interval_ms
    scaled_ms = (base_ms * context.cooldown_scale) / multiplier
    return max(1000, round(scaled_ms))
