"""Typed settings models, schema migration (v0/v1 -> v2), and validation helpers."""

from __future__ import annotations

import copy
import logging
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from desktop_buddy.activity.config import parse_activity_settings
from desktop_buddy.core.constants import (
    BUDDY_NAME_MAX_LENGTH,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    DEFAULT_GROQ_MODEL,
    DEFAULT_INTERACTION_PREFERENCE,
    DEFAULT_PERSONALITY_PROFILE,
    DEFAULT_SEASONAL_THEME,
    DEFAULT_SETTINGS,
    INTERACTION_PREFERENCES,
    ONLINE_INTELLIGENCE_ENABLED,
    PERSONALITY_PROFILE_OPTIONS,
    SEASONAL_THEME_OPTIONS,
    SETTINGS_SCHEMA_VERSION,
    USER_NAME_MAX_LENGTH,
)
from desktop_buddy.utilities.models import parse_utility_settings

logger = logging.getLogger("desktop_buddy.config.preferences")

MIN_BUDDY_SIZE_SCALE: float = 0.75
MAX_BUDDY_SIZE_SCALE: float = 1.50
MIN_ANIMATION_SPEED: float = 0.50
MAX_ANIMATION_SPEED: float = 1.50
MIN_BUDDY_OPACITY: float = 0.60
MAX_BUDDY_OPACITY: float = 1.00
MIN_COOLDOWN_SCALE: float = 0.50
MAX_COOLDOWN_SCALE: float = 2.00
MIN_HISTORY_RETENTION_DAYS: int = 1
MAX_HISTORY_RETENTION_DAYS: int = 90

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_VALID_LOG_LEVELS = frozenset({"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"})
_VALID_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9_.:/-]{3,80}$")

# Legacy key aliases from hypothetical pre-schema or manual configs.
_LEGACY_KEY_ALIASES: dict[str, str] = {
    "alwaysOnTop": "always_on_top",
    "buddyName": "character_display_name",
    "userName": "user_name",
    "startWithWindows": "start_with_windows",
}

SECTION_DEFAULT_KEYS: dict[str, tuple[str, ...]] = {
    "general": (
        "character_display_name",
        "favourite_characters",
        "start_with_windows",
        "always_on_top",
        "close_to_tray_on_close",
        "startup_greeting_enabled",
    ),
    "appearance": (
        "buddy_size_scale",
        "animation_speed",
        "buddy_opacity",
        "reduced_visual_effects",
        "speech_bubbles_enabled",
        "seasonal_appearance_enabled",
        "active_seasonal_theme",
        "seasonal_snowfall_enabled",
        "reduced_seasonal_effects",
        "voice_enabled",
        "voice_auto_speak_replies",
    ),
    "interaction": (
        "personality_profile",
        "interaction_preference",
        "interactive_reactions_enabled",
        "spontaneous_dialogue_enabled",
        "attention_initiative_frequency",
        "motion_detection_enabled",
        "motion_sensitivity",
        "proactive_interactions_enabled",
        "interaction_cooldown_scale",
        "affection_bubbles_enabled",
        "suppress_proactive_during_focus",
        "focus_auto_continue_cycles",
        "dynamic_moods_enabled",
        "mood_sensitivity",
        "unanswered_reactions_enabled",
        "default_busy_minutes",
    ),
    "activity": (
        "activity_awareness_enabled",
        "activity_poll_interval_ms",
        "inactivity_threshold_seconds",
        "extended_inactivity_threshold_seconds",
        "idle_sleep_enabled",
        "typing_reaction_enabled",
        "break_reminder_enabled",
        "break_reminder_interval_minutes",
        "break_reminder_duration_minutes",
        "break_reminder_snooze_minutes",
        "break_reminder_allow_during_focus",
        "utility_default_focus_preset",
        "utility_custom_focus_minutes",
        "utility_custom_break_minutes",
        "focus_auto_continue_cycles",
    ),
    "notifications": (
        "utility_dnd_enabled",
        "utility_quiet_hours_enabled",
        "utility_quiet_hours_start",
        "utility_quiet_hours_end",
        "startup_greeting_enabled",
        "activity_return_greeting_enabled",
        "activity_return_greeting_cooldown_seconds",
        "proactive_interactions_enabled",
        "break_reminder_enabled",
        "utility_timer_notifications_enabled",
        "utility_focus_notifications_enabled",
        "windows_notifications_enabled",
    ),
    "privacy": (
        "activity_awareness_enabled",
        "proactive_interactions_enabled",
        "conversation_history_enabled",
        "conversation_history_retention_days",
        "conversation_mode",
        "online_consent_granted",
        "groq_model",
        "online_timeout_ms",
        "online_send_history",
        "online_max_requests_per_minute",
    ),
    "voice": (
        "voice_enabled",
        "voice_auto_speak_replies",
        "voice_speech_mode",
        "voice_volume",
        "voice_character_overrides",
    ),
}


