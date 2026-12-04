"""Tests for data-driven personality profiles and varied response selection."""

from __future__ import annotations

import random

from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.personality import (
    MOCHI_PERSONALITY_PROFILE,
    PersonalityProfile,
    ResponseSelector,
    load_personality_profile,
)


def test_load_mochi_and_custom_character_personality_profiles() -> None:
    """Personality loader returns Mochi by default and supports character-independent profiles."""
    mochi = load_personality_profile(DEFAULT_CHARACTER_ID)
    assert mochi is MOCHI_PERSONALITY_PROFILE
    assert "playful" in mochi.traits
    assert len(mochi.conversation_choices) >= 4

    custom = PersonalityProfile(
        character_id="pixel_fox",
        default_display_name="Foxie",
        traits=("clever", "calm"),
        tone_summary="Calm and crisp.",
        responses_by_category={"pet": ("Foxie wags gently!",)},
    )
    loaded_custom = load_personality_profile(
        "pixel_fox",
        extra_profiles={"pixel_fox": custom},
    )
    assert loaded_custom is custom

    fallback = load_personality_profile("unknown_companion", display_name="Pip")
    assert fallback.character_id == "unknown_companion"
    assert fallback.default_display_name == "Pip"
    assert len(fallback.templates_for("pet")) >= 1


def test_response_selector_avoids_immediate_repeats_and_interpolates_names() -> None:
    """ResponseSelector avoids repeating recent messages and inserts user/buddy names safely."""
    selector = ResponseSelector(rng=random.Random(42))
    profile = load_personality_profile(DEFAULT_CHARACTER_ID)

    recent: list[str] = []
    seen_pet: list[str] = []
    for _ in range(len(profile.templates_for("pet"))):
        msg = selector.select_response(
            profile,
            "pet",
            user_name="Alex",
            buddy_display_name="Pebble",
            recent_messages=recent,
        )
        assert msg not in recent
        seen_pet.append(msg)
        recent.append(msg)

    assert len(set(seen_pet)) == len(profile.templates_for("pet"))

    greet_msg = selector.select_response(
        profile,
        "greeting",
        user_name="Alex",
        buddy_display_name="Pebble",
        recent_messages=(),
    )
    assert "{user_name}" not in greet_msg
    assert "{user_or_friend}" not in greet_msg
    assert "{buddy_name}" not in greet_msg
