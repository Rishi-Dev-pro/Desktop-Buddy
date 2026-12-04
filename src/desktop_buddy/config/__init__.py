"""Configuration package for Desktop Buddy."""

from desktop_buddy.config.preferences import (
    AppearancePreferences,
    GeneralPreferences,
    InteractionPreferences,
    PrivacyPreferences,
    migrate_settings_dict,
    parse_appearance_preferences,
    parse_general_preferences,
    parse_interaction_preferences,
    parse_privacy_preferences,
    section_default_updates,
    validate_settings_dict,
)
from desktop_buddy.config.settings import SettingsManager

__all__ = [
    "AppearancePreferences",
    "GeneralPreferences",
    "InteractionPreferences",
    "PrivacyPreferences",
    "SettingsManager",
    "migrate_settings_dict",
    "parse_appearance_preferences",
    "parse_general_preferences",
    "parse_interaction_preferences",
    "parse_privacy_preferences",
    "section_default_updates",
    "validate_settings_dict",
]