@dataclass(frozen=True)
class GeneralPreferences:
    """Validated general companion identity and launch preferences."""

    user_name: str
    character_id: str
    character_display_name: str
    start_with_windows: bool
    always_on_top: bool
    startup_greeting_enabled: bool
    close_to_tray_on_close: bool = False


@dataclass(frozen=True)
class AppearancePreferences:
    """Validated visual rendering and accessibility preferences."""

    buddy_size_scale: float
    animation_speed: float
    buddy_opacity: float
    reduced_visual_effects: bool
    speech_bubbles_enabled: bool


@dataclass(frozen=True)
class InteractionPreferences:
    """Validated companion responsiveness and affection preferences."""

    interaction_preference: str
    proactive_interactions_enabled: bool
    interaction_cooldown_scale: float
    affection_bubbles_enabled: bool
    suppress_proactive_during_focus: bool
    focus_auto_continue_cycles: bool
    personality_profile: str = DEFAULT_PERSONALITY_PROFILE
    interactive_reactions_enabled: bool = True
    spontaneous_dialogue_enabled: bool = True
    attention_initiative_frequency: str = "balanced"
    motion_detection_enabled: bool = True
    motion_sensitivity: str = "normal"


@dataclass(frozen=True)
class PrivacyPreferences:
    """Validated privacy boundary and local retention preferences."""

    activity_awareness_enabled: bool
    conversation_history_enabled: bool
    conversation_history_retention_days: int


def sanitize_single_line(raw: Any) -> str:
    """Clean control characters and collapse whitespace cleanly."""
    if not isinstance(raw, str):
        return ""
    cleaned = _CONTROL_CHARS_RE.sub(" ", raw).strip()
    return " ".join(cleaned.split())


def coerce_bool(raw: Any, *, key: str, default: bool, app_logger: logging.Logger | None = None) -> bool:
    """Validate a boolean configuration value strictly (rejecting ambiguous strings)."""
    if isinstance(raw, bool):
        return raw
    (app_logger or logger).warning("Invalid boolean setting for %s; using %s.", key, default)
    return default


def coerce_int(
    raw: Any,
    *,
    key: str,
    default: int,
    minimum: int,
    maximum: int,
    app_logger: logging.Logger | None = None,
) -> int:
    """Validate and clamp an integer configuration value safely."""
    log = app_logger or logger
    if isinstance(raw, bool) or not isinstance(raw, int):
        log.warning("Invalid integer setting for %s (%r); using %d.", key, raw, default)
        return default
    clamped = max(minimum, min(maximum, raw))
    if clamped != raw:
        log.warning("Out-of-range setting %s=%d clamped to %d.", key, raw, clamped)
    return clamped


def coerce_float(
    raw: Any,
    *,
    key: str,
    default: float,
    minimum: float,
    maximum: float,
    app_logger: logging.Logger | None = None,
) -> float:
    """Validate and clamp a finite floating-point configuration value safely."""
    log = app_logger or logger
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        log.warning("Invalid numeric setting for %s (%r); using %.2f.", key, raw, default)
        return default
    value = float(raw)
    if not math.isfinite(value):
        log.warning("Non-finite setting for %s (%r); using %.2f.", key, raw, default)
        return default
    clamped = max(minimum, min(maximum, value))
    if clamped != value:
        log.warning("Out-of-range setting %s=%.3f clamped to %.3f.", key, value, clamped)
    return round(clamped, 3)


