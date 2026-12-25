"""Central lifecycle-safe interaction controller bridging personality and AnimationController."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.core.constants import (
    DEFAULT_CHARACTER_ID,
    ONLINE_INTELLIGENCE_ENABLED,
)
from desktop_buddy.interaction.chat_pipeline import (
    build_and_emit_chat_reaction,
    build_and_emit_event_reaction,
    compute_proactive_interval_ms,
    dispatch_async_chat_worker,
    fetch_node_chat_reply,
    resolve_event_presentation,
    resolve_followup_restore_ms,
    resolve_ts_interaction_event_type,
    resolve_user_chat_reply,
    should_enter_typing_animation,
)
from desktop_buddy.interaction.companion_memory import (
    CompanionMemoryItem,
    CompanionMemoryStore,
)
from desktop_buddy.interaction.context import InteractionContextManager
from desktop_buddy.interaction.emotions import resolve_emotion_and_state
from desktop_buddy.interaction.events import (
    InteractionCategory,
    InteractionEvent,
    InteractionReaction,
    InteractionSource,
    normalize_interaction_category,
)
from desktop_buddy.interaction.history import ConversationHistoryStore
from desktop_buddy.interaction.lifecycle_sync import (
    apply_personality_routing_sync,
    build_dismissal_reaction,
    resolve_engine_source_label,
    run_activate_busy_mode,
    run_cancel_busy_mode,
    run_lifecycle_tick,
    run_typing_started,
    run_typing_stopped,
)
from desktop_buddy.interaction.mood import CompanionMood, MoodSnapshot
from desktop_buddy.interaction.motion_planner import MotionReactionPlanner
from desktop_buddy.interaction.motion_profiles import (
    EXPANSION_MOTION_PROFILES,
)
from desktop_buddy.interaction.motion_reaction import (
    MotionReactionDecision,
    MotionReactionInterface,
)
from desktop_buddy.interaction.motion_tracker import MotionEvent
from desktop_buddy.interaction.tracker import BusyStatus
from desktop_buddy.personality.conversation import OfflineConversationEngine
from desktop_buddy.personality.models import (
    ConversationChoice,
    PersonalityProfile,
    ResolvedPersonalityRouting,
)
from desktop_buddy.personality.node_bridge import (
    NODE_ENGINE_PROFILE_IDS,
    NodePersonalityBridge,
)
from desktop_buddy.personality.profiles import resolve_personality_routing
from desktop_buddy.personality.selector import ResponseSelector

if TYPE_CHECKING:
    from desktop_buddy.animation.animation_controller import AnimationController

logger = logging.getLogger("desktop_buddy.interaction.controller")


class InteractionController(QObject):
    """Coordinates structured companion events, personality replies, and emotional animations."""

    reaction_ready = Signal(object)
    bubble_requested = Signal(str, int, str)
    bubble_dismiss_requested = Signal()
    history_updated = Signal()
    mood_changed = Signal(object)
    busy_state_changed = Signal(object)
    visual_feedback_requested = Signal(str, int)
    motion_reaction_ready = Signal(object)
    chat_reply_ready = Signal(object)
    async_chat_reply_ready = Signal(object)
    _async_online_reply_ready = Signal(int, str, bool, object)

    def __init__(
        self,
        animation_controller: AnimationController,
        *,
        personality_profile: PersonalityProfile | None = None,
        personality_routing: ResolvedPersonalityRouting | None = None,
        context_manager: InteractionContextManager | None = None,
        history_store: ConversationHistoryStore | None = None,
        selector: ResponseSelector | None = None,
        conversation_engine: OfflineConversationEngine | None = None,
        node_bridge: NodePersonalityBridge | None = None,
        enable_proactive_timer: bool = True,
        enable_lifecycle_timer: bool = True,
        lifecycle_interval_ms: int = 10_000,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._animation_controller = animation_controller
        character_id = (
            animation_controller.manifest.character_id
            if animation_controller.manifest is not None
            else ""
        )
        self._routing = personality_routing or resolve_personality_routing(
            character_id or (personality_profile.character_id if personality_profile else ""),
            configured_personality_profile="auto",
            python_profile_override=personality_profile,
        )
        self._profile = personality_profile or self._routing.python_profile
        self._ts_profile_id: str | None = self._routing.resolved_ts_profile_id
        self._active_character_id: str = (
            normalize_character_id(self._routing.visual_character_id)
            or normalize_character_id(self._profile.character_id)
            or DEFAULT_CHARACTER_ID
        )
        self._character_session_snapshots: dict[str, dict[str, Any]] = {}
        self._context = context_manager or InteractionContextManager(
            buddy_display_name=self._profile.default_display_name
        )
        self._context.set_active_character_id(self._active_character_id)
        self._context.mood_engine.set_character(
            self._active_character_id,
            self._profile,
        )
        self._motion_reaction = MotionReactionInterface(
            active_character_id=self._active_character_id,
            monotonic_fn=self._context._monotonic,
        )
        self._motion_reaction.configure(
            motion_enabled=self._context.motion_detection_enabled,
            interactive_reactions_enabled=self._context.interactive_reactions_enabled,
            motion_sensitivity=self._context.motion_sensitivity,
            buddy_visible=True,
            sleeping=False,
        )
        self._motion_planner = MotionReactionPlanner(
            monotonic_fn=self._context._monotonic,
            motion_sensitivity=self._context.motion_sensitivity,
        )
        for exp_cid in EXPANSION_MOTION_PROFILES:
            self._motion_reaction.register_behavior_hook(exp_cid, self._motion_planner.evaluate)
        self._last_emitted_mood: CompanionMood = self._context.current_mood
        self._history = history_store
        self._selector = selector or ResponseSelector()
        self._conversation_engine = conversation_engine or OfflineConversationEngine(selector=self._selector)
        self._node_bridge = node_bridge
        self._last_conversation_engine_source: str = self._compute_engine_source_label()
        self._recent_user_messages: deque[str] = deque(maxlen=6)
        self._enable_proactive_timer = bool(enable_proactive_timer)
        self._enable_lifecycle_timer = bool(enable_lifecycle_timer)
        self._lifecycle_interval_ms = max(250, int(lifecycle_interval_ms))

        self._active: bool = False
        self._expected_temporary_state: str | None = None
        self._startup_phase_pending: bool = True
        self._is_playing_typing_state: bool = False
        self._voice_speaking: bool = False
        self._conversation_mode: str = "offline"
        self._online_consent_granted: bool = False
        self._async_req_seq: int = 0
        self._async_req_character_id: str | None = None
        self._pending_async_user_turn: tuple[str, str] | None = None
        self._async_online_reply_ready.connect(
            self._on_async_online_reply_received,
            Qt.ConnectionType.QueuedConnection,
        )

        self._followup_timer = QTimer(self)
        self._followup_timer.setSingleShot(True)
        self._followup_timer.timeout.connect(self._on_followup_timeout)

        self._proactive_timer = QTimer(self)
        self._proactive_timer.setSingleShot(True)
        self._proactive_timer.timeout.connect(self._on_proactive_timer)

        self._lifecycle_timer = QTimer(self)
        self._lifecycle_timer.setSingleShot(False)
        self._lifecycle_timer.setInterval(self._lifecycle_interval_ms)
        self._lifecycle_timer.timeout.connect(self.tick_lifecycle)

        self._welcome_timer = QTimer(self)
        self._welcome_timer.setSingleShot(True)
        self._welcome_timer.timeout.connect(lambda: self.greet(force=True))

        self._animation_controller.state_changed.connect(self._on_animation_state_changed)

    def _on_animation_state_changed(self, new_state: str) -> None:
        """Stop temporary followup timer once AnimationController returns cleanly to idle."""
        if new_state == AnimationState.IDLE.value:
            self._expected_temporary_state = None
            self._followup_timer.stop()

    def _ts_engine_eligible(self) -> bool:
        return (
            self._node_bridge is not None
            and self._ts_profile_id is not None
            and self._ts_profile_id in NODE_ENGINE_PROFILE_IDS
        )

    def _compute_engine_source_label(self) -> str:
        return resolve_engine_source_label(
            node_bridge=self._node_bridge,
            ts_profile_id=self._ts_profile_id,
        )

    @property
    def profile(self) -> PersonalityProfile:
        """Return the loaded Python companion profile (visual character fallback metadata)."""
        return self._profile

    @property
    def personality_routing(self) -> ResolvedPersonalityRouting:
        """Return current separation of visual character, personality, and intelligence engine."""
        return self._routing

    @property
    def active_ts_profile_id(self) -> str | None:
        """Return the resolved TypeScript personality profile ID, or None for Python auto defaults."""
        return self._ts_profile_id

    @property
    def active_character_id(self) -> str:
        """Return active validated character_id owning current session & state buckets."""
        return self._active_character_id

    @property
    def context(self) -> InteractionContextManager:
        """Return the active interaction context manager."""
        return self._context

    @property
    def history_store(self) -> ConversationHistoryStore | None:
        """Return the bounded local conversation history store, if configured."""
        return self._history

    @property
    def motion_reaction(self) -> MotionReactionInterface:
        """Return decoupled Phase 16A motion reaction interface and hook registry."""
        return self._motion_reaction

    @property
    def motion_planner(self) -> MotionReactionPlanner:
        """Return Phase 16B expansion-character motion reaction planner."""
        return self._motion_planner

    def set_motion_geometry_provider(self, provider: Callable[[], tuple[Any, Sequence[Any], float]]) -> None:
        """Attach monitor/window geometry provider cleanly for normalized screen-position sensing."""
        self._motion_planner._geometry_provider = provider

    @property
    def node_bridge(self) -> NodePersonalityBridge | None:
        """Return the optional persistent Node.js personality engine sidecar client."""
        return self._node_bridge

    @property
    def active_conversation_engine(self) -> str:
        """Expose honestly whether Groq Online, Node TypeScript, or Python fallback is active."""
        return resolve_engine_source_label(
            node_bridge=self._node_bridge,
            ts_profile_id=self._ts_profile_id,
            online_enabled=ONLINE_INTELLIGENCE_ENABLED,
            conversation_mode=self._conversation_mode,
            online_consent_granted=self._online_consent_granted,
            include_online_mode=True,
        )

    @property
    def conversation_mode(self) -> str:
        return self._conversation_mode

    def set_online_conversation_policy(
        self,
        *,
        conversation_mode: str = "offline",
        consent_granted: bool = False,
    ) -> None:
        """Update opt-in online mode policy cleanly without touching stored credentials."""
        if not ONLINE_INTELLIGENCE_ENABLED:
            self._conversation_mode = "offline"
            self._online_consent_granted = False
            return
        cleaned = str(conversation_mode or "offline").strip().lower()
        self._conversation_mode = "online" if (cleaned == "online" and consent_granted) else "offline"
        self._online_consent_granted = bool(consent_granted)

    def cancel_pending_online_chat(self) -> None:
        """Invalidate any in-flight async reply without silently losing the submitted user message."""
        self._async_req_seq += 1
        pending = self._pending_async_user_turn
        self._pending_async_user_turn = None
        self._async_req_character_id = None
        if pending is not None and self._history is not None and self._context.conversation_history_enabled:
            req_cid, user_text = pending
            if req_cid and user_text:
                self._history.append(
                    category=InteractionCategory.CONVERSATION_REPLY.value,
                    speaker="user",
                    message=user_text,
                    character_id=req_cid,
                )

    @property
    def last_conversation_engine_source(self) -> str:
        """Return which engine generated the most recent chat response."""
        return self._last_conversation_engine_source

    @property
    def proactive_timer_active(self) -> bool:
        """Return True while the controlled buddy-initiated check-in timer is running."""
        return self._proactive_timer.isActive()

    @property
    def followup_timer_active(self) -> bool:
        """Return True while a temporary looping emotion return-to-idle timer is running."""
        return self._followup_timer.isActive()

    @property
    def lifecycle_timer_active(self) -> bool:
        """Return True while the independent companion lifecycle timer is running."""
        return self._lifecycle_timer.isActive()

    def conversation_choices(self) -> tuple[ConversationChoice, ...]:
        """Return compact conversation topic options defined by the active personality."""
        return self._profile.conversation_choices

    def update_user_preferences(
        self,
        *,
        user_name: str | None = None,
        buddy_display_name: str | None = None,
        interaction_preference: str | None = None,
    ) -> None:
        """Refresh user preferences and adjust proactive timing cleanly."""
        self._context.update_user_preferences(
            user_name=user_name,
            buddy_display_name=buddy_display_name,
            interaction_preference=interaction_preference,
        )
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def set_personality_profile(self, profile: PersonalityProfile) -> None:
        """Swap character personality profile cleanly (synthesizes routing for backwards compatibility)."""
        routing = resolve_personality_routing(
            profile.character_id,
            configured_personality_profile="auto",
            python_profile_override=profile,
        )
        self.set_personality_routing(routing, preserve_context=False)

    def set_personality_routing(
        self,
        routing: ResolvedPersonalityRouting,
        *,
        preserve_context: bool = False,
    ) -> None:
        """Swap character and/or TypeScript personality profile cleanly with per-character isolation."""
        prev_character_id = self._active_character_id
        new_character_id = normalize_character_id(routing.visual_character_id) or prev_character_id
        self._routing = routing
        self._profile = routing.python_profile
        self._ts_profile_id = routing.resolved_ts_profile_id
        self._active_character_id = new_character_id
        snap = apply_personality_routing_sync(
            routing=routing,
            preserve_context=preserve_context,
            recent_user_messages=self._recent_user_messages,
            context=self._context,
            node_bridge=self._node_bridge,
            prev_character_id=prev_character_id,
            session_snapshots=self._character_session_snapshots,
        )
        self._last_conversation_engine_source = self._compute_engine_source_label()
        self._emit_mood_if_changed(snap)
        self._motion_reaction.configure(active_character_id=new_character_id)
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def cancel_character_transient_state(self) -> None:
        """Reset transient animation/feedback/typing and pending async state cleanly on character switch."""
        self.cancel_pending_online_chat()
        self._followup_timer.stop()
        self._expected_temporary_state = None
        self._is_playing_typing_state = False
        self._voice_speaking = False
        self._context.set_runtime_flags(typing_active=False)
        self._motion_reaction.clear_character_state()
        self._motion_planner.clear_character_state()
        self.visual_feedback_requested.emit("", 0)

    @property
    def current_mood(self) -> MoodSnapshot:
        """Return active MoodSnapshot cleanly."""
        return self._context.mood_engine.current

    def _emit_mood_if_changed(self, snap: MoodSnapshot) -> None:
        if snap.mood != self._last_emitted_mood:
            self._last_emitted_mood = snap.mood
            self.mood_changed.emit(snap)

    def start(self) -> None:
        """Activate controlled buddy-initiated interaction and lifecycle scheduling when visible."""
        self._active = True
        self._context.set_runtime_flags(buddy_visible=True, onboarding_active=False)
        self._motion_reaction.configure(buddy_visible=True)
        if self._enable_lifecycle_timer and not self._lifecycle_timer.isActive():
            self._lifecycle_timer.start(self._lifecycle_interval_ms)
        if self._enable_proactive_timer and not self._proactive_timer.isActive():
            self._schedule_next_proactive_tick()
        self.tick_lifecycle()

    def pause(self) -> None:
        """Pause timers safely while the buddy window is hidden or inactive."""
        self._active = False
        self._context.set_runtime_flags(buddy_visible=False)
        self._motion_reaction.configure(buddy_visible=False)
        self._lifecycle_timer.stop()
        self._proactive_timer.stop()
        self._followup_timer.stop()
        self._welcome_timer.stop()
        self._expected_temporary_state = None
        self._is_playing_typing_state = False
        self._voice_speaking = False

    def shutdown(self) -> None:
        """Stop all internal timers and optional sidecar bridges cleanly during shutdown."""
        self._active = False
        self._motion_reaction.shutdown()
        self._motion_planner.clear_character_state()
        self._async_req_seq += 1
        self._lifecycle_timer.stop()
        self._proactive_timer.stop()
        self._followup_timer.stop()
        self._welcome_timer.stop()
        self._expected_temporary_state = None
        self._is_playing_typing_state = False
        self._voice_speaking = False
        if self._node_bridge is not None:
            self._node_bridge.shutdown()

    def schedule_welcome_greeting(self, delay_ms: int = 250) -> None:
        """Trigger one friendly welcome greeting shortly after desktop launch."""
        if not self._active:
            return
        self._welcome_timer.start(max(0, int(delay_ms)))

    def handle_event(self, event: InteractionEvent) -> InteractionReaction:
        """Validate, contextualize, animate, and respond to one interaction event."""
        category = normalize_interaction_category(event.category)
        if category is None:
            logger.warning("Rejected unsupported interaction category: %r", event.category)
            return InteractionReaction(
                accepted=False,
                category=str(event.category),
                rejection_reason="invalid_category",
            )

        allowed, reason, cooldown_s = self._context.can_accept(event)
        if not allowed:
            logger.debug("Ignored interaction %s (%s).", category.value, reason)
            return InteractionReaction(
                accepted=False,
                category=category.value,
                rejection_reason=reason,
                cooldown_seconds=cooldown_s,
            )

        if category == InteractionCategory.DISMISS:
            return self._handle_dismissal(event)

        # Record pattern-aware interaction state inside bounded per-character memory
        enriched_meta = dict(event.metadata)
        now = self._context._monotonic()
        if category == InteractionCategory.CLICK:
            pattern, _streak = self._context.interaction_memory.record_click(now)
            ts_click_map = {
                "click_single": "click",
                "click_repeated": "repeated_click",
                "click_annoyed": "repeated_click",
                "click_cool_off": "click_cool_off",
            }
            enriched_meta.setdefault("interaction_pattern", pattern)
            enriched_meta.setdefault("interaction_event_type", ts_click_map.get(pattern, "click"))
        elif category == InteractionCategory.PET:
            phase = str(enriched_meta.get("pet_phase", "auto")).strip().lower() or "auto"
            pattern, _streak, _dur = self._context.interaction_memory.record_pet(now, phase=phase)
            enriched_meta.setdefault("interaction_pattern", pattern)
            enriched_meta.setdefault("interaction_event_type", pattern)
        elif category == InteractionCategory.HUG:
            pattern, _cnt = self._context.interaction_memory.record_hug(now)
            enriched_meta.setdefault("interaction_pattern", pattern)
            enriched_meta.setdefault("interaction_event_type", "hug")
        elif category == InteractionCategory.PLAY:
            pattern, _cnt = self._context.interaction_memory.record_play(now)
            enriched_meta.setdefault("interaction_pattern", pattern)
            enriched_meta.setdefault("interaction_event_type", "play")
        elif category == InteractionCategory.USER_RETURNED:
            self._context.interaction_memory.mark_returned_after_inactivity(now)
        elif category == InteractionCategory.BUDDY_INITIATED:
            resolved_evt = resolve_ts_interaction_event_type(
                category=category,
                event=InteractionEvent(
                    category=event.category,
                    source=event.source,
                    topic_tag=event.topic_tag,
                    metadata=enriched_meta,
                    force=event.force,
                ),
                context=self._context,
            )
            if resolved_evt == "motion_attention_seek":
                enriched_meta.setdefault("interaction_event_type", "motion_attention_seek")
        else:
            self._context.interaction_memory.record_generic(category.value, now)

        effective_event = (
            event
            if enriched_meta == event.metadata
            else InteractionEvent(
                category=event.category,
                source=event.source,
                topic_tag=event.topic_tag,
                metadata=enriched_meta,
                force=event.force,
            )
        )

        target_state, spec = resolve_emotion_and_state(
            category,
            self._animation_controller.available_states,
            profile_overrides=self._profile.emotion_overrides,
        )
        evt_tag = str(enriched_meta.get("interaction_event_type", ""))
        if evt_tag == "click_cool_off":
            target_state = AnimationState.IDLE.value
        elif evt_tag == "pet_paused":
            resolved_listen = self._animation_controller.resolve_state(AnimationState.LISTENING.value)
            if resolved_listen:
                target_state = resolved_listen
        elif evt_tag == "pet_ended":
            resolved_happy = self._animation_controller.resolve_state(AnimationState.HAPPY.value)
            if resolved_happy:
                target_state = resolved_happy
        elif evt_tag == "motion_attention_seek":
            resolved_wave = self._animation_controller.resolve_state("motion_attention_wave")
            if resolved_wave:
                target_state = resolved_wave
            self._motion_planner.mark_attention_seeking(self._active_character_id)

        target_state, show_bubble, duration_ms = resolve_event_presentation(
            category, target_state, spec, self._context, self._animation_controller
        )
        if category == InteractionCategory.ACTIVITY_SLEEP:
            self._context.set_runtime_flags(sleeping=True)
            self._motion_reaction.configure(sleeping=True)
        elif category == InteractionCategory.USER_RETURNED:
            self._context.set_runtime_flags(sleeping=False)
            self._motion_reaction.configure(sleeping=False)

        self._followup_timer.stop()
        self._expected_temporary_state = None
        self._is_playing_typing_state = False

        had_unanswered = False
        if event.source == InteractionSource.USER:
            had_unanswered = self._context.unanswered_tracker.mark_user_replied()

        snap = self._context.mood_engine.record_interaction(category)
        self._emit_mood_if_changed(snap)

        animation_accepted = self._animation_controller.request_state(
            target_state,
            force=bool(
                event.force
                and category not in {InteractionCategory.BUDDY_INITIATED, InteractionCategory.USER_RETURNED}
            ),
        )

        restore_ms = resolve_followup_restore_ms(
            animation_accepted, spec, category, target_state, self._animation_controller
        )
        if restore_ms is not None:
            self._expected_temporary_state = target_state
            self._followup_timer.start(restore_ms)

        reaction = build_and_emit_event_reaction(
            category=category,
            event=effective_event,
            target_state=target_state,
            animation_accepted=animation_accepted,
            show_bubble=show_bubble,
            duration_ms=duration_ms,
            had_unanswered=had_unanswered,
            cooldown_s=cooldown_s,
            visual_feedback=spec.visual_feedback,
            profile=self._profile,
            context=self._context,
            selector=self._selector,
            conversation_engine=self._conversation_engine,
            history_store=self._history,
            on_history_updated=self.history_updated.emit,
            on_visual_feedback=self.visual_feedback_requested.emit,
            on_bubble=self.bubble_requested.emit,
            on_reaction=self.reaction_ready.emit,
            node_bridge=self._node_bridge,
            used_node_eligible=self._ts_engine_eligible(),
            ts_profile_id=self._ts_profile_id,
            character_identity=self._routing.character_identity,
        )
        logger.debug(
            "Processed interaction=%s state=%s accepted=%s bubble=%s",
            category.value,
            target_state,
            animation_accepted,
            show_bubble,
        )
        return reaction

    def _trigger_source_event(
        self,
        category: InteractionCategory,
        source: InteractionSource = InteractionSource.USER,
        *,
        force: bool = False,
    ) -> InteractionReaction:
        return self.handle_event(InteractionEvent(category=category, source=source, force=force))

    def greet(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper triggering a companion greeting."""
        return self._trigger_source_event(InteractionCategory.GREETING, force=force)

    def click(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper for clicking/poking the active buddy with pattern memory."""
        return self.handle_event(
            InteractionEvent(
                category=InteractionCategory.CLICK,
                source=InteractionSource.USER,
                metadata={"from_click": True},
                force=force,
            )
        )

    def pet(self, *, phase: str = "auto", force: bool = False) -> InteractionReaction:
        """Convenience wrapper for petting the active buddy across gentle/long/paused/ended phases."""
        return self.handle_event(
            InteractionEvent(
                category=InteractionCategory.PET,
                source=InteractionSource.USER,
                metadata={"pet_phase": str(phase or "auto").strip().lower()},
                force=force,
            )
        )

    def pause_petting(self) -> InteractionReaction:
        """Signal that a continuous petting interaction briefly paused."""
        return self.pet(phase="paused", force=True)

    def end_petting(self) -> InteractionReaction:
        """Signal that a petting interaction ended gently."""
        return self.pet(phase="ended", force=True)

    def handle_motion_event(self, event: MotionEvent) -> MotionReactionDecision:
        """Route a validated drag MotionEvent through Phase 16A/16B planner, TS dialogue & animations."""
        self._motion_planner.set_motion_sensitivity(self._context.motion_sensitivity)
        self._motion_reaction.configure(
            active_character_id=self._active_character_id,
            motion_enabled=self._context.motion_detection_enabled,
            interactive_reactions_enabled=self._context.interactive_reactions_enabled,
            motion_sensitivity=self._context.motion_sensitivity,
            buddy_visible=self._active,
            sleeping=self._context.sleeping,
        )
        decision = self._motion_reaction.process_motion_event(event)
        self.motion_reaction_ready.emit(decision)
        if not (decision.eligible and decision.handled):
            return decision

        # Never disturb active typing or sleeping states cleanly; fall back peacefully via request_state.
        is_typing_now = (
            self._is_playing_typing_state
            or self._animation_controller.current_state == AnimationState.TYPING.value
        )
        if decision.preferred_animation and not is_typing_now:
            self._animation_controller.request_state(decision.preferred_animation, force=False)

        if (
            decision.routed_to_dialogue
            and decision.dialogue_intent
            and self._context.speech_bubbles_enabled
            and not self._context.dnd_enabled
            and not self._context.is_in_quiet_hours()
            and not self._context.is_busy_mode_active()
            and self._context.interaction_preference != "quiet"
        ):
            bubble_msg = ""
            if self._ts_engine_eligible() and self._node_bridge is not None and self._ts_profile_id is not None:
                ts_reply = self._node_bridge.generate_interaction_reaction(
                    decision.dialogue_intent,
                    profile_id=self._ts_profile_id,
                    character_id=self._active_character_id,
                    user_name=self._context.user_name,
                    buddy_display_name=self._context.buddy_display_name,
                    character_identity=self._routing.character_identity,
                    recent_messages=self._context.recent_messages,
                    motion_context=decision.motion_context,
                    is_busy=self._context.is_busy_mode_active(),
                    is_quiet_preference=(self._context.interaction_preference == "quiet"),
                )
                if ts_reply is not None and ts_reply.text:
                    bubble_msg = ts_reply.text
            if not bubble_msg:
                bubble_msg = self._conversation_engine.select_motion_fallback_text(
                    self._profile,
                    character_id=self._active_character_id,
                    event_type=decision.dialogue_intent,
                    user_name=self._context.user_name,
                    buddy_display_name=self._context.buddy_display_name,
                    recent_messages=self._context.recent_messages,
                )
            if bubble_msg:
                self._context._recent_messages.append(bubble_msg)
                self.bubble_requested.emit(bubble_msg, 3000, "motion")
        return decision

    def hug(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper for hugging the active buddy."""
        return self._trigger_source_event(InteractionCategory.HUG, force=force)

    def play(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper for a quick playful reaction."""
        return self._trigger_source_event(InteractionCategory.PLAY, force=force)

    def start_conversation(self) -> InteractionReaction:
        """Transition companion to attentive thinking state for quick companion talk."""
        return self._trigger_source_event(InteractionCategory.CONVERSATION_START, force=True)

    def end_conversation(self) -> None:
        """Return companion cleanly to idle after closing the Talk prompt without a choice."""
        self._followup_timer.stop()
        if self._animation_controller.current_state in {
            AnimationState.THINKING.value,
            AnimationState.LISTENING.value,
        }:
            self._expected_temporary_state = None
            self._animation_controller.request_state(AnimationState.IDLE)

    def is_busy_with_user(self) -> bool:
        """Return True while an active user interaction or temporary emotion is running."""
        if self._context.is_interaction_busy():
            return True
        return self._animation_controller.current_state not in {
            AnimationState.IDLE.value,
            AnimationState.SLEEPING.value,
        }

    def handle_activity_state_change(self, new_state: str) -> None:
        """Keep interaction context aligned with coarse desktop activity state and mood."""
        self._context.set_runtime_flags(user_activity_state=new_state)
        self.tick_lifecycle()

    def handle_typing_started(self) -> bool:
        """Transition buddy cleanly into typing (or deliberate fallback) animation + pulse."""
        accepted, new_playing = run_typing_started(
            active=self._active,
            is_playing_typing=self._is_playing_typing_state,
            followup_active=self._followup_timer.isActive(),
            context=self._context,
            animation_controller=self._animation_controller,
            should_enter_fn=lambda cur: should_enter_typing_animation(
                context=self._context,
                followup_active=self._followup_timer.isActive(),
                current_state=cur,
            ),
            on_mood=self._emit_mood_if_changed,
            on_visual_feedback=self.visual_feedback_requested.emit,
        )
        self._is_playing_typing_state = new_playing
        return accepted

    def handle_typing_stopped(self) -> bool:
        """Return smoothly from typing animation back to idle once typing stops."""
        was_playing = self._is_playing_typing_state
        self._is_playing_typing_state = False
        return run_typing_stopped(
            was_playing_typing=was_playing,
            followup_active=self._followup_timer.isActive(),
            context=self._context,
            animation_controller=self._animation_controller,
            on_visual_feedback=self.visual_feedback_requested.emit,
        )

    def tick_lifecycle(self) -> None:
        """Evaluate busy expiry, gentle unanswered escalation, and gradual mood drift cleanly."""
        run_lifecycle_tick(
            active=self._active,
            enable_proactive_timer=self._enable_proactive_timer,
            context=self._context,
            animation_controller=self._animation_controller,
            profile=self._profile,
            selector=self._selector,
            on_busy_status=self.busy_state_changed.emit,
            on_mood=self._emit_mood_if_changed,
            on_reschedule_proactive=self._schedule_next_proactive_tick,
            on_bubble=self.bubble_requested.emit,
            on_event=self.handle_event,
        )

    def send_user_chat_message(self, user_text: str) -> InteractionReaction:
        """Process a user's written chat message synchronously with context, mood recovery, and history."""
        cleaned = str(user_text or "").strip()
        if not cleaned:
            return InteractionReaction(accepted=False, category="conversation_reply", rejection_reason="empty_message")

        had_unanswered = self._context.unanswered_tracker.mark_user_replied()
        self._recent_user_messages.append(cleaned)

        used_node_eligible = self._ts_engine_eligible()
        mode_to_use = (
            "online"
            if (ONLINE_INTELLIGENCE_ENABLED and self._conversation_mode == "online" and self._online_consent_granted)
            else "offline"
        )
        reply = fetch_node_chat_reply(
            node_bridge=self._node_bridge,
            used_node_eligible=used_node_eligible,
            ts_profile_id=self._ts_profile_id,
            cleaned=cleaned,
            context=self._context,
            character_identity=self._routing.character_identity,
            had_unanswered=had_unanswered,
            conversation_mode=mode_to_use,
            character_id=self._active_character_id,
        )
        return self._finalize_user_chat_reply(
            cleaned=cleaned,
            had_unanswered=had_unanswered,
            reply=reply,
            used_node_eligible=used_node_eligible,
            mode_wanted_online=(mode_to_use == "online"),
        )

    def submit_user_chat_message_async(self, user_text: str) -> InteractionReaction | None:
        """Process chat asynchronously when Online Mode is active; returns reaction immediately in Offline Mode."""
        cleaned = str(user_text or "").strip()
        if not cleaned:
            return InteractionReaction(accepted=False, category="conversation_reply", rejection_reason="empty_message")

        used_node_eligible = (
            self._ts_engine_eligible()
            and self._node_bridge is not None
            and self._node_bridge.is_available
        )
        if not (ONLINE_INTELLIGENCE_ENABLED and used_node_eligible and self._conversation_mode == "online" and self._online_consent_granted):
            return self.send_user_chat_message(cleaned)

        had_unanswered = self._context.unanswered_tracker.mark_user_replied()
        self._recent_user_messages.append(cleaned)
        self._async_req_seq += 1
        self._async_req_character_id = self._active_character_id
        self._pending_async_user_turn = (self._active_character_id, cleaned)
        dispatch_async_chat_worker(
            bridge=self._node_bridge,
            req_seq=self._async_req_seq,
            cleaned=cleaned,
            profile_id=self._ts_profile_id or self._profile.character_id,
            user_name=self._context.user_name,
            buddy_name=self._context.buddy_display_name,
            character_identity=self._routing.character_identity,
            recent_messages=self._context.recent_messages,
            had_unanswered=had_unanswered,
            is_busy=self._context.is_busy_mode_active(),
            on_complete=self._async_online_reply_ready.emit,
            character_id=self._active_character_id,
        )
        return None

    def _on_async_online_reply_received(
        self,
        req_seq: int,
        cleaned: str,
        had_unanswered: bool,
        reply: object,
    ) -> None:
        if (
            not self._active
            or req_seq != self._async_req_seq
            or (
                self._async_req_character_id is not None
                and self._async_req_character_id != self._active_character_id
            )
        ):
            return
        self._pending_async_user_turn = None
        self._async_req_character_id = None
        from desktop_buddy.personality.conversation import ConversationReply

        typed_reply = reply if isinstance(reply, ConversationReply) else None
        reaction = self._finalize_user_chat_reply(
            cleaned=cleaned,
            had_unanswered=had_unanswered,
            reply=typed_reply,
            used_node_eligible=True,
            mode_wanted_online=True,
        )
        self.async_chat_reply_ready.emit(reaction)

    def _finalize_user_chat_reply(
        self,
        *,
        cleaned: str,
        had_unanswered: bool,
        reply: object,
        used_node_eligible: bool,
        mode_wanted_online: bool = False,
    ) -> InteractionReaction:
        from desktop_buddy.personality.conversation import ConversationReply

        typed_input = reply if isinstance(reply, ConversationReply) else None
        typed_reply, engine_source, fallback_reason, snap = resolve_user_chat_reply(
            cleaned=cleaned,
            had_unanswered=had_unanswered,
            reply=typed_input,
            used_node_eligible=used_node_eligible,
            mode_wanted_online=mode_wanted_online,
            profile=self._profile,
            context=self._context,
            conversation_engine=self._conversation_engine,
            node_bridge=self._node_bridge,
            recent_user_messages=self._recent_user_messages,
        )

        self._last_conversation_engine_source = engine_source
        self._emit_mood_if_changed(snap)

        self._followup_timer.stop()
        self._is_playing_typing_state = False
        anim_accepted = self._animation_controller.request_state(typed_reply.preferred_animation, force=True)
        if typed_reply.response_metadata is not None:
            meta_applied = self._animation_controller.apply_response_metadata(typed_reply.response_metadata)
            anim_accepted = anim_accepted or meta_applied
        if anim_accepted and self._animation_controller.current_state != AnimationState.IDLE.value:
            self._expected_temporary_state = self._animation_controller.current_state
            self._followup_timer.start(3000)

        return build_and_emit_chat_reaction(
            cleaned_user_text=cleaned,
            typed_reply=typed_reply,
            engine_source=engine_source,
            fallback_reason=fallback_reason,
            animation_state=self._animation_controller.current_state,
            animation_accepted=anim_accepted,
            context=self._context,
            history_store=self._history,
            on_history_updated=self.history_updated.emit,
            on_visual_feedback=self.visual_feedback_requested.emit,
            on_bubble=self.bubble_requested.emit,
            on_chat_reply=self.chat_reply_ready.emit,
            on_reaction=self.reaction_ready.emit,
        )

    def activate_busy_mode(self, minutes: int | None) -> tuple[BusyStatus, str]:
        """Enable respectful timed/indefinite Busy mode and reply warmly without guilt."""
        return run_activate_busy_mode(
            minutes=minutes,
            context=self._context,
            profile=self._profile,
            selector=self._selector,
            history_store=self._history,
            on_mood=self._emit_mood_if_changed,
            on_busy_status=self.busy_state_changed.emit,
            on_history_updated=self.history_updated.emit,
            on_bubble=self.bubble_requested.emit,
        )

    def cancel_busy_mode(self) -> BusyStatus:
        """Manually end Busy mode and restore normal proactive cadence without backlog."""
        return run_cancel_busy_mode(
            active=self._active,
            enable_proactive_timer=self._enable_proactive_timer,
            context=self._context,
            animation_controller=self._animation_controller,
            on_mood=self._emit_mood_if_changed,
            on_busy_status=self.busy_state_changed.emit,
            on_reschedule_proactive=self._schedule_next_proactive_tick,
        )

    def handle_activity_sleep(self) -> InteractionReaction:
        """Transition buddy gently into silent sleeping animation on extended inactivity."""
        return self._trigger_source_event(InteractionCategory.ACTIVITY_SLEEP, InteractionSource.SYSTEM)

    def handle_activity_wake(self, was_extended: bool = True) -> InteractionReaction | None:
        """Wake buddy naturally on resumed activity, respecting short pauses and cooldowns."""
        self._context.set_runtime_flags(sleeping=False)
        self._motion_reaction.configure(sleeping=False)
        if not was_extended:
            if self._animation_controller.current_state == AnimationState.SLEEPING.value:
                self._animation_controller.request_state(AnimationState.IDLE)
            return None
        return self._trigger_source_event(InteractionCategory.USER_RETURNED, InteractionSource.SYSTEM)

    def try_buddy_initiated_interaction(self, *, force: bool = False) -> InteractionReaction:
        """Attempt one polite, rate-limited buddy-initiated check-in."""
        return self._trigger_source_event(
            InteractionCategory.BUDDY_INITIATED,
            InteractionSource.BUDDY,
            force=force,
        )

    def _handle_dismissal(self, event: InteractionEvent) -> InteractionReaction:
        self._followup_timer.stop()
        reaction = build_dismissal_reaction(
            event=event,
            context=self._context,
            animation_controller=self._animation_controller,
            on_clear_expected=lambda: setattr(self, "_expected_temporary_state", None),
            on_dismiss_bubble=self.bubble_dismiss_requested.emit,
        )
        self.reaction_ready.emit(reaction)
        return reaction

    def _on_followup_timeout(self) -> None:
        self._followup_timer.stop()
        if self._voice_speaking:
            return
        expected = self._expected_temporary_state
        self._expected_temporary_state = None
        if expected and self._animation_controller.current_state == expected:
            self._animation_controller.request_state(AnimationState.IDLE)

    def set_voice_speaking(self, speaking: bool) -> None:
        """Synchronize buddy talking animation cleanly with offline speech synthesis."""
        desired = bool(speaking)
        if desired:
            self._voice_speaking = True
            self._followup_timer.stop()
            cur = self._animation_controller.current_state
            if (
                cur not in {AnimationState.SLEEPING.value, AnimationState.HUGGING.value}
                and self._animation_controller.request_state(AnimationState.TALKING, force=True)
            ):
                self._expected_temporary_state = AnimationState.TALKING.value
            return

        if not self._voice_speaking:
            return
        self._voice_speaking = False
        if self._animation_controller.current_state == AnimationState.TALKING.value:
            self._expected_temporary_state = None
            self._followup_timer.stop()
            self._animation_controller.request_state(AnimationState.IDLE)

    def _on_proactive_timer(self) -> None:
        if not self._active:
            return
        self._startup_phase_pending = False
        self.tick_lifecycle()
        # Coordinate spontaneous dialogue with visual LivingIdleScheduler micro-actions so both never fire together.
        if self._animation_controller.is_visual_micro_busy(min_gap_seconds=1.5):
            if self._active and self._enable_proactive_timer:
                self._proactive_timer.start(2500)
            return
        self.try_buddy_initiated_interaction()
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def clear_conversation_history(self, *, scope: str = "active") -> None:
        """Clear persisted conversation history, recent chat memory, and unanswered state cleanly."""
        target_cid = None if scope == "all" else self._active_character_id
        if self._history is not None:
            self._history.clear(character_id=target_cid)
        self._recent_user_messages.clear()
        self._context.clear_recent_memory()
        self._context.unanswered_tracker.reset()
        if scope == "all":
            self._character_session_snapshots.clear()
        if self._node_bridge is not None:
            self._node_bridge.clear_context(preserve_durable_memory=True, character_id=target_cid)
        self.history_updated.emit()

    def set_companion_memory_policy(self, enabled: bool) -> bool:
        """Pause or resume durable companion memory writes across runtime & Node bridge."""
        if self._node_bridge is not None:
            return self._node_bridge.set_memory_policy(bool(enabled))
        return True

    def list_companion_memory_items(self, *, include_superseded: bool = False) -> list[CompanionMemoryItem]:
        """List non-PII structured companion memory items for the active character."""
        if self._node_bridge is not None:
            return self._node_bridge.get_memory_items(
                include_superseded=include_superseded,
                character_id=self._active_character_id,
            )
        if self._history is not None:
            return CompanionMemoryStore(app_data_dir=self._history.history_path.parent).list_items(
                include_superseded=include_superseded,
                character_id=self._active_character_id,
            )
        return []

    def delete_companion_memory_item(self, item_id: str) -> bool:
        """Delete one stored companion memory item for the active character from disk & live context."""
        if self._node_bridge is not None:
            return self._node_bridge.delete_memory_item(item_id, character_id=self._active_character_id)
        if self._history is not None:
            return CompanionMemoryStore(app_data_dir=self._history.history_path.parent).delete_item(
                item_id,
                character_id=self._active_character_id,
            )
        return False

    def clear_companion_memory(self, *, scope: str = "active") -> bool:
        """Delete durable companion memory for active character (or all characters if ``scope='all'``)."""
        target_cid = None if scope == "all" else self._active_character_id
        self._context.clear_recent_memory()
        if scope == "all":
            self._character_session_snapshots.clear()
        if self._node_bridge is not None:
            return self._node_bridge.clear_companion_memory(character_id=target_cid)
        if self._history is not None:
            CompanionMemoryStore(app_data_dir=self._history.history_path.parent).clear(character_id=target_cid)
        return True

    def reset_relationship(self, profile_id: str | None = None, *, scope: str = "active") -> bool:
        """Reset companion relationship/familiarity state globally or for active character."""
        target_cid = None if scope == "all" else (None if profile_id else self._active_character_id)
        if self._node_bridge is not None:
            return self._node_bridge.reset_relationship(profile_id=profile_id, character_id=target_cid)
        return True

    def refresh_proactive_schedule(self) -> None:
        """Apply updated proactive interaction toggle or cooldown scaling without duplicates."""
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def _schedule_next_proactive_tick(self) -> None:
        interval_ms = compute_proactive_interval_ms(
            self._context,
            self._profile,
            startup_phase_pending=self._startup_phase_pending,
        )
        if interval_ms is None:
            self._proactive_timer.stop()
            return
        self._proactive_timer.start(interval_ms)
