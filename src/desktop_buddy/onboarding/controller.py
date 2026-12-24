"""Navigation and state controller for the 6-step Desktop Buddy onboarding flow."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.constants import (
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    DEFAULT_INTERACTION_PREFERENCE,
)
from desktop_buddy.onboarding.profile import (
    OnboardingProfile,
    OnboardingValidationError,
    load_onboarding_profile,
    normalize_interaction_preference,
    profile_to_settings_updates,
    validate_buddy_display_name,
    validate_user_name,
)

logger = logging.getLogger("desktop_buddy.onboarding.controller")


class OnboardingStep(IntEnum):
    """Ordered screens in the Phase 04 first-launch onboarding experience."""

    WELCOME = 0
    USER_NAME = 1
    CHOOSE_BUDDY = 2
    NAME_BUDDY = 3
    PREFERENCES = 4
    MEET_BUDDY = 5


@dataclass(frozen=True)
class CharacterOption:
    """Selectable companion metadata shown on the Choose Your Buddy screen."""

    character_id: str
    display_name: str
    tagline: str
    available: bool = True
    preview_path: str | None = None


DEFAULT_CHARACTER_OPTIONS: tuple[CharacterOption, ...] = (
    CharacterOption(
        character_id=DEFAULT_CHARACTER_ID,
        display_name="Mochi",
        tagline="A cheerful little desktop cat ready to keep you company.",
        available=True,
    ),
)


class OnboardingController:
    """Coordinates step progression, input validation, draft state, and final save."""

    TOTAL_STEPS: int = len(OnboardingStep)

    def __init__(
        self,
        settings_manager: SettingsManager,
        initial_settings: Mapping[str, Any] | None = None,
        *,
        character_registry: CharacterRegistry | None = None,
    ) -> None:
        self._settings_manager = settings_manager
        self._character_registry = character_registry or CharacterRegistry()
        base_settings = dict(initial_settings) if initial_settings is not None else settings_manager.load()
        self.profile: OnboardingProfile = load_onboarding_profile(base_settings)
        self.current_step: OnboardingStep = OnboardingStep.WELCOME
        self.completed: bool = False
        self.skipped: bool = False
        # When expansion starters are active, default starter choice is the first starter unless already set.
        starters = self.available_characters()
        starter_ids = {opt.character_id for opt in starters}
        if (
            starters
            and self._character_registry.include_expansion
            and (
                not isinstance(base_settings.get("character_id"), str)
                or base_settings.get("character_id") not in starter_ids
            )
        ):
            self.profile.character_id = starters[0].character_id
            self.profile.character_display_name = starters[0].display_name

    @property
    def character_registry(self) -> CharacterRegistry:
        """Return the character registry used to discover built-in companions."""
        return self._character_registry

    def available_characters(self) -> tuple[CharacterOption, ...]:
        """Discover starter companion choices dynamically without crowding Onboarding."""
        discovered = self._character_registry.list_characters(
            builtin_only=not self._character_registry.include_expansion,
            onboarding_only=True,
        )
        if not discovered:
            return DEFAULT_CHARACTER_OPTIONS
        return tuple(
            CharacterOption(
                character_id=item.character_id,
                display_name=item.display_name,
                tagline=item.behaviour_summary or item.tagline,
                available=True,
                preview_path=str(item.preview_path) if item.preview_path else None,
            )
            for item in discovered
        )

    def can_go_back(self) -> bool:
        """Return True when the user can step backward without losing draft inputs."""
        return self.current_step > OnboardingStep.WELCOME

    def go_back(self) -> OnboardingStep:
        """Move back one step while keeping all entered draft fields intact."""
        if self.current_step > OnboardingStep.WELCOME:
            self.current_step = OnboardingStep(self.current_step - 1)
        return self.current_step

    def advance_from_welcome(self) -> OnboardingStep:
        """Advance from Screen 1 (Welcome) to Screen 2 (Your Name)."""
        self.current_step = OnboardingStep.USER_NAME
        return self.current_step

    def submit_user_name(self, raw_name: str) -> str:
        """Validate and store the user's nickname, then advance to buddy selection."""
        cleaned = validate_user_name(raw_name)
        self.profile.user_name = cleaned
        self.current_step = OnboardingStep.CHOOSE_BUDDY
        return cleaned

    def select_character(self, character_id: str) -> str:
        """Select an available companion ID and advance to buddy naming."""
        available_ids = {opt.character_id for opt in self.available_characters() if opt.available}
        if character_id not in available_ids:
            raise OnboardingValidationError(f"Character '{character_id}' is not available.")
        self.profile.character_id = character_id
        self.current_step = OnboardingStep.NAME_BUDDY
        return character_id

    def submit_buddy_name(self, raw_name: str) -> str:
        """Validate and store the buddy's display name, then advance to preferences."""
        cleaned = validate_buddy_display_name(raw_name)
        self.profile.character_display_name = cleaned
        self.current_step = OnboardingStep.PREFERENCES
        return cleaned

    def submit_preferences(
        self,
        *,
        start_with_windows: bool,
        always_on_top: bool,
        interaction_preference: str,
        seasonal_appearance_enabled: bool = False,
    ) -> OnboardingProfile:
        """Validate and store basic companion preferences, then advance to Meet Your Buddy."""
        normalized_pref = normalize_interaction_preference(interaction_preference)
        self.profile.start_with_windows = bool(start_with_windows)
        self.profile.always_on_top = bool(always_on_top)
        self.profile.interaction_preference = normalized_pref
        self.profile.seasonal_appearance_enabled = bool(seasonal_appearance_enabled)
        self.current_step = OnboardingStep.MEET_BUDDY
        return self.profile

    def complete_onboarding(self) -> dict[str, Any]:
        """Persist validated onboarding choices and mark onboarding complete."""
        updates = profile_to_settings_updates(
            self.profile,
            completed=True,
            include_seasonal=True,
        )
        persisted = self._settings_manager.update(updates)
        self.completed = True
        self.skipped = False
        logger.info(
            "Completed first-time onboarding (character_id=%s, interaction=%s, seasonal=%s).",
            updates["character_id"],
            updates["interaction_preference"],
            updates["seasonal_appearance_enabled"],
        )
        return persisted

    def skip_onboarding(self) -> dict[str, Any]:
        """Skip first-time setup while retaining safe default companion behaviour."""
        updates = {
            "onboarding_completed": True,
            "character_id": DEFAULT_CHARACTER_ID,
            "character_display_name": DEFAULT_BUDDY_DISPLAY_NAME,
            "interaction_preference": DEFAULT_INTERACTION_PREFERENCE,
            "seasonal_appearance_enabled": False,
            "active_seasonal_theme": "none",
        }
        persisted = self._settings_manager.update(updates)
        self.profile.character_id = DEFAULT_CHARACTER_ID
        self.profile.character_display_name = DEFAULT_BUDDY_DISPLAY_NAME
        self.profile.seasonal_appearance_enabled = False
        self.completed = True
        self.skipped = True
        logger.info("Skipped first-time onboarding; retaining default companion '%s'.", DEFAULT_CHARACTER_ID)
        return persisted
