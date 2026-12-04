"""Data models for character manifests and validated animation definitions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from desktop_buddy.animation.animation_definition import AnimationDefinition


class CharacterValidationError(ValueError):
    """Raised when a character manifest or asset definition fails validation."""


@dataclass(frozen=True)
class CharacterManifest:
    """Validated metadata and animation index for a Desktop Buddy character."""

    schema_version: int
    character_id: str
    display_name: str
    asset_version: str
    canvas_width: int
    canvas_height: int
    default_scale: float
    default_animation: str
    supported_states: tuple[str, ...]
    animations: dict[str, AnimationDefinition]
    root_dir: Path
    manifest_path: Path

    def get_animation(self, state: str) -> AnimationDefinition | None:
        """Return the animation definition for ``state`` if present."""
        return self.animations.get(state)
