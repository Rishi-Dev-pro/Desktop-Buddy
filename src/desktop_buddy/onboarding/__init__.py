"""First-time onboarding package for Desktop Buddy."""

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

__all__ = [
    "OnboardingProfile",
    "OnboardingValidationError",
    "is_onboarding_completed",
    "load_onboarding_profile",
    "normalize_interaction_preference",
    "profile_to_settings_updates",
    "validate_buddy_display_name",
    "validate_user_name",
]
