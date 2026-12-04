"""Discovery and manifest resolution for Desktop Buddy character packs."""

from __future__ import annotations

import logging
from pathlib import Path

from desktop_buddy.characters.manifest import load_character_manifest
from desktop_buddy.characters.models import CharacterManifest, CharacterValidationError
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID

logger = logging.getLogger("desktop_buddy.characters.registry")

MANIFEST_FILENAME = "character.json"


def get_characters_dir(characters_dir: Path | str | None = None) -> Path:
    """Return the built-in characters asset directory."""
    if characters_dir is not None:
        return Path(characters_dir)

    package_root = Path(__file__).resolve().parents[3]
    repo_candidate = package_root / "assets" / "characters"
    if repo_candidate.is_dir():
        return repo_candidate

    # Fallback for bundled layouts where assets sit alongside the package directory.
    bundle_candidate = Path(__file__).resolve().parents[2] / "assets" / "characters"
    return bundle_candidate


def discover_character_manifests(characters_dir: Path | str | None = None) -> dict[str, Path]:
    """Discover character folders containing a ``character.json`` manifest."""
    root = get_characters_dir(characters_dir)
    if not root.is_dir():
        return {}

    discovered: dict[str, Path] = {}
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        manifest_path = entry / MANIFEST_FILENAME
        if manifest_path.is_file():
            discovered[entry.name] = manifest_path
    return discovered


def load_character_by_id(
    character_id: str,
    *,
    characters_dir: Path | str | None = None,
) -> CharacterManifest | None:
    """Load and validate a character manifest by directory/ID, returning None on failure."""
    root = get_characters_dir(characters_dir)
    manifest_path = root / character_id / MANIFEST_FILENAME
    try:
        return load_character_manifest(manifest_path)
    except CharacterValidationError as exc:
        logger.error("Failed to load character '%s': %s", character_id, exc)
        return None


def load_default_character(characters_dir: Path | str | None = None) -> CharacterManifest | None:
    """Load the default Phase 03 demonstration character manifest safely."""
    return load_character_by_id(DEFAULT_CHARACTER_ID, characters_dir=characters_dir)
