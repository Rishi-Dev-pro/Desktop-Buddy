"""Centralized application metadata, defaults, and platform constants."""

from __future__ import annotations

import platform
import sys
from typing import Any

APP_NAME: str = "Desktop Buddy"
APP_VERSION: str = "2.0.0"
APP_EDITION: str = "Christmas × Demon Slayer Edition"
APP_RELEASE_TITLE: str = f"{APP_NAME} v{APP_VERSION} — {APP_EDITION}"
APP_IDENTIFIER: str = "com.desktopbuddy.desktop"
APP_ORG_NAME: str = "DesktopBuddy"
APP_ORG_DOMAIN: str = "desktopbuddy.local"
APP_DATA_DIR_NAME: str = "DesktopBuddy"

PRIMARY_PLATFORM: str = "Windows"
SUPPORTED_PLATFORMS: tuple[str, ...] = ("win32",)
MIN_PYTHON_VERSION: tuple[int, int] = (3, 12)

CONFIG_FILENAME: str = "settings.json"
LOG_DIR_NAME: str = "logs"
LOG_FILENAME: str = "desktop_buddy.log"
LOG_MAX_BYTES: int = 1_048_576  # 1 MiB per log file
LOG_BACKUP_COUNT: int = 5

BUDDY_DEFAULT_WIDTH: int = 160
BUDDY_DEFAULT_HEIGHT: int = 160
BUDDY_EDGE_MARGIN: int = 24
BUDDY_DRAG_THRESHOLD: int = 4
DEFAULT_CHARACTER_ID: str = "default_buddy"
SETTINGS_SCHEMA_VERSION: int = 2

USER_NAME_MAX_LENGTH: int = 32
BUDDY_NAME_MAX_LENGTH: int = 32
DEFAULT_BUDDY_DISPLAY_NAME: str = "Mochi"
INTERACTION_PREFERENCES: tuple[str, ...] = ("quiet", "balanced", "very_interactive")
DEFAULT_INTERACTION_PREFERENCE: str = "balanced"
DEFAULT_PERSONALITY_PROFILE: str = "auto"
PERSONALITY_PROFILE_OPTIONS: tuple[str, ...] = (
    "auto",
    "cutie_gadhi",
    "affectionate",
    "best_friend",
    "playful_teaser",
    "tsundere",
    "chaotic_gremlin",
    "calm_companion",
    "sleepy_companion",
)
ONLINE_INTELLIGENCE_ENABLED: bool = False
BUILTIN_ONBOARDING_DEFAULT_ORDER: tuple[str, ...] = ("default_buddy", "byte", "bubbles", "boo", "cutie_gadhi")
EXPANSION_STARTER_ORDER: tuple[str, ...] = ("snowman", "shinobu", "lumi")
SEASONAL_THEME_OPTIONS: tuple[str, ...] = ("none", "christmas")
DEFAULT_SEASONAL_THEME: str = "none"
CHARACTER_CATEGORIES: tuple[str, ...] = ("classic", "anime", "original", "christmas", "custom")
DEFAULT_GROQ_MODEL: str = "llama-3.1-8b-instant"
SUPPORTED_GROQ_MODELS: tuple[str, ...] = (
    "llama-3.1-8b-instant",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
)

ACTIVITY_AWARENESS_ENABLED_DEFAULT: bool = True
ACTIVITY_POLL_INTERVAL_MS_DEFAULT: int = 2000
INACTIVITY_THRESHOLD_SECONDS_DEFAULT: float = 90.0
EXTENDED_INACTIVITY_THRESHOLD_SECONDS_DEFAULT: float = 300.0
ACTIVITY_RETURN_GREETING_ENABLED_DEFAULT: bool = True
ACTIVITY_RETURN_GREETING_COOLDOWN_SECONDS_DEFAULT: float = 180.0