def migrate_settings_dict(
    raw_settings: Mapping[str, Any],
    *,
    app_logger: logging.Logger | None = None,
) -> tuple[dict[str, Any], int | None, int | None]:
    """Migrate raw settings dictionary to ``SETTINGS_SCHEMA_VERSION``.

    Returns ``(migrated_dict, migrated_from_version, unsupported_future_version)``.
    Unknown extra keys are intentionally preserved across migrations.
    """
    log = app_logger or logger
    source = dict(raw_settings)
    raw_version = source.get("schema_version")

    migrated_from: int | None = None
    unsupported_future: int | None = None

    if "schema_version" not in source or isinstance(raw_version, bool) or not isinstance(raw_version, int):
        version = 0
    else:
        version = raw_version

    working: dict[str, Any] = copy.deepcopy(source)

    if version <= 0:
        for legacy_key, target_key in _LEGACY_KEY_ALIASES.items():
            if legacy_key in working and target_key not in working:
                working[target_key] = working.pop(legacy_key)
        migrated_from = 0
        working["schema_version"] = SETTINGS_SCHEMA_VERSION
    elif version == 1:
        migrated_from = 1
        working["schema_version"] = SETTINGS_SCHEMA_VERSION
    elif version == SETTINGS_SCHEMA_VERSION:
        working["schema_version"] = SETTINGS_SCHEMA_VERSION
    elif version > SETTINGS_SCHEMA_VERSION:
        unsupported_future = version
        log.warning(
            "Settings file uses newer schema_version=%d (supported=%d); applying safe compatible defaults.",
            version,
            SETTINGS_SCHEMA_VERSION,
        )
        working["schema_version"] = SETTINGS_SCHEMA_VERSION

    # Fill missing defaults while keeping unknown/custom keys intact.
    merged = copy.deepcopy(DEFAULT_SETTINGS)
    merged.update(working)
    merged["schema_version"] = SETTINGS_SCHEMA_VERSION
    return merged, migrated_from, unsupported_future


