"""Data models for character manifests, summaries, and validated animation definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from desktop_buddy.animation.animation_definition import AnimationDefinition


class CharacterValidationError(ValueError):
    """Raised when a character manifest or asset definition fails validation."""


@dataclass(frozen=True)
class CharacterManifest:
    """Validated metadata, animation index, and optional safe personality data for a buddy."""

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
    description: str = ""
    tagline: str = ""
    author: str = "Desktop Buddy"
    art_style: str = "2d_illustrated"
    personality_profile_id: str | None = None
    inline_personality: dict[str, Any] | None = None
    state_fallbacks: dict[str, str] = field(default_factory=dict)
    preview_path: Path | None = None
    is_builtin: bool = True

    def get_animation(self, state: str) -> AnimationDefinition | None:
        """Return the animation definition for ``state`` if present."""
        return self.animations.get(state)


@dataclass(frozen=True)
class CharacterSummary:
    """Lightweight discovery metadata exposed to Onboarding and Character Library UIs."""

    character_id: str
    display_name: str
    description: str
    tagline: str
    personality_summary: str
    author: str
    asset_version: str
    art_style: str
    default_scale: float
    supported_states: tuple[str, ...]
    is_builtin: bool
    preview_path: Path | None
    root_dir: Path
    manifest_path: Path
