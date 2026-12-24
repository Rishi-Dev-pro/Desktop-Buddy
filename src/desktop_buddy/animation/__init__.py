"""Reusable frame-based animation engine package."""

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_definition import (
    AnimationClip,
    AnimationDefinition,
)
from desktop_buddy.animation.animation_player import AnimationPlayer
from desktop_buddy.animation.animation_state import (
    AnimationState,
    normalize_animation_state,
)
from desktop_buddy.animation.living_idle import (
    CharacterIdleProfile,
    IdleMicroActionSpec,
    LivingIdleScheduler,
    build_character_idle_profiles,
    get_character_idle_profile,
)
from desktop_buddy.animation.response_metadata import (
    MappedMetadataVisualReaction,
    ValidatedResponseMetadata,
    map_metadata_to_rig_reaction,
    validate_response_metadata,
)
from desktop_buddy.animation.rig_animations import (
    EXPRESSION_PRESETS,
    RigAnimationProfile,
    RigClipDefinition,
    build_animation_profile_from_manifest,
)
from desktop_buddy.animation.rig_models import (
    AccessoryAttachmentSpec,
    CharacterRigDefinition,
    RigFramePose,
    RigPartSpec,
    RigPartTransform,
    SeasonalThemeSpec,
    parse_rig_definition_from_manifest,
)
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigAssetBundle, RigRenderer

__all__ = [
    "EXPRESSION_PRESETS",
    "AccessoryAttachmentSpec",
    "AnimationClip",
    "AnimationController",
    "AnimationDefinition",
    "AnimationPlayer",
    "AnimationState",
    "CharacterIdleProfile",
    "CharacterRigDefinition",
    "IdleMicroActionSpec",
    "LivingIdleScheduler",
    "MappedMetadataVisualReaction",
    "RigAnimationPlayer",
    "RigAnimationProfile",
    "RigAssetBundle",
    "RigClipDefinition",
    "RigFramePose",
    "RigPartSpec",
    "RigPartTransform",
    "RigRenderer",
    "SeasonalThemeSpec",
    "ValidatedResponseMetadata",
    "build_animation_profile_from_manifest",
    "build_character_idle_profiles",
    "get_character_idle_profile",
    "map_metadata_to_rig_reaction",
    "normalize_animation_state",
    "parse_rig_definition_from_manifest",
    "validate_response_metadata",
]
