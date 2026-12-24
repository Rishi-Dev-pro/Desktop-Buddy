"""Extracted typing, dismissal, routing sync, and lifecycle tick helpers for InteractionController (P9-A)."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.interaction.chat_pipeline import (
    evaluate_mood_snapshot,
    maybe_select_busy_ended_greeting,
    record_single_buddy_record,
)
from desktop_buddy.interaction.events import (
    InteractionCategory,
    InteractionEvent,
    InteractionReaction,
    InteractionSource,
)
from desktop_buddy.interaction.history import ConversationHistoryStore
from desktop_buddy.interaction.mood import MoodSnapshot
from desktop_buddy.interaction.tracker import BusyStatus
from desktop_buddy.personality.models import (
    PersonalityProfile,
    ResolvedPersonalityRouting,
)
from desktop_buddy.personality.node_bridge import (
    NODE_ENGINE_PROFILE_IDS,
    NodePersonalityBridge,
)
from desktop_buddy.personality.selector import ResponseSelector

if TYPE_CHECKING:
    from desktop_buddy.animation.animation_controller import AnimationController
    from desktop_buddy.interaction.context import InteractionContextManager

_DISMISS_RESET_STATES: frozenset[str] = frozenset(
    {
        AnimationState.TALKING.value,
        AnimationState.THINKING.value,
        AnimationState.LISTENING.value,
        AnimationState.SAD.value,
    }
)


def resolve_engine_source_label(
    *,
    node_bridge: NodePersonalityBridge | None,
    ts_profile_id: str | None,
    online_enabled: bool = False,
    conversation_mode: str = "offline",
    online_consent_granted: bool = False,
    include_online_mode: bool = False,
) -> str:
    """Compute honest engine source label without duplicating bridge eligibility branches."""
    eligible = (
        node_bridge is not None
        and ts_profile_id is not None
        and ts_profile_id in NODE_ENGINE_PROFILE_IDS
    )
    if eligible and node_bridge is not None and node_bridge.is_available:
        if include_online_mode and online_enabled and conversation_mode == "online" and online_consent_granted:
            return "groq_online_or_node"
        return "node_ts_engine"
    if eligible:
        return "python_offline_fallback"
    return "python_offline_engine"


def apply_personality_routing_sync(
    *,
    routing: ResolvedPersonalityRouting,
    preserve_context: bool,
    recent_user_messages: deque[str],
    context: InteractionContextManager,
    node_bridge: NodePersonalityBridge | None,
    prev_character_id: str | None = None,
    session_snapshots: dict[str, dict[str, Any]] | None = None,
) -> MoodSnapshot:
    """Sync isolated per-character runtime buffers, Node sidecar character/profile, and mood snapshot."""
    ts_profile_id = routing.resolved_ts_profile_id
    py_profile = routing.python_profile
    clean_prev = normalize_character_id(prev_character_id)
    new_cid = normalize_character_id(routing.visual_character_id) or clean_prev or DEFAULT_CHARACTER_ID
    switched_character = clean_prev is not None and new_cid != clean_prev

    if switched_character:
        if session_snapshots is not None and clean_prev:
            session_snapshots[clean_prev] = {
                "recent_user_messages": list(recent_user_messages),
                "context_state": context.export_character_session_state(),
            }
        recent_user_messages.clear()
        restored = session_snapshots.get(new_cid) if session_snapshots is not None else None
        if isinstance(restored, dict):
            recent_user_messages.extend(
                str(m) for m in restored.get("recent_user_messages", ()) if isinstance(m, str)
            )
            ctx_snap = restored.get("context_state")
            mood_snap = context.restore_character_session_state(
                ctx_snap if isinstance(ctx_snap, dict) else None,
                character_id=new_cid,
                profile=py_profile,
            )
        else:
            mood_snap = context.restore_character_session_state(
                None,
                character_id=new_cid,
                profile=py_profile,
            )
        if node_bridge is not None and node_bridge.is_running:
            node_bridge.set_character(new_cid, ts_profile_id)
        return mood_snap

    context.set_active_character_id(new_cid)
    if not preserve_context:
        recent_user_messages.clear()
        context.clear_recent_memory()
        if node_bridge is not None and node_bridge.is_running:
            node_bridge.clear_context(preserve_durable_memory=True, character_id=new_cid)
    if (
        node_bridge is not None
        and ts_profile_id is not None
        and ts_profile_id in NODE_ENGINE_PROFILE_IDS
        and node_bridge.is_running
    ):
        node_bridge.set_character(new_cid, ts_profile_id)
    if context.is_busy_mode_active():
        return context.mood_engine.apply_busy_or_calm_state(reason="busy_mode")
    return context.mood_engine.set_character(new_cid, py_profile)


def run_typing_started(
    *,
    active: bool,
    is_playing_typing: bool,
    followup_active: bool,
    context: InteractionContextManager,
    animation_controller: AnimationController,
    should_enter_fn: Callable[[str], bool],
    on_mood: Callable[[MoodSnapshot], None],
    on_visual_feedback: Callable[[str, int], None],
) -> tuple[bool, bool]:
    """Handle typing started; return `(accepted, new_is_playing_typing_state)`."""
    if not context.typing_reaction_enabled or context.dnd_enabled or not active:
        return False, is_playing_typing
    context.set_runtime_flags(typing_active=True)
    on_mood(context.mood_engine.mark_meaningful_activity(reason="typing"))

    cur = animation_controller.current_state
    resolved_typing = animation_controller.resolve_state(AnimationState.TYPING.value)
    if (
        is_playing_typing
        and resolved_typing
        and cur == resolved_typing
        and not context.is_interaction_busy()
        and not followup_active
    ):
        on_visual_feedback("typing_tap", 1100)
        return True, True

    if not should_enter_fn(cur):
        return False, is_playing_typing

    accepted = animation_controller.request_state(AnimationState.TYPING)
    if accepted:
        on_visual_feedback("typing_tap", 1100)
        return True, True
    return False, is_playing_typing


def run_typing_stopped(
    *,
    was_playing_typing: bool,
    followup_active: bool,
    context: InteractionContextManager,
    animation_controller: AnimationController,
    on_visual_feedback: Callable[[str, int], None],
) -> bool:
    """Handle typing stopped and restore cleanly to idle when no temporary reaction is active."""
    context.set_runtime_flags(typing_active=False)
    if not was_playing_typing or followup_active or context.is_interaction_busy():
        return False
    cur = animation_controller.current_state
    resolved_typing = animation_controller.resolve_state(AnimationState.TYPING.value)
    on_visual_feedback("", 0)
    if resolved_typing and cur == resolved_typing and cur != AnimationState.IDLE.value:
        return animation_controller.request_state(AnimationState.IDLE)
    return False


def run_lifecycle_tick(
    *,
    active: bool,
    enable_proactive_timer: bool,
    context: InteractionContextManager,
    animation_controller: AnimationController,
    profile: PersonalityProfile,
    selector: ResponseSelector,
    on_busy_status: Callable[[object], None],
    on_mood: Callable[[MoodSnapshot], None],
    on_reschedule_proactive: Callable[[], None],
    on_bubble: Callable[[str, int, str], None],
    on_event: Callable[[InteractionEvent], InteractionReaction],
) -> None:
    """Evaluate busy expiry, gentle unanswered escalation, and gradual mood drift cleanly."""
    if context.busy_manager.check_expiry():
        on_busy_status(context.busy_status())
        snap = evaluate_mood_snapshot(
            context,
            animation_controller,
            is_busy=False,
            is_user_active=(context.user_activity_state != "extended_inactive"),
        )
        on_mood(snap)
        if active and enable_proactive_timer:
            on_reschedule_proactive()
        msg = maybe_select_busy_ended_greeting(
            active=active,
            context=context,
            profile=profile,
            selector=selector,
        )
        if msg is not None:
            context.record_reaction(InteractionCategory.GREETING, bubble_text=msg, bubble_duration_ms=3400)
            on_bubble(msg, 3400, InteractionCategory.GREETING.value)
        return

    if active:
        stage = context.unanswered_tracker.evaluate(is_protected=context.is_protected_for_unanswered())
        if stage is not None:
            on_mood(
                context.mood_engine.apply_unanswered_escalation(
                    stage,
                    is_protected=context.is_protected_for_unanswered(),
                )
            )
            on_event(
                InteractionEvent(
                    category=InteractionCategory.UNANSWERED_PROMPT,
                    source=InteractionSource.BUDDY,
                    metadata={"stage": stage},
                )
            )

    on_mood(
        evaluate_mood_snapshot(
            context,
            animation_controller,
            is_busy=context.is_busy_mode_active(),
            is_user_active=(context.user_activity_state == "active_working"),
        )
    )


def build_dismissal_reaction(
    *,
    event: InteractionEvent,
    context: InteractionContextManager,
    animation_controller: AnimationController,
    on_clear_expected: Callable[[], None],
    on_dismiss_bubble: Callable[[], None],
) -> InteractionReaction:
    """Record bubble dismissal, gently restore temporary speaking/thinking animations to idle."""
    dismissed_cat = event.dismissed_category or (context.active_bubble_category or "")
    context.record_dismissal(dismissed_cat)
    on_dismiss_bubble()
    if animation_controller.current_state in _DISMISS_RESET_STATES:
        on_clear_expected()
        animation_controller.request_state(AnimationState.IDLE)
    return InteractionReaction(
        accepted=True,
        category=InteractionCategory.DISMISS.value,
        animation_state=AnimationState.IDLE.value,
        animation_accepted=True,
        followup_state=AnimationState.IDLE.value,
        show_bubble=False,
    )


def run_activate_busy_mode(
    *,
    minutes: int | None,
    context: InteractionContextManager,
    profile: PersonalityProfile,
    selector: ResponseSelector,
    history_store: ConversationHistoryStore | None,
    on_mood: Callable[[MoodSnapshot], None],
    on_busy_status: Callable[[BusyStatus], None],
    on_history_updated: Callable[[], None],
    on_bubble: Callable[[str, int, str], None],
) -> tuple[BusyStatus, str]:
    """Enable Busy mode cleanly, emit calm mood + status, and optionally show confirmation bubble."""
    status = context.busy_manager.enable(minutes)
    context.unanswered_tracker.reset()
    on_mood(context.mood_engine.apply_busy_or_calm_state(reason="busy_mode"))
    on_busy_status(status)

    confirmation = selector.select_response(
        profile,
        "busy_confirmed",
        user_name=context.user_name,
        buddy_display_name=context.buddy_display_name,
        recent_messages=context.recent_messages,
    )
    if record_single_buddy_record(
        history_store,
        enabled=context.conversation_history_enabled,
        category="busy_confirmed",
        message=confirmation,
        topic_tag="busy_mode",
        character_id=context.active_character_id or profile.character_id,
    ):
        on_history_updated()
    if not context.chat_open and context.speech_bubbles_enabled:
        on_bubble(confirmation, 3400, InteractionCategory.BUSY_CONFIRMED.value)
    return status, confirmation


def run_cancel_busy_mode(
    *,
    active: bool,
    enable_proactive_timer: bool,
    context: InteractionContextManager,
    animation_controller: AnimationController,
    on_mood: Callable[[MoodSnapshot], None],
    on_busy_status: Callable[[BusyStatus], None],
    on_reschedule_proactive: Callable[[], None],
) -> BusyStatus:
    """Disable Busy mode cleanly, re-evaluate mood drift, and resume proactive cadence."""
    status = context.busy_manager.cancel()
    context.unanswered_tracker.reset()
    on_mood(
        evaluate_mood_snapshot(
            context,
            animation_controller,
            is_busy=False,
            is_user_active=(context.user_activity_state == "active_working"),
        )
    )
    on_busy_status(status)
    if active and enable_proactive_timer:
        on_reschedule_proactive()
    return status
