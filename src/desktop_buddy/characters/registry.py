"""Unified discovery, validation, fallback, and removal registry for built-in & custom buddies."""

from __future__ import annotations

import logging
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path

from desktop_buddy.characters.catalog import (
    EXPANSION_CHARACTER_DEFINITIONS,
    get_expansion_character_spec,
    normalize_character_id,
)
from desktop_buddy.characters.manifest import load_character_manifest
from desktop_buddy.characters.models import (
    CharacterManifest,
    CharacterSummary,
    CharacterValidationError,
)
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.utils.paths import get_app_data_dir, get_resource_path

logger = logging.getLogger("desktop_buddy.characters.registry")

MANIFEST_FILENAME = "character.json"
MANIFEST_FILENAMES: tuple[str, ...] = ("character.json", "buddy.json")
BUILTIN_ORDER: tuple[str, ...] = (DEFAULT_CHARACTER_ID, "byte", "bubbles", "boo", "cutie_gadhi")
EXPANSION_STARTER_IDS: tuple[str, ...] = ("snowman", "shinobu", "lumi")
LIBRARY_COLLECTIONS: tuple[tuple[str, str], ...] = (
    ("original_companions", "Original Companions"),
    ("demon_slayer", "Demon Slayer Collection"),
    ("christmas_original", "Christmas & Original Collection"),
    ("custom", "Custom Packs"),
)
_BUILTIN_BEHAVIOUR_SUMMARIES: dict[str, str] = {
    DEFAULT_CHARACTER_ID: "Cheerful, warm, and upbeat everyday cat companion.",
    "byte": "Witty, sharp, and playfully helpful tech-minded buddy.",
    "bubbles": "Bubbly, energetic, and enthusiastically optimistic cheerleader.",
    "boo": "Shy, soft-spoken, and comforting gentle little ghost.",
    "cutie_gadhi": "Warm, deeply affectionate, playful, and emotionally attentive companion.",
}
_CHARACTER_SEARCH_ALIASES: dict[str, tuple[str, ...]] = {
    DEFAULT_CHARACTER_ID: ("mochi", "cat"),
    "snowman": ("snowman", "snowball", "frosty"),
    "minecraft_steve": ("minecraft", "minecraft steve", "steve"),
    "shinobu": ("shinobu", "kocho", "butterfly"),
    "mitsuri": ("mitsuri", "kanroji"),
    "obanai": ("obanai", "iguro", "serpent", "snake"),
    "giyu": ("giyu", "tomioka"),
    "tanjiro": ("tanjiro", "kamado"),
    "nezuko": ("nezuko", "kamado"),
    "cutie_gadhi": ("cutie gadhi", "cutie", "octopus"),
}


def get_characters_dir(characters_dir: Path | str | None = None) -> Path:
    """Return the built-in characters asset directory across source and frozen runs."""
    if characters_dir is not None:
        return Path(characters_dir)
    return get_resource_path("assets", "characters")


def get_prototype_characters_dir(prototypes_dir: Path | str | None = None) -> Path:
    """Return the Phase 04 prototype character directory cleanly isolated from shipping built-ins."""
    if prototypes_dir is not None:
        return Path(prototypes_dir)
    return get_resource_path("assets", "prototypes")


def get_expansion_characters_dir(expansion_dir: Path | str | None = None) -> Path:
    """Return the Phase 06 production expansion character directory isolated from built-ins."""
    if expansion_dir is not None:
        return Path(expansion_dir)
    return get_resource_path("assets", "expansion")


def get_redesign_rigs_dir(redesign_rigs_dir: Path | str | None = None) -> Path:
    """Return derived 2.5D redesigned chibi rig packs layered ahead of legacy expansion sprites."""
    if redesign_rigs_dir is not None:
        return Path(redesign_rigs_dir)
    return get_resource_path("assets", "redesign_rigs")


def load_redesigned_character(
    character_id: str,
    *,
    redesign_rigs_dir: Path | str | None = None,
) -> CharacterManifest | None:
    """Load and validate a derived 2.5D redesigned character pack cleanly by ID."""
    root = get_redesign_rigs_dir(redesign_rigs_dir)
    char_dir = root / character_id
    manifest_path = find_character_manifest_path(char_dir) or (char_dir / MANIFEST_FILENAME)
    try:
        return load_character_manifest(manifest_path, verify_files_exist=True, is_builtin=False)
    except CharacterValidationError as exc:
        logger.error("Failed to load redesigned character '%s': %s", character_id, exc)
        return None


