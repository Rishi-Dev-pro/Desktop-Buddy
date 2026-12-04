"""Reusable frame-based animation engine package."""

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_definition import AnimationClip, AnimationDefinition
from desktop_buddy.animation.animation_player import AnimationPlayer
from desktop_buddy.animation.animation_state import AnimationState, normalize_animation_state

__all__ = [
    "AnimationClip",
    "AnimationController",
    "AnimationDefinition",
    "AnimationPlayer",
    "AnimationState",
    "normalize_animation_state",
]
