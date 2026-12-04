"""Unified discovery, validation, fallback, and removal registry for built-in & custom buddies."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from desktop_buddy.characters.manifest import load_character_manifest
from desktop_buddy.characters.models import (
    CharacterManifest,
    CharacterSummary,
    CharacterValidationError,
)
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.utils.paths import get_app_data_dir

logger = logging.getLogger("desktop_buddy.characters.registry")

MANIFEST_FILENAME = "character.json"
MANIFEST_FILENAMES: tuple[str, ...] = ("character.json", "buddy.json")
BUILTIN_ORDER: tuple[str, ...] = (DEFAULT_CHARACTER_ID, "byte", "bubbles", "boo", "cutie_gadhi")


def get_characters_dir(characters_dir: Path | str | None = None) -> Path:
    """Return the built-in characters asset directory."""
    if characters_dir is not None:
        return Path(characters_dir)

    package_root = Path(__file__).resolve().parents[3]
    repo_candidate = package_root / "assets" / "characters"
    if repo_candidate.is_dir():
        return repo_candidate

    bundle_candidate = Path(__file__).resolve().parents[2] / "assets" / "characters"
    return bundle_candidate


def get_custom_characters_dir(
    custom_dir: Path | str | None = None,
    *,
    app_data_dir: Path | str | None = None,
) -> Path:
    """Return per-user custom character installation directory cleanly outside app install dir."""
    if custom_dir is not None:
        return Path(custom_dir)
    return get_app_data_dir(app_data_dir) / "characters"


def find_character_manifest_path(character_dir: Path) -> Path | None:
    """Find ``character.json`` or ``buddy.json`` cleanly inside a character directory."""
    for name in MANIFEST_FILENAMES:
        candidate = character_dir / name
        if candidate.is_file():
            return candidate
    return None


def discover_character_manifests(characters_dir: Path | str | None = None) -> dict[str, Path]:
    """Discover character folders containing a supported manifest filename."""
    root = get_characters_dir(characters_dir)
    if not root.is_dir():
        return {}

    discovered: dict[str, Path] = {}
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        manifest_path = find_character_manifest_path(entry)
        if manifest_path is not None:
            discovered[entry.name] = manifest_path
    return discovered


def load_character_by_id(
    character_id: str,
    *,
    characters_dir: Path | str | None = None,
    is_builtin: bool = True,
) -> CharacterManifest | None:
    """Load and validate a character manifest by directory/ID, returning None on failure."""
    root = get_characters_dir(characters_dir)
    char_dir = root / character_id
    manifest_path = find_character_manifest_path(char_dir) or (char_dir / MANIFEST_FILENAME)
    try:
        return load_character_manifest(manifest_path, is_builtin=is_builtin)
    except CharacterValidationError as exc:
        logger.error("Failed to load character '%s': %s", character_id, exc)
        return None


def load_default_character(characters_dir: Path | str | None = None) -> CharacterManifest | None:
    """Load the default Mochi character manifest safely."""
    return load_character_by_id(DEFAULT_CHARACTER_ID, characters_dir=characters_dir, is_builtin=True)


def _personality_summary_for(manifest: CharacterManifest) -> str:
    if manifest.inline_personality and manifest.inline_personality.get("tone_summary"):
        return str(manifest.inline_personality["tone_summary"])
    from desktop_buddy.personality.profiles import load_personality_profile

    profile = load_personality_profile(
        manifest.character_id,
        display_name=manifest.display_name,
        manifest=manifest,
    )
    return profile.tone_summary


def manifest_to_summary(manifest: CharacterManifest) -> CharacterSummary:
    """Build lightweight library/onboarding summary from a validated CharacterManifest."""
    idle_def = manifest.get_animation(manifest.default_animation)
    fallback_thumb = idle_def.frame_paths[0] if idle_def and idle_def.frame_paths else None
    preview = manifest.preview_path or fallback_thumb
    return CharacterSummary(
        character_id=manifest.character_id,
        display_name=manifest.display_name,
        description=manifest.description or f"Meet {manifest.display_name}!",
        tagline=manifest.tagline or manifest.description or f"Meet {manifest.display_name}!",
        personality_summary=_personality_summary_for(manifest),
        author=manifest.author,
        asset_version=manifest.asset_version,
        art_style=manifest.art_style,
        default_scale=manifest.default_scale,
        supported_states=manifest.supported_states,
        is_builtin=manifest.is_builtin,
        preview_path=preview,
        root_dir=manifest.root_dir,
        manifest_path=manifest.manifest_path,
    )


class CharacterRegistry:
    """Discovers and manages both built-in and user-installed character packs."""

    def __init__(
        self,
        *,
        builtin_dir: Path | str | None = None,
        custom_dir: Path | str | None = None,
        app_data_dir: Path | str | None = None,
    ) -> None:
        self._builtin_dir = get_characters_dir(builtin_dir)
        self._custom_dir = get_custom_characters_dir(custom_dir, app_data_dir=app_data_dir)

    @property
    def builtin_dir(self) -> Path:
        """Return built-in character pack root directory."""
        return self._builtin_dir

    @property
    def custom_dir(self) -> Path:
        """Return custom per-user character pack root directory."""
        return self._custom_dir

    def discover_manifests(self) -> dict[str, CharacterManifest]:
        """Discover all valid built-in and custom manifests, rejecting duplicate IDs cleanly."""
        manifests: dict[str, CharacterManifest] = {}

        for source_dir, is_builtin in ((self._builtin_dir, True), (self._custom_dir, False)):
            if not source_dir.is_dir():
                continue
            for entry in sorted(source_dir.iterdir()):
                if not entry.is_dir():
                    continue
                manifest_path = find_character_manifest_path(entry)
                if manifest_path is None:
                    continue
                try:
                    manifest = load_character_manifest(
                        manifest_path,
                        verify_files_exist=True,
                        is_builtin=is_builtin,
                    )
                except CharacterValidationError as exc:
                    logger.warning("Skipping invalid character pack '%s': %s", entry.name, exc)
                    continue
                if manifest.character_id != entry.name:
                    logger.warning(
                        "Skipping character pack '%s': character_id '%s' mismatches directory name.",
                        entry.name,
                        manifest.character_id,
                    )
                    continue
                if manifest.character_id in manifests:
                    logger.warning(
                        "Rejecting duplicate character_id '%s' in %s.",
                        manifest.character_id,
                        source_dir,
                    )
                    continue
                manifests[manifest.character_id] = manifest

        return manifests

    def list_characters(self, *, builtin_only: bool = False) -> tuple[CharacterSummary, ...]:
        """Return ordered summaries for valid discovered built-in (and optionally custom) characters."""
        manifests = self.discover_manifests()
        order_index = {cid: idx for idx, cid in enumerate(BUILTIN_ORDER)}

        def _sort_key(item: CharacterManifest) -> tuple[int, int, str]:
            tier = 0 if item.is_builtin else 1
            rank = order_index.get(item.character_id, len(BUILTIN_ORDER))
            return (tier, rank, item.display_name.lower())

        items = [m for m in manifests.values() if not builtin_only or m.is_builtin]
        items.sort(key=_sort_key)
        return tuple(manifest_to_summary(m) for m in items)

    def load_manifest(
        self,
        character_id: str,
        *,
        allow_fallback_to_default: bool = False,
    ) -> CharacterManifest | None:
        """Load one validated manifest across built-in or custom registries."""
        cleaned = str(character_id or "").strip()
        manifests = self.discover_manifests()
        if cleaned in manifests:
            return manifests[cleaned]
        if allow_fallback_to_default and DEFAULT_CHARACTER_ID in manifests:
            logger.warning(
                "Configured character '%s' is unavailable; falling back cleanly to '%s'.",
                cleaned,
                DEFAULT_CHARACTER_ID,
            )
            return manifests[DEFAULT_CHARACTER_ID]
        return None

    def get_summary(self, character_id: str) -> CharacterSummary | None:
        """Return lightweight CharacterSummary for ``character_id`` if present and valid."""
        manifest = self.load_manifest(character_id)
        return manifest_to_summary(manifest) if manifest is not None else None

    def has_character(self, character_id: str) -> bool:
        """Return True if a valid character with ``character_id`` is registered."""
        return self.load_manifest(character_id) is not None

    def is_builtin(self, character_id: str) -> bool:
        """Return True if ``character_id`` is a built-in character pack."""
        manifest = self.load_manifest(character_id)
        return bool(manifest is not None and manifest.is_builtin)

    def remove_custom_character(
        self,
        character_id: str,
        *,
        active_character_id: str | None = None,
    ) -> None:
        """Safely uninstall a user-imported custom character pack cleanly."""
        cleaned = str(character_id or "").strip()
        if not cleaned:
            raise CharacterValidationError("Character ID cannot be empty.")

        manifest = self.load_manifest(cleaned)
        if manifest is not None and manifest.is_builtin:
            raise CharacterValidationError(
                f"'{manifest.display_name}' is a built-in character and cannot be removed."
            )
        if cleaned == active_character_id:
            raise CharacterValidationError(
                "Switch to another character before removing the currently active buddy."
            )

        target_dir = (self._custom_dir / cleaned).resolve()
        custom_root = self._custom_dir.resolve()
        if not target_dir.is_relative_to(custom_root) or target_dir == custom_root:
            raise CharacterValidationError("Refused unsafe custom character removal path.")
        if not target_dir.is_dir():
            raise CharacterValidationError(f"Custom character '{cleaned}' is not installed.")

        shutil.rmtree(target_dir)
        logger.info("Removed custom character pack '%s'.", cleaned)
