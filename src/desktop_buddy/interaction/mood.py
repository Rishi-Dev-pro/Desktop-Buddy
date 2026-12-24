"""Dynamic companion mood lifecycle, gradual idle progression, and recovery rules."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from desktop_buddy.interaction.events import InteractionCategory

if TYPE_CHECKING:
    from desktop_buddy.personality.models import PersonalityProfile

logger = logging.getLogger("desktop_buddy.interaction.mood")


class CompanionMood(StrEnum):
    """Expressive emotional mood state separate from short-lived animation clips."""

    HAPPY = "happy"
    EXCITED = "excited"
    CURIOUS = "curious"
    CALM = "calm"
    SHY = "shy"
    SLEEPY = "sleepy"
    BORED = "bored"
    SAD = "sad"
    PLAYFUL = "playful"
    FRUSTRATED = "frustrated"


@dataclass(frozen=True)
class MoodTendency:
    """Character-specific mood baseline, idle drift targets, and affection flavor."""

    baseline_mood: CompanionMood = CompanionMood.CALM
    idle_mid_mood: CompanionMood = CompanionMood.CURIOUS
    idle_late_mood: CompanionMood = CompanionMood.SLEEPY
    affection_mood: CompanionMood = CompanionMood.HAPPY
    play_mood: CompanionMood = CompanionMood.PLAYFUL
    prefers_shy_compliment: bool = False


CHARACTER_MOOD_TENDENCIES: dict[str, MoodTendency] = {
    "default_buddy": MoodTendency(
        baseline_mood=CompanionMood.HAPPY,
        idle_mid_mood=CompanionMood.CURIOUS,
        idle_late_mood=CompanionMood.SLEEPY,
        affection_mood=CompanionMood.HAPPY,
        play_mood=CompanionMood.PLAYFUL,
        prefers_shy_compliment=False,
    ),
    "byte": MoodTendency(
        baseline_mood=CompanionMood.CURIOUS,
        idle_mid_mood=CompanionMood.CALM,
        idle_late_mood=CompanionMood.BORED,
        affection_mood=CompanionMood.HAPPY,
        play_mood=CompanionMood.EXCITED,
        prefers_shy_compliment=False,
    ),
    "bubbles": MoodTendency(
        baseline_mood=CompanionMood.PLAYFUL,
        idle_mid_mood=CompanionMood.CURIOUS,
        idle_late_mood=CompanionMood.BORED,
        affection_mood=CompanionMood.EXCITED,
        play_mood=CompanionMood.EXCITED,
        prefers_shy_compliment=False,
    ),
    "boo": MoodTendency(
        baseline_mood=CompanionMood.CALM,
        idle_mid_mood=CompanionMood.CALM,
        idle_late_mood=CompanionMood.SLEEPY,
        affection_mood=CompanionMood.SHY,
        play_mood=CompanionMood.PLAYFUL,
        prefers_shy_compliment=True,
    ),
    "cutie_gadhi": MoodTendency(
        baseline_mood=CompanionMood.HAPPY,
        idle_mid_mood=CompanionMood.CURIOUS,
        idle_late_mood=CompanionMood.SLEEPY,
        affection_mood=CompanionMood.SHY,
        play_mood=CompanionMood.PLAYFUL,
        prefers_shy_compliment=True,
    ),
}


def tendency_for_character(character_id: str, profile: PersonalityProfile | None = None) -> MoodTendency:
    """Resolve character mood tendency cleanly with trait-based custom fallback."""
    cid = str(character_id or "").strip().lower()
    if cid in CHARACTER_MOOD_TENDENCIES:
        return CHARACTER_MOOD_TENDENCIES[cid]
    if profile is not None:
        traits = {t.strip().lower() for t in profile.traits}
        if "shy" in traits or "quiet" in traits:
            return MoodTendency(
                baseline_mood=CompanionMood.CALM,
                idle_mid_mood=CompanionMood.CURIOUS,
                idle_late_mood=CompanionMood.SLEEPY,
                affection_mood=CompanionMood.SHY,
                play_mood=CompanionMood.PLAYFUL,
                prefers_shy_compliment=True,
            )
        if "energetic" in traits or "playful" in traits:
            return MoodTendency(
                baseline_mood=CompanionMood.PLAYFUL,
                idle_mid_mood=CompanionMood.CURIOUS,
                idle_late_mood=CompanionMood.BORED,
                affection_mood=CompanionMood.EXCITED,
                play_mood=CompanionMood.EXCITED,
                prefers_shy_compliment=False,
            )
    return MoodTendency()


def normalize_mood_sensitivity(raw: str | float | None) -> float:
    """Map named ('low'/'normal'/'high') or float mood sensitivity into [0.5, 1.5]."""
    if isinstance(raw, str):
        cleaned = raw.strip().lower()
        mapping = {"low": 0.65, "normal": 1.0, "balanced": 1.0, "high": 1.4}
        if cleaned in mapping:
            return mapping[cleaned]
        try:
            raw = float(cleaned)
        except ValueError:
            return 1.0
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 1.0
    return max(0.5, min(1.5, float(raw)))


@dataclass(frozen=True)
class MoodSnapshot:
    """Immutable view of the companion's current emotional mood state."""

    mood: CompanionMood
    intensity: float
    reason: str
    updated_at: float
    source: str = "baseline"


