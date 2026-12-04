"""Character loading, validation, and discovery package."""

from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.manifest import load_character_manifest, parse_character_manifest
from desktop_buddy.characters.models import CharacterManifest, CharacterValidationError
from desktop_buddy.characters.registry import (
    MANIFEST_FILENAME,
    discover_character_manifests,
    get_characters_dir,
    load_character_by_id,
    load_default_character,
)

__all__ = [
    "CharacterAssetLoader",
    "CharacterManifest",
    "CharacterValidationError",
    "MANIFEST_FILENAME",
    "discover_character_manifests",
    "get_characters_dir",
    "load_character_by_id",
    "load_character_manifest",
    "load_default_character",
    "parse_character_manifest",
]