def load_expansion_character(
    character_id: str,
    *,
    expansion_dir: Path | str | None = None,
) -> CharacterManifest | None:
    """Load and validate a Phase 06 expansion character pack cleanly by ID."""
    root = get_expansion_characters_dir(expansion_dir)
    char_dir = root / character_id
    manifest_path = find_character_manifest_path(char_dir) or (char_dir / MANIFEST_FILENAME)
    try:
        return load_character_manifest(manifest_path, verify_files_exist=True, is_builtin=False)
    except CharacterValidationError as exc:
        logger.error("Failed to load expansion character '%s': %s", character_id, exc)
        return None


def load_prototype_character(
    character_id: str,
    *,
    prototypes_dir: Path | str | None = None,
) -> CharacterManifest | None:
    """Load and validate a Phase 04 prototype character pack cleanly by ID."""
    root = get_prototype_characters_dir(prototypes_dir)
    char_dir = root / character_id
    manifest_path = find_character_manifest_path(char_dir) or (char_dir / MANIFEST_FILENAME)
    try:
        return load_character_manifest(manifest_path, verify_files_exist=True, is_builtin=False)
    except CharacterValidationError as exc:
        logger.error("Failed to load prototype character '%s': %s", character_id, exc)
        return None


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


def library_collection_for(manifest: CharacterManifest) -> tuple[str, str]:
    """Return user-facing library collection ``(key, label)`` for ``manifest``."""
    if manifest.is_builtin:
        return ("original_companions", "Original Companions")
    if manifest.character_category == "anime":
        return ("demon_slayer", "Demon Slayer Collection")
    if manifest.character_category in {"christmas", "original"} and get_expansion_character_spec(manifest.character_id) is not None:
        return ("christmas_original", "Christmas & Original Collection")
    if manifest.character_category == "christmas":
        return ("christmas_original", "Christmas & Original Collection")
    return ("custom", "Custom Packs")


def _behaviour_summary_for(manifest: CharacterManifest) -> str:
    """Return clean human-readable behaviour description without exposing internal engine IDs."""
    if manifest.character_id in _BUILTIN_BEHAVIOUR_SUMMARIES:
        return _BUILTIN_BEHAVIOUR_SUMMARIES[manifest.character_id]
    exp_spec = get_expansion_character_spec(manifest.character_id)
    if exp_spec is not None and exp_spec.behaviour_summary:
        return exp_spec.behaviour_summary
    if isinstance(manifest.behaviour_meta, dict):
        custom_summary = manifest.behaviour_meta.get("behaviour_summary") or manifest.behaviour_meta.get("summary")
        if isinstance(custom_summary, str) and custom_summary.strip():
            return custom_summary.strip()
    return _personality_summary_for(manifest)


def _seasonal_details_for(manifest: CharacterManifest) -> tuple[bool, str]:
    """Return ``(has_seasonal_appearance, display_label)`` strictly from non-empty local metadata."""
    has_manifest_seasonal = bool(
        isinstance(manifest.seasonal_appearance_meta, dict)
        and isinstance(manifest.seasonal_appearance_meta.get("christmas"), dict)
        and isinstance(manifest.seasonal_appearance_meta["christmas"].get("attachments"), dict)
        and manifest.seasonal_appearance_meta["christmas"]["attachments"]
    )
    if not has_manifest_seasonal:
        return False, ""
    from desktop_buddy.seasonal.catalog import get_character_seasonal_profile

    profile = get_character_seasonal_profile(manifest.character_id, theme_id="christmas")
    if profile is not None:
        return True, profile.accessory_style.replace("_", " ").capitalize()
    return True, "Christmas holiday outfit"


def manifest_to_summary(manifest: CharacterManifest) -> CharacterSummary:
    """Build lightweight library/onboarding summary from a validated CharacterManifest."""
    idle_def = manifest.get_animation(manifest.default_animation)
    fallback_thumb = idle_def.frame_paths[0] if idle_def and idle_def.frame_paths else None
    preview = manifest.preview_path or fallback_thumb
    collection_key, collection_label = library_collection_for(manifest)
    has_seasonal, seasonal_label = _seasonal_details_for(manifest)
    exp_spec = get_expansion_character_spec(manifest.character_id)
    starter_ok = (manifest.character_id in BUILTIN_ORDER) or bool(exp_spec and exp_spec.onboarding_eligible)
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
        category=manifest.character_category,
        onboarding_eligible=starter_ok,
        collection_key=collection_key,
        collection_label=collection_label,
        behaviour_summary=_behaviour_summary_for(manifest),
        has_seasonal_appearance=has_seasonal,
        seasonal_label=seasonal_label,
        searchable_aliases=_CHARACTER_SEARCH_ALIASES.get(manifest.character_id, ()),
    )


