"""Central lifecycle-safe interaction controller bridging personality and AnimationController."""

from __future__ import annotations

import logging
from collections import deque
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.interaction.context import InteractionContextManager
from desktop_buddy.interaction.emotions import resolve_emotion_and_state
from desktop_buddy.interaction.events import (
    InteractionCategory,
    InteractionEvent,
    InteractionReaction,
    InteractionSource,
    normalize_interaction_category,
)
from desktop_buddy.interaction.history import (
    ConversationHistoryStore,
    should_record_interaction,
)
from desktop_buddy.interaction.mood import CompanionMood, MoodSnapshot
from desktop_buddy.interaction.tracker import BusyStatus
from desktop_buddy.personality.conversation import OfflineConversationEngine
from desktop_buddy.personality.models import ConversationChoice, PersonalityProfile
from desktop_buddy.personality.profiles import load_personality_profile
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
    chat_reply_ready = Signal(object)

    def __init__(
        self,
        animation_controller: AnimationController,
        *,
        personality_profile: PersonalityProfile | None = None,
        context_manager: InteractionContextManager | None = None,
        history_store: ConversationHistoryStore | None = None,
        selector: ResponseSelector | None = None,
        conversation_engine: OfflineConversationEngine | None = None,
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
        self._profile = personality_profile or load_personality_profile(character_id)
        self._context = context_manager or InteractionContextManager(
            buddy_display_name=self._profile.default_display_name
        )
        self._context.mood_engine.set_character(self._profile.character_id, self._profile)
        self._last_emitted_mood: CompanionMood = self._context.current_mood
        self._history = history_store
        self._selector = selector or ResponseSelector()
        self._conversation_engine = conversation_engine or OfflineConversationEngine(selector=self._selector)
        self._recent_user_messages: deque[str] = deque(maxlen=6)
        self._enable_proactive_timer = bool(enable_proactive_timer)
        self._enable_lifecycle_timer = bool(enable_lifecycle_timer)
        self._lifecycle_interval_ms = max(250, int(lifecycle_interval_ms))

        self._active: bool = False
        self._expected_temporary_state: str | None = None
        self._startup_phase_pending: bool = True
        self._is_playing_typing_state: bool = False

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

    @property
    def profile(self) -> PersonalityProfile:
        """Return the loaded character personality profile."""
        return self._profile

    @property
    def context(self) -> InteractionContextManager:
        """Return the active interaction context manager."""
        return self._context

    @property
    def history_store(self) -> ConversationHistoryStore | None:
        """Return the bounded local conversation history store, if configured."""
        return self._history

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
        """Swap character personality profile cleanly without rebuilding controller."""
        self._profile = profile
        self._recent_user_messages.clear()
        self._context.clear_recent_memory()
        if self._context.is_busy_mode_active():
            snap = self._context.mood_engine.apply_busy_or_calm_state(reason="busy_mode")
        else:
            snap = self._context.mood_engine.set_character(profile.character_id, profile)
        self._emit_mood_if_changed(snap)
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def cancel_character_transient_state(self) -> None:
        """Reset transient animation/feedback/typing flags cleanly on character switch."""
        self._followup_timer.stop()
        self._expected_temporary_state = None
        self._is_playing_typing_state = False
        self._is_playing_typing_state = False
        self._context.set_runtime_flags(typing_active=False)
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
        if self._enable_lifecycle_timer and not self._lifecycle_timer.isActive():
            self._lifecycle_timer.start(self._lifecycle_interval_ms)
        if self._enable_proactive_timer and not self._proactive_timer.isActive():
            self._schedule_next_proactive_tick()
        self.tick_lifecycle()

    def pause(self) -> None:
        """Pause timers safely while the buddy window is hidden or inactive."""
        self._active = False
        self._context.set_runtime_flags(buddy_visible=False)
        self._lifecycle_timer.stop()
        self._proactive_timer.stop()
        self._followup_timer.stop()
        self._welcome_timer.stop()
        self._expected_temporary_state = None
        self._is_playing_typing_state = False

    def shutdown(self) -> None:
        """Stop all internal timers cleanly during window close or app shutdown."""
        self._active = False
        self._lifecycle_timer.stop()
        self._proactive_timer.stop()
        self._followup_timer.stop()
        self._welcome_timer.stop()
        self._expected_temporary_state = None
        self._is_playing_typing_state = False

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

        target_state, spec = resolve_emotion_and_state(
            category,
            self._animation_controller.available_states,
            profile_overrides=self._profile.emotion_overrides,
        )

        # Quiet mode keeps return-to-active calm (no happy popups or speech bubbles).
        show_bubble = False
        if category == InteractionCategory.USER_RETURNED:
            if self._context.interaction_preference == "quiet":
                target_state = AnimationState.IDLE.value
            elif (
                self._context.interaction_preference == "very_interactive"
                and AnimationState.EXCITED.value in self._animation_controller.available_states
            ):
                target_state = AnimationState.EXCITED.value
            show_bubble = self._context.can_show_return_greeting()
        else:
            duration_candidate = int(
                round(spec.bubble_duration_ms * self._context.policy.bubble_duration_multiplier)
            )
            show_bubble = duration_candidate > 0 and self._context.allows_utility_bubble(category)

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

        restore_ms = spec.restore_to_idle_after_ms
        if animation_accepted and restore_ms is None and category != InteractionCategory.ACTIVITY_SLEEP:
            manifest = self._animation_controller.manifest
            anim_def = manifest.get_animation(target_state) if manifest is not None else None
            if anim_def is not None and anim_def.loop and target_state != AnimationState.IDLE.value:
                restore_ms = 2600
        if animation_accepted and restore_ms is not None and restore_ms > 0:
            self._expected_temporary_state = target_state
            self._followup_timer.start(restore_ms)

        duration_ms = (
            int(round(spec.bubble_duration_ms * self._context.policy.bubble_duration_multiplier))
            if show_bubble
            else 0
        )
        proactive_subcat: str = ""
        if not show_bubble:
            message = ""
        elif category == InteractionCategory.BUDDY_INITIATED:
            proactive_subcat, message = self._conversation_engine.select_proactive_category_and_text(
                self._profile,
                mood=self._context.current_mood,
                user_name=self._context.user_name,
                buddy_display_name=self._context.buddy_display_name,
                user_activity_state=self._context.user_activity_state,
                is_typing=self._context.typing_active,
                is_focus_active=self._context.is_focus_active(),
                recent_messages=self._context.recent_messages,
                recent_categories=self._context.recent_categories,
            )
        elif category == InteractionCategory.UNANSWERED_PROMPT:
            stage = int(event.metadata.get("stage", 1))
            stage_cat = f"unanswered_{min(3, max(1, stage))}"
            message = self._selector.select_response(
                self._profile,
                stage_cat if stage_cat in self._profile.responses_by_category else "buddy_initiated",
                user_name=self._context.user_name,
                buddy_display_name=self._context.buddy_display_name,
                recent_messages=self._context.recent_messages,
                mood=self._context.current_mood.value,
            )
        elif had_unanswered and category == InteractionCategory.GREETING and "reconnected" in self._profile.responses_by_category:
            message = self._selector.select_response(
                self._profile,
                "reconnected",
                user_name=self._context.user_name,
                buddy_display_name=self._context.buddy_display_name,
                recent_messages=self._context.recent_messages,
                mood=self._context.current_mood.value,
            )
        else:
            message = self._selector.select_response(
                self._profile,
                category.value,
                user_name=self._context.user_name,
                buddy_display_name=self._context.buddy_display_name,
                recent_messages=self._context.recent_messages,
                mood=self._context.current_mood.value,
            )

        if category == InteractionCategory.USER_RETURNED and show_bubble:
            self._context.record_return_greeting()

        self._context.record_reaction(
            category,
            bubble_text=message if show_bubble else "",
            bubble_duration_ms=duration_ms if show_bubble else 0,
        )
        if proactive_subcat:
            self._context._recent_categories.append(proactive_subcat)
        if category == InteractionCategory.BUDDY_INITIATED and show_bubble and not self._context.is_protected_for_unanswered():
            self._context.unanswered_tracker.mark_invitation_sent()

        recorded = False
        if (
            self._history is not None
            and self._context.conversation_history_enabled
            and should_record_interaction(category.value)
        ):
            try:
                self._history.append(
                    category=category.value,
                    message=message,
                    speaker="buddy",
                    topic_tag=event.topic_tag,
                )
                recorded = True
                self.history_updated.emit()
            except OSError as exc:
                logger.warning("Failed to append conversation history (%s).", type(exc).__name__)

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
            visual_feedback=spec.visual_feedback,
        )

        if spec.visual_feedback and animation_accepted and not self._context.dnd_enabled:
            self.visual_feedback_requested.emit(spec.visual_feedback, 1650)
        if show_bubble:
            self.bubble_requested.emit(message, duration_ms, category.value)
        self.reaction_ready.emit(reaction)
        logger.debug(
            "Processed interaction=%s state=%s accepted=%s bubble=%s",
            category.value,
            target_state,
            animation_accepted,
            show_bubble,
        )
        return reaction

    def greet(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper triggering a companion greeting."""
        return self.handle_event(
            InteractionEvent(
                category=InteractionCategory.GREETING,
                source=InteractionSource.USER,
                force=force,
            )
        )

    def pet(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper for petting Mochi."""
        return self.handle_event(
            InteractionEvent(category=InteractionCategory.PET, source=InteractionSource.USER, force=force)
        )

    def hug(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper for hugging Mochi."""
        return self.handle_event(
            InteractionEvent(category=InteractionCategory.HUG, source=InteractionSource.USER, force=force)
        )

    def play(self, *, force: bool = False) -> InteractionReaction:
        """Convenience wrapper for a quick playful reaction."""
        return self.handle_event(
            InteractionEvent(category=InteractionCategory.PLAY, source=InteractionSource.USER, force=force)
        )

    def start_conversation(self) -> InteractionReaction:
        """Transition Mochi to attentive thinking state for quick companion talk."""
        return self.handle_event(
            InteractionEvent(
                category=InteractionCategory.CONVERSATION_START,
                source=InteractionSource.USER,
                force=True,
            )
        )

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
        if not self._context.typing_reaction_enabled or self._context.dnd_enabled:
            return False
        if not self._active:
            return False
        self._context.set_runtime_flags(typing_active=True)
        snap = self._context.mood_engine.mark_meaningful_activity(reason="typing")
        self._emit_mood_if_changed(snap)

        cur = self._animation_controller.current_state
        resolved_typing = self._animation_controller.resolve_state(AnimationState.TYPING.value)

        # Keep active typing synchronized without restarting animation on every keypress.
        if (
            self._is_playing_typing_state
            and resolved_typing
            and cur == resolved_typing
            and not self._context.is_interaction_busy()
            and not self._followup_timer.isActive()
        ):
            self.visual_feedback_requested.emit("typing_tap", 1100)
            return True

        if (
            self._context.is_interaction_busy()
            or self._followup_timer.isActive()
            or cur
            in {
                AnimationState.SLEEPING.value,
                AnimationState.HUGGING.value,
                AnimationState.EXCITED.value,
                AnimationState.HAPPY.value,
                AnimationState.SAD.value,
                AnimationState.LISTENING.value,
                AnimationState.THINKING.value,
            }
        ):
            return False

        accepted = self._animation_controller.request_state(AnimationState.TYPING)
        if accepted:
            self._is_playing_typing_state = True
            self.visual_feedback_requested.emit("typing_tap", 1100)
        return accepted

    def handle_typing_stopped(self) -> bool:
        """Return smoothly from typing animation back to idle once typing stops."""
        self._context.set_runtime_flags(typing_active=False)
        was_typing_state = self._is_playing_typing_state
        self._is_playing_typing_state = False
        if not was_typing_state:
            return False
        if self._followup_timer.isActive() or self._context.is_interaction_busy():
            return False
        cur = self._animation_controller.current_state
        resolved_typing = self._animation_controller.resolve_state(AnimationState.TYPING.value)
        self.visual_feedback_requested.emit("", 0)
        if resolved_typing and cur == resolved_typing and cur != AnimationState.IDLE.value:
            return self._animation_controller.request_state(AnimationState.IDLE)
        return False

    def tick_lifecycle(self) -> None:
        """Evaluate busy expiry, gentle unanswered escalation, and gradual mood drift cleanly."""
        if self._context.busy_manager.check_expiry():
            status = self._context.busy_status()
            self.busy_state_changed.emit(status)
            snap = self._context.mood_engine.evaluate(
                is_busy=False,
                is_dnd=self._context.dnd_enabled,
                is_focus_active=self._context.is_focus_active(),
                is_sleeping=(self._animation_controller.current_state == AnimationState.SLEEPING.value),
                is_typing=self._context.typing_active,
                is_user_active=(self._context.user_activity_state != "extended_inactive"),
            )
            self._emit_mood_if_changed(snap)
            if self._active and self._enable_proactive_timer:
                self._schedule_next_proactive_tick()
            # Optional single polite greeting after timed busy ends (zero missed-message backlog).
            if (
                self._active
                and not self._context.dnd_enabled
                and not self._context.is_in_quiet_hours()
                and self._context.interaction_preference != "quiet"
                and self._context.speech_bubbles_enabled
                and not self._context.is_speaking()
                and not self._context.chat_open
                and "busy_ended" in self._profile.responses_by_category
            ):
                msg = self._selector.select_response(
                    self._profile,
                    "busy_ended",
                    user_name=self._context.user_name,
                    buddy_display_name=self._context.buddy_display_name,
                    recent_messages=self._context.recent_messages,
                )
                self._context.record_reaction(
                    InteractionCategory.GREETING,
                    bubble_text=msg,
                    bubble_duration_ms=3400,
                )
                self.bubble_requested.emit(msg, 3400, InteractionCategory.GREETING.value)
            return

        if self._active:
            stage = self._context.unanswered_tracker.evaluate(
                is_protected=self._context.is_protected_for_unanswered()
            )
            if stage is not None:
                snap = self._context.mood_engine.apply_unanswered_escalation(
                    stage,
                    is_protected=self._context.is_protected_for_unanswered(),
                )
                self._emit_mood_if_changed(snap)
                self.handle_event(
                    InteractionEvent(
                        category=InteractionCategory.UNANSWERED_PROMPT,
                        source=InteractionSource.BUDDY,
                        metadata={"stage": stage},
                    )
                )

        snap = self._context.mood_engine.evaluate(
            is_busy=self._context.is_busy_mode_active(),
            is_dnd=self._context.dnd_enabled,
            is_focus_active=self._context.is_focus_active(),
            is_sleeping=(self._animation_controller.current_state == AnimationState.SLEEPING.value),
            is_typing=self._context.typing_active,
            is_user_active=(self._context.user_activity_state == "active_working"),
        )
        self._emit_mood_if_changed(snap)

    def send_user_chat_message(self, user_text: str) -> InteractionReaction:
        """Process a user's written chat message offline with context, mood recovery, and history."""
        cleaned = str(user_text or "").strip()
        if not cleaned:
            return InteractionReaction(accepted=False, category="conversation_reply", rejection_reason="empty_message")

        had_unanswered = self._context.unanswered_tracker.mark_user_replied()
        self._recent_user_messages.append(cleaned)

        reply = self._conversation_engine.generate_reply(
            cleaned,
            self._profile,
            mood=self._context.current_mood,
            user_name=self._context.user_name,
            buddy_display_name=self._context.buddy_display_name,
            recent_messages=self._context.recent_messages,
            recent_user_messages=tuple(self._recent_user_messages),
            had_unanswered=had_unanswered,
            is_busy=self._context.is_busy_mode_active(),
        )

        snap = self._context.mood_engine.record_interaction(reply.category, is_chat=True)
        self._emit_mood_if_changed(snap)

        self._followup_timer.stop()
        self._is_playing_typing_state = False
        anim_accepted = self._animation_controller.request_state(reply.preferred_animation, force=True)
        if anim_accepted and reply.preferred_animation != AnimationState.IDLE.value:
            self._expected_temporary_state = self._animation_controller.current_state
            self._followup_timer.start(3000)

        self._context.record_reaction(
            reply.category,
            bubble_text=reply.text,
            bubble_duration_ms=0 if self._context.chat_open else 3800,
        )

        recorded = False
        if self._history is not None and self._context.conversation_history_enabled:
            try:
                self._history.append(
                    category="user_chat",
                    message=cleaned,
                    speaker="user",
                    topic_tag=reply.intent_tag,
                )
                self._history.append(
                    category=reply.category.value,
                    message=reply.text,
                    speaker="buddy",
                    topic_tag=reply.intent_tag,
                )
                recorded = True
                self.history_updated.emit()
            except OSError as exc:
                logger.warning("Failed to record chat conversation (%s).", type(exc).__name__)

        reaction = InteractionReaction(
            accepted=True,
            category=reply.category.value,
            animation_state=self._animation_controller.current_state,
            animation_accepted=anim_accepted,
            followup_state=AnimationState.IDLE.value,
            bubble_text=reply.text,
            bubble_duration_ms=0 if self._context.chat_open else 3800,
            show_bubble=not self._context.chat_open and self._context.speech_bubbles_enabled,
            record_history=recorded,
            visual_feedback=reply.visual_feedback,
        )
        if reply.visual_feedback and anim_accepted and not self._context.dnd_enabled:
            self.visual_feedback_requested.emit(reply.visual_feedback, 1550)
        if reaction.show_bubble:
            self.bubble_requested.emit(reply.text, 3800, reply.category.value)
        self.chat_reply_ready.emit(reaction)
        self.reaction_ready.emit(reaction)
        return reaction

    def activate_busy_mode(self, minutes: int | None) -> tuple[BusyStatus, str]:
        """Enable respectful timed/indefinite Busy mode and reply warmly without guilt."""
        status = self._context.busy_manager.enable(minutes)
        self._context.unanswered_tracker.reset()
        snap = self._context.mood_engine.apply_busy_or_calm_state(reason="busy_mode")
        self._emit_mood_if_changed(snap)
        self.busy_state_changed.emit(status)

        confirmation = self._selector.select_response(
            self._profile,
            "busy_confirmed",
            user_name=self._context.user_name,
            buddy_display_name=self._context.buddy_display_name,
            recent_messages=self._context.recent_messages,
        )
        if self._history is not None and self._context.conversation_history_enabled:
            try:
                self._history.append(
                    category="busy_confirmed",
                    message=confirmation,
                    speaker="buddy",
                    topic_tag="busy_mode",
                )
                self.history_updated.emit()
            except OSError:
                pass
        if not self._context.chat_open and self._context.speech_bubbles_enabled:
            self.bubble_requested.emit(confirmation, 3400, InteractionCategory.BUSY_CONFIRMED.value)
        return status, confirmation

    def cancel_busy_mode(self) -> BusyStatus:
        """Manually end Busy mode and restore normal proactive cadence without backlog."""
        status = self._context.busy_manager.cancel()
        self._context.unanswered_tracker.reset()
        snap = self._context.mood_engine.evaluate(
            is_busy=False,
            is_dnd=self._context.dnd_enabled,
            is_focus_active=self._context.is_focus_active(),
            is_sleeping=(self._animation_controller.current_state == AnimationState.SLEEPING.value),
            is_typing=self._context.typing_active,
            is_user_active=(self._context.user_activity_state == "active_working"),
        )
        self._emit_mood_if_changed(snap)
        self.busy_state_changed.emit(status)
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()
        return status

    def handle_activity_sleep(self) -> InteractionReaction:
        """Transition Mochi gently into silent sleeping animation on extended inactivity."""
        return self.handle_event(
            InteractionEvent(
                category=InteractionCategory.ACTIVITY_SLEEP,
                source=InteractionSource.SYSTEM,
            )
        )

    def handle_activity_wake(self, was_extended: bool = True) -> InteractionReaction | None:
        """Wake Mochi naturally on resumed activity, respecting short pauses and cooldowns."""
        if not was_extended:
            if self._animation_controller.current_state == AnimationState.SLEEPING.value:
                self._animation_controller.request_state(AnimationState.IDLE)
            return None
        return self.handle_event(
            InteractionEvent(
                category=InteractionCategory.USER_RETURNED,
                source=InteractionSource.SYSTEM,
            )
        )

    def try_buddy_initiated_interaction(self, *, force: bool = False) -> InteractionReaction:
        """Attempt one polite, rate-limited buddy-initiated check-in."""
        return self.handle_event(
            InteractionEvent(
                category=InteractionCategory.BUDDY_INITIATED,
                source=InteractionSource.BUDDY,
                force=force,
            )
        )

    def _handle_dismissal(self, event: InteractionEvent) -> InteractionReaction:
        self._followup_timer.stop()
        dismissed_cat = event.dismissed_category or (self._context.active_bubble_category or "")
        self._context.record_dismissal(dismissed_cat)
        self.bubble_dismiss_requested.emit()

        if self._animation_controller.current_state in {
            AnimationState.TALKING.value,
            AnimationState.THINKING.value,
            AnimationState.LISTENING.value,
            AnimationState.SAD.value,
        }:
            self._expected_temporary_state = None
            self._animation_controller.request_state(AnimationState.IDLE)

        reaction = InteractionReaction(
            accepted=True,
            category=InteractionCategory.DISMISS.value,
            animation_state=AnimationState.IDLE.value,
            animation_accepted=True,
            followup_state=AnimationState.IDLE.value,
            show_bubble=False,
        )
        self.reaction_ready.emit(reaction)
        return reaction

    def _on_followup_timeout(self) -> None:
        self._followup_timer.stop()
        expected = self._expected_temporary_state
        self._expected_temporary_state = None
        if expected and self._animation_controller.current_state == expected:
            self._animation_controller.request_state(AnimationState.IDLE)

    def _on_proactive_timer(self) -> None:
        if not self._active:
            return
        self._startup_phase_pending = False
        self.tick_lifecycle()
        self.try_buddy_initiated_interaction()
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def clear_conversation_history(self) -> None:
        """Clear local persisted conversation history, recent chat memory, and unanswered state."""
        if self._history is not None:
            self._history.clear()
        self._recent_user_messages.clear()
        self._context.clear_recent_memory()
        self._context.unanswered_tracker.reset()
        self.history_updated.emit()

    def refresh_proactive_schedule(self) -> None:
        """Apply updated proactive interaction toggle or cooldown scaling without duplicates."""
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def _schedule_next_proactive_tick(self) -> None:
        policy = self._context.policy
        if not policy.proactive_enabled or not self._context.proactive_interactions_enabled:
            self._proactive_timer.stop()
            return
        multiplier = max(0.25, min(1.5, float(self._profile.proactive_frequency_multiplier)))
        if policy.preference == "quiet":
            # Personality never increases proactive interruptions when user chose quiet mode.
            multiplier = min(1.0, multiplier)
        base_ms = (
            policy.proactive_startup_delay_ms
            if self._startup_phase_pending
            else policy.proactive_interval_ms
        )
        scaled_ms = (base_ms * self._context.cooldown_scale) / multiplier
        interval_ms = max(1000, int(round(scaled_ms)))
        self._proactive_timer.start(interval_ms)
