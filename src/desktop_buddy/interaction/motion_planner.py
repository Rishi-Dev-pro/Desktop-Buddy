"""Capability-based Phase 16B motion reaction planner for the 13 expansion characters."""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QRect

from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.interaction.motion_profiles import (
    CharacterMotionProfile,
    get_character_motion_profile,
)
from desktop_buddy.interaction.motion_reaction import MotionReactionDecision
from desktop_buddy.interaction.motion_tracker import MotionEvent, MotionEventType
from desktop_buddy.interaction.screen_position import (
    ScreenPositionContext,
    analyze_screen_position,
    evaluate_position_comfort,
)
from desktop_buddy.ui.positioning import ScreenBounds

MOTION_REACTION_STATES: tuple[str, ...] = (
    "neutral",
    "being_moved",
    "surprised",
    "uncomfortable",
    "dizzy",
    "frightened",
    "enjoying_movement",
    "attention_seeking",
    "recovering",
)

_REPEATED_DRAG_WINDOW_S: float = 20.0
_MIN_REPOSITION_TRAVEL_PX: float = 40.0
_MEANINGFUL_RELOCATION_PX: float = 120.0


@dataclass
class _CharacterMotionSessionState:
    reaction_state: str = "neutral"
    drag_active: bool = False
    drag_started_at: float | None = None
    drag_start_y_ratio: float | None = None
    total_upward_px: float = 0.0
    total_travel_px: float = 0.0
    peak_velocity: float = 0.0
    peak_acceleration: float = 0.0
    drag_timestamps: deque[float] = field(default_factory=lambda: deque(maxlen=8))
    last_dialogue_at: float | None = None
    last_height_fear_at: float | None = None
    last_position_reacted_at: float | None = None
    last_position_region: str = ""
    last_reaction_intent: str = ""
    is_height_frightened: bool = False
    is_dizzy: bool = False

    def reset_drag_metrics(self) -> None:
        self.drag_active = False
        self.drag_started_at = None
        self.drag_start_y_ratio = None
        self.total_upward_px = 0.0
        self.total_travel_px = 0.0
        self.peak_velocity = 0.0
        self.peak_acceleration = 0.0


