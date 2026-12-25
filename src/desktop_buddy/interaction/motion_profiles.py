"""Typed, validated motion personality profiles for the 13 Phase 16B expansion companions."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from desktop_buddy.characters.catalog import normalize_character_id

VALID_SCREEN_POSITIONS: frozenset[str] = frozenset(
    {"no_preference", "centre", "left", "right", "top", "bottom", "quiet_corner"}
)
VALID_MOTION_SENSITIVITIES: frozenset[str] = frozenset({"low", "normal", "high"})

_PHASE_16B_ELIGIBLE_IDS: frozenset[str] = frozenset(
    {
        "shinobu",
        "mitsuri",
        "nezuko",
        "giyu",
        "tanjiro",
        "obanai",
        "yuki",
        "ginger",
        "peppermint",
        "lumi",
        "holly",
        "snowman",
        "minecraft_steve",
    }
)


def _check_unit(value: float, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"CharacterMotionProfile.{field_name} must be numeric, got {type(value).__name__}")
    num = float(value)
    if not math.isfinite(num) or num < 0.0 or num > 1.0:
        raise ValueError(f"CharacterMotionProfile.{field_name} must be in [0.0, 1.0], got {num!r}")
    return round(num, 3)


@dataclass(frozen=True)
class CharacterMotionProfile:
    """Data-driven motion personality traits and explicit capability gates for one companion."""

    character_id: str
    movement_enjoyment: float = 0.5
    movement_sensitivity: float = 0.5
    fast_movement_tolerance: float = 0.5
    fear_of_heights: float = 0.0
    attention_seeking: float = 0.0
    preferred_screen_position: str = "no_preference"
    centre_preference: bool = False
    corner_preference: bool = False
    pickup_comfort: float = 0.5
    sudden_movement_response: str = "neutral"
    dizzy_reaction: bool = False
    playful_movement: bool = False
    embarrassment_response: bool = False
    recovery_behaviour: str = "calm_settle"
    preferred_interaction_frequency: float = 0.5
    supports_fear_of_heights: bool = False
    supports_attention_seeking: bool = False
    attention_style: str = "none"
    talkativeness_scale: float = 0.5
    pickup_clip: str = "motion_pickup_curious"
    fast_clip: str = "motion_fast_composed"
    recovery_clip: str = "motion_recovery"
    position_clip: str = "motion_position_happy"

    def __post_init__(self) -> None:
        clean_id = normalize_character_id(self.character_id)
        if not clean_id:
            raise ValueError("CharacterMotionProfile.character_id must not be empty")
        object.__setattr__(self, "character_id", clean_id)

        for fname in (
            "movement_enjoyment",
            "movement_sensitivity",
            "fast_movement_tolerance",
            "fear_of_heights",
            "attention_seeking",
            "pickup_comfort",
            "preferred_interaction_frequency",
            "talkativeness_scale",
        ):
            object.__setattr__(self, fname, _check_unit(getattr(self, fname), fname))

        pos = str(self.preferred_screen_position or "no_preference").strip().lower()
        if pos not in VALID_SCREEN_POSITIONS:
            raise ValueError(f"Unsupported preferred_screen_position: {pos!r}")
        object.__setattr__(self, "preferred_screen_position", pos)

        if not self.supports_fear_of_heights and self.fear_of_heights > 0.0:
            raise ValueError(
                f"{clean_id}: fear_of_heights={self.fear_of_heights} requires supports_fear_of_heights=True"
            )
        if not self.supports_attention_seeking and self.attention_seeking > 0.0:
            raise ValueError(
                f"{clean_id}: attention_seeking={self.attention_seeking} requires supports_attention_seeking=True"
            )

    def to_capability_dict(self) -> dict[str, bool | str | float]:
        """Return compact non-sensitive capability summary for TS dialogue planning."""
        return {
            "fearOfHeights": self.supports_fear_of_heights,
            "attentionSeeking": self.supports_attention_seeking,
            "centrePreference": self.centre_preference,
            "cornerPreference": self.corner_preference,
            "dizzyReaction": self.dizzy_reaction,
            "playfulMovement": self.playful_movement,
            "embarrassmentResponse": self.embarrassment_response,
            "preferredScreenPosition": self.preferred_screen_position,
            "suddenMovementResponse": self.sudden_movement_response,
            "recoveryBehaviour": self.recovery_behaviour,
            "attentionStyle": self.attention_style,
            "movementEnjoyment": self.movement_enjoyment,
            "fastMovementTolerance": self.fast_movement_tolerance,
        }


EXPANSION_MOTION_PROFILES: dict[str, CharacterMotionProfile] = {
    "shinobu": CharacterMotionProfile(
        character_id="shinobu",
        movement_enjoyment=0.35,
        movement_sensitivity=0.72,
        fast_movement_tolerance=0.35,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.52,
        sudden_movement_response="composed_tease",
        dizzy_reaction=False,
        playful_movement=False,
        embarrassment_response=False,
        recovery_behaviour="graceful_poise",
        preferred_interaction_frequency=0.42,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.55,
        pickup_clip="motion_pickup_graceful",
        fast_clip="motion_fast_composed",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "mitsuri": CharacterMotionProfile(
        character_id="mitsuri",
        movement_enjoyment=0.90,
        movement_sensitivity=0.35,
        fast_movement_tolerance=0.62,
        fear_of_heights=0.0,
        attention_seeking=0.88,
        preferred_screen_position="centre",
        centre_preference=True,
        corner_preference=False,
        pickup_comfort=0.88,
        sudden_movement_response="dramatic_dizzy",
        dizzy_reaction=True,
        playful_movement=True,
        embarrassment_response=False,
        recovery_behaviour="bouncy_shake",
        preferred_interaction_frequency=0.82,
        supports_fear_of_heights=False,
        supports_attention_seeking=True,
        attention_style="affectionate_direct",
        talkativeness_scale=0.82,
        pickup_clip="motion_pickup_bouncy",
        fast_clip="motion_fast_dizzy",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "nezuko": CharacterMotionProfile(
        character_id="nezuko",
        movement_enjoyment=0.80,
        movement_sensitivity=0.45,
        fast_movement_tolerance=0.65,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.75,
        sudden_movement_response="curious_startle",
        dizzy_reaction=False,
        playful_movement=True,
        embarrassment_response=False,
        recovery_behaviour="playful_blink",
        preferred_interaction_frequency=0.55,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.50,
        pickup_clip="motion_pickup_curious",
        fast_clip="motion_sudden_stop",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "giyu": CharacterMotionProfile(
        character_id="giyu",
        movement_enjoyment=0.15,
        movement_sensitivity=0.82,
        fast_movement_tolerance=0.25,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="quiet_corner",
        centre_preference=False,
        corner_preference=True,
        pickup_comfort=0.35,
        sudden_movement_response="calm_minimal",
        dizzy_reaction=False,
        playful_movement=False,
        embarrassment_response=False,
        recovery_behaviour="still_settle",
        preferred_interaction_frequency=0.18,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.22,
        pickup_clip="motion_pickup_graceful",
        fast_clip="motion_fast_composed",
        recovery_clip="motion_recovery",
        position_clip="motion_recovery",
    ),
    "tanjiro": CharacterMotionProfile(
        character_id="tanjiro",
        movement_enjoyment=0.65,
        movement_sensitivity=0.42,
        fast_movement_tolerance=0.68,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.78,
        sudden_movement_response="polite_alert",
        dizzy_reaction=False,
        playful_movement=True,
        embarrassment_response=False,
        recovery_behaviour="steady_wave",
        preferred_interaction_frequency=0.52,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.60,
        pickup_clip="motion_pickup_curious",
        fast_clip="motion_sudden_stop",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "obanai": CharacterMotionProfile(
        character_id="obanai",
        movement_enjoyment=0.20,
        movement_sensitivity=0.86,
        fast_movement_tolerance=0.25,
        fear_of_heights=0.0,
        attention_seeking=0.42,
        preferred_screen_position="quiet_corner",
        centre_preference=False,
        corner_preference=True,
        pickup_comfort=0.20,
        sudden_movement_response="defensive_fluster",
        dizzy_reaction=False,
        playful_movement=False,
        embarrassment_response=True,
        recovery_behaviour="guarded_huff",
        preferred_interaction_frequency=0.35,
        supports_fear_of_heights=False,
        supports_attention_seeking=True,
        attention_style="reluctant_indirect",
        talkativeness_scale=0.54,
        pickup_clip="motion_pickup_flustered",
        fast_clip="motion_fast_composed",
        recovery_clip="motion_position_huff",
        position_clip="motion_position_huff",
    ),
    "yuki": CharacterMotionProfile(
        character_id="yuki",
        movement_enjoyment=0.35,
        movement_sensitivity=0.75,
        fast_movement_tolerance=0.30,
        fear_of_heights=0.84,
        attention_seeking=0.0,
        preferred_screen_position="bottom",
        centre_preference=False,
        corner_preference=True,
        pickup_comfort=0.38,
        sudden_movement_response="shy_startle",
        dizzy_reaction=False,
        playful_movement=False,
        embarrassment_response=True,
        recovery_behaviour="gentle_relief",
        preferred_interaction_frequency=0.35,
        supports_fear_of_heights=True,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.46,
        pickup_clip="motion_pickup_shy",
        fast_clip="motion_height_nervous",
        recovery_clip="motion_height_relief",
        position_clip="motion_height_relief",
    ),
    "ginger": CharacterMotionProfile(
        character_id="ginger",
        movement_enjoyment=0.92,
        movement_sensitivity=0.22,
        fast_movement_tolerance=0.82,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.90,
        sudden_movement_response="humorous_quip",
        dizzy_reaction=True,
        playful_movement=True,
        embarrassment_response=False,
        recovery_behaviour="playful_bounce",
        preferred_interaction_frequency=0.72,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.76,
        pickup_clip="motion_pickup_bouncy",
        fast_clip="motion_fast_dizzy",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "peppermint": CharacterMotionProfile(
        character_id="peppermint",
        movement_enjoyment=0.88,
        movement_sensitivity=0.32,
        fast_movement_tolerance=0.70,
        fear_of_heights=0.0,
        attention_seeking=0.82,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.86,
        sudden_movement_response="flutter_gasp",
        dizzy_reaction=True,
        playful_movement=True,
        embarrassment_response=False,
        recovery_behaviour="sparkle_flutter",
        preferred_interaction_frequency=0.80,
        supports_fear_of_heights=False,
        supports_attention_seeking=True,
        attention_style="curious_share",
        talkativeness_scale=0.80,
        pickup_clip="motion_pickup_bouncy",
        fast_clip="motion_fast_dizzy",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "lumi": CharacterMotionProfile(
        character_id="lumi",
        movement_enjoyment=0.30,
        movement_sensitivity=0.85,
        fast_movement_tolerance=0.22,
        fear_of_heights=0.72,
        attention_seeking=0.0,
        preferred_screen_position="quiet_corner",
        centre_preference=False,
        corner_preference=True,
        pickup_comfort=0.40,
        sudden_movement_response="gentle_plea",
        dizzy_reaction=False,
        playful_movement=False,
        embarrassment_response=False,
        recovery_behaviour="soft_float",
        preferred_interaction_frequency=0.22,
        supports_fear_of_heights=True,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.30,
        pickup_clip="motion_pickup_graceful",
        fast_clip="motion_height_nervous",
        recovery_clip="motion_height_relief",
        position_clip="motion_height_relief",
    ),
    "holly": CharacterMotionProfile(
        character_id="holly",
        movement_enjoyment=0.86,
        movement_sensitivity=0.30,
        fast_movement_tolerance=0.75,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.84,
        sudden_movement_response="clumsy_gasp",
        dizzy_reaction=True,
        playful_movement=True,
        embarrassment_response=False,
        recovery_behaviour="clumsy_hop",
        preferred_interaction_frequency=0.66,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.70,
        pickup_clip="motion_pickup_bouncy",
        fast_clip="motion_fast_dizzy",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "snowman": CharacterMotionProfile(
        character_id="snowman",
        movement_enjoyment=0.85,
        movement_sensitivity=0.28,
        fast_movement_tolerance=0.72,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.85,
        sudden_movement_response="bouncy_gasp",
        dizzy_reaction=True,
        playful_movement=True,
        embarrassment_response=False,
        recovery_behaviour="boing_settle",
        preferred_interaction_frequency=0.68,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.72,
        pickup_clip="motion_pickup_bouncy",
        fast_clip="motion_fast_dizzy",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
    "minecraft_steve": CharacterMotionProfile(
        character_id="minecraft_steve",
        movement_enjoyment=0.58,
        movement_sensitivity=0.40,
        fast_movement_tolerance=0.65,
        fear_of_heights=0.0,
        attention_seeking=0.0,
        preferred_screen_position="no_preference",
        centre_preference=False,
        corner_preference=False,
        pickup_comfort=0.72,
        sudden_movement_response="practical_note",
        dizzy_reaction=False,
        playful_movement=False,
        embarrassment_response=False,
        recovery_behaviour="practical_step",
        preferred_interaction_frequency=0.44,
        supports_fear_of_heights=False,
        supports_attention_seeking=False,
        attention_style="none",
        talkativeness_scale=0.48,
        pickup_clip="motion_pickup_curious",
        fast_clip="motion_fast_composed",
        recovery_clip="motion_recovery",
        position_clip="motion_position_happy",
    ),
}


def get_character_motion_profile(character_id: str | None) -> CharacterMotionProfile | None:
    """Return the validated Phase 16B profile for expansion characters, or None for original companions."""
    clean = normalize_character_id(character_id)
    if not clean or clean not in _PHASE_16B_ELIGIBLE_IDS:
        return None
    return EXPANSION_MOTION_PROFILES.get(clean)


def get_neutral_motion_profile(character_id: str) -> CharacterMotionProfile:
    """Build a safe neutral baseline profile for optional capability checks."""
    clean = normalize_character_id(character_id) or "custom"
    return CharacterMotionProfile(character_id=clean)


def list_expansion_motion_profiles() -> Mapping[str, CharacterMotionProfile]:
    """Return a shallow mapping copy of all 13 expansion character motion profiles."""
    return dict(EXPANSION_MOTION_PROFILES)
