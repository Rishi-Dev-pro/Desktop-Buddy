"""Tests for Phase 04 onboarding profile validation and persistence mapping."""

from __future__ import annotations

import pytest

from desktop_buddy.core.constants import (
    BUDDY_NAME_MAX_LENGTH,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    DEFAULT_INTERACTION_PREFERENCE,
    DEFAULT_SETTINGS,
    USER_NAME_MAX_LENGTH,
)
from desktop_buddy.onboarding.profile import (
    OnboardingProfile,
    OnboardingValidationError,
    is_onboarding_completed,
    load_onboarding_profile,
    normalize_interaction_preference,
    profile_to_settings_updates,
    validate_buddy_display_name,
    validate_user_name,
)


def test_user_name_validation_trims_and_rejects_empty_or_overlong() -> None:
    """User name validation trims whitespace, preserves valid nicknames, and rejects invalid input."""
    assert validate_user_name("  Alex  ") == "Alex"
    assert validate_user_name("Sam\n  K") == "Sam K"

    for invalid in ("", "   ", "\t\n", None, 123):
        with pytest.raises(OnboardingValidationError):
            validate_user_name(invalid)

    with pytest.raises(OnboardingValidationError):
        validate_user_name("A" * (USER_NAME_MAX_LENGTH + 1))


def test_buddy_display_name_validation_preserves_default_or_custom() -> None:
    """Buddy display name defaults cleanly and validates custom names."""
    assert validate_buddy_display_name("Mochi") == DEFAULT_BUDDY_DISPLAY_NAME
    assert validate_buddy_display_name("  Biscuit  ") == "Biscuit"

    with pytest.raises(OnboardingValidationError):
        validate_buddy_display_name("   ")

    with pytest.raises(OnboardingValidationError):
        validate_buddy_display_name("M" * (BUDDY_NAME_MAX_LENGTH + 1))


def test_interaction_preference_normalization() -> None:
    """Interaction preferences normalize cleanly and reject invalid choices."""
    assert normalize_interaction_preference("Quiet") == "quiet"
    assert normalize_interaction_preference("balanced") == "balanced"
    assert normalize_interaction_preference("Very Interactive") == "very_interactive"

    with pytest.raises(OnboardingValidationError):
        normalize_interaction_preference("hyper_chaotic")


def test_onboarding_completion_flag_and_safe_loading() -> None:
    """Missing or non-boolean onboarding flags safely require onboarding and recover defaults."""
    assert is_onboarding_completed(DEFAULT_SETTINGS) is False
    assert is_onboarding_completed({}) is False
    assert is_onboarding_completed({"onboarding_completed": "yes"}) is False
    assert is_onboarding_completed({"onboarding_completed": True}) is True

    corrupt = {
        "onboarding_completed": "invalid",
        "user_name": "   ",
        "character_id": "",
        "character_display_name": "\x00  ",
        "start_with_windows": "true",
        "always_on_top": "false",
        "interaction_preference": "unknown",
    }
    profile = load_onboarding_profile(corrupt)
    assert profile.user_name == ""
    assert profile.character_id == DEFAULT_CHARACTER_ID
    assert profile.character_display_name == DEFAULT_BUDDY_DISPLAY_NAME
    assert profile.start_with_windows is False
    assert profile.always_on_top is True
    assert profile.interaction_preference == DEFAULT_INTERACTION_PREFERENCE


def test_profile_to_settings_updates_preserves_character_id_separately() -> None:
    """Serializing profile updates validates inputs and keeps character_id unchanged."""
    profile = OnboardingProfile(
        user_name="  Rishi ",
        character_id=DEFAULT_CHARACTER_ID,
        character_display_name="  Pudding  ",
        start_with_windows=True,
        always_on_top=False,
        interaction_preference="Very Interactive",
    )
    payload = profile_to_settings_updates(profile, completed=True)
    assert payload == {
        "onboarding_completed": True,
        "user_name": "Rishi",
        "character_id": "default_buddy",
        "character_display_name": "Pudding",
        "start_with_windows": True,
        "always_on_top": False,
        "interaction_preference": "very_interactive",
    }
