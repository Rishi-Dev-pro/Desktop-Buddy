"""Canonical animation state identifiers, normalization, and semantic fallbacks."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum


class AnimationState(StrEnum):
    """Canonical companion animation states across Desktop Buddy characters."""

    IDLE = "idle"
    TYPING = "typing"
    WATCHING = "watching"
    THINKING = "thinking"
    HAPPY = "happy"
    SAD = "sad"
    SLEEPING = "sleeping"
    EXCITED = "excited"
    WALKING = "walking"
    HUGGING = "hugging"
    TALKING = "talking"
    LISTENING = "listening"


MANDATORY_CHARACTER_STATES: tuple[str, ...] = (
    AnimationState.IDLE.value,
    AnimationState.HAPPY.value,
    AnimationState.THINKING.value,
    AnimationState.SLEEPING.value,
    AnimationState.TALKING.value,
    AnimationState.EXCITED.value,
)

# Explicit semantic fallback hierarchy used when a pack omits optional states.
STATE_FALLBACK_CHAIN: dict[str, tuple[str, ...]] = {
    AnimationState.HUGGING.value: (AnimationState.EXCITED.value, AnimationState.HAPPY.value, AnimationState.IDLE.value),
    AnimationState.HAPPY.value: (AnimationState.EXCITED.value, AnimationState.IDLE.value),
    AnimationState.EXCITED.value: (AnimationState.HAPPY.value, AnimationState.IDLE.value),
    AnimationState.LISTENING.value: (AnimationState.THINKING.value, AnimationState.IDLE.value),
    AnimationState.WATCHING.value: (AnimationState.THINKING.value, AnimationState.IDLE.value),
    AnimationState.TYPING.value: (
        AnimationState.THINKING.value,
        AnimationState.WATCHING.value,
        AnimationState.LISTENING.value,
        AnimationState.TALKING.value,
        AnimationState.IDLE.value,
    ),
    AnimationState.TALKING.value: (AnimationState.HAPPY.value, AnimationState.IDLE.value),
    AnimationState.WALKING.value: (AnimationState.HAPPY.value, AnimationState.IDLE.value),
    AnimationState.SAD.value: (AnimationState.THINKING.value, AnimationState.IDLE.value),
    AnimationState.THINKING.value: (AnimationState.IDLE.value,),
    AnimationState.SLEEPING.value: (AnimationState.IDLE.value,),
}

_KNOWN_STATES: frozenset[str] = frozenset(member.value for member in AnimationState)


def normalize_animation_state(state: str | AnimationState) -> str:
    """Normalize an animation state name for case-insensitive matching."""
    return str(state).strip().lower()


def is_canonical_animation_state(state: str | AnimationState) -> bool:
    """Return True if ``state`` matches one of the 12 canonical AnimationState values."""
    return normalize_animation_state(state) in _KNOWN_STATES


def resolve_fallback_state(
    requested_state: str | AnimationState,
    supported_states: Iterable[str],
    *,
    explicit_fallbacks: Mapping[str, str] | None = None,
    default_state: str = AnimationState.IDLE.value,
) -> str | None:
    """Resolve ``requested_state`` cleanly against supported states and semantic fallbacks.

    Returns ``None`` for completely unknown custom strings without explicit mapping so callers
    can distinguish truly unsupported arbitrary strings from canonical optional states.
    """
    target = normalize_animation_state(requested_state)
    supported_set = {normalize_animation_state(s) for s in supported_states}
    if not target or not supported_set:
        return None
    if target in supported_set:
        return target

    if explicit_fallbacks:
        cursor = explicit_fallbacks.get(target)
        visited = {target}
        while cursor:
            norm_cursor = normalize_animation_state(cursor)
            if norm_cursor in supported_set:
                return norm_cursor
            if norm_cursor in visited:
                break
            visited.add(norm_cursor)
            cursor = explicit_fallbacks.get(norm_cursor)

    chain = STATE_FALLBACK_CHAIN.get(target)
    if chain is None:
        return None

    for candidate in chain:
        if candidate in supported_set:
            return candidate
    if default_state in supported_set:
        return default_state
    return None