class MoodEngine:
    """Manages gradual mood transitions, idle drift (~5m), recovery, and protection rules."""

    def __init__(
        self,
        *,
        character_id: str = "default_buddy",
        profile: PersonalityProfile | None = None,
        enabled: bool = True,
        sensitivity: float | str = "normal",
        idle_mood_threshold_seconds: float = 300.0,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        self._monotonic = monotonic_fn or time.monotonic
        self._enabled = bool(enabled)
        self._sensitivity = normalize_mood_sensitivity(sensitivity)
        self._idle_threshold = max(30.0, float(idle_mood_threshold_seconds))
        self._tendency = tendency_for_character(character_id, profile)

        now = self._monotonic()
        self._last_meaningful_interaction_at: float = now
        self._transient_until: float | None = None
        self._snapshot = MoodSnapshot(
            mood=self._tendency.baseline_mood,
            intensity=0.65,
            reason="startup",
            updated_at=now,
            source="baseline",
        )

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def current(self) -> MoodSnapshot:
        return self._snapshot

    @property
    def tendency(self) -> MoodTendency:
        return self._tendency

    def set_character(self, character_id: str, profile: PersonalityProfile | None = None) -> MoodSnapshot:
        """Update mood tendencies after buddy switch cleanly without leaking prior idle timers."""
        self._tendency = tendency_for_character(character_id, profile)
        now = self._monotonic()
        self._last_meaningful_interaction_at = now
        if not self._enabled:
            self._snapshot = MoodSnapshot(
                mood=self._tendency.baseline_mood,
                intensity=0.5,
                reason="character_switch",
                updated_at=now,
                source="baseline",
            )
            return self._snapshot
        # Re-anchor gently onto the new buddy's welcoming baseline mood.
        self._transient_until = now + 45.0
        self._snapshot = MoodSnapshot(
            mood=self._tendency.baseline_mood,
            intensity=0.7,
            reason="character_switch",
            updated_at=now,
            source="baseline",
        )
        return self._snapshot

    def export_state(self) -> dict[str, object]:
        """Export current mood state for isolated per-character session preservation."""
        return {
            "mood": self._snapshot.mood.value,
            "intensity": float(self._snapshot.intensity),
            "reason": str(self._snapshot.reason),
            "updated_at": float(self._snapshot.updated_at),
            "source": str(self._snapshot.source),
            "last_meaningful_at": float(self._last_meaningful_interaction_at),
            "transient_until": self._transient_until,
        }

    def restore_state(
        self,
        snapshot: dict[str, object] | None,
        *,
        character_id: str,
        profile: PersonalityProfile | None = None,
    ) -> MoodSnapshot:
        """Restore isolated mood state for ``character_id`` or start at its clean baseline."""
        if not isinstance(snapshot, dict) or not self._enabled:
            return self.set_character(character_id, profile)
        self._tendency = tendency_for_character(character_id, profile)
        now = self._monotonic()
        try:
            mood = CompanionMood(str(snapshot.get("mood", self._tendency.baseline_mood.value)))
        except ValueError:
            mood = self._tendency.baseline_mood
        intensity_raw = snapshot.get("intensity", 0.65)
        intensity = max(0.0, min(1.0, float(intensity_raw))) if isinstance(intensity_raw, (int, float)) else 0.65
        last_at_raw = snapshot.get("last_meaningful_at", now)
        self._last_meaningful_interaction_at = float(last_at_raw) if isinstance(last_at_raw, (int, float)) else now
        trans_raw = snapshot.get("transient_until")
        self._transient_until = float(trans_raw) if isinstance(trans_raw, (int, float)) else None
        self._snapshot = MoodSnapshot(
            mood=mood,
            intensity=intensity,
            reason=str(snapshot.get("reason", "restored_session")),
            updated_at=float(snapshot.get("updated_at", now))
            if isinstance(snapshot.get("updated_at"), (int, float))
            else now,
            source=str(snapshot.get("source", "session_restore")),
        )
        return self._snapshot

    def set_policy(
        self,
        *,
        enabled: bool | None = None,
        sensitivity: float | str | None = None,
        idle_mood_threshold_seconds: float | None = None,
    ) -> MoodSnapshot:
        """Apply updated settings safely."""
        if enabled is not None:
            self._enabled = bool(enabled)
        if sensitivity is not None:
            self._sensitivity = normalize_mood_sensitivity(sensitivity)
        if idle_mood_threshold_seconds is not None:
            self._idle_threshold = max(30.0, float(idle_mood_threshold_seconds))
        if not self._enabled:
            now = self._monotonic()
            self._transient_until = None
            self._snapshot = MoodSnapshot(
                mood=self._tendency.baseline_mood,
                intensity=0.5,
                reason="dynamic_moods_disabled",
                updated_at=now,
                source="baseline",
            )
        return self._snapshot

    def mark_meaningful_activity(self, *, reason: str = "activity") -> MoodSnapshot:
        """Refresh active timestamp (e.g. active typing) without losing good moods."""
        now = self._monotonic()
        self._last_meaningful_interaction_at = now
        if self._enabled and self._snapshot.mood in {CompanionMood.SLEEPY, CompanionMood.BORED, CompanionMood.SAD}:
            self._transient_until = now + 35.0
            self._snapshot = MoodSnapshot(
                mood=CompanionMood.CURIOUS,
                intensity=0.65,
                reason=reason,
                updated_at=now,
                source="recovery",
            )
        return self._snapshot

    def record_interaction(self, category: InteractionCategory, *, is_chat: bool = False) -> MoodSnapshot:
        """Update mood naturally in response to user or meaningful companion events."""
        now = self._monotonic()
        user_driven = category in {
            InteractionCategory.GREETING,
            InteractionCategory.PET,
            InteractionCategory.HUG,
            InteractionCategory.PLAY,
            InteractionCategory.CLICK,
            InteractionCategory.COMPLIMENT,
            InteractionCategory.CONVERSATION_START,
            InteractionCategory.CONVERSATION_REPLY,
            InteractionCategory.POSITIVE_SHARE,
            InteractionCategory.NEGATIVE_SHARE,
            InteractionCategory.ENCOURAGEMENT,
        }
        if user_driven or is_chat:
            self._last_meaningful_interaction_at = now

        if not self._enabled:
            return self._snapshot

        hold_seconds = 60.0 * (0.85 + 0.3 * self._sensitivity)
        new_mood = self._snapshot.mood
        intensity = 0.75
        source = "interaction"

        if category == InteractionCategory.PET:
            new_mood = self._tendency.affection_mood
            intensity = 0.85
            source = "recovery"
        elif category == InteractionCategory.HUG:
            new_mood = CompanionMood.SHY if self._tendency.prefers_shy_compliment else CompanionMood.HAPPY
            intensity = 0.92
            hold_seconds = 75.0
            source = "recovery"
        elif category == InteractionCategory.PLAY:
            new_mood = self._tendency.play_mood
            intensity = 0.90
            source = "recovery"
        elif category == InteractionCategory.COMPLIMENT:
            new_mood = CompanionMood.SHY if self._tendency.prefers_shy_compliment else CompanionMood.EXCITED
            intensity = 0.88
            source = "recovery"
        elif category in {InteractionCategory.POSITIVE_SHARE, InteractionCategory.UTILITY_TASK_COMPLETE, InteractionCategory.UTILITY_FOCUS_DONE, InteractionCategory.UTILITY_TIMER_DONE}:
            new_mood = CompanionMood.EXCITED
            intensity = 0.90
        elif category == InteractionCategory.NEGATIVE_SHARE:
            new_mood = CompanionMood.SAD
            intensity = 0.72
            hold_seconds = 55.0
        elif category in {InteractionCategory.CONVERSATION_START, InteractionCategory.CONVERSATION_REPLY} or is_chat:
            new_mood = CompanionMood.HAPPY if self._snapshot.mood in {CompanionMood.SAD, CompanionMood.BORED, CompanionMood.FRUSTRATED, CompanionMood.SLEEPY} else CompanionMood.CURIOUS
            intensity = 0.82
            source = "recovery"
        elif category in {InteractionCategory.GREETING, InteractionCategory.CLICK, InteractionCategory.ENCOURAGEMENT}:
            new_mood = CompanionMood.HAPPY
            intensity = 0.78
        elif category == InteractionCategory.USER_RETURNED:
            new_mood = CompanionMood.HAPPY
            intensity = 0.80
            source = "recovery"
        elif category == InteractionCategory.ACTIVITY_SLEEP:
            new_mood = CompanionMood.SLEEPY
            intensity = 0.85
            hold_seconds = 0.0
            source = "idle_progression"
        elif category == InteractionCategory.BUSY_CONFIRMED:
            new_mood = CompanionMood.CALM
            intensity = 0.75
            hold_seconds = 0.0
            source = "busy"
        elif category == InteractionCategory.UTILITY_FOCUS_START:
            new_mood = CompanionMood.CALM
            intensity = 0.72
            source = "focus"
        else:
            return self._snapshot

        self._transient_until = (now + hold_seconds) if hold_seconds > 0 else None
        self._snapshot = MoodSnapshot(
            mood=new_mood,
            intensity=intensity,
            reason=category.value,
            updated_at=now,
            source=source,
        )
        return self._snapshot

    def sync_external_mood(
        self,
        mood_name: str,
        *,
        reason: str = "external_engine",
        source: str = "node_ts_engine",
    ) -> MoodSnapshot:
        """Synchronize UI/controller mood from the active sidecar personality engine."""
        now = self._monotonic()
        self._last_meaningful_interaction_at = now
        if not self._enabled:
            return self._snapshot

        cleaned = str(mood_name or "").strip().lower()
        resolved = self._snapshot.mood
        if cleaned == "concerned":
            resolved = CompanionMood.CALM
        else:
            for member in CompanionMood:
                if member.value == cleaned:
                    resolved = member
                    break

        self._transient_until = now + (60.0 * (0.85 + 0.3 * self._sensitivity))
        self._snapshot = MoodSnapshot(
            mood=resolved,
            intensity=0.78,
            reason=cleaned or reason,
            updated_at=now,
            source=source,
        )
        return self._snapshot

    def apply_busy_or_calm_state(self, *, reason: str = "busy_mode") -> MoodSnapshot:
        """Keep buddy gently calm when user activates Busy/DND (never sad/frustrated)."""
        now = self._monotonic()
        self._last_meaningful_interaction_at = now
        self._transient_until = None
        if self._enabled and self._snapshot.mood != CompanionMood.CALM:
            self._snapshot = MoodSnapshot(
                mood=CompanionMood.CALM,
                intensity=0.7,
                reason=reason,
                updated_at=now,
                source="busy",
            )
        return self._snapshot

    def apply_unanswered_escalation(self, stage: int, *, is_protected: bool = False) -> MoodSnapshot:
        """Apply controlled 1..3 unanswered-invitation mood curve with strict protections."""
        if not self._enabled or is_protected or stage <= 0:
            return self._snapshot
        now = self._monotonic()
        if stage == 1:
            mood, intensity, ttl = CompanionMood.CURIOUS, 0.60, 75.0
        elif stage == 2:
            mood, intensity, ttl = CompanionMood.SAD, 0.72, 95.0
        else:
            # Stage 3 gentle pout / temporary sad-or-frustrated cap (auto-recovers calmly).
            mood = CompanionMood.FRUSTRATED if self._tendency.idle_late_mood == CompanionMood.BORED else CompanionMood.SAD
            intensity, ttl = 0.78, 120.0
        self._transient_until = now + ttl
        self._snapshot = MoodSnapshot(
            mood=mood,
            intensity=intensity,
            reason=f"unanswered_stage_{stage}",
            updated_at=now,
            source="unanswered",
        )
        return self._snapshot

    def evaluate(
        self,
        *,
        is_busy: bool = False,
        is_dnd: bool = False,
        is_focus_active: bool = False,
        is_sleeping: bool = False,
        is_typing: bool = False,
        is_user_active: bool = True,
    ) -> MoodSnapshot:
        """Evaluate gradual time-based mood progression and recovery without timers."""
        if not self._enabled:
            return self._snapshot

        now = self._monotonic()

        if is_sleeping:
            if self._snapshot.mood != CompanionMood.SLEEPY:
                self._snapshot = MoodSnapshot(
                    mood=CompanionMood.SLEEPY,
                    intensity=0.85,
                    reason="sleeping_state",
                    updated_at=now,
                    source="idle_progression",
                )
            return self._snapshot

        if is_busy or is_dnd:
            if self._snapshot.mood in {CompanionMood.SAD, CompanionMood.FRUSTRATED, CompanionMood.BORED}:
                self._snapshot = MoodSnapshot(
                    mood=CompanionMood.CALM,
                    intensity=0.70,
                    reason="busy_or_dnd_calm",
                    updated_at=now,
                    source="busy",
                )
            return self._snapshot

        # Active typing or focused study/work counts as constructive companionship; never go sad/bored!
        if is_typing or is_focus_active:
            if is_typing:
                self._last_meaningful_interaction_at = now
            if self._snapshot.mood in {CompanionMood.SAD, CompanionMood.BORED, CompanionMood.FRUSTRATED, CompanionMood.SLEEPY}:
                self._snapshot = MoodSnapshot(
                    mood=CompanionMood.CALM if is_focus_active else CompanionMood.CURIOUS,
                    intensity=0.70,
                    reason="focus_or_typing_support",
                    updated_at=now,
                    source="focus",
                )
            return self._snapshot

        # Transient boosts expire smoothly before gradual idle drift.
        if self._transient_until is not None and now < self._transient_until:
            return self._snapshot

        elapsed = max(0.0, now - self._last_meaningful_interaction_at)
        mid_point = (self._idle_threshold * 0.45) / self._sensitivity
        late_point = self._idle_threshold / self._sensitivity

        if elapsed >= late_point:
            # If user is still subtly active at PC without talking to buddy, Byte/Bubbles lean bored while gentler characters lean sleepy.
            target = self._tendency.idle_late_mood if not is_user_active or self._tendency.idle_late_mood == CompanionMood.BORED else CompanionMood.SLEEPY
            reason = "five_min_inactivity_drift"
            source = "idle_progression"
            intensity = 0.72
        elif elapsed >= mid_point:
            target = self._tendency.idle_mid_mood
            reason = "gentle_waiting_drift"
            source = "idle_progression"
            intensity = 0.62
        else:
            target = self._tendency.baseline_mood
            reason = "natural_baseline"
            source = "baseline"
            intensity = 0.65

        if self._snapshot.mood != target or (self._transient_until is not None and now >= self._transient_until):
            self._transient_until = None
            self._snapshot = MoodSnapshot(
                mood=target,
                intensity=intensity,
                reason=reason,
                updated_at=now,
                source=source,
            )
        return self._snapshot
