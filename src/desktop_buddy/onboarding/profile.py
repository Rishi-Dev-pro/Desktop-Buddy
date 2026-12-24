"""Onboarding profile data model, validation, and settings mapping."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from desktop_buddy.core.constants import (
    BUDDY_NAME_MAX_LENGTH,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    DEFAULT_INTERACTION_PREFERENCE,
    INTERACTION_PREFERENCES,
    USER_NAME_MAX_LENGTH,
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


class OnboardingValidationError(ValueError):
    """Raised when user-entered onboarding fields fail validation."""


@dataclass
class OnboardingProfile:
    """Validated companion onboarding choices and user preferences."""

    user_name: str = ""
    character_id: str = DEFAULT_CHARACTER_ID
    character_display_name: str = DEFAULT_BUDDY_DISPLAY_NAME
    start_with_windows: bool = False
    always_on_top: bool = True
    interaction_preference: str = DEFAULT_INTERACTION_PREFERENCE
    seasonal_appearance_enabled: bool = False


def _sanitize_single_line_text(raw_value: Any) -> str:
    if not isinstance(raw_value, str):
        raise OnboardingValidationError("Name must be text.")
    cleaned = _CONTROL_CHARS_RE.sub(" ", raw_value).strip()
    return " ".join(cleaned.split())


def validate_user_name(raw_name: Any) -> str:
    """Trim and validate the user's preferred name or nickname."""
    cleaned = _sanitize_single_line_text(raw_name)
    if not cleaned:
        raise OnboardingValidationError("Please enter a name or nickname so Mochi knows what to call you.")
    if len(cleaned) > USER_NAME_MAX_LENGTH:
        raise OnboardingValidationError(
            f"Please keep your name to {USER_NAME_MAX_LENGTH} characters or fewer."
        )
    return cleaned


def validate_buddy_display_name(raw_name: Any) -> str:
    """Trim and validate the companion's custom display name."""
    cleaned = _sanitize_single_line_text(raw_name)
    if not cleaned:
        raise OnboardingValidationError(
            f"Please enter a name for your buddy (or keep '{DEFAULT_BUDDY_DISPLAY_NAME}')."
        )
    if len(cleaned) > BUDDY_NAME_MAX_LENGTH:
        raise OnboardingValidationError(
            f"Please keep your buddy's name to {BUDDY_NAME_MAX_LENGTH} characters or fewer."
        )
    return cleaned


def normalize_interaction_preference(raw_value: Any) -> str:
    """Validate and normalize interaction preference, raising on unsupported values."""
    if not isinstance(raw_value, str):
        raise OnboardingValidationError("Interaction preference must be a valid option.")
    normalized = raw_value.strip().lower().replace("-", "_").replace(" ", "_")
    if normalized not in INTERACTION_PREFERENCES:
        raise OnboardingValidationError(
            f"Unsupported interaction preference '{raw_value}'."
        )
    return normalized


def is_onboarding_completed(settings: Mapping[str, Any]) -> bool:
    """Return True only when onboarding was explicitly completed."""
    return settings.get("onboarding_completed") is True


def load_onboarding_profile(settings: Mapping[str, Any]) -> OnboardingProfile:
    """Build a safe OnboardingProfile from persisted settings, handling invalid data cleanly."""
    raw_user = settings.get("user_name")
    try:
        user_name = validate_user_name(raw_user) if raw_user else ""
    except OnboardingValidationError:
        user_name = ""

    raw_char_id = settings.get("character_id")
    character_id = (
        raw_char_id.strip()
        if isinstance(raw_char_id, str) and raw_char_id.strip()
        else DEFAULT_CHARACTER_ID
    )

    raw_buddy_name = settings.get("character_display_name")
    try:
        buddy_display_name = validate_buddy_display_name(raw_buddy_name)
    except OnboardingValidationError:
        buddy_display_name = DEFAULT_BUDDY_DISPLAY_NAME

    raw_start = settings.get("start_with_windows")
    start_with_windows = raw_start if isinstance(raw_start, bool) else False

    raw_aot = settings.get("always_on_top")
    always_on_top = raw_aot if isinstance(raw_aot, bool) else True

    raw_pref = settings.get("interaction_preference")
    try:
        interaction_preference = normalize_interaction_preference(raw_pref)
    except OnboardingValidationError:
        interaction_preference = DEFAULT_INTERACTION_PREFERENCE

    raw_seasonal = settings.get("seasonal_appearance_enabled")
    seasonal_enabled = raw_seasonal if isinstance(raw_seasonal, bool) else False

    return OnboardingProfile(
        user_name=user_name,
        character_id=character_id,
        character_display_name=buddy_display_name,
        start_with_windows=start_with_windows,
        always_on_top=always_on_top,
        interaction_preference=interaction_preference,
        seasonal_appearance_enabled=seasonal_enabled,
    )


def profile_to_settings_updates(
    profile: OnboardingProfile,
    *,
    completed: bool,
    include_seasonal: bool = False,
) -> dict[str, Any]:
    """Validate and serialize an OnboardingProfile into settings updates."""
    validated_user_name = validate_user_name(profile.user_name)
    validated_buddy_name = validate_buddy_display_name(profile.character_display_name)
    validated_pref = normalize_interaction_preference(profile.interaction_preference)

    char_id = (
        profile.character_id.strip()
        if isinstance(profile.character_id, str) and profile.character_id.strip()
        else DEFAULT_CHARACTER_ID
    )

    payload: dict[str, Any] = {
        "onboarding_completed": bool(completed),
        "user_name": validated_user_name,
        "character_id": char_id,
        "character_display_name": validated_buddy_name,
        "start_with_windows": bool(profile.start_with_windows),
        "always_on_top": bool(profile.always_on_top),
        "interaction_preference": validated_pref,
    }
    if include_seasonal:
        seasonal_on = bool(profile.seasonal_appearance_enabled)
        payload["seasonal_appearance_enabled"] = seasonal_on
        payload["active_seasonal_theme"] = "christmas" if seasonal_on else "none"
    return payload
