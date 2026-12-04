"""Canonical animation state identifiers and normalization helpers."""

from __future__ import annotations

from enum import StrEnum


class AnimationState(StrEnum):
    """Standard companion animation states supported by Phase 03."""

    IDLE = "idle"
    HAPPY = "happy"
    SAD = "sad"
    THINKING = "thinking"
    SLEEPING = "sleeping"
    EXCITED = "excited"
    TALKING = "talking"


def normalize_animation_state(state: str | AnimationState) -> str:
    """Normalize an animation state name for case-insensitive matching."""
    return str(state).strip().lower()