def _collect_manifest_asset_paths(manifest: CharacterManifest) -> tuple[Path, ...]:
    """Collect all resolved disk asset paths referenced by ``manifest`` for fast cache validation."""
    paths: list[Path] = []
    seen: set[Path] = set()

    def _add(path: Path | None) -> None:
        if path is None:
            return
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            paths.append(resolved)

    _add(manifest.preview_path)
    for anim in manifest.animations.values():
        for frame_path in anim.frame_paths:
            _add(frame_path)

    root = manifest.root_dir.resolve()
    if isinstance(manifest.rig_meta, Mapping):
        parts = manifest.rig_meta.get("parts")
        if isinstance(parts, Mapping):
            for part_cfg in parts.values():
                if not isinstance(part_cfg, Mapping):
                    continue
                img = part_cfg.get("image")
                if isinstance(img, str) and img.strip():
                    _add(root / img.strip().replace("\\", "/"))
                variants = part_cfg.get("variants")
                if isinstance(variants, Mapping):
                    for var_img in variants.values():
                        if isinstance(var_img, str) and var_img.strip():
                            _add(root / var_img.strip().replace("\\", "/"))

    if isinstance(manifest.seasonal_appearance_meta, Mapping):
        for theme_cfg in manifest.seasonal_appearance_meta.values():
            if not isinstance(theme_cfg, Mapping):
                continue
            attachments = theme_cfg.get("attachments")
            if isinstance(attachments, Mapping):
                for att_cfg in attachments.values():
                    if isinstance(att_cfg, Mapping):
                        img = att_cfg.get("image")
                        if isinstance(img, str) and img.strip():
                            _add(root / img.strip().replace("\\", "/"))

    return tuple(paths)


