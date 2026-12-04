"""Character loading, validation, caching, registry, and secure ZIP import package."""

from desktop_buddy.characters.asset_loader import (
    CharacterAssetLoader,
    inspect_media_file,
    sniff_image_format,
)
from desktop_buddy.characters.importer import (
    CharacterImportCanceled,
    CharacterImportError,
    import_character_zip,
)
from desktop_buddy.characters.manifest import load_character_manifest, parse_character_manifest
from desktop_buddy.characters.models import (
    CharacterManifest,
    CharacterSummary,
    CharacterValidationError,
)
from desktop_buddy.characters.registry import (
    BUILTIN_ORDER,
    MANIFEST_FILENAME,
    MANIFEST_FILENAMES,
    CharacterRegistry,
    discover_character_manifests,
    find_character_manifest_path,
    get_characters_dir,
    get_custom_characters_dir,
    load_character_by_id,
    load_default_character,
    manifest_to_summary,
)

__all__ = [
    "BUILTIN_ORDER",
    "CharacterAssetLoader",
    "CharacterImportCanceled",
    "CharacterImportError",
    "CharacterManifest",
    "CharacterRegistry",
    "CharacterSummary",
    "CharacterValidationError",
    "MANIFEST_FILENAME",
    "MANIFEST_FILENAMES",
    "discover_character_manifests",
    "find_character_manifest_path",
    "get_characters_dir",
    "get_custom_characters_dir",
    "import_character_zip",
    "inspect_media_file",
    "load_character_by_id",
    "load_character_manifest",
    "load_default_character",
    "manifest_to_summary",
    "parse_character_manifest",
    "sniff_image_format",
]
