"""Centralized SeasonalThemeManager coordinating themes, accessories, variations, and effects."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

from desktop_buddy.animation.rig_animations import (
    RigAnimationProfile,
    RigClipDefinition,
    build_default_clips,
)
from desktop_buddy.animation.rig_models import CharacterRigDefinition, SeasonalThemeSpec
from desktop_buddy.animation.rig_renderer import RigAssetBundle
from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.characters.models import CharacterManifest
from desktop_buddy.seasonal.catalog import (
    CharacterSeasonalProfile,
    get_character_seasonal_profile,
    is_supported_seasonal_theme,
)
from desktop_buddy.seasonal.effects import (
    EnvironmentalEffectConfig,
    preset_defaults,
)

logger = logging.getLogger("desktop_buddy.seasonal.manager")


@dataclass(frozen=True)
class SeasonalThemeState:
    """Immutable resolved snapshot describing active seasonal configuration for one character."""

    enabled: bool = False
    theme_id: str = "none"
    snowfall_enabled: bool = False
    reduced_seasonal_effects: bool = False
    reduced_visual_effects: bool = False
    active_character_id: str = ""
    character_profile: CharacterSeasonalProfile | None = None
    effect_config: EnvironmentalEffectConfig = field(default_factory=EnvironmentalEffectConfig)
    resolved_accessory_ids: tuple[str, ...] = ()
    missing_assets: tuple[str, ...] = ()
    has_seasonal_animation_variation: bool = False

    @property
    def is_christmas_active(self) -> bool:
        """Return True iff Christmas mode is effectively enabled for the active character."""
        return self.enabled and self.theme_id == "christmas"


class SeasonalThemeManager:
    """Coordinates optional seasonal appearances cleanly without mutating permanent character data."""

    def __init__(self) -> None:
        self._enabled: bool = False
        self._theme_id: str = "none"
        self._snowfall_enabled: bool = False
        self._reduced_seasonal_effects: bool = False
        self._reduced_visual_effects: bool = False
        self._character_overrides: dict[str, str] = {}  # character_id -> "none" | "christmas" | "inherit"
        self._active_character_id: str = ""
        self._last_state: SeasonalThemeState = SeasonalThemeState()

    @property
    def state(self) -> SeasonalThemeState:
        """Return the latest resolved immutable seasonal snapshot."""
        return self._last_state

    def configure(
        self,
        *,
        enabled: bool,
        theme_id: str | None = None,
        snowfall_enabled: bool = False,
        reduced_seasonal_effects: bool = False,
        reduced_visual_effects: bool = False,
        character_id: str | None = None,
    ) -> SeasonalThemeState:
        """Update global seasonal settings cleanly, validating invalid themes to 'none'."""
        self._enabled = bool(enabled)
        norm_theme = str(theme_id or "none").strip().lower()
        if not self._enabled:
            self._theme_id = "none"
        elif is_supported_seasonal_theme(norm_theme):
            self._theme_id = norm_theme
        elif self._enabled and norm_theme in {"", "none"}:
            # Enabling Christmas mode without explicit theme defaults cleanly to christmas
            self._theme_id = "christmas"
        else:
            logger.warning("Unsupported seasonal theme '%s'; falling back cleanly to 'none'.", theme_id)
            self._theme_id = "none"
            self._enabled = False

        self._snowfall_enabled = bool(snowfall_enabled)
        self._reduced_seasonal_effects = bool(reduced_seasonal_effects)
        self._reduced_visual_effects = bool(reduced_visual_effects)
        if character_id is not None:
            norm_char = normalize_character_id(character_id)
            self._active_character_id = norm_char or str(character_id).strip().lower()
        return self._last_state

    def set_character_override(self, character_id: str, theme_override: str | None) -> None:
        """Allow per-character seasonal override ('none', 'christmas', or None/'inherit')."""
        norm_char = normalize_character_id(character_id)
        if norm_char is None:
            return
        if theme_override is None or str(theme_override).strip().lower() in {"", "inherit"}:
            self._character_overrides.pop(norm_char, None)
            return
        val = str(theme_override).strip().lower()
        if val == "none" or is_supported_seasonal_theme(val):
            self._character_overrides[norm_char] = val

    def effective_theme_for_character(self, character_id: str) -> str:
        """Resolve effective seasonal theme ('none' or theme ID) for ``character_id``."""
        if not self._enabled or self._theme_id == "none":
            return "none"
        norm_char = normalize_character_id(character_id) or character_id.strip().lower()
        override = self._character_overrides.get(norm_char)
        if override == "none":
            return "none"
        if override and is_supported_seasonal_theme(override):
            return override
        return self._theme_id

    def resolve_for_character(
        self,
        *,
        character_id: str,
        manifest: CharacterManifest | None = None,
        rig_bundle: RigAssetBundle | None = None,
    ) -> SeasonalThemeState:
        """Compute immutable resolved accessories, diagnostics, and environmental effect config."""
        norm_char = normalize_character_id(character_id) or str(character_id).strip().lower()
        self._active_character_id = norm_char
        eff_theme = self.effective_theme_for_character(norm_char)

        if eff_theme == "none":
            state = SeasonalThemeState(
                enabled=False,
                theme_id="none",
                snowfall_enabled=self._snowfall_enabled,
                reduced_seasonal_effects=self._reduced_seasonal_effects,
                reduced_visual_effects=self._reduced_visual_effects,
                active_character_id=norm_char,
                effect_config=EnvironmentalEffectConfig(
                    enabled=False,
                    preset="none",
                    max_particles=0,
                    reduced_effects=self._reduced_visual_effects or self._reduced_seasonal_effects,
                ),
            )
            self._last_state = state
            return state

        char_profile = get_character_seasonal_profile(norm_char, theme_id=eff_theme)
        resolved_ids: list[str] = []
        missing: list[str] = []

        # Inspect manifest seasonal theme & verify loaded pixmaps cleanly (never borrow another buddy's art!)
        rig_theme: SeasonalThemeSpec | None = None
        if rig_bundle is not None:
            rig_theme = rig_bundle.rig.seasonal_themes.get(eff_theme)
            if rig_theme is not None:
                for aid, att in rig_theme.attachments.items():
                    pm = rig_bundle.resolve_accessory_pixmap(att)
                    if pm is None:
                        missing.append(aid)
                        logger.warning(
                            "Seasonal asset '%s' for character '%s' is missing or corrupt; displaying permanent look cleanly.",
                            aid,
                            norm_char,
                        )
                    else:
                        resolved_ids.append(aid)
        elif manifest is not None and isinstance(manifest.seasonal_appearance_meta, Mapping):
            theme_meta = manifest.seasonal_appearance_meta.get(eff_theme)
            if isinstance(theme_meta, Mapping) and isinstance(theme_meta.get("attachments"), Mapping):
                resolved_ids.extend(str(k) for k in theme_meta["attachments"])

        if missing and not resolved_ids:
            logger.info(
                "Character '%s' has no loadable seasonal accessory art for '%s'; keeping permanent artwork.",
                norm_char,
                eff_theme,
            )

        # Environmental effects: disabled cleanly if snowfall toggle OFF OR reduced effects ON!
        reduced = self._reduced_visual_effects or self._reduced_seasonal_effects
        if self._snowfall_enabled and not reduced:
            preset_name = (
                rig_theme.particle_preset
                if rig_theme is not None and rig_theme.particle_preset
                else (char_profile.effect_preset if char_profile is not None else "gentle_snow")
            )
            intensity = char_profile.effect_intensity if char_profile is not None else 1.0
            accents = char_profile.accent_colors if char_profile is not None else ("#FFFFFF", "#BAE6FD")
            eff_cfg = preset_defaults(preset_name, intensity=intensity, accents=accents)
        else:
            eff_cfg = EnvironmentalEffectConfig(
                enabled=False,
                preset="none",
                max_particles=0,
                reduced_effects=reduced,
            )

        state = SeasonalThemeState(
            enabled=True,
            theme_id=eff_theme,
            snowfall_enabled=self._snowfall_enabled,
            reduced_seasonal_effects=self._reduced_seasonal_effects,
            reduced_visual_effects=self._reduced_visual_effects,
            active_character_id=norm_char,
            character_profile=char_profile,
            effect_config=eff_cfg,
            resolved_accessory_ids=tuple(resolved_ids),
            missing_assets=tuple(missing),
            has_seasonal_animation_variation=char_profile is not None,
        )
        self._last_state = state
        return state

    def apply_animation_variation(
        self,
        base_profile: RigAnimationProfile,
        *,
        character_id: str,
        theme_id: str | None = None,
    ) -> RigAnimationProfile:
        """Return a fresh merged ``RigAnimationProfile`` with seasonal variations without mutating ``base_profile``."""
        eff_theme = theme_id if theme_id is not None else self.effective_theme_for_character(character_id)
        if eff_theme in {"", "none"} or self._reduced_visual_effects or self._reduced_seasonal_effects:
            return base_profile

        char_profile = get_character_seasonal_profile(character_id, theme_id=eff_theme)
        if char_profile is None:
            return base_profile

        var = char_profile.animation_variation
        new_amp = max(0.2, min(2.5, round(base_profile.idle_amplitude * var.idle_amplitude_scale, 3)))
        new_bounce = max(0.2, min(2.5, round(base_profile.bounce_scale * var.bounce_scale_factor, 3)))
        new_breath = max(900, min(8000, round(base_profile.breath_period_ms * var.breath_period_scale)))

        default_base_clips = build_default_clips(
            preset=base_profile.preset,
            idle_amplitude=base_profile.idle_amplitude,
            bounce_scale=base_profile.bounce_scale,
            breath_period_ms=base_profile.breath_period_ms,
            idle_continuous=base_profile.idle_continuous,
        )
        merged_clips = build_default_clips(
            preset=base_profile.preset,
            idle_amplitude=new_amp,
            bounce_scale=new_bounce,
            breath_period_ms=new_breath,
            idle_continuous=base_profile.idle_continuous,
        )
        # Preserve any manifest-declared custom clips cleanly even when overriding default state names.
        for cname, cdef in base_profile.clips.items():
            if cname not in merged_clips or cdef != default_base_clips.get(cname):
                merged_clips[cname] = cdef

        # Apply character seasonal clip track variations safely on new dict instances
        for clip_name, track_deltas in var.clip_track_deltas.items():
            existing = merged_clips.get(clip_name)
            if existing is None:
                continue
            updated_tracks = {tkey: dict(tmap) for tkey, tmap in existing.tracks.items()}
            for target_part, channels in track_deltas.items():
                part_ch = dict(updated_tracks.get(target_part, {}))
                for ch_name, seq in channels.items():
                    part_ch[ch_name] = tuple(seq)
                updated_tracks[target_part] = part_ch
            merged_clips[clip_name] = RigClipDefinition(
                name=existing.name,
                duration_ms=existing.duration_ms,
                loop=existing.loop,
                priority=existing.priority,
                interruptible=existing.interruptible,
                next_state=existing.next_state,
                easing=existing.easing,
                expression=existing.expression,
                tracks=updated_tracks,
                continuous=existing.continuous,
            )

        return RigAnimationProfile(
            preset=base_profile.preset,
            blink_interval_ms=base_profile.blink_interval_ms,
            blink_duration_ms=base_profile.blink_duration_ms,
            breath_period_ms=new_breath,
            idle_amplitude=new_amp,
            bounce_scale=new_bounce,
            blend_duration_ms=base_profile.blend_duration_ms,
            idle_continuous=base_profile.idle_continuous,
            idle_pulse_interval_ms=base_profile.idle_pulse_interval_ms,
            clips=merged_clips,
        )


def rig_has_loadable_seasonal_theme(rig: CharacterRigDefinition | None, theme_id: str) -> bool:
    """Return True if ``rig`` declares any attachments for ``theme_id``."""
    return bool(rig is not None and theme_id in rig.seasonal_themes)