class CharacterRegistry:
    """Discovers and manages both built-in and user-installed character packs."""

    def __init__(
        self,
        *,
        builtin_dir: Path | str | None = None,
        custom_dir: Path | str | None = None,
        app_data_dir: Path | str | None = None,
        prototypes_dir: Path | str | None = None,
        include_prototypes: bool = False,
        expansion_dir: Path | str | None = None,
        include_expansion: bool = False,
        redesign_rigs_dir: Path | str | None = None,
        include_redesign: bool | None = None,
    ) -> None:
        self._builtin_dir = get_characters_dir(builtin_dir)
        self._custom_dir = get_custom_characters_dir(custom_dir, app_data_dir=app_data_dir)
        self._prototypes_dir = get_prototype_characters_dir(prototypes_dir)
        self._include_prototypes = bool(include_prototypes)
        self._expansion_dir = get_expansion_characters_dir(expansion_dir)
        self._include_expansion = bool(include_expansion)
        self._redesign_rigs_dir = get_redesign_rigs_dir(redesign_rigs_dir)
        # Auto-enable redesigned 2.5D rigs when normal expansion packs are active unless a test isolates expansion_dir.
        self._include_redesign = (
            bool(include_redesign)
            if include_redesign is not None
            else (self._include_expansion and expansion_dir is None)
        )
        # Mtime + asset-existence validated manifest cache & summary cache
        self._manifest_cache: dict[
            tuple[Path, bool],
            tuple[int, int, tuple[Path, ...], CharacterManifest],
        ] = {}
        self._summary_cache: dict[Path, tuple[CharacterManifest, CharacterSummary]] = {}

    @property
    def builtin_dir(self) -> Path:
        """Return built-in character pack root directory."""
        return self._builtin_dir

    @property
    def custom_dir(self) -> Path:
        """Return custom per-user character pack root directory."""
        return self._custom_dir

    @property
    def include_expansion(self) -> bool:
        """Return True when expansion companion packs are part of discovery."""
        return self._include_expansion

    @property
    def include_redesign(self) -> bool:
        """Return True when derived 2.5D redesigned rigs override matching expansion packs."""
        return self._include_redesign

    def invalidate_cache(self) -> None:
        """Clear cached manifests and summaries so disk edits/imports are re-parsed cleanly."""
        self._manifest_cache.clear()
        self._summary_cache.clear()

    def _sources(self) -> list[tuple[Path, bool]]:
        sources: list[tuple[Path, bool]] = [(self._builtin_dir, True)]
        if self._include_redesign:
            sources.append((self._redesign_rigs_dir, False))
        if self._include_expansion:
            sources.append((self._expansion_dir, False))
        if self._include_prototypes:
            sources.append((self._prototypes_dir, False))
        sources.append((self._custom_dir, False))
        return sources

    def _load_manifest_cached(
        self,
        manifest_path: Path,
        *,
        is_builtin: bool,
    ) -> CharacterManifest:
        resolved_manifest = manifest_path.resolve()
        cache_key = (resolved_manifest, bool(is_builtin))
        cached = self._manifest_cache.get(cache_key)
        if cached is not None:
            cached_mtime_ns, cached_size, asset_paths, cached_manifest = cached
            try:
                st = resolved_manifest.stat()
                if (
                    st.st_mtime_ns == cached_mtime_ns
                    and st.st_size == cached_size
                    and all(asset_path.is_file() for asset_path in asset_paths)
                ):
                    return cached_manifest
            except OSError:
                pass
            self._manifest_cache.pop(cache_key, None)
            self._summary_cache.pop(resolved_manifest, None)

        manifest = load_character_manifest(
            resolved_manifest,
            verify_files_exist=True,
            is_builtin=is_builtin,
        )
        try:
            st = resolved_manifest.stat()
            asset_paths = _collect_manifest_asset_paths(manifest)
            self._manifest_cache[cache_key] = (
                st.st_mtime_ns,
                st.st_size,
                asset_paths,
                manifest,
            )
        except OSError:
            pass
        return manifest

    def _summary_for_manifest(self, manifest: CharacterManifest) -> CharacterSummary:
        key = manifest.manifest_path.resolve()
        cached = self._summary_cache.get(key)
        if cached is not None and cached[0] is manifest:
            return cached[1]
        summary = manifest_to_summary(manifest)
        self._summary_cache[key] = (manifest, summary)
        return summary

    def discover_manifests(self) -> dict[str, CharacterManifest]:
        """Discover all valid built-in and custom manifests, rejecting duplicate IDs cleanly."""
        manifests: dict[str, CharacterManifest] = {}

        for source_dir, is_builtin in self._sources():
            if not source_dir.is_dir():
                continue
            for entry in sorted(source_dir.iterdir()):
                if not entry.is_dir():
                    continue
                manifest_path = find_character_manifest_path(entry)
                if manifest_path is None:
                    continue
                try:
                    manifest = self._load_manifest_cached(
                        manifest_path,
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
                    if not (self._include_redesign and source_dir == self._expansion_dir):
                        logger.warning(
                            "Rejecting duplicate character_id '%s' in %s.",
                            manifest.character_id,
                            source_dir,
                        )
                    continue
                manifests[manifest.character_id] = manifest

        return manifests

    def list_characters(
        self,
        *,
        builtin_only: bool = False,
        category: str | None = None,
        onboarding_only: bool = False,
    ) -> tuple[CharacterSummary, ...]:
        """Return ordered summaries for valid discovered built-in, expansion, and custom characters."""
        manifests = self.discover_manifests()
        builtin_index = {cid: idx for idx, cid in enumerate(BUILTIN_ORDER)}
        expansion_index = {
            spec.character_id: idx for idx, spec in enumerate(EXPANSION_CHARACTER_DEFINITIONS)
        }
        collection_keys = {key for key, _ in LIBRARY_COLLECTIONS}

        def _sort_key(item: CharacterManifest) -> tuple[int, int, str]:
            if item.is_builtin:
                return (0, builtin_index.get(item.character_id, len(BUILTIN_ORDER)), item.display_name.lower())
            if item.character_id in expansion_index:
                return (1, expansion_index[item.character_id], item.display_name.lower())
            return (2, 0, item.display_name.lower())

        norm_cat = category.strip().lower() if isinstance(category, str) and category.strip() else None

        def _matches_category(item: CharacterManifest) -> bool:
            if norm_cat is None or norm_cat == "all":
                return True
            coll_key, _ = library_collection_for(item)
            if norm_cat in collection_keys:
                return coll_key == norm_cat
            return item.character_category == norm_cat

        def _matches_onboarding(item: CharacterManifest) -> bool:
            if not onboarding_only:
                return True
            if self._include_expansion and any(cid in manifests for cid in EXPANSION_STARTER_IDS):
                return item.character_id in EXPANSION_STARTER_IDS
            return item.character_id in BUILTIN_ORDER

        items = [
            m
            for m in manifests.values()
            if (not builtin_only or m.is_builtin)
            and _matches_category(m)
            and _matches_onboarding(m)
        ]
        if onboarding_only and self._include_expansion and any(cid in manifests for cid in EXPANSION_STARTER_IDS):
            starter_pos = {cid: idx for idx, cid in enumerate(EXPANSION_STARTER_IDS)}
            items.sort(key=lambda m: (starter_pos.get(m.character_id, 99), m.display_name.lower()))
        else:
            items.sort(key=_sort_key)
        return tuple(self._summary_for_manifest(m) for m in items)

    @staticmethod
    def filter_summaries(
        summaries: Sequence[CharacterSummary],
        query: str = "",
        *,
        category: str | None = None,
        favourites: Sequence[str] = (),
        favourites_only: bool = False,
    ) -> tuple[CharacterSummary, ...]:
        """Filter an already-loaded sequence of CharacterSummary items cleanly in memory."""
        norm_cat = category.strip().lower() if isinstance(category, str) and category.strip() else None
        collection_keys = {key for key, _ in LIBRARY_COLLECTIONS}
        fav_set = {norm for raw in favourites if (norm := normalize_character_id(raw))}
        needle = str(query or "").strip().lower()
        results: list[CharacterSummary] = []
        for summary in summaries:
            if norm_cat is not None and norm_cat != "all":
                if norm_cat in collection_keys:
                    if summary.collection_key != norm_cat:
                        continue
                elif summary.category != norm_cat:
                    continue
            if favourites_only and summary.character_id not in fav_set:
                continue
            if needle:
                haystack = " ".join(
                    (
                        summary.display_name,
                        summary.character_id,
                        summary.tagline,
                        summary.description,
                        summary.collection_label,
                        *summary.searchable_aliases,
                    )
                ).lower()
                if needle not in haystack:
                    continue
            results.append(summary)
        return tuple(results)

    def search_characters(
        self,
        query: str = "",
        *,
        category: str | None = None,
        favourites: Sequence[str] = (),
        favourites_only: bool = False,
    ) -> tuple[CharacterSummary, ...]:
        """Filter discovered companions cleanly by name/alias search, collection/category, and favourites."""
        summaries = self.list_characters(category=category)
        return self.filter_summaries(
            summaries,
            query,
            category=category,
            favourites=favourites,
            favourites_only=favourites_only,
        )

    def _load_direct_manifest(self, character_id: str) -> CharacterManifest | None:
        """Load ``character_id`` directly from its source directory in priority order (O(1) packs)."""
        if not character_id or any(sep in character_id for sep in ("/", "\\", "..")):
            return None
        for source_dir, is_builtin in self._sources():
            if not source_dir.is_dir():
                continue
            entry = source_dir / character_id
            if not entry.is_dir():
                continue
            manifest_path = find_character_manifest_path(entry)
            if manifest_path is None:
                continue
            try:
                manifest = self._load_manifest_cached(manifest_path, is_builtin=is_builtin)
            except CharacterValidationError as exc:
                logger.warning("Skipping invalid character pack '%s': %s", entry.name, exc)
                continue
            if manifest.character_id == character_id:
                return manifest
        return None

    def load_manifest(
        self,
        character_id: str,
        *,
        allow_fallback_to_default: bool = False,
    ) -> CharacterManifest | None:
        """Load one validated manifest across built-in or custom registries."""
        cleaned = str(character_id or "").strip()
        if cleaned:
            direct = self._load_direct_manifest(cleaned)
            if direct is not None:
                return direct
        if allow_fallback_to_default:
            default_manifest = self._load_direct_manifest(DEFAULT_CHARACTER_ID)
            if default_manifest is not None:
                logger.warning(
                    "Configured character '%s' is unavailable; falling back cleanly to '%s'.",
                    cleaned,
                    DEFAULT_CHARACTER_ID,
                )
                return default_manifest
        return None

    def get_summary(self, character_id: str) -> CharacterSummary | None:
        """Return lightweight CharacterSummary for ``character_id`` if present and valid."""
        manifest = self.load_manifest(character_id)
        return self._summary_for_manifest(manifest) if manifest is not None else None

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
        self.invalidate_cache()
        logger.info("Removed custom character pack '%s'.", cleaned)
