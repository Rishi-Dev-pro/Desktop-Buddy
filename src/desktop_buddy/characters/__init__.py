"""Character loading, validation, caching, registry, and secure ZIP import package."""

from desktop_buddy.characters.asset_loader import (
    CharacterAssetLoader,
    inspect_media_file,
    sniff_image_format,
)
from desktop_buddy.characters.catalog import (
    EXPANSION_CHARACTER_DEFINITIONS,
    ExpansionCharacterSpec,
    get_expansion_character_spec,
    is_valid_character_id,
    list_expansion_character_specs,
    normalize_character_id,
)
from desktop_buddy.characters.importer import (
    CharacterImportCanceled,
    CharacterImportError,
    import_character_zip,
)
from desktop_buddy.characters.manifest import (
    load_character_manifest,
    parse_character_manifest,
)
from desktop_buddy.characters.models import (
    CharacterIdentityMeta,
    CharacterManifest,
    CharacterSummary,
    CharacterValidationError,
)
from desktop_buddy.characters.registry import (
    BUILTIN_ORDER,
    EXPANSION_STARTER_IDS,
    LIBRARY_COLLECTIONS,
    MANIFEST_FILENAME,
    MANIFEST_FILENAMES,
    CharacterRegistry,
    discover_character_manifests,
    find_character_manifest_path,
    get_characters_dir,
    get_custom_characters_dir,
    get_expansion_characters_dir,
    get_prototype_characters_dir,
    library_collection_for,
    load_character_by_id,
    load_default_character,
    load_expansion_character,
    load_prototype_character,
    manifest_to_summary,
)

__all__ = [
    "BUILTIN_ORDER",
    "EXPANSION_CHARACTER_DEFINITIONS",
    "EXPANSION_STARTER_IDS",
    "LIBRARY_COLLECTIONS",
    "MANIFEST_FILENAME",
    "MANIFEST_FILENAMES",
    "CharacterAssetLoader",
    "CharacterIdentityMeta",
    "CharacterImportCanceled",
    "CharacterImportError",
    "CharacterManifest",
    "CharacterRegistry",
    "CharacterSummary",
    "CharacterValidationError",
    "ExpansionCharacterSpec",
    "discover_character_manifests",
    "find_character_manifest_path",
    "get_characters_dir",
    "get_custom_characters_dir",
    "get_expansion_character_spec",
    "get_expansion_characters_dir",
    "get_prototype_characters_dir",
    "import_character_zip",
    "inspect_media_file",
    "is_valid_character_id",
    "library_collection_for",
    "list_expansion_character_specs",
    "load_character_by_id",
    "load_character_manifest",
    "load_default_character",
    "load_expansion_character",
    "load_prototype_character",
    "manifest_to_summary",
    "normalize_character_id",
    "parse_character_manifest",
    "sniff_image_format",
]
