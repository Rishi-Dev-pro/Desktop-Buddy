"""Intermediate motion reaction interface for Phase 16A (extensible for Phase 16B).

Receives classified MotionEvent instances from DesktopMotionTracker, enforces settings,
character matching, reduced-effects throttling, cooldowns, and duplicate suppression, and
provides character-profile hooks without implementing Phase 16B Demon Slayer motion rules.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.interaction.motion_tracker import MotionEvent, MotionEventType

MotionBehaviorHook = Callable[[MotionEvent], "MotionReactionDecision | None"]


@dataclass(frozen=True)
class MotionReactionDecision:
    """Outcome from evaluating one classified desktop MotionEvent."""

    eligible: bool
    handled: bool
    character_id: str
    event_type: str
    suppression_reason: str = ""
    preferred_animation: str = ""
    dialogue_intent: str = ""
    routed_to_dialogue: bool = False
    reaction_state: str = "neutral"
    recovery_animation: str = ""
    motion_context: Mapping[str, Any] = field(default_factory=dict)


class MotionReactionInterface:
    """Reusable coordinator separating desktop motion sensing from character reactions.

    Phase 16A keeps default motion behaviour non-intrusive (no generic fast-drag
    complaints or height-fear dialogue), while exposing deterministic cooldowns,
    character scoping, and Future/Phase-16B behavior registration hooks.
    """

    def __init__(
        self,
        *,
        active_character_id: str = "default_buddy",
        default_cooldown_seconds: float = 2.0,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        self._active_character_id = normalize_character_id(active_character_id) or "default_buddy"
        self._default_cooldown_s = max(0.25, float(default_cooldown_seconds))
        self._monotonic = monotonic_fn or time.monotonic

        self._motion_enabled: bool = True
        self._interactive_reactions_enabled: bool = True
        self._reduced_visual_effects: bool = False
        self._motion_sensitivity: str = "normal"
        self._buddy_visible: bool = True
        self._sleeping: bool = False
        self._shutting_down: bool = False

        self._last_event_at_by_char: dict[tuple[str, str], float] = {}
        self._last_signature_by_char: dict[str, tuple[str, str, float]] = {}
        self._behavior_hooks: dict[str, MotionBehaviorHook] = {}

    def configure(
        self,
        *,
        active_character_id: str | None = None,
        motion_enabled: bool | None = None,
        interactive_reactions_enabled: bool | None = None,
        reduced_visual_effects: bool | None = None,
        motion_sensitivity: str | None = None,
        buddy_visible: bool | None = None,
        sleeping: bool | None = None,
    ) -> None:
        """Update runtime eligibility gates cleanly without leaking stale cooldowns across switches."""
        if active_character_id is not None:
            clean = normalize_character_id(active_character_id)
            if clean and clean != self._active_character_id:
                self._active_character_id = clean
        if motion_enabled is not None:
            self._motion_enabled = bool(motion_enabled)
        if interactive_reactions_enabled is not None:
            self._interactive_reactions_enabled = bool(interactive_reactions_enabled)
        if reduced_visual_effects is not None:
            self._reduced_visual_effects = bool(reduced_visual_effects)
        if motion_sensitivity is not None:
            norm_ms = str(motion_sensitivity).strip().lower()
            self._motion_sensitivity = norm_ms if norm_ms in {"low", "normal", "high"} else "normal"
        if buddy_visible is not None:
            self._buddy_visible = bool(buddy_visible)
        if sleeping is not None:
            self._sleeping = bool(sleeping)

    def register_behavior_hook(self, character_id: str, hook: MotionBehaviorHook) -> None:
        """Register an extensible character-specific motion behavior hook (Phase 16B integration seam)."""
        clean = normalize_character_id(character_id)
        if not clean:
            raise ValueError("Cannot register motion behavior hook without valid character_id")
        self._behavior_hooks[clean] = hook

    def clear_character_state(self, character_id: str | None = None) -> None:
        """Drop transient cooldowns/dedup tracking on character switch or reset."""
        if character_id is None:
            self._last_event_at_by_char.clear()
            self._last_signature_by_char.clear()
            return
        clean = normalize_character_id(character_id) or ""
        for k in [key for key in self._last_event_at_by_char if key[0] == clean]:
            self._last_event_at_by_char.pop(k, None)
        self._last_signature_by_char.pop(clean, None)

    def shutdown(self) -> None:
        """Prevent further motion reaction routing during application teardown."""
        self._shutting_down = True
        self._last_event_at_by_char.clear()
        self._last_signature_by_char.clear()

    def process_motion_event(self, event: MotionEvent) -> MotionReactionDecision:
        """Evaluate eligibility, enforce cooldowns/dedup, and optionally delegate to registered hooks."""
        evt_name = event.event_type.value
        cid = event.character_id

        if self._shutting_down:
            return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="shutting_down")
        if not self._motion_enabled or not self._interactive_reactions_enabled:
            return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="disabled_by_setting")
        if not self._buddy_visible:
            return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="buddy_hidden")
        if self._sleeping:
            return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="buddy_sleeping")
        if cid != self._active_character_id:
            return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="stale_character")

        if self._reduced_visual_effects and event.event_type in {
            MotionEventType.FAST_MOVEMENT,
            MotionEventType.SUDDEN_ACCELERATION,
        }:
            return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="reduced_visual_effects")

        now = self._monotonic()
        # Terminal / boundary events bypass normal repeat suppression so drag completion always cleans up.
        is_lifecycle_boundary = event.event_type in {MotionEventType.DRAG_STARTED, MotionEventType.DRAG_ENDED, MotionEventType.STATIONARY_AFTER_DRAG}

        if not is_lifecycle_boundary:
            sens_mult = {"low": 1.35, "normal": 1.0, "high": 0.72}.get(self._motion_sensitivity, 1.0)
            cooldown = self._default_cooldown_s * sens_mult * (1.75 if self._reduced_visual_effects else 1.0)
            last_at = self._last_event_at_by_char.get((cid, evt_name))
            if last_at is not None and (now - last_at) < cooldown:
                return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="cooldown")

            last_sig = self._last_signature_by_char.get(cid)
            if last_sig is not None and last_sig[0] == evt_name and last_sig[1] == event.direction.value and (now - last_sig[2]) < cooldown * 1.25:
                return MotionReactionDecision(eligible=False, handled=False, character_id=cid, event_type=evt_name, suppression_reason="duplicate_suppressed")

            self._last_event_at_by_char[(cid, evt_name)] = now
            self._last_signature_by_char[cid] = (evt_name, event.direction.value, now)

        hook = self._behavior_hooks.get(cid)
        if hook is not None:
            decision = hook(event)
            if decision is not None:
                return decision

        # Phase 16A foundation: intentionally does NOT generate generic drag complaints or Phase 16B lore dialogue.
        return MotionReactionDecision(
            eligible=True,
            handled=False,
            character_id=cid,
            event_type=evt_name,
            preferred_animation="idle" if event.event_type == MotionEventType.STATIONARY_AFTER_DRAG else "",
            routed_to_dialogue=False,
        )