def validate_settings_dict(
    raw_settings: Mapping[str, Any] | None,
    *,
    strict_names: bool = False,
    app_logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Validate and normalize every known configuration key cleanly."""
    log = app_logger or logger
    base, _migrated_from, _future = migrate_settings_dict(raw_settings or {}, app_logger=log)

    # Preserve custom unknown keys explicitly.
    validated = dict(base)
    validated["schema_version"] = SETTINGS_SCHEMA_VERSION

    raw_level = base.get("log_level", "INFO")
    if isinstance(raw_level, str) and raw_level.strip().upper() in _VALID_LOG_LEVELS:
        validated["log_level"] = raw_level.strip().upper()
    else:
        log.warning("Invalid log_level (%r); using INFO.", raw_level)
        validated["log_level"] = "INFO"

    validated["window_width"] = coerce_int(
        base.get("window_width", DEFAULT_SETTINGS["window_width"]),
        key="window_width",
        default=int(DEFAULT_SETTINGS["window_width"]),
        minimum=160,
        maximum=4096,
        app_logger=log,
    )
    validated["window_height"] = coerce_int(
        base.get("window_height", DEFAULT_SETTINGS["window_height"]),
        key="window_height",
        default=int(DEFAULT_SETTINGS["window_height"]),
        minimum=120,
        maximum=4096,
        app_logger=log,
    )

    bool_keys = (
        "always_on_top",
        "close_to_tray_on_close",
        "buddy_visible",
        "onboarding_completed",
        "start_with_windows",
        "windows_notifications_enabled",
        "reduced_visual_effects",
        "speech_bubbles_enabled",
        "interactive_reactions_enabled",
        "spontaneous_dialogue_enabled",
        "motion_detection_enabled",
        "proactive_interactions_enabled",
        "startup_greeting_enabled",
        "affection_bubbles_enabled",
        "suppress_proactive_during_focus",
        "focus_auto_continue_cycles",
        "conversation_history_enabled",
        "dynamic_moods_enabled",
        "unanswered_reactions_enabled",
        "idle_sleep_enabled",
        "typing_reaction_enabled",
        "busy_mode_active",
        "seasonal_snowfall_enabled",
        "reduced_seasonal_effects",
        "voice_enabled",
        "voice_auto_speak_replies",
    )
    for bkey in bool_keys:
        validated[bkey] = coerce_bool(
            base.get(bkey, DEFAULT_SETTINGS[bkey]),
            key=bkey,
            default=bool(DEFAULT_SETTINGS[bkey]),
            app_logger=log,
        )

    raw_user = sanitize_single_line(base.get("user_name", ""))
    if strict_names and len(raw_user) > USER_NAME_MAX_LENGTH:
        raise ValueError(f"Please keep your name to {USER_NAME_MAX_LENGTH} characters or fewer.")
    validated["user_name"] = raw_user[:USER_NAME_MAX_LENGTH]

    raw_buddy_name = sanitize_single_line(base.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME))
    if strict_names:
        if not raw_buddy_name:
            raise ValueError(
                f"Please enter a buddy name (or keep '{DEFAULT_BUDDY_DISPLAY_NAME}')."
            )
        if len(raw_buddy_name) > BUDDY_NAME_MAX_LENGTH:
            raise ValueError(
                f"Please keep your buddy's name to {BUDDY_NAME_MAX_LENGTH} characters or fewer."
            )
    validated["character_display_name"] = (
        raw_buddy_name[:BUDDY_NAME_MAX_LENGTH] if raw_buddy_name else DEFAULT_BUDDY_DISPLAY_NAME
    )

    raw_char_id = base.get("character_id", DEFAULT_CHARACTER_ID)
    validated["character_id"] = (
        raw_char_id.strip()
        if isinstance(raw_char_id, str) and raw_char_id.strip()
        else DEFAULT_CHARACTER_ID
    )

    from desktop_buddy.characters.catalog import normalize_character_id

    raw_favs = base.get("favourite_characters", [])
    clean_favs: list[str] = []
    if isinstance(raw_favs, (list, tuple)):
        seen_favs: set[str] = set()
        for entry in raw_favs:
            norm_fav = normalize_character_id(entry)
            if norm_fav and norm_fav not in seen_favs:
                seen_favs.add(norm_fav)
                clean_favs.append(norm_fav)
    else:
        log.warning("Invalid favourite_characters (%r); resetting to empty list.", raw_favs)
    validated["favourite_characters"] = clean_favs

    raw_pref = base.get("interaction_preference", DEFAULT_INTERACTION_PREFERENCE)
    norm_pref = (
        raw_pref.strip().lower().replace("-", "_").replace(" ", "_")
        if isinstance(raw_pref, str)
        else ""
    )
    if norm_pref in INTERACTION_PREFERENCES:
        validated["interaction_preference"] = norm_pref
    else:
        log.warning("Invalid interaction_preference (%r); using %s.", raw_pref, DEFAULT_INTERACTION_PREFERENCE)
        validated["interaction_preference"] = DEFAULT_INTERACTION_PREFERENCE

    raw_pp = base.get("personality_profile", DEFAULT_PERSONALITY_PROFILE)
    norm_pp = (
        raw_pp.strip().lower().replace("-", "_").replace(" ", "_")
        if isinstance(raw_pp, str)
        else ""
    )
    if norm_pp in PERSONALITY_PROFILE_OPTIONS:
        validated["personality_profile"] = norm_pp
    else:
        log.warning("Invalid personality_profile (%r); using %s.", raw_pp, DEFAULT_PERSONALITY_PROFILE)
        validated["personality_profile"] = DEFAULT_PERSONALITY_PROFILE

    validated["buddy_size_scale"] = coerce_float(
        base.get("buddy_size_scale", 1.0),
        key="buddy_size_scale",
        default=1.0,
        minimum=MIN_BUDDY_SIZE_SCALE,
        maximum=MAX_BUDDY_SIZE_SCALE,
        app_logger=log,
    )
    validated["animation_speed"] = coerce_float(
        base.get("animation_speed", 1.0),
        key="animation_speed",
        default=1.0,
        minimum=MIN_ANIMATION_SPEED,
        maximum=MAX_ANIMATION_SPEED,
        app_logger=log,
    )
    validated["buddy_opacity"] = coerce_float(
        base.get("buddy_opacity", 1.0),
        key="buddy_opacity",
        default=1.0,
        minimum=MIN_BUDDY_OPACITY,
        maximum=MAX_BUDDY_OPACITY,
        app_logger=log,
    )
    validated["interaction_cooldown_scale"] = coerce_float(
        base.get("interaction_cooldown_scale", 1.0),
        key="interaction_cooldown_scale",
        default=1.0,
        minimum=MIN_COOLDOWN_SCALE,
        maximum=MAX_COOLDOWN_SCALE,
        app_logger=log,
    )
    validated["conversation_history_retention_days"] = coerce_int(
        base.get("conversation_history_retention_days", 14),
        key="conversation_history_retention_days",
        default=14,
        minimum=MIN_HISTORY_RETENTION_DAYS,
        maximum=MAX_HISTORY_RETENTION_DAYS,
        app_logger=log,
    )
    raw_sens = base.get("mood_sensitivity", "normal")
    norm_sens = raw_sens.strip().lower() if isinstance(raw_sens, str) else "normal"
    validated["mood_sensitivity"] = norm_sens if norm_sens in {"low", "normal", "high"} else "normal"
    raw_motion_sens = base.get("motion_sensitivity", "normal")
    norm_motion_sens = raw_motion_sens.strip().lower() if isinstance(raw_motion_sens, str) else "normal"
    if norm_motion_sens in {"low", "normal", "high"}:
        validated["motion_sensitivity"] = norm_motion_sens
    else:
        log.warning("Invalid motion_sensitivity (%r); using normal.", raw_motion_sens)
        validated["motion_sensitivity"] = "normal"

    raw_init_freq = base.get("attention_initiative_frequency", "balanced")
    norm_init_freq = raw_init_freq.strip().lower() if isinstance(raw_init_freq, str) else "balanced"
    if norm_init_freq in {"low", "balanced", "high"}:
        validated["attention_initiative_frequency"] = norm_init_freq
    else:
        log.warning("Invalid attention_initiative_frequency (%r); using balanced.", raw_init_freq)
        validated["attention_initiative_frequency"] = "balanced"
    validated["default_busy_minutes"] = coerce_int(
        base.get("default_busy_minutes", 15),
        key="default_busy_minutes",
        default=15,
        minimum=5,
        maximum=60,
        app_logger=log,
    )
    raw_busy_until = base.get("busy_until_utc")
    validated["busy_until_utc"] = (
        sanitize_single_line(raw_busy_until)[:64] or None
        if isinstance(raw_busy_until, str) and raw_busy_until.strip()
        else None
    )

    raw_seasonal_theme = base.get("active_seasonal_theme", DEFAULT_SEASONAL_THEME)
    norm_theme = (
        raw_seasonal_theme.strip().lower().replace("-", "_").replace(" ", "_")
        if isinstance(raw_seasonal_theme, str)
        else DEFAULT_SEASONAL_THEME
    )
    validated["active_seasonal_theme"] = (
        norm_theme if norm_theme in SEASONAL_THEME_OPTIONS else DEFAULT_SEASONAL_THEME
    )
    validated["seasonal_appearance_enabled"] = coerce_bool(
        base.get("seasonal_appearance_enabled", False),
        key="seasonal_appearance_enabled",
        default=False,
        app_logger=log,
    )
    if not validated["seasonal_appearance_enabled"] and validated["active_seasonal_theme"] != DEFAULT_SEASONAL_THEME:
        validated["active_seasonal_theme"] = DEFAULT_SEASONAL_THEME
    if (
        validated["seasonal_appearance_enabled"]
        and validated["active_seasonal_theme"] == DEFAULT_SEASONAL_THEME
        and isinstance(raw_seasonal_theme, str)
        and raw_seasonal_theme.strip().lower() in SEASONAL_THEME_OPTIONS
    ):
        validated["active_seasonal_theme"] = "christmas"

    raw_mode = base.get("conversation_mode", "offline")
    norm_mode = raw_mode.strip().lower() if isinstance(raw_mode, str) else "offline"
    if ONLINE_INTELLIGENCE_ENABLED:
        validated["conversation_mode"] = norm_mode if norm_mode in {"offline", "online"} else "offline"
        validated["online_consent_granted"] = coerce_bool(
            base.get("online_consent_granted", False),
            key="online_consent_granted",
            default=False,
            app_logger=log,
        )
    else:
        validated["conversation_mode"] = "offline"
        validated["online_consent_granted"] = False
    raw_model = sanitize_single_line(base.get("groq_model", DEFAULT_GROQ_MODEL))
    validated["groq_model"] = raw_model if _VALID_MODEL_ID_RE.match(raw_model) else DEFAULT_GROQ_MODEL
    validated["online_timeout_ms"] = coerce_int(
        base.get("online_timeout_ms", 8000),
        key="online_timeout_ms",
        default=8000,
        minimum=2000,
        maximum=30000,
        app_logger=log,
    )
    validated["online_send_history"] = coerce_bool(
        base.get("online_send_history", True),
        key="online_send_history",
        default=True,
        app_logger=log,
    )
    validated["online_max_requests_per_minute"] = coerce_int(
        base.get("online_max_requests_per_minute", 15),
        key="online_max_requests_per_minute",
        default=15,
        minimum=1,
        maximum=60,
        app_logger=log,
    )

    act = parse_activity_settings(base, app_logger=log)
    validated["activity_awareness_enabled"] = act.enabled
    validated["activity_poll_interval_ms"] = act.poll_interval_ms
    validated["inactivity_threshold_seconds"] = act.inactivity_threshold_seconds
    validated["extended_inactivity_threshold_seconds"] = act.extended_inactivity_threshold_seconds
    validated["activity_return_greeting_enabled"] = act.return_greeting_enabled
    validated["activity_return_greeting_cooldown_seconds"] = act.return_greeting_cooldown_seconds

    util = parse_utility_settings(base, app_logger=log)
    validated["utility_default_focus_preset"] = util.default_focus_preset
    validated["utility_custom_focus_minutes"] = util.custom_focus_minutes
    validated["utility_custom_break_minutes"] = util.custom_break_minutes
    validated["break_reminder_enabled"] = util.break_reminder_enabled
    validated["break_reminder_interval_minutes"] = util.break_work_interval_minutes
    validated["break_reminder_duration_minutes"] = util.break_duration_minutes
    validated["break_reminder_snooze_minutes"] = util.break_snooze_minutes
    validated["break_reminder_allow_during_focus"] = util.break_allow_during_focus
    validated["utility_dnd_enabled"] = util.dnd_enabled
    validated["utility_quiet_hours_enabled"] = util.quiet_hours_enabled
    validated["utility_quiet_hours_start"] = util.quiet_hours_start
    validated["utility_quiet_hours_end"] = util.quiet_hours_end
    validated["utility_timer_notifications_enabled"] = util.timer_notifications_enabled
    validated["utility_focus_notifications_enabled"] = util.focus_notifications_enabled
    validated["utility_sound_enabled"] = util.sound_enabled

    raw_speech_mode = base.get("voice_speech_mode", "off")
    norm_speech_mode = (
        raw_speech_mode.strip().lower() if isinstance(raw_speech_mode, str) else "off"
    )
    if norm_speech_mode not in {"off", "replies_only", "all"}:
        log.warning("Invalid voice_speech_mode (%r); using off.", raw_speech_mode)
        norm_speech_mode = "off"

    validated["voice_enabled"] = coerce_bool(
        base.get("voice_enabled", True),
        key="voice_enabled",
        default=True,
        app_logger=log,
    )
    validated["voice_auto_speak_replies"] = coerce_bool(
        base.get("voice_auto_speak_replies", False),
        key="voice_auto_speak_replies",
        default=False,
        app_logger=log,
    )
    raw_had_mode = isinstance(raw_settings, Mapping) and ("voice_speech_mode" in raw_settings)
    raw_had_auto = isinstance(raw_settings, Mapping) and ("voice_auto_speak_replies" in raw_settings)
    if not raw_had_mode and validated["voice_auto_speak_replies"] and norm_speech_mode == "off":
        norm_speech_mode = "replies_only"
    elif (
        norm_speech_mode in {"replies_only", "all"}
        and (not raw_had_auto or raw_had_mode)
    ):
        validated["voice_auto_speak_replies"] = True
    validated["voice_speech_mode"] = norm_speech_mode
    validated["voice_volume"] = round(
        coerce_float(
            base.get("voice_volume", 0.85),
            key="voice_volume",
            default=0.85,
            minimum=0.0,
            maximum=1.0,
            app_logger=log,
        ),
        2,
    )
    raw_voice_overrides = base.get("voice_character_overrides", {})
    clean_voice_overrides: dict[str, dict[str, Any]] = {}
    if isinstance(raw_voice_overrides, Mapping):
        from desktop_buddy.voice.profiles import (
            clamp_pitch,
            clamp_rate,
            get_character_voice_profile,
        )

        for raw_cid, entry in raw_voice_overrides.items():
            norm_cid = normalize_character_id(str(raw_cid))
            if not norm_cid or not isinstance(entry, Mapping):
                continue
            prof = get_character_voice_profile(norm_cid)
            raw_vname = entry.get("voice_name")
            clean_vname = (
                sanitize_single_line(raw_vname)[:120] or None
                if isinstance(raw_vname, str) and raw_vname.strip()
                else None
            )
            clean_voice_overrides[norm_cid] = {
                "voice_name": clean_vname,
                "pitch": clamp_pitch(entry.get("pitch", prof.default_pitch), default=prof.default_pitch),
                "rate": clamp_rate(entry.get("rate", prof.default_rate), default=prof.default_rate),
            }
    else:
        log.warning("Invalid voice_character_overrides (%r); resetting to empty dict.", raw_voice_overrides)
    validated["voice_character_overrides"] = clean_voice_overrides

    return validated


def section_default_updates(section_key: str) -> dict[str, Any]:
    """Return a clean dictionary of default values for one settings section."""
    keys = SECTION_DEFAULT_KEYS.get(section_key, ())
    return {k: copy.deepcopy(DEFAULT_SETTINGS[k]) for k in keys if k in DEFAULT_SETTINGS}


def parse_general_preferences(settings: Mapping[str, Any]) -> GeneralPreferences:
    """Extract typed general settings cleanly from validated dictionary."""
    data = validate_settings_dict(settings)
    return GeneralPreferences(
        user_name=data["user_name"],
        character_id=data["character_id"],
        character_display_name=data["character_display_name"],
        start_with_windows=data["start_with_windows"],
        always_on_top=data["always_on_top"],
        startup_greeting_enabled=data["startup_greeting_enabled"],
        close_to_tray_on_close=data["close_to_tray_on_close"],
    )


def parse_appearance_preferences(settings: Mapping[str, Any]) -> AppearancePreferences:
    """Extract typed appearance settings cleanly from validated dictionary."""
    data = validate_settings_dict(settings)
    return AppearancePreferences(
        buddy_size_scale=data["buddy_size_scale"],
        animation_speed=data["animation_speed"],
        buddy_opacity=data["buddy_opacity"],
        reduced_visual_effects=data["reduced_visual_effects"],
        speech_bubbles_enabled=data["speech_bubbles_enabled"],
    )


def parse_interaction_preferences(settings: Mapping[str, Any]) -> InteractionPreferences:
    """Extract typed interaction settings cleanly from validated dictionary."""
    data = validate_settings_dict(settings)
    return InteractionPreferences(
        interaction_preference=data["interaction_preference"],
        proactive_interactions_enabled=data["proactive_interactions_enabled"],
        interaction_cooldown_scale=data["interaction_cooldown_scale"],
        affection_bubbles_enabled=data["affection_bubbles_enabled"],
        suppress_proactive_during_focus=data["suppress_proactive_during_focus"],
        focus_auto_continue_cycles=data["focus_auto_continue_cycles"],
        personality_profile=data["personality_profile"],
        interactive_reactions_enabled=data["interactive_reactions_enabled"],
        spontaneous_dialogue_enabled=data["spontaneous_dialogue_enabled"],
        attention_initiative_frequency=data["attention_initiative_frequency"],
        motion_detection_enabled=data["motion_detection_enabled"],
        motion_sensitivity=data["motion_sensitivity"],
    )


def parse_privacy_preferences(settings: Mapping[str, Any]) -> PrivacyPreferences:
    """Extract typed privacy settings cleanly from validated dictionary."""
    data = validate_settings_dict(settings)
    return PrivacyPreferences(
        activity_awareness_enabled=data["activity_awareness_enabled"],
        conversation_history_enabled=data["conversation_history_enabled"],
        conversation_history_retention_days=data["conversation_history_retention_days"],
    )
