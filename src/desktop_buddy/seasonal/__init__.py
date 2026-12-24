"""Optional, extensible seasonal appearance and lightweight environmental effects package."""

from desktop_buddy.seasonal.catalog import (
    CHARACTER_SEASONAL_PROFILES,
    SEASONAL_THEME_REGISTRY,
    SUPPORTED_SEASONAL_THEMES,
    CharacterSeasonalProfile,
    SeasonalAnimationVariation,
    SeasonalAttachmentDefault,
    SeasonalThemeDefinition,
    get_character_seasonal_profile,
    is_supported_seasonal_theme,
    list_character_seasonal_profiles,
)
from desktop_buddy.seasonal.effects import (
    MAX_SEASONAL_PARTICLES,
    VALID_EFFECT_PRESETS,
    EnvironmentalEffectConfig,
    SeasonalEffectsEngine,
    SeasonalParticle,
    preset_defaults,
)
from desktop_buddy.seasonal.manager import (
    SeasonalThemeManager,
    SeasonalThemeState,
    rig_has_loadable_seasonal_theme,
)

__all__ = [
    "CHARACTER_SEASONAL_PROFILES",
    "MAX_SEASONAL_PARTICLES",
    "SEASONAL_THEME_REGISTRY",
    "SUPPORTED_SEASONAL_THEMES",
    "VALID_EFFECT_PRESETS",
    "CharacterSeasonalProfile",
    "EnvironmentalEffectConfig",
    "SeasonalAnimationVariation",
    "SeasonalAttachmentDefault",
    "SeasonalEffectsEngine",
    "SeasonalParticle",
    "SeasonalThemeDefinition",
    "SeasonalThemeManager",
    "SeasonalThemeState",
    "get_character_seasonal_profile",
    "is_supported_seasonal_theme",
    "list_character_seasonal_profiles",
    "preset_defaults",
    "rig_has_loadable_seasonal_theme",
]
