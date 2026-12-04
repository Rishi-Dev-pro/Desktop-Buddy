"""Central lifecycle-safe interaction controller bridging personality and AnimationController."""

from __future__ import annotations

import logging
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

    def __init__(
        self,
        animation_controller: AnimationController,
        *,
        personality_profile: PersonalityProfile | None = None,
        context_manager: InteractionContextManager | None = None,
        history_store: ConversationHistoryStore | None = None,
        selector: ResponseSelector | None = None,
        enable_proactive_timer: bool = True,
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
        self._history = history_store
        self._selector = selector or ResponseSelector()
        self._enable_proactive_timer = bool(enable_proactive_timer)

        self._active: bool = False
        self._expected_temporary_state: str | None = None
        self._startup_phase_pending: bool = True

        self._followup_timer = QTimer(self)
        self._followup_timer.setSingleShot(True)
        self._followup_timer.timeout.connect(self._on_followup_timeout)

        self._proactive_timer = QTimer(self)
        self._proactive_timer.setSingleShot(True)
        self._proactive_timer.timeout.connect(self._on_proactive_timer)

        self._welcome_timer = QTimer(self)
        self._welcome_timer.setSingleShot(True)
        self._welcome_timer.timeout.connect(lambda: self.greet(force=True))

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
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def start(self) -> None:
        """Activate controlled buddy-initiated interaction scheduling when visible."""
        self._active = True
        self._context.set_runtime_flags(buddy_visible=True, onboarding_active=False)
        if self._enable_proactive_timer and not self._proactive_timer.isActive():
            self._schedule_next_proactive_tick()

    def pause(self) -> None:
        """Pause timers safely while the buddy window is hidden or inactive."""
        self._active = False
        self._context.set_runtime_flags(buddy_visible=False)
        self._proactive_timer.stop()
        self._followup_timer.stop()
        self._welcome_timer.stop()
        self._expected_temporary_state = None

    def shutdown(self) -> None:
        """Stop all internal timers cleanly during window close or app shutdown."""
        self._active = False
        self._proactive_timer.stop()
        self._followup_timer.stop()
        self._welcome_timer.stop()
        self._expected_temporary_state = None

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

        animation_accepted = self._animation_controller.request_state(
            target_state,
            force=bool(
                event.force
                and category not in {InteractionCategory.BUDDY_INITIATED, InteractionCategory.USER_RETURNED}
            ),
        )

        restore_ms = spec.restore_to_idle_after_ms
        if animation_accepted and restore_ms is not None and restore_ms > 0:
            self._expected_temporary_state = target_state
            self._followup_timer.start(restore_ms)

        duration_ms = (
            int(round(spec.bubble_duration_ms * self._context.policy.bubble_duration_multiplier))
            if show_bubble
            else 0
        )
        message = (
            self._selector.select_response(
                self._profile,
                category.value,
                user_name=self._context.user_name,
                buddy_display_name=self._context.buddy_display_name,
                recent_messages=self._context.recent_messages,
            )
            if show_bubble
            else ""
        )
        if category == InteractionCategory.USER_RETURNED and show_bubble:
            self._context.record_return_greeting()

        self._context.record_reaction(
            category,
            bubble_text=message if show_bubble else "",
            bubble_duration_ms=duration_ms if show_bubble else 0,
        )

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
        """Keep interaction context aligned with coarse desktop activity state."""
        self._context.set_runtime_flags(user_activity_state=new_state)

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
        expected = self._expected_temporary_state
        self._expected_temporary_state = None
        if expected and self._animation_controller.current_state == expected:
            self._animation_controller.request_state(AnimationState.IDLE)

    def _on_proactive_timer(self) -> None:
        if not self._active:
            return
        self._startup_phase_pending = False
        self.try_buddy_initiated_interaction()
        if self._active and self._enable_proactive_timer:
            self._schedule_next_proactive_tick()

    def clear_conversation_history(self) -> None:
        """Clear local persisted conversation history and recent anti-repeat memory."""
        if self._history is not None:
            self._history.clear()
        self._context.clear_recent_memory()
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