class MotionReactionPlanner:
    """Evaluates desktop MotionEvents against CharacterMotionProfile & ScreenPositionContext.

    Enforces capability gates, dialogue cooldowns, anti-spam suppression, and safe
    fallback for characters without Phase 16B traits.
    """

    def __init__(
        self,
        *,
        geometry_provider: Callable[[], tuple[QRect, Sequence[ScreenBounds], float]] | None = None,
        monotonic_fn: Callable[[], float] | None = None,
        motion_sensitivity: str = "normal",
    ) -> None:
        self._geometry_provider = geometry_provider
        self._monotonic = monotonic_fn or time.monotonic
        self._motion_sensitivity = self._norm_sensitivity(motion_sensitivity)
        self._states_by_char: dict[str, _CharacterMotionSessionState] = {}

    @staticmethod
    def _norm_sensitivity(raw: str) -> str:
        clean = str(raw or "normal").strip().lower()
        return clean if clean in {"low", "normal", "high"} else "normal"

    def set_motion_sensitivity(self, sensitivity: str) -> None:
        """Adjust speed/cooldown scaling cleanly (`low` | `normal` | `high`)."""
        self._motion_sensitivity = self._norm_sensitivity(sensitivity)

    def clear_character_state(self, character_id: str | None = None) -> None:
        """Clear transient motion reaction state on character switch or reset."""
        if character_id is None:
            self._states_by_char.clear()
            return
        clean = normalize_character_id(character_id)
        if clean:
            self._states_by_char.pop(clean, None)

    def get_state_name(self, character_id: str) -> str:
        """Return current motion lifecycle state name for ``character_id``."""
        clean = normalize_character_id(character_id) or ""
        st = self._states_by_char.get(clean)
        return st.reaction_state if st is not None else "neutral"

    def mark_attention_seeking(self, character_id: str) -> str:
        """Transition an attention-eligible character smoothly into ``attention_seeking``."""
        clean = normalize_character_id(character_id) or ""
        profile = get_character_motion_profile(clean)
        if profile is None or not profile.supports_attention_seeking:
            return "neutral"
        st = self._get_state(clean)
        st.reaction_state = "attention_seeking"
        st.last_reaction_intent = "motion_attention_seek"
        return st.reaction_state

    def _get_state(self, character_id: str) -> _CharacterMotionSessionState:
        st = self._states_by_char.get(character_id)
        if st is None:
            st = _CharacterMotionSessionState()
            self._states_by_char[character_id] = st
        return st

    def _sense_factors(self) -> tuple[float, float]:
        # Returns (threshold_multiplier, cooldown_multiplier)
        if self._motion_sensitivity == "low":
            return 1.28, 1.35
        if self._motion_sensitivity == "high":
            return 0.78, 0.72
        return 1.0, 1.0

    def _current_screen_context(self) -> ScreenPositionContext | None:
        if self._geometry_provider is None:
            return None
        try:
            rect, screens, dpi_scale = self._geometry_provider()
        except (RuntimeError, TypeError, ValueError):
            return None
        return analyze_screen_position(rect, screens, dpi_scale=dpi_scale)

    def _can_emit_dialogue(
        self,
        st: _CharacterMotionSessionState,
        profile: CharacterMotionProfile,
        now: float,
        min_gap_s: float,
    ) -> bool:
        _, cd_mult = self._sense_factors()
        # Reserved/quiet characters naturally speak less frequently than energetic companions.
        talk_scale = max(0.20, profile.talkativeness_scale)
        effective_gap = min_gap_s * cd_mult * (1.35 if talk_scale < 0.35 else 1.0)
        if st.last_dialogue_at is None:
            return True
        return (now - st.last_dialogue_at) >= effective_gap

    def _build_context_payload(
        self,
        event: MotionEvent,
        profile: CharacterMotionProfile,
        pos_ctx: ScreenPositionContext | None,
        intensity_label: str,
        previous_reaction: str,
    ) -> dict[str, Any]:
        return {
            "motionEventType": event.event_type.value,
            "intensity": intensity_label,
            "direction": event.direction.value,
            "screenRegion": pos_ctx.region if pos_ctx is not None else "unknown",
            "heightRatio": pos_ctx.y_ratio if pos_ctx is not None else 0.5,
            "previousReaction": previous_reaction,
            "motionStyle": profile.sudden_movement_response,
            "capabilities": profile.to_capability_dict(),
        }

    def _decide(
        self,
        *,
        event: MotionEvent,
        profile: CharacterMotionProfile,
        st: _CharacterMotionSessionState,
        pos_ctx: ScreenPositionContext | None,
        reaction_state: str,
        preferred_animation: str,
        dialogue_intent: str,
        min_dialogue_gap_s: float = 4.2,
        force_animation_only: bool = False,
        intensity_label: str = "moderate",
        recovery_animation: str = "",
        now: float,
    ) -> MotionReactionDecision:
        prev_reaction = st.last_reaction_intent
        st.reaction_state = reaction_state
        can_speak = (
            bool(dialogue_intent)
            and not force_animation_only
            and self._can_emit_dialogue(st, profile, now, min_dialogue_gap_s)
        )
        if can_speak:
            st.last_dialogue_at = now
            st.last_reaction_intent = dialogue_intent

        return MotionReactionDecision(
            eligible=True,
            handled=True,
            character_id=profile.character_id,
            event_type=event.event_type.value,
            preferred_animation=preferred_animation,
            dialogue_intent=dialogue_intent if can_speak else "",
            routed_to_dialogue=can_speak,
            reaction_state=reaction_state,
            recovery_animation=recovery_animation or profile.recovery_clip,
            motion_context=self._build_context_payload(
                event,
                profile,
                pos_ctx,
                intensity_label,
                prev_reaction,
            ),
        )

    def evaluate(self, event: MotionEvent) -> MotionReactionDecision | None:
        """Evaluate a MotionEvent for an eligible expansion character (or return None for built-ins)."""
        profile = get_character_motion_profile(event.character_id)
        if profile is None:
            return None

        now = self._monotonic()
        st = self._get_state(profile.character_id)
        pos_ctx = self._current_screen_context()
        thresh_mult, _ = self._sense_factors()
        step_dist = math.hypot(event.dx, event.dy)

        if event.event_type == MotionEventType.DRAG_STARTED:
            st.drag_active = True
            st.drag_started_at = now
            st.drag_start_y_ratio = pos_ctx.y_ratio if pos_ctx is not None else None
            st.total_upward_px = 0.0
            st.total_travel_px = 0.0
            st.peak_velocity = 0.0
            st.peak_acceleration = 0.0
            st.drag_timestamps.append(now)
            recent_drags = sum(1 for ts in st.drag_timestamps if (now - ts) <= _REPEATED_DRAG_WINDOW_S)

            if recent_drags >= 3:
                state_name = "uncomfortable" if profile.movement_sensitivity >= 0.65 or profile.embarrassment_response else "being_moved"
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state=state_name,
                    preferred_animation="motion_pickup_flustered" if profile.embarrassment_response else profile.pickup_clip,
                    dialogue_intent="motion_repeated_drag",
                    min_dialogue_gap_s=3.5,
                    intensity_label="repeated",
                    now=now,
                )

            anim_only = profile.talkativeness_scale < 0.30 and st.last_dialogue_at is not None and (now - st.last_dialogue_at) < 12.0
            return self._decide(
                event=event,
                profile=profile,
                st=st,
                pos_ctx=pos_ctx,
                reaction_state="being_moved" if profile.pickup_comfort >= 0.45 else "uncomfortable",
                preferred_animation=profile.pickup_clip,
                dialogue_intent="motion_pickup",
                min_dialogue_gap_s=4.5,
                force_animation_only=anim_only,
                intensity_label="light",
                now=now,
            )

        if st.drag_active:
            st.total_travel_px += step_dist
            if event.dy < 0:
                st.total_upward_px += -event.dy
            st.peak_velocity = max(st.peak_velocity, event.velocity)
            st.peak_acceleration = max(st.peak_acceleration, abs(event.acceleration))

        if event.event_type == MotionEventType.UPWARD_MOVEMENT:
            if profile.supports_fear_of_heights and pos_ctx is not None:
                pos_eval = evaluate_position_comfort(
                    profile,
                    pos_ctx,
                    upward_travel_px=st.total_upward_px,
                    start_y_ratio=st.drag_start_y_ratio,
                    was_height_frightened=st.is_height_frightened,
                )
                fear_cd_ok = st.last_height_fear_at is None or (now - st.last_height_fear_at) >= 12.0
                if pos_eval.height_fear_triggered and not st.is_height_frightened and fear_cd_ok:
                    st.is_height_frightened = True
                    st.last_height_fear_at = now
                    return self._decide(
                        event=event,
                        profile=profile,
                        st=st,
                        pos_ctx=pos_ctx,
                        reaction_state="frightened",
                        preferred_animation="motion_height_nervous",
                        dialogue_intent="motion_height_nervous",
                        min_dialogue_gap_s=0.8,
                        intensity_label="high_altitude",
                        recovery_animation="motion_height_relief",
                        now=now,
                    )
            return MotionReactionDecision(
                eligible=True,
                handled=False,
                character_id=profile.character_id,
                event_type=event.event_type.value,
                reaction_state=st.reaction_state,
            )

        if event.event_type in {MotionEventType.FAST_MOVEMENT, MotionEventType.SUDDEN_ACCELERATION}:
            tolerance_scale = 0.75 + (0.55 * profile.fast_movement_tolerance)
            fast_cutoff = 620.0 * tolerance_scale * thresh_mult
            accel_cutoff = 1700.0 * tolerance_scale * thresh_mult
            dizzy_vel_cutoff = max(920.0, 1080.0 * thresh_mult)

            if profile.dizzy_reaction and (event.velocity >= dizzy_vel_cutoff or abs(event.acceleration) >= accel_cutoff * 1.45):
                st.is_dizzy = True
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state="dizzy",
                    preferred_animation="motion_fast_dizzy",
                    dialogue_intent="motion_dizzy",
                    min_dialogue_gap_s=3.8,
                    intensity_label="extreme",
                    now=now,
                )

            if event.velocity >= fast_cutoff or abs(event.acceleration) >= accel_cutoff:
                state_name = "uncomfortable" if profile.movement_sensitivity >= 0.70 else "surprised"
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state=state_name,
                    preferred_animation=profile.fast_clip,
                    dialogue_intent="motion_fast",
                    min_dialogue_gap_s=3.5,
                    intensity_label="fast",
                    now=now,
                )

            if profile.playful_movement and profile.movement_enjoyment >= 0.70:
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state="enjoying_movement",
                    preferred_animation="motion_pickup_bouncy",
                    dialogue_intent="",
                    force_animation_only=True,
                    intensity_label="moderate",
                    now=now,
                )

        if event.event_type == MotionEventType.MOVEMENT_STOPPED:
            if st.peak_velocity >= (520.0 * thresh_mult):
                st.peak_velocity = 0.0
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state="surprised",
                    preferred_animation="motion_sudden_stop",
                    dialogue_intent="motion_sudden_stop",
                    min_dialogue_gap_s=3.8,
                    intensity_label="abrupt_stop",
                    now=now,
                )
            return MotionReactionDecision(
                eligible=True,
                handled=False,
                character_id=profile.character_id,
                event_type=event.event_type.value,
                reaction_state=st.reaction_state,
            )

        if event.event_type in {
            MotionEventType.GENTLE_MOVEMENT,
            MotionEventType.DOWNWARD_MOVEMENT,
            MotionEventType.NORMAL_MOVEMENT,
            MotionEventType.HORIZONTAL_MOVEMENT,
        }:
            if st.is_height_frightened and profile.supports_fear_of_heights and pos_ctx is not None:
                pos_eval = evaluate_position_comfort(
                    profile,
                    pos_ctx,
                    was_height_frightened=True,
                )
                if pos_eval.height_relieved:
                    st.is_height_frightened = False
                    return self._decide(
                        event=event,
                        profile=profile,
                        st=st,
                        pos_ctx=pos_ctx,
                        reaction_state="recovering",
                        preferred_animation="motion_height_relief",
                        dialogue_intent="motion_height_relief",
                        min_dialogue_gap_s=0.8,
                        intensity_label="relief",
                        now=now,
                    )
            if (
                event.event_type == MotionEventType.GENTLE_MOVEMENT
                and profile.movement_enjoyment >= 0.72
                and profile.playful_movement
            ):
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state="enjoying_movement",
                    preferred_animation="happy",
                    dialogue_intent="motion_gentle",
                    min_dialogue_gap_s=7.5,
                    intensity_label="gentle",
                    now=now,
                )
            return MotionReactionDecision(
                eligible=True,
                handled=False,
                character_id=profile.character_id,
                event_type=event.event_type.value,
                reaction_state=st.reaction_state,
            )

        if event.event_type == MotionEventType.DRAG_ENDED:
            travel = max(st.total_travel_px, step_dist)
            peak_vel = st.peak_velocity
            was_dizzy = st.is_dizzy
            was_frightened = st.is_height_frightened
            upward_px = st.total_upward_px
            start_y = st.drag_start_y_ratio
            st.reset_drag_metrics()

            if was_dizzy:
                st.is_dizzy = False
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state="recovering",
                    preferred_animation=profile.recovery_clip,
                    dialogue_intent="motion_recovery",
                    min_dialogue_gap_s=2.5,
                    intensity_label="recovery",
                    now=now,
                )

            if was_frightened and pos_ctx is not None:
                pos_eval = evaluate_position_comfort(
                    profile,
                    pos_ctx,
                    upward_travel_px=upward_px,
                    start_y_ratio=start_y,
                    was_height_frightened=True,
                )
                if pos_eval.height_relieved:
                    st.is_height_frightened = False
                    return self._decide(
                        event=event,
                        profile=profile,
                        st=st,
                        pos_ctx=pos_ctx,
                        reaction_state="recovering",
                        preferred_animation="motion_height_relief",
                        dialogue_intent="motion_height_relief",
                        min_dialogue_gap_s=0.8,
                        intensity_label="relief",
                        now=now,
                    )
                if pos_eval.height_fear_triggered or pos_ctx.is_high_altitude:
                    return self._decide(
                        event=event,
                        profile=profile,
                        st=st,
                        pos_ctx=pos_ctx,
                        reaction_state="frightened",
                        preferred_animation="motion_height_nervous",
                        dialogue_intent="",
                        force_animation_only=True,
                        intensity_label="high_altitude",
                        now=now,
                    )
                st.is_height_frightened = False

            if travel < _MIN_REPOSITION_TRAVEL_PX:
                st.reaction_state = "neutral"
                return MotionReactionDecision(
                    eligible=True,
                    handled=True,
                    character_id=profile.character_id,
                    event_type=event.event_type.value,
                    preferred_animation="idle",
                    reaction_state="neutral",
                )

            if pos_ctx is not None:
                pos_eval = evaluate_position_comfort(
                    profile,
                    pos_ctx,
                    upward_travel_px=upward_px,
                    start_y_ratio=start_y,
                    was_height_frightened=was_frightened,
                )
                pos_cd_ok = st.last_position_reacted_at is None or (now - st.last_position_reacted_at) >= 5.5
                region_changed = pos_ctx.region != st.last_position_region
                if pos_eval.height_fear_triggered and profile.supports_fear_of_heights:
                    st.is_height_frightened = True
                    st.last_height_fear_at = now
                    return self._decide(
                        event=event,
                        profile=profile,
                        st=st,
                        pos_ctx=pos_ctx,
                        reaction_state="frightened",
                        preferred_animation="motion_height_nervous",
                        dialogue_intent="motion_height_nervous",
                        min_dialogue_gap_s=3.5,
                        intensity_label="high_altitude",
                        now=now,
                    )
                if pos_eval.preferred_position_matched and (region_changed or pos_cd_ok):
                    st.last_position_reacted_at = now
                    st.last_position_region = pos_ctx.region
                    anim_only = profile.talkativeness_scale < 0.25 and not pos_cd_ok
                    return self._decide(
                        event=event,
                        profile=profile,
                        st=st,
                        pos_ctx=pos_ctx,
                        reaction_state="enjoying_movement" if not profile.embarrassment_response else "neutral",
                        preferred_animation=profile.position_clip,
                        dialogue_intent="motion_position_preferred",
                        min_dialogue_gap_s=4.5,
                        force_animation_only=anim_only,
                        intensity_label="settled",
                        now=now,
                    )
                if pos_eval.uncomfortable_position and (region_changed or pos_cd_ok):
                    st.last_position_reacted_at = now
                    st.last_position_region = pos_ctx.region
                    return self._decide(
                        event=event,
                        profile=profile,
                        st=st,
                        pos_ctx=pos_ctx,
                        reaction_state="uncomfortable",
                        preferred_animation="motion_position_huff" if profile.embarrassment_response else "shy",
                        dialogue_intent="motion_position_uncomfortable",
                        min_dialogue_gap_s=5.0,
                        intensity_label="uncomfortable",
                        now=now,
                    )

            if travel >= _MEANINGFUL_RELOCATION_PX or peak_vel >= 650.0:
                anim_only = profile.talkativeness_scale < 0.30
                return self._decide(
                    event=event,
                    profile=profile,
                    st=st,
                    pos_ctx=pos_ctx,
                    reaction_state="recovering",
                    preferred_animation=profile.recovery_clip,
                    dialogue_intent="motion_recovery" if peak_vel >= 650.0 else "motion_gentle",
                    min_dialogue_gap_s=5.5,
                    force_animation_only=anim_only,
                    intensity_label="settled",
                    now=now,
                )

            st.reaction_state = "neutral"
            return MotionReactionDecision(
                eligible=True,
                handled=True,
                character_id=profile.character_id,
                event_type=event.event_type.value,
                preferred_animation=profile.recovery_clip,
                reaction_state="neutral",
            )

        if event.event_type == MotionEventType.STATIONARY_AFTER_DRAG:
            if st.reaction_state == "being_moved":
                st.reaction_state = "neutral"
            return MotionReactionDecision(
                eligible=True,
                handled=False,
                character_id=profile.character_id,
                event_type=event.event_type.value,
                reaction_state=st.reaction_state,
            )

        return None
