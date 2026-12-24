"""Data models for character manifests, summaries, and validated animation definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from desktop_buddy.animation.animation_definition import AnimationDefinition


class CharacterValidationError(ValueError):
    """Raised when a character manifest or asset definition fails validation."""


@dataclass(frozen=True)
class CharacterIdentityMeta:
    """Structured trusted identity descriptors for Schema v2 character packs."""

    universe: str = "desktop_buddy"
    species_or_form: str = ""
    visual_traits: tuple[str, ...] = ()


@dataclass(frozen=True)
class CharacterManifest:
    """Validated metadata, animation index, and optional safe Schema v1/v2 data for a buddy."""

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
    fallback_python_profile_id: str | None = None
    inline_personality: dict[str, Any] | None = None
    state_fallbacks: dict[str, str] = field(default_factory=dict)
    preview_path: Path | None = None
    is_builtin: bool = True
    character_category: str = "classic"
    identity_meta: CharacterIdentityMeta | None = None
    rig_meta: dict[str, Any] | None = None
    animation_profile_meta: dict[str, Any] | None = None
    seasonal_appearance_meta: dict[str, Any] | None = None
    behaviour_meta: dict[str, Any] | None = None

    def get_animation(self, state: str) -> AnimationDefinition | None:
        """Return the animation definition for ``state`` if present."""
        return self.animations.get(state)

    def iter_extra_image_paths(self) -> tuple[tuple[str, Path], ...]:
        """Return resolved (label, Path) tuples for Schema v2 rig and seasonal accessory images."""
        items: list[tuple[str, Path]] = []
        if isinstance(self.rig_meta, dict) and isinstance(self.rig_meta.get("parts"), dict):
            for part_id, part_cfg in self.rig_meta["parts"].items():
                if not isinstance(part_cfg, dict):
                    continue
                if isinstance(part_cfg.get("image"), str) and part_cfg["image"].strip():
                    items.append((f"rig part '{part_id}'", Path(part_cfg["image"])))
                if isinstance(part_cfg.get("variants"), dict):
                    for var_key, var_path in part_cfg["variants"].items():
                        if isinstance(var_path, str) and var_path.strip():
                            items.append((f"rig variant '{part_id}.{var_key}'", Path(var_path)))
        if isinstance(self.seasonal_appearance_meta, dict):
            for theme_id, theme_cfg in self.seasonal_appearance_meta.items():
                if not isinstance(theme_cfg, dict) or not isinstance(theme_cfg.get("attachments"), dict):
                    continue
                for att_id, att_cfg in theme_cfg["attachments"].items():
                    if isinstance(att_cfg, dict) and isinstance(att_cfg.get("image"), str) and att_cfg["image"].strip():
                        items.append((f"seasonal '{theme_id}.{att_id}'", Path(att_cfg["image"])))
        return tuple(items)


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
    category: str = "classic"
    onboarding_eligible: bool = True
    collection_key: str = "original_companions"
    collection_label: str = "Original Companions"
    behaviour_summary: str = ""
    has_seasonal_appearance: bool = False
    seasonal_label: str = ""
    searchable_aliases: tuple[str, ...] = ()
