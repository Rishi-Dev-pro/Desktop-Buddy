"""Structured local context tracking, cooldowns, suppression, and preference tuning."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.core.constants import (
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    DEFAULT_INTERACTION_PREFERENCE,
)
from desktop_buddy.interaction.events import (
    InteractionCategory,
    InteractionEvent,
    normalize_interaction_category,
)
from desktop_buddy.interaction.interaction_memory import InteractionMemoryTracker
from desktop_buddy.interaction.mood import CompanionMood, MoodEngine, MoodSnapshot
from desktop_buddy.interaction.tracker import (
    BusyModeManager,
    BusyStatus,
    UnansweredTracker,
)
from desktop_buddy.onboarding.profile import normalize_interaction_preference

if TYPE_CHECKING:
    from desktop_buddy.personality.models import PersonalityProfile


@dataclass(frozen=True)
class PreferencePolicy:
    """Frequency, cooldown, and backoff parameters per Phase 04 interaction preference."""

    preference: str
    proactive_enabled: bool
    proactive_startup_delay_ms: int
    proactive_interval_ms: int
    max_unsolicited_per_hour: int
    user_action_cooldown_seconds: float
    proactive_cooldown_seconds: float
    dismiss_suppression_seconds: float
    bubble_duration_multiplier: float


PREFERENCE_POLICIES: dict[str, PreferencePolicy] = {
    "quiet": PreferencePolicy(
        preference="quiet",
        proactive_enabled=True,
        proactive_startup_delay_ms=180_000,
        proactive_interval_ms=600_000,
        max_unsolicited_per_hour=1,
        user_action_cooldown_seconds=0.8,
        proactive_cooldown_seconds=600.0,
        dismiss_suppression_seconds=360.0,
        bubble_duration_multiplier=0.9,
    ),
    "balanced": PreferencePolicy(
        preference="balanced",
        proactive_enabled=True,
        proactive_startup_delay_ms=25_000,
        proactive_interval_ms=150_000,
        max_unsolicited_per_hour=6,
        user_action_cooldown_seconds=0.6,
        proactive_cooldown_seconds=120.0,
        dismiss_suppression_seconds=180.0,
        bubble_duration_multiplier=1.0,
    ),
    "very_interactive": PreferencePolicy(
        preference="very_interactive",
        proactive_enabled=True,
        proactive_startup_delay_ms=10_000,
        proactive_interval_ms=55_000,
        max_unsolicited_per_hour=14,
        user_action_cooldown_seconds=0.4,
        proactive_cooldown_seconds=45.0,
        dismiss_suppression_seconds=90.0,
        bubble_duration_multiplier=1.1,
    ),
}


def get_preference_policy(preference: str) -> PreferencePolicy:
    """Return normalized PreferencePolicy for quiet/balanced/very_interactive."""
    normalized = normalize_interaction_preference(preference)
    return PREFERENCE_POLICIES.get(normalized, PREFERENCE_POLICIES[DEFAULT_INTERACTION_PREFERENCE])


_AFFECTION_CATEGORIES = frozenset(
    {
        InteractionCategory.PET.value,
        InteractionCategory.HUG.value,
        InteractionCategory.PLAY.value,
        InteractionCategory.COMPLIMENT.value,
    }
)


class InteractionContextManager:
    """Maintains lightweight recent interaction state without computer or key monitoring."""

    def __init__(
        self,
        *,
        user_name: str = "",
        buddy_display_name: str = DEFAULT_BUDDY_DISPLAY_NAME,
        interaction_preference: str = DEFAULT_INTERACTION_PREFERENCE,
        monotonic_fn: Callable[[], float] | None = None,
        wall_utc_fn: Callable[[], datetime] | None = None,
        is_focus_active_fn: Callable[[], bool] | None = None,
        is_quiet_hours_fn: Callable[[], bool] | None = None,
        mood_engine: MoodEngine | None = None,
        busy_manager: BusyModeManager | None = None,
        unanswered_tracker: UnansweredTracker | None = None,
    ) -> None:
        self._monotonic = monotonic_fn or time.monotonic
        self._is_focus_active = is_focus_active_fn or (lambda: False)
        self._is_quiet_hours = is_quiet_hours_fn or (lambda: False)
        self._mood_engine = mood_engine or MoodEngine(monotonic_fn=self._monotonic)
        self._busy_manager = busy_manager or BusyModeManager(wall_utc_fn=wall_utc_fn)
        self._unanswered_tracker = unanswered_tracker or UnansweredTracker(monotonic_fn=self._monotonic)
        self._user_name = user_name.strip()
        self._buddy_display_name = buddy_display_name.strip() or DEFAULT_BUDDY_DISPLAY_NAME
        self._preference = normalize_interaction_preference(interaction_preference)
        self._active_character_id: str = DEFAULT_CHARACTER_ID

        self._recent_messages: deque[str] = deque(maxlen=12)
        self._recent_categories: deque[str] = deque(maxlen=12)
        self._last_category_at: dict[str, float] = {}
        self._suppressed_until: dict[str, float] = {}
        self._unsolicited_timestamps: deque[float] = deque()

        self._active_bubble_category: str | None = None
        self._active_bubble_expires_at: float = 0.0
        self._buddy_visible: bool = True
        self._menu_open: bool = False
        self._chat_open: bool = False
        self._typing_active: bool = False
        self._is_dragging: bool = False
        self._onboarding_active: bool = False
        self._user_activity_state: str = "active_working"
        self._return_greeting_enabled: bool = True
        self._return_greeting_cooldown_seconds: float = 180.0
        self._last_return_greeting_at: float | None = None
        self._dnd_enabled: bool = False
        self._timer_notifications_enabled: bool = True
        self._focus_notifications_enabled: bool = True
        self._proactive_enabled: bool = True
        self._cooldown_scale: float = 1.0
        self._startup_greeting_enabled: bool = True
        self._speech_bubbles_enabled: bool = True
        self._affection_bubbles_enabled: bool = True
        self._suppress_proactive_during_focus: bool = True
        self._conversation_history_enabled: bool = True
        self._idle_sleep_enabled: bool = True
        self._typing_reaction_enabled: bool = True
        self._interactive_reactions_enabled: bool = True
        self._spontaneous_dialogue_enabled: bool = True
        self._attention_initiative_frequency: str = "balanced"
        self._motion_detection_enabled: bool = True
        self._motion_sensitivity: str = "normal"
        self._sleeping: bool = False
        self._interaction_memory = InteractionMemoryTracker(character_id=self._active_character_id)

    @property
    def user_name(self) -> str:
        """Return customized user nickname, if available."""
        return self._user_name

    @property
    def buddy_display_name(self) -> str:
        """Return personalized companion display name."""
        return self._buddy_display_name

    @property
    def interaction_preference(self) -> str:
        """Return active normalized preference key."""
        return self._preference

    @property
    def policy(self) -> PreferencePolicy:
        """Return active PreferencePolicy matching user preference."""
        return get_preference_policy(self._preference)

    @property
    def recent_messages(self) -> tuple[str, ...]:
        """Return recently displayed speech messages to avoid repetition."""
        return tuple(self._recent_messages)

    @property
    def recent_categories(self) -> tuple[str, ...]:
        """Return recently executed interaction category keys."""
        return tuple(self._recent_categories)

    @property
    def active_bubble_category(self) -> str | None:
        """Return the category of the currently active bubble, or None if expired/cleared."""
        if self._active_bubble_category is None:
            return None
        if self._monotonic() >= self._active_bubble_expires_at:
            self._active_bubble_category = None
            return None
        return self._active_bubble_category

    def update_user_preferences(
        self,
        *,
        user_name: str | None = None,
        buddy_display_name: str | None = None,
        interaction_preference: str | None = None,
    ) -> None:
        """Update user/buddy names and interaction style from onboarding or settings."""
        if user_name is not None:
            self._user_name = user_name.strip()
        if buddy_display_name is not None:
            self._buddy_display_name = buddy_display_name.strip() or DEFAULT_BUDDY_DISPLAY_NAME
        if interaction_preference is not None:
            self._preference = normalize_interaction_preference(interaction_preference)
            if self._preference == "quiet":
                self._unanswered_tracker.reset()

    def set_runtime_flags(
        self,
        *,
        buddy_visible: bool | None = None,
        menu_open: bool | None = None,
        chat_open: bool | None = None,
        typing_active: bool | None = None,
        is_dragging: bool | None = None,
        onboarding_active: bool | None = None,
        user_activity_state: str | None = None,
        sleeping: bool | None = None,
    ) -> None:
        """Update UI visibility/interaction flags cleanly."""
        if buddy_visible is not None:
            self._buddy_visible = bool(buddy_visible)
        if menu_open is not None:
            self._menu_open = bool(menu_open)
        if chat_open is not None:
            self._chat_open = bool(chat_open)
        if typing_active is not None:
            self._typing_active = bool(typing_active)
        if is_dragging is not None:
            self._is_dragging = bool(is_dragging)
        if onboarding_active is not None:
            self._onboarding_active = bool(onboarding_active)
        if user_activity_state is not None:
            self._user_activity_state = str(user_activity_state).strip().lower()
        if sleeping is not None:
            self._sleeping = bool(sleeping)

    def set_return_greeting_policy(
        self,
        *,
        enabled: bool | None = None,
        cooldown_seconds: float | None = None,
    ) -> None:
        """Configure wake-up return greeting toggle and cooldown."""
        if enabled is not None:
            self._return_greeting_enabled = bool(enabled)
        if cooldown_seconds is not None:
            self._return_greeting_cooldown_seconds = max(10.0, float(cooldown_seconds))

    @property
    def user_activity_state(self) -> str:
        """Return latest reported coarse user activity state."""
        return self._user_activity_state

    def is_interaction_busy(self) -> bool:
        """Return True while user menu, drag, or active speech bubble is running."""
        return self._menu_open or self._is_dragging or self.is_speaking()

    def can_show_return_greeting(self) -> bool:
        """Return True if waking from inactivity may show a polite greeting bubble."""
        if not self._speech_bubbles_enabled or not self._return_greeting_enabled or self._preference == "quiet":
            return False
        if not self._buddy_visible or self._onboarding_active or self.is_interaction_busy():
            return False
        if self._dnd_enabled or self._busy_manager.active or self.is_in_quiet_hours():
            return False
        if self.is_suppressed(InteractionCategory.USER_RETURNED.value) or self.is_suppressed(
            InteractionCategory.BUDDY_INITIATED.value
        ):
            return False
        if self._last_return_greeting_at is not None:
            if (self._monotonic() - self._last_return_greeting_at) < self._return_greeting_cooldown_seconds:
                return False
        return True

    def record_return_greeting(self) -> None:
        """Record timestamp of an emitted wake-up greeting bubble."""
        self._last_return_greeting_at = self._monotonic()

    @property
    def active_character_id(self) -> str:
        """Return currently active validated character_id for session & history partitioning."""
        return self._active_character_id

    def set_active_character_id(self, character_id: str) -> str:
        """Update tracked character_id used to partition history & interaction buffers."""
        clean = normalize_character_id(character_id)
        if clean:
            self._active_character_id = clean
            self._interaction_memory.clear(character_id=clean)
        return self._active_character_id

    @property
    def interaction_memory(self) -> InteractionMemoryTracker:
        """Return bounded character-scoped interaction pattern tracker."""
        return self._interaction_memory

    def clear_interaction_memory(self, character_id: str | None = None) -> None:
        """Clear transient click/pet/hug/play tracking without wiping user preferences."""
        self._interaction_memory.clear(character_id=character_id)

    def export_character_session_state(self) -> dict[str, Any]:
        """Export transient Python runtime buffers for the active character cleanly."""
        return {
            "recent_messages": list(self._recent_messages),
            "recent_categories": list(self._recent_categories),
            "last_category_at": dict(self._last_category_at),
            "suppressed_until": dict(self._suppressed_until),
            "unsolicited_timestamps": list(self._unsolicited_timestamps),
            "last_return_greeting_at": self._last_return_greeting_at,
            "mood_state": self._mood_engine.export_state(),
            "interaction_memory": self._interaction_memory.export_state(),
        }

    def restore_character_session_state(
        self,
        snapshot: dict[str, Any] | None,
        *,
        character_id: str,
        profile: PersonalityProfile | None = None,
    ) -> MoodSnapshot:
        """Restore isolated per-character runtime buffers & mood without cross-character leakage."""
        clean = self.set_active_character_id(character_id)
        self._active_bubble_category = None
        self._active_bubble_expires_at = 0.0
        self._unanswered_tracker.reset()
        self._recent_messages.clear()
        self._recent_categories.clear()
        self._last_category_at.clear()
        self._suppressed_until.clear()
        self._unsolicited_timestamps.clear()
        self._last_return_greeting_at = None

        if isinstance(snapshot, dict):
            self._recent_messages.extend(str(m) for m in snapshot.get("recent_messages", ()) if isinstance(m, str))
            self._recent_categories.extend(str(c) for c in snapshot.get("recent_categories", ()) if isinstance(c, str))
            raw_last_cat = snapshot.get("last_category_at")
            if isinstance(raw_last_cat, dict):
                self._last_category_at.update(
                    {str(k): float(v) for k, v in raw_last_cat.items() if isinstance(v, (int, float))}
                )
            raw_supp = snapshot.get("suppressed_until")
            if isinstance(raw_supp, dict):
                self._suppressed_until.update(
                    {str(k): float(v) for k, v in raw_supp.items() if isinstance(v, (int, float))}
                )
            raw_unsol = snapshot.get("unsolicited_timestamps")
            if isinstance(raw_unsol, list):
                self._unsolicited_timestamps.extend(float(v) for v in raw_unsol if isinstance(v, (int, float)))
            last_rg = snapshot.get("last_return_greeting_at")
            if isinstance(last_rg, (int, float)):
                self._last_return_greeting_at = float(last_rg)
            mood_snap_raw = snapshot.get("mood_state")
            mood_snap = self._mood_engine.restore_state(
                mood_snap_raw if isinstance(mood_snap_raw, dict) else None,
                character_id=clean,
                profile=profile,
            )
            im_raw = snapshot.get("interaction_memory")
            self._interaction_memory.restore_state(
                im_raw if isinstance(im_raw, dict) else None,
                character_id=clean,
            )
        else:
            mood_snap = self._mood_engine.set_character(clean, profile)
            self._interaction_memory.clear(character_id=clean)

        if self.is_busy_mode_active():
            return self._mood_engine.apply_busy_or_calm_state(reason="busy_mode")
        return mood_snap

    def clear_active_bubble(self) -> None:
        """Clear active speaking indicator without applying dismissal suppression."""
        self._active_bubble_category = None
        self._active_bubble_expires_at = 0.0

    def clear_recent_memory(self) -> None:
        """Reset recent message/category anti-repeat caches cleanly on history reset."""
        self._recent_messages.clear()
        self._recent_categories.clear()

    def set_utility_notification_policy(
        self,
        *,
        dnd_enabled: bool | None = None,
        timer_notifications_enabled: bool | None = None,
        focus_notifications_enabled: bool | None = None,
    ) -> None:
        """Configure Phase 07 DND and utility notification preferences."""
        if dnd_enabled is not None:
            self._dnd_enabled = bool(dnd_enabled)
        if timer_notifications_enabled is not None:
            self._timer_notifications_enabled = bool(timer_notifications_enabled)
        if focus_notifications_enabled is not None:
            self._focus_notifications_enabled = bool(focus_notifications_enabled)

    def set_interaction_preferences(
        self,
        *,
        proactive_enabled: bool | None = None,
        cooldown_scale: float | None = None,
        startup_greeting_enabled: bool | None = None,
        speech_bubbles_enabled: bool | None = None,
        affection_bubbles_enabled: bool | None = None,
        suppress_proactive_during_focus: bool | None = None,
        conversation_history_enabled: bool | None = None,
        dynamic_moods_enabled: bool | None = None,
        mood_sensitivity: float | str | None = None,
        unanswered_reactions_enabled: bool | None = None,
        idle_sleep_enabled: bool | None = None,
        typing_reaction_enabled: bool | None = None,
        interactive_reactions_enabled: bool | None = None,
        spontaneous_dialogue_enabled: bool | None = None,
        attention_initiative_frequency: str | None = None,
        motion_detection_enabled: bool | None = None,
        motion_sensitivity: str | None = None,
    ) -> None:
        """Apply Phase 09 & 10 interaction, mood, typing, focus suppression, and history controls."""
        if proactive_enabled is not None:
            self._proactive_enabled = bool(proactive_enabled)
            if not self._proactive_enabled:
                self._unanswered_tracker.reset()
        if cooldown_scale is not None:
            self._cooldown_scale = max(0.5, min(2.0, float(cooldown_scale)))
        if startup_greeting_enabled is not None:
            self._startup_greeting_enabled = bool(startup_greeting_enabled)
        if speech_bubbles_enabled is not None:
            self._speech_bubbles_enabled = bool(speech_bubbles_enabled)
        if affection_bubbles_enabled is not None:
            self._affection_bubbles_enabled = bool(affection_bubbles_enabled)
        if suppress_proactive_during_focus is not None:
            self._suppress_proactive_during_focus = bool(suppress_proactive_during_focus)
        if conversation_history_enabled is not None:
            self._conversation_history_enabled = bool(conversation_history_enabled)
        if dynamic_moods_enabled is not None or mood_sensitivity is not None:
            self._mood_engine.set_policy(
                enabled=dynamic_moods_enabled,
                sensitivity=mood_sensitivity,
            )
        if unanswered_reactions_enabled is not None:
            self._unanswered_tracker.set_enabled(bool(unanswered_reactions_enabled))
        if idle_sleep_enabled is not None:
            self._idle_sleep_enabled = bool(idle_sleep_enabled)
        if typing_reaction_enabled is not None:
            self._typing_reaction_enabled = bool(typing_reaction_enabled)
        if interactive_reactions_enabled is not None:
            self._interactive_reactions_enabled = bool(interactive_reactions_enabled)
        if spontaneous_dialogue_enabled is not None:
            self._spontaneous_dialogue_enabled = bool(spontaneous_dialogue_enabled)
        if attention_initiative_frequency is not None:
            norm_freq = str(attention_initiative_frequency).strip().lower()
            self._attention_initiative_frequency = (
                norm_freq if norm_freq in {"low", "balanced", "high"} else "balanced"
            )
        if motion_detection_enabled is not None:
            self._motion_detection_enabled = bool(motion_detection_enabled)
        if motion_sensitivity is not None:
            norm_ms = str(motion_sensitivity).strip().lower()
            self._motion_sensitivity = norm_ms if norm_ms in {"low", "normal", "high"} else "normal"

    @property
    def motion_sensitivity(self) -> str:
        return self._motion_sensitivity

    @property
    def mood_engine(self) -> MoodEngine:
        return self._mood_engine

    @property
    def current_mood(self) -> CompanionMood:
        return self._mood_engine.current.mood

    @property
    def busy_manager(self) -> BusyModeManager:
        return self._busy_manager

    @property
    def unanswered_tracker(self) -> UnansweredTracker:
        return self._unanswered_tracker

    @property
    def idle_sleep_enabled(self) -> bool:
        return self._idle_sleep_enabled

    @property
    def typing_reaction_enabled(self) -> bool:
        return self._typing_reaction_enabled

    @property
    def interactive_reactions_enabled(self) -> bool:
        return self._interactive_reactions_enabled

    @property
    def spontaneous_dialogue_enabled(self) -> bool:
        return self._spontaneous_dialogue_enabled

    @property
    def attention_initiative_frequency(self) -> str:
        return self._attention_initiative_frequency

    @property
    def motion_detection_enabled(self) -> bool:
        return self._motion_detection_enabled

    @property
    def sleeping(self) -> bool:
        return self._sleeping

    @property
    def chat_open(self) -> bool:
        return self._chat_open

    @property
    def typing_active(self) -> bool:
        return self._typing_active

    def is_busy_mode_active(self) -> bool:
        return self._busy_manager.active

    def busy_status(self) -> BusyStatus:
        return self._busy_manager.status()

    def is_in_quiet_hours(self) -> bool:
        try:
            return bool(self._is_quiet_hours())
        except (RuntimeError, TypeError, ValueError, OSError):
            return False

    def is_focus_active(self) -> bool:
        try:
            return bool(self._is_focus_active())
        except (RuntimeError, TypeError, ValueError, OSError):
            return False

    def is_protected_for_unanswered(self) -> bool:
        """Return True when companion must never guilt/escalate unanswered prompts."""
        return (
            not self._buddy_visible
            or not self._proactive_enabled
            or self._onboarding_active
            or self._busy_manager.active
            or self._dnd_enabled
            or self.is_in_quiet_hours()
            or self._user_activity_state == "extended_inactive"
            or self._preference == "quiet"
            or (self._suppress_proactive_during_focus and self.is_focus_active())
            or self._chat_open
        )

    @property
    def proactive_interactions_enabled(self) -> bool:
        return self._proactive_enabled

    @property
    def cooldown_scale(self) -> float:
        return self._cooldown_scale

    @property
    def startup_greeting_enabled(self) -> bool:
        return self._startup_greeting_enabled

    @property
    def speech_bubbles_enabled(self) -> bool:
        return self._speech_bubbles_enabled

    @property
    def affection_bubbles_enabled(self) -> bool:
        return self._affection_bubbles_enabled

    @property
    def suppress_proactive_during_focus(self) -> bool:
        return self._suppress_proactive_during_focus

    @property
    def conversation_history_enabled(self) -> bool:
        return self._conversation_history_enabled

    @property
    def dnd_enabled(self) -> bool:
        """Return True when Do Not Disturb mode is active."""
        return self._dnd_enabled

    def allows_utility_bubble(self, category: InteractionCategory) -> bool:
        """Determine whether interaction/utility category may show a speech bubble."""
        if not self._speech_bubbles_enabled:
            return False
        if not self._affection_bubbles_enabled and category.value in _AFFECTION_CATEGORIES:
            return False
        if self._dnd_enabled:
            if category in {
                InteractionCategory.UTILITY_TIMER_DONE,
                InteractionCategory.UTILITY_ALARM_DONE,
                InteractionCategory.UTILITY_TIMER_START,
                InteractionCategory.UTILITY_FOCUS_START,
                InteractionCategory.UTILITY_FOCUS_DONE,
                InteractionCategory.UTILITY_BREAK_START,
                InteractionCategory.UTILITY_BREAK_DONE,
                InteractionCategory.UTILITY_BREAK_REMINDER,
                InteractionCategory.UTILITY_TASK_COMPLETE,
                InteractionCategory.BUDDY_INITIATED,
                InteractionCategory.UNANSWERED_PROMPT,
                InteractionCategory.GREETING,
            }:
                return False
        if self._busy_manager.active and category in {
            InteractionCategory.BUDDY_INITIATED,
            InteractionCategory.UNANSWERED_PROMPT,
            InteractionCategory.USER_RETURNED,
            InteractionCategory.UTILITY_BREAK_REMINDER,
        }:
            return False
        if category in {
            InteractionCategory.UTILITY_TIMER_DONE,
            InteractionCategory.UTILITY_ALARM_DONE,
            InteractionCategory.UTILITY_TIMER_START,
        }:
            return self._timer_notifications_enabled
        if category in {
            InteractionCategory.UTILITY_FOCUS_START,
            InteractionCategory.UTILITY_FOCUS_DONE,
            InteractionCategory.UTILITY_BREAK_START,
            InteractionCategory.UTILITY_BREAK_DONE,
        }:
            return self._focus_notifications_enabled
        return True

    def is_proactive_cooldown_active(self) -> bool:
        """Return True while currently speaking or inside proactive/dismissal cooldown."""
        if self.is_speaking():
            return True
        if self.is_suppressed(InteractionCategory.BUDDY_INITIATED.value):
            return True
        last_pro = self._last_category_at.get(InteractionCategory.BUDDY_INITIATED.value)
        if last_pro is not None and (self._monotonic() - last_pro) < min(30.0, self.policy.proactive_cooldown_seconds):
            return True
        return False

    def is_speaking(self) -> bool:
        """Return True while a speech bubble is actively being shown."""
        return self.active_bubble_category is not None

    def is_suppressed(self, category: str) -> bool:
        """Return True when ``category`` is temporarily suppressed after dismissal."""
        now = self._monotonic()
        until = self._suppressed_until.get(category)
        if until is None:
            return False
        if now >= until:
            self._suppressed_until.pop(category, None)
            return False
        return True

    def can_accept(self, event: InteractionEvent) -> tuple[bool, str, float]:
        """Evaluate whether ``event`` may run now; returns (allowed, reason, cooldown_s)."""
        category = normalize_interaction_category(event.category)
        if category is None:
            return False, "invalid_category", 0.0

        if category == InteractionCategory.DISMISS:
            return True, "", 0.0

        now = self._monotonic()
        policy = self.policy

        if category in {
            InteractionCategory.CLICK,
            InteractionCategory.PET,
            InteractionCategory.HUG,
            InteractionCategory.PLAY,
        } and not self._interactive_reactions_enabled:
            return False, "interactive_reactions_disabled", 0.0

        if category == InteractionCategory.BUDDY_INITIATED:
            if not self._proactive_enabled or not policy.proactive_enabled:
                return False, "proactive_disabled", 0.0
            if not self._spontaneous_dialogue_enabled:
                return False, "spontaneous_disabled", 0.0
            if self._busy_manager.active:
                return False, "busy_mode", 0.0
            if self._dnd_enabled:
                return False, "dnd", 0.0
            if self.is_in_quiet_hours():
                return False, "quiet_hours", 0.0
            if self._suppress_proactive_during_focus and self._is_focus_active():
                return False, "focus_active", 0.0
            if not self._buddy_visible or self._onboarding_active:
                return False, "buddy_inactive", 0.0
            if self._user_activity_state == "extended_inactive":
                return False, "user_inactive", 0.0
            if self._sleeping:
                return False, "sleeping", 0.0
            if self._preference == "quiet":
                return False, "quiet_mode", 0.0
            if self._menu_open or self._is_dragging:
                return False, "user_busy", 0.0
            if self._chat_open:
                return False, "chat_open", 0.0
            if self.is_speaking():
                return False, "already_speaking", 0.0
            if self.is_suppressed(InteractionCategory.BUDDY_INITIATED.value):
                return False, "suppressed", 0.0
            effective_proactive_cooldown = max(15.0, policy.proactive_cooldown_seconds * self._cooldown_scale)
            last_pro = self._last_category_at.get(InteractionCategory.BUDDY_INITIATED.value)
            if last_pro is not None and not event.force:
                remaining = (last_pro + effective_proactive_cooldown) - now
                if remaining > 0:
                    return False, "cooldown", remaining
            self._prune_hourly_window(now)
            if len(self._unsolicited_timestamps) >= policy.max_unsolicited_per_hour and not event.force:
                return False, "rate_limited", effective_proactive_cooldown
            return True, "", effective_proactive_cooldown

        if category == InteractionCategory.UNANSWERED_PROMPT:
            if not self._proactive_enabled or not policy.proactive_enabled:
                return False, "proactive_disabled", 0.0
            if not self._unanswered_tracker.enabled:
                return False, "unanswered_disabled", 0.0
            if self.is_protected_for_unanswered() and not event.force:
                return False, "protected", 0.0
            if not self._speech_bubbles_enabled or self.is_speaking():
                return False, "unavailable", 0.0
            return True, "", 0.0

        if category == InteractionCategory.ACTIVITY_SLEEP:
            if not self._idle_sleep_enabled:
                return False, "idle_sleep_disabled", 0.0
            if not self._buddy_visible or self._onboarding_active:
                return False, "buddy_inactive", 0.0
            if self.is_interaction_busy():
                return False, "user_busy", 0.0
            return True, "", 0.0

        if category == InteractionCategory.USER_RETURNED:
            if not self._buddy_visible or self._onboarding_active:
                return False, "buddy_inactive", 0.0
            return True, "", 0.0

        effective_action_cooldown = max(0.2, policy.user_action_cooldown_seconds * self._cooldown_scale)
        is_pet_phase_end = category == InteractionCategory.PET and str(
            event.metadata.get("pet_phase", "")
        ).strip().lower() in {"paused", "ended"}
        is_click_pattern = category == InteractionCategory.CLICK and bool(
            event.metadata.get("from_click", False)
        )
        if not event.force and not is_pet_phase_end and not is_click_pattern:
            last_ts = self._last_category_at.get(category.value)
            if last_ts is not None and (now - last_ts) < effective_action_cooldown:
                return False, "cooldown", max(0.0, effective_action_cooldown - (now - last_ts))

        return True, "", effective_action_cooldown

    def record_reaction(
        self,
        category: InteractionCategory,
        *,
        bubble_text: str = "",
        bubble_duration_ms: int = 0,
    ) -> None:
        """Record an executed interaction cleanly in recent context."""
        now = self._monotonic()
        self._last_category_at[category.value] = now
        self._recent_categories.append(category.value)
        if bubble_text:
            self._recent_messages.append(bubble_text)
        if bubble_duration_ms > 0:
            self._active_bubble_category = category.value
            self._active_bubble_expires_at = now + (bubble_duration_ms / 1000.0)
        if category == InteractionCategory.BUDDY_INITIATED:
            self._unsolicited_timestamps.append(now)
            self._prune_hourly_window(now)

    def record_dismissal(self, dismissed_category: str = "") -> None:
        """Clear active speech state and suppress similar unsolicited prompts temporarily."""
        target = dismissed_category.strip().lower() or self._active_bubble_category or ""
        self._active_bubble_category = None
        self._active_bubble_expires_at = 0.0

        now = self._monotonic()
        backoff = self.policy.dismiss_suppression_seconds
        if target:
            self._suppressed_until[target] = now + backoff
        if target in {
            InteractionCategory.GREETING.value,
            InteractionCategory.BUDDY_INITIATED.value,
            "",
        }:
            self._suppressed_until[InteractionCategory.BUDDY_INITIATED.value] = now + backoff

    def _prune_hourly_window(self, now: float) -> None:
        cutoff = now - 3600.0
        while self._unsolicited_timestamps and self._unsolicited_timestamps[0] < cutoff:
            self._unsolicited_timestamps.popleft()