DEFAULT_SETTINGS: dict[str, Any] = {
    "schema_version": SETTINGS_SCHEMA_VERSION,
    "log_level": "INFO",
    "window_width": 480,
    "window_height": 320,
    "always_on_top": True,
    "close_to_tray_on_close": False,
    "buddy_visible": True,
    "buddy_position": None,
    "onboarding_completed": False,
    "user_name": "",
    "character_id": DEFAULT_CHARACTER_ID,
    "character_display_name": DEFAULT_BUDDY_DISPLAY_NAME,
    "favourite_characters": [],
    "personality_profile": DEFAULT_PERSONALITY_PROFILE,
    "start_with_windows": False,
    "interaction_preference": DEFAULT_INTERACTION_PREFERENCE,
    "buddy_size_scale": 1.0,
    "animation_speed": 1.0,
    "buddy_opacity": 1.0,
    "reduced_visual_effects": False,
    "speech_bubbles_enabled": True,
    "interactive_reactions_enabled": True,
    "spontaneous_dialogue_enabled": True,
    "attention_initiative_frequency": "balanced",
    "motion_detection_enabled": True,
    "motion_sensitivity": "normal",
    "proactive_interactions_enabled": True,
    "interaction_cooldown_scale": 1.0,
    "startup_greeting_enabled": True,
    "affection_bubbles_enabled": True,
    "suppress_proactive_during_focus": True,
    "focus_auto_continue_cycles": False,
    "conversation_history_enabled": True,
    "conversation_history_retention_days": 14,
    "activity_awareness_enabled": ACTIVITY_AWARENESS_ENABLED_DEFAULT,
    "activity_poll_interval_ms": ACTIVITY_POLL_INTERVAL_MS_DEFAULT,
    "inactivity_threshold_seconds": INACTIVITY_THRESHOLD_SECONDS_DEFAULT,
    "extended_inactivity_threshold_seconds": EXTENDED_INACTIVITY_THRESHOLD_SECONDS_DEFAULT,
    "activity_return_greeting_enabled": ACTIVITY_RETURN_GREETING_ENABLED_DEFAULT,
    "activity_return_greeting_cooldown_seconds": ACTIVITY_RETURN_GREETING_COOLDOWN_SECONDS_DEFAULT,
    "utility_default_focus_preset": "classic",
    "utility_custom_focus_minutes": 25,
    "utility_custom_break_minutes": 5,
    "break_reminder_enabled": True,
    "break_reminder_interval_minutes": 50,
    "break_reminder_duration_minutes": 5,
    "break_reminder_snooze_minutes": 5,
    "break_reminder_allow_during_focus": False,
    "utility_dnd_enabled": False,
    "utility_quiet_hours_enabled": False,
    "utility_quiet_hours_start": "22:00",
    "utility_quiet_hours_end": "07:00",
    "utility_timer_notifications_enabled": True,
    "utility_focus_notifications_enabled": True,
    "utility_sound_enabled": False,
    "windows_notifications_enabled": True,
    "dynamic_moods_enabled": True,
    "mood_sensitivity": "normal",
    "unanswered_reactions_enabled": True,
    "idle_sleep_enabled": True,
    "typing_reaction_enabled": True,
    "default_busy_minutes": 15,
    "busy_mode_active": False,
    "busy_until_utc": None,
    "active_seasonal_theme": DEFAULT_SEASONAL_THEME,
    "seasonal_appearance_enabled": False,
    "seasonal_snowfall_enabled": False,
    "reduced_seasonal_effects": False,
    "conversation_mode": "offline",
    "online_consent_granted": False,
    "groq_model": DEFAULT_GROQ_MODEL,
    "online_timeout_ms": 8000,
    "online_send_history": True,
    "online_max_requests_per_minute": 15,
    "voice_enabled": True,
    "voice_auto_speak_replies": False,
    "voice_speech_mode": "off",
    "voice_volume": 0.85,
    "voice_character_overrides": {},
}


def get_platform_info() -> dict[str, Any]:
    """Return non-sensitive runtime and platform support metadata."""
    return {
        "current_platform": sys.platform,
        "system": platform.system(),
        "primary_platform": PRIMARY_PLATFORM,
        "supported_platforms": SUPPORTED_PLATFORMS,
        "is_primary_platform": sys.platform in SUPPORTED_PLATFORMS,
        "python_version": platform.python_version(),
        "frozen": bool(getattr(sys, "frozen", False)),
    }
