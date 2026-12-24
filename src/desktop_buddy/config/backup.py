"""Secure local archive backup, integrity validation, preview, and rollback restore."""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import math
import os
import re
import shutil
import tempfile
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from desktop_buddy.characters.asset_loader import inspect_media_file
from desktop_buddy.characters.catalog import is_valid_character_id
from desktop_buddy.characters.manifest import load_character_manifest
from desktop_buddy.characters.registry import (
    CharacterRegistry,
    find_character_manifest_path,
)
from desktop_buddy.config.preferences import (
    migrate_settings_dict,
    validate_settings_dict,
)
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.constants import (
    APP_NAME,
    APP_VERSION,
    CONFIG_FILENAME,
    SETTINGS_SCHEMA_VERSION,
)
from desktop_buddy.interaction.companion_memory import (
    COMPANION_MEMORY_FILENAME,
    CompanionMemoryCompatibilityError,
    CompanionMemoryError,
    CompanionMemoryStore,
    validate_companion_memory_bytes,
)
from desktop_buddy.interaction.history import HISTORY_FILENAME, ConversationHistoryStore
from desktop_buddy.personality.node_bridge import RELATIONSHIP_STATE_FILENAME
from desktop_buddy.utilities.task_manager import TASKS_FILENAME, TaskManager
from desktop_buddy.utils.archive_security import (
    collect_validated_archive_entries,
    stream_archive_entry,
    validate_archive_file_bounds,
)
from desktop_buddy.utils.atomic_io import atomic_write_bytes
from desktop_buddy.utils.paths import get_app_data_dir, get_logs_dir

logger = logging.getLogger("desktop_buddy.config.backup")

BACKUP_FORMAT_VERSION: int = 2
BACKUP_MANIFEST_FILENAME: str = "backup_manifest.json"
_REL_ID_RE = re.compile(r"^[a-z0-9_-]{1,48}$")
_REL_TOPIC_RE = re.compile(r"^[a-z0-9_-]{2,24}$")
_VALID_REL_TIERS = frozenset({"stranger_new", "acquainted", "comfortable", "close_companion"})
_ALLOWED_REL_ENTRY_KEYS = frozenset(
    {
        "profileId",
        "characterId",
        "familiarity",
        "trust",
        "comfort",
        "affection",
        "sharedInteractions",
        "positiveMoments",
        "sharedTopics",
        "tier",
        "updatedAt",
        "sessionCount",
        "sessionStartAt",
        "sessionLastInteractionAt",
        "sessionTurns",
        "sessionMeaningfulTurns",
        "sessionStartFamiliarity",
    }
)
MAX_BACKUP_ARCHIVE_BYTES: int = 20 * 1024 * 1024  # 20 MiB
MAX_BACKUP_UNCOMPRESSED_BYTES: int = 40 * 1024 * 1024  # 40 MiB
MAX_BACKUP_SINGLE_FILE_BYTES: int = 4 * 1024 * 1024  # 4 MiB
MAX_BACKUP_FILES: int = 400
MAX_BACKUP_COMPRESSION_RATIO: float = 100.0

_EXCLUDED_FILENAMES = frozenset({"thumbs.db", ".ds_store", "desktop.ini"})
_EXCLUDED_SUFFIXES = frozenset({".tmp", ".corrupt", ".bak", ".exe", ".dll", ".bat", ".cmd", ".ps1", ".py"})
_ALLOWED_CHARACTER_SUFFIXES = frozenset({".json", ".png", ".gif"})


class BackupError(ValueError):
    """Base error for backup creation, inspection, and restoration failures."""


class BackupSecurityError(BackupError):
    """Raised when an archive violates path, symlink, integrity, or resource safety checks."""


class BackupCompatibilityError(BackupError):
    """Raised when a backup uses an unsupported or incompatible schema/archive version."""


@dataclass(frozen=True)
class DataCategoryOverview:
    """User-friendly summary of one local Desktop Buddy data category."""

    key: str
    title: str
    description: str
    exists: bool
    item_count: int
    size_bytes: int
    user_editable: bool


@dataclass(frozen=True)
class AppDataOverview:
    """Summary of Desktop Buddy's per-user local data directory."""

    app_data_dir: Path
    categories: tuple[DataCategoryOverview, ...]
    total_bytes: int


@dataclass(frozen=True)
class BackupPreview:
    """Validated summary displayed to the user before confirming restore."""

    archive_path: Path
    backup_format_version: int
    app_version: str
    settings_schema_version: int | None
    created_at_utc: str
    has_settings: bool
    task_count: int
    history_count: int
    custom_characters: tuple[tuple[str, str], ...]
    total_uncompressed_bytes: int
    has_relationship: bool = False
    relationship_profile_count: int = 0
    has_companion_memory: bool = False
    companion_memory_count: int = 0


@dataclass(frozen=True)
class RestoreResult:
    """Outcome reported after an atomic backup restore succeeds."""

    preview: BackupPreview
    restored_files_count: int
    migrated_from_version: int | None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _dir_size_and_files(directory: Path) -> tuple[int, int]:
    if not directory.is_dir():
        return 0, 0
    total_bytes = 0
    count = 0
    for item in directory.rglob("*"):
        if item.is_symlink() or not item.is_file():
            continue
        try:
            total_bytes += item.stat().st_size
            count += 1
        except OSError:
            continue
    return total_bytes, count


def _validate_relationship_entries_map(
    entries: Any,
    *,
    section_name: str,
    character_mode: bool = False,
) -> int:
    if not isinstance(entries, dict):
        raise BackupError(f"Backup relationship_state.json has invalid '{section_name}' map.")

    for key, entry in entries.items():
        if character_mode:
            if not isinstance(key, str) or not is_valid_character_id(key):
                raise BackupError("Backup relationship_state.json contains an invalid character key.")
        elif not isinstance(key, str) or not _REL_ID_RE.match(key):
            raise BackupError("Backup relationship_state.json contains an invalid profile key.")
        if not isinstance(entry, dict):
            raise BackupError(f"Backup relationship entry '{key}' must be an object.")
        unexpected = set(entry.keys()) - _ALLOWED_REL_ENTRY_KEYS
        if unexpected:
            raise BackupError(
                f"Backup relationship entry '{key}' contains disallowed fields ({', '.join(sorted(unexpected)[:3])})."
            )
        pid = entry.get("profileId")
        if pid is not None and (not isinstance(pid, str) or not _REL_ID_RE.match(pid.strip().lower())):
            raise BackupError(f"Backup relationship entry '{key}' has invalid profileId.")
        cid = entry.get("characterId")
        if character_mode:
            if cid is not None and (not isinstance(cid, str) or cid.strip().lower() != key):
                raise BackupError(f"Backup relationship entry '{key}' has mismatched characterId.")
        elif cid is not None and (not isinstance(cid, str) or not is_valid_character_id(cid.strip().lower())):
            raise BackupError(f"Backup relationship entry '{key}' has invalid characterId.")

        for score_key in ("familiarity", "trust", "comfort", "affection"):
            val = entry.get(score_key)
            if (
                isinstance(val, bool)
                or not isinstance(val, (int, float))
                or not math.isfinite(val)
                or val < 0.0
                or val > 1.0
            ):
                raise BackupError(f"Backup relationship entry '{key}' has invalid {score_key}.")

        for count_key in ("sharedInteractions", "positiveMoments"):
            val = entry.get(count_key)
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                raise BackupError(f"Backup relationship entry '{key}' has invalid {count_key}.")

        if int(entry["positiveMoments"]) > int(entry["sharedInteractions"]):
            raise BackupError(f"Backup relationship entry '{key}' has inconsistent interaction counters.")

        tier = entry.get("tier")
        if not isinstance(tier, str) or tier not in _VALID_REL_TIERS:
            raise BackupError(f"Backup relationship entry '{key}' has invalid tier.")

        topics = entry.get("sharedTopics")
        if not isinstance(topics, list) or len(topics) > 10:
            raise BackupError(f"Backup relationship entry '{key}' has invalid sharedTopics.")
        for topic in topics:
            if not isinstance(topic, str) or not _REL_TOPIC_RE.match(topic):
                raise BackupError(f"Backup relationship entry '{key}' has disallowed topic token.")

        updated_at = entry.get("updatedAt")
        if not isinstance(updated_at, str) or len(updated_at) > 64 or not updated_at.strip():
            raise BackupError(f"Backup relationship entry '{key}' has invalid updatedAt timestamp.")

        for opt_count in ("sessionCount", "sessionTurns", "sessionMeaningfulTurns"):
            if opt_count in entry:
                ov = entry[opt_count]
                if isinstance(ov, bool) or not isinstance(ov, int) or ov < 0:
                    raise BackupError(f"Backup relationship entry '{key}' has invalid {opt_count}.")

        if "sessionStartFamiliarity" in entry:
            sf = entry["sessionStartFamiliarity"]
            if isinstance(sf, bool) or not isinstance(sf, (int, float)) or not math.isfinite(sf) or sf < 0.0 or sf > 1.0:
                raise BackupError(f"Backup relationship entry '{key}' has invalid sessionStartFamiliarity.")

        for opt_ts in ("sessionStartAt", "sessionLastInteractionAt"):
            if opt_ts in entry:
                ts = entry[opt_ts]
                if not isinstance(ts, str) or len(ts) > 64 or not ts.strip():
                    raise BackupError(f"Backup relationship entry '{key}' has invalid {opt_ts}.")

    return len(entries)


def _validate_relationship_store_bytes(raw_bytes: bytes) -> int:
    """Validate relationship_state.json strictly before backup or restore. Returns active entity count."""
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError("Backup relationship_state.json is malformed.") from exc
    if not isinstance(parsed, dict):
        raise BackupError("Backup relationship_state.json must contain a JSON object.")

    schema_ver = parsed.get("schemaVersion")
    if isinstance(schema_ver, bool) or not isinstance(schema_ver, int) or schema_ver < 1 or schema_ver > 2:
        raise BackupError("Backup relationship_state.json has an unsupported schemaVersion.")

    profiles = parsed.get("profiles")
    if not isinstance(profiles, dict):
        raise BackupError("Backup relationship_state.json is missing a valid 'profiles' map.")
    profile_count = _validate_relationship_entries_map(profiles, section_name="profiles", character_mode=False)

    char_count = 0
    if "characters" in parsed:
        char_count = _validate_relationship_entries_map(
            parsed["characters"],
            section_name="characters",
            character_mode=True,
        )
    elif schema_ver >= 2 and profile_count == 0 and "legacyProfiles" not in parsed:
        raise BackupError("Backup relationship_state.json v2 is missing 'characters'.")

    if "legacyProfiles" in parsed:
        _validate_relationship_entries_map(
            parsed["legacyProfiles"],
            section_name="legacyProfiles",
            character_mode=False,
        )

    return char_count if char_count > 0 else profile_count


def _validate_companion_memory_bytes(raw_bytes: bytes) -> int:
    """Validate companion_memory.json strictly before backup or restore. Returns active item count."""
    try:
        _parsed, count = validate_companion_memory_bytes(raw_bytes)
        return count
    except CompanionMemoryCompatibilityError as exc:
        raise BackupCompatibilityError(str(exc)) from exc
    except CompanionMemoryError as exc:
        raise BackupError(str(exc)) from exc


def inspect_app_data_overview(app_data_dir: Path | str | None = None) -> AppDataOverview:
    """Inspect local Desktop Buddy data files cleanly without mutating anything."""
    root = get_app_data_dir(app_data_dir)
    settings_path = root / CONFIG_FILENAME
    tasks_path = root / TASKS_FILENAME
    history_path = root / HISTORY_FILENAME
    mem_path = root / COMPANION_MEMORY_FILENAME
    rel_path = root / RELATIONSHIP_STATE_FILENAME
    chars_dir = root / "characters"
    logs_dir = get_logs_dir(root)
    backups_dir = root / "backups"

    settings_size = settings_path.stat().st_size if settings_path.is_file() else 0
    tasks_size = tasks_path.stat().st_size if tasks_path.is_file() else 0
    task_count = len(TaskManager(app_data_dir=root).all_tasks()) if tasks_path.is_file() else 0
    history_size = history_path.stat().st_size if history_path.is_file() else 0
    history_count = (
        len(ConversationHistoryStore(app_data_dir=root).load()) if history_path.is_file() else 0
    )
    rel_size = rel_path.stat().st_size if rel_path.is_file() else 0
    rel_profile_count = 0
    if rel_path.is_file():
        try:
            rel_profile_count = _validate_relationship_store_bytes(rel_path.read_bytes())
        except (OSError, BackupError):
            rel_profile_count = 0

    mem_size = mem_path.stat().st_size if mem_path.is_file() else 0
    mem_item_count = 0
    if mem_path.is_file():
        try:
            mem_item_count = len(CompanionMemoryStore(app_data_dir=root).list_items())
        except OSError:
            mem_item_count = 0

    custom_dirs = (
        [d for d in chars_dir.iterdir() if d.is_dir() and not d.is_symlink()]
        if chars_dir.is_dir()
        else []
    )
    chars_bytes, _char_files = _dir_size_and_files(chars_dir)
    logs_bytes, logs_count = _dir_size_and_files(logs_dir)
    backups_bytes, backups_count = _dir_size_and_files(backups_dir)

    categories = (
        DataCategoryOverview(
            key="settings",
            title="Preferences & Profile",
            description="Your buddy choices, appearance, notifications, and privacy settings (settings.json).",
            exists=settings_path.is_file(),
            item_count=1 if settings_path.is_file() else 0,
            size_bytes=settings_size,
            user_editable=True,
        ),
        DataCategoryOverview(
            key="tasks",
            title="Daily Tasks",
            description="Local daily checklist items (tasks.json).",
            exists=tasks_path.is_file(),
            item_count=task_count,
            size_bytes=tasks_size,
            user_editable=True,
        ),
        DataCategoryOverview(
            key="history",
            title="Conversation History",
            description="Optional short companion memory window (conversation_history.json).",
            exists=history_path.is_file(),
            item_count=history_count,
            size_bytes=history_size,
            user_editable=False,
        ),
        DataCategoryOverview(
            key="companion_memory",
            title="Companion Memory",
            description="Structured non-transcript user facts, preferences, and style notes (companion_memory.json).",
            exists=mem_path.is_file(),
            item_count=mem_item_count,
            size_bytes=mem_size,
            user_editable=True,
        ),
        DataCategoryOverview(
            key="relationship",
            title="Companion Relationship State",
            description="Per-character familiarity, trust, comfort, and session counters (relationship_state.json).",
            exists=rel_path.is_file(),
            item_count=rel_profile_count,
            size_bytes=rel_size,
            user_editable=True,
        ),
        DataCategoryOverview(
            key="characters",
            title="Custom Characters",
            description="Imported custom companion packs installed per user.",
            exists=chars_dir.is_dir() and len(custom_dirs) > 0,
            item_count=len(custom_dirs),
            size_bytes=chars_bytes,
            user_editable=True,
        ),
        DataCategoryOverview(
            key="logs",
            title="Diagnostic Logs",
            description="Internal troubleshooting logs (excluded from personal backups).",
            exists=logs_dir.is_dir() and logs_count > 0,
            item_count=logs_count,
            size_bytes=logs_bytes,
            user_editable=False,
        ),
        DataCategoryOverview(
            key="backups",
            title="Backup Archives",
            description="Saved backup bundles if stored inside the Desktop Buddy folder.",
            exists=backups_dir.is_dir() and backups_count > 0,
            item_count=backups_count,
            size_bytes=backups_bytes,
            user_editable=True,
        ),
    )
    total = sum(cat.size_bytes for cat in categories)
    return AppDataOverview(app_data_dir=root, categories=categories, total_bytes=total)


def _is_safe_contained_file(candidate: Path, root: Path) -> bool:
    if candidate.is_symlink():
        return False
    try:
        resolved_candidate = candidate.resolve(strict=True)
        resolved_root = root.resolve(strict=True)
        return resolved_candidate.is_relative_to(resolved_root) and resolved_candidate.is_file()
    except OSError:
        return False


def _validate_character_pack_folder(pack_dir: Path, *, allow_custom_error: type[Exception]) -> tuple[str, str]:
    manifest_file = find_character_manifest_path(pack_dir)
    if manifest_file is None:
        raise allow_custom_error(f"Missing character manifest inside '{pack_dir.name}'.")
    manifest = load_character_manifest(
        manifest_file,
        verify_files_exist=True,
        require_mandatory_states=True,
        is_builtin=False,
    )
    if manifest.character_id != pack_dir.name:
        raise allow_custom_error(
            f"Character folder '{pack_dir.name}' mismatches manifest ID '{manifest.character_id}'."
        )

    referenced: set[Path] = {manifest_file.resolve()}
    for anim in manifest.animations.values():
        for frame_path in anim.frame_paths:
            resolved = frame_path.resolve()
            referenced.add(resolved)
            ok, reason, _meta = inspect_media_file(
                resolved,
                expected_width=manifest.canvas_width,
                expected_height=manifest.canvas_height,
            )
            if not ok:
                raise allow_custom_error(
                    f"Invalid character frame '{frame_path.name}' in '{manifest.character_id}': {reason}."
                )
    if manifest.preview_path is not None:
        resolved_prev = manifest.preview_path.resolve()
        referenced.add(resolved_prev)
        ok, reason, _meta = inspect_media_file(resolved_prev)
        if not ok:
            raise allow_custom_error(
                f"Invalid preview image in '{manifest.character_id}': {reason}."
            )

    for label, extra_path in manifest.iter_extra_image_paths():
        resolved_extra = extra_path.resolve()
        referenced.add(resolved_extra)
        ok, reason, _meta = inspect_media_file(resolved_extra, min_dim=8, max_dim=512)
        if not ok:
            raise allow_custom_error(
                f"Invalid {label} image '{resolved_extra.name}' in '{manifest.character_id}': {reason}."
            )

    actual = {p.resolve() for p in pack_dir.rglob("*") if p.is_file() and not p.is_symlink()}
    extra = actual - referenced
    if extra:
        sample = sorted(str(p.relative_to(pack_dir)) for p in extra)[0]
        raise allow_custom_error(
            f"Unexpected file '{sample}' inside custom character pack '{manifest.character_id}'."
        )
    return manifest.character_id, manifest.display_name


def create_backup_archive(
    destination_path: Path | str,
    *,
    app_data_dir: Path | str | None = None,
    include_history: bool = True,
    process_events_fn: Callable[[], None] | None = None,
) -> Path:
    """Create a validated, self-describing local backup ZIP of user data atomically."""
    root = get_app_data_dir(app_data_dir).resolve()
    dest = Path(destination_path)
    if dest.exists() and dest.is_dir():
        raise BackupError("Selected backup destination is a directory, not a file.")
    dest.parent.mkdir(parents=True, exist_ok=True)

    staged_files: list[tuple[Path, str]] = []
    included_sections: list[str] = []
    custom_character_ids: list[str] = []

    # 1. Settings
    settings_path = root / CONFIG_FILENAME
    if settings_path.exists() and _is_safe_contained_file(settings_path, root):
        try:
            parsed_settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError(f"Settings file is unreadable and cannot be backed up ({type(exc).__name__}).") from exc
        if not isinstance(parsed_settings, dict):
            raise BackupError("Settings file must contain a JSON object to be backed up.")
        staged_files.append((settings_path, f"data/{CONFIG_FILENAME}"))
        included_sections.append("settings")

    # 2. Daily tasks
    tasks_path = root / TASKS_FILENAME
    if tasks_path.exists() and _is_safe_contained_file(tasks_path, root):
        try:
            parsed_tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError(f"Tasks file is unreadable ({type(exc).__name__}).") from exc
        if not isinstance(parsed_tasks, list):
            raise BackupError("Tasks file must contain a JSON array.")
        staged_files.append((tasks_path, f"data/{TASKS_FILENAME}"))
        included_sections.append("tasks")

    # 3. Conversation history (optional / respects privacy preference)
    history_path = root / HISTORY_FILENAME
    if include_history and history_path.exists() and _is_safe_contained_file(history_path, root):
        try:
            parsed_history = json.loads(history_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError(f"Conversation history file is unreadable ({type(exc).__name__}).") from exc
        if not isinstance(parsed_history, list):
            raise BackupError("Conversation history file must contain a JSON array.")
        staged_files.append((history_path, f"data/{HISTORY_FILENAME}"))
        included_sections.append("history")

    # 3b. Companion relationship state (strictly non-PII numeric/session state)
    rel_path = root / RELATIONSHIP_STATE_FILENAME
    if rel_path.exists() and _is_safe_contained_file(rel_path, root):
        try:
            rel_bytes = rel_path.read_bytes()
        except OSError as exc:
            raise BackupError(
                f"Relationship state file is unreadable ({type(exc).__name__})."
            ) from exc
        _validate_relationship_store_bytes(rel_bytes)
        staged_files.append((rel_path, f"data/{RELATIONSHIP_STATE_FILENAME}"))
        included_sections.append("relationship")

    # 3c. Companion durable memory (structured facts/preferences, zero raw transcripts)
    mem_path = root / COMPANION_MEMORY_FILENAME
    if mem_path.exists() and _is_safe_contained_file(mem_path, root):
        try:
            mem_bytes = mem_path.read_bytes()
        except OSError as exc:
            raise BackupError(
                f"Companion memory file is unreadable ({type(exc).__name__})."
            ) from exc
        _validate_companion_memory_bytes(mem_bytes)
        staged_files.append((mem_path, f"data/{COMPANION_MEMORY_FILENAME}"))
        included_sections.append("companion_memory")

    # 4. Validated custom character packs
    chars_dir = root / "characters"
    if chars_dir.is_dir() and not chars_dir.is_symlink():
        for entry in sorted(chars_dir.iterdir()):
            if entry.is_symlink() or not entry.is_dir():
                continue
            try:
                resolved_entry = entry.resolve(strict=True)
            except OSError:
                continue
            if not resolved_entry.is_relative_to(root):
                continue
            try:
                char_id, _ = _validate_character_pack_folder(
                    resolved_entry,
                    allow_custom_error=BackupError,
                )
            except Exception as exc:
                raise BackupError(
                    f"Custom character '{entry.name}' failed validation before backup: {exc}"
                ) from exc
            custom_character_ids.append(char_id)
            for item in sorted(resolved_entry.rglob("*")):
                if item.is_symlink() or not item.is_file():
                    continue
                fname_lower = item.name.lower()
                if fname_lower in _EXCLUDED_FILENAMES or item.suffix.lower() in _EXCLUDED_SUFFIXES:
                    continue
                if item.suffix.lower() not in _ALLOWED_CHARACTER_SUFFIXES:
                    continue
                if not _is_safe_contained_file(item, resolved_entry):
                    continue
                rel_pack = item.relative_to(chars_dir).as_posix()
                staged_files.append((item, f"data/characters/{rel_pack}"))
        if custom_character_ids:
            included_sections.append("characters")

    if len(staged_files) + 1 > MAX_BACKUP_FILES:
        raise BackupError(f"Too many files to package safely into one backup ({len(staged_files)}).")

    manifest_files: dict[str, dict[str, Any]] = {}
    total_bytes = 0
    for idx, (src_path, rel_zip) in enumerate(staged_files):
        if process_events_fn is not None and idx % 20 == 0:
            process_events_fn()
        size = src_path.stat().st_size
        if size > MAX_BACKUP_SINGLE_FILE_BYTES:
            raise BackupError(f"File '{src_path.name}' exceeds single-file backup limit.")
        total_bytes += size
        if total_bytes > MAX_BACKUP_UNCOMPRESSED_BYTES:
            raise BackupError("Total data size exceeds maximum supported backup size.")
        manifest_files[rel_zip] = {
            "sha256": _sha256_file(src_path),
            "size": size,
        }

    settings_ver = SETTINGS_SCHEMA_VERSION
    if (root / CONFIG_FILENAME).is_file():
        loaded_s = SettingsManager(app_data_dir=root).load()
        settings_ver = int(loaded_s.get("schema_version", SETTINGS_SCHEMA_VERSION))

    manifest_payload = {
        "backup_format_version": BACKUP_FORMAT_VERSION,
        "app_name": APP_NAME,
        "app_version": APP_VERSION,
        "settings_schema_version": settings_ver,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "included_sections": included_sections,
        "custom_character_ids": custom_character_ids,
        "files": manifest_files,
    }
    manifest_bytes = (json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n").encode("utf-8")

    fd, tmp_name = tempfile.mkstemp(prefix=".db_backup_", suffix=".zip.tmp", dir=str(dest.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(BACKUP_MANIFEST_FILENAME, manifest_bytes)
            for idx, (src_path, rel_zip) in enumerate(staged_files):
                if process_events_fn is not None and idx % 15 == 0:
                    process_events_fn()
                zf.write(src_path, arcname=rel_zip)
        os.replace(tmp_path, dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    logger.info(
        "Created backup archive (%d files, sections=%s).",
        len(staged_files),
        ",".join(included_sections) or "empty",
    )
    return dest


def _extract_and_validate_backup(
    archive_path: Path | str,
    staging_root: Path,
    *,
    builtin_dir: Path | str | None = None,
) -> tuple[
    BackupPreview,
    dict[str, Any] | None,
    bytes | None,
    bytes | None,
    bytes | None,
    bytes | None,
    Path | None,
]:
    """Validate archive structure, security, checksums, schemas, and custom packs inside ``staging_root``."""
    src_path, _archive_size = validate_archive_file_bounds(
        archive_path,
        max_archive_bytes=MAX_BACKUP_ARCHIVE_BYTES,
        missing_message="Selected backup file does not exist.",
        empty_message="Backup archive is empty.",
        error_cls=BackupError,
    )

    try:
        with zipfile.ZipFile(src_path, "r") as zf:
            file_entries = collect_validated_archive_entries(
                zf,
                max_files=MAX_BACKUP_FILES,
                max_uncompressed_bytes=MAX_BACKUP_UNCOMPRESSED_BYTES,
                max_single_file_bytes=MAX_BACKUP_SINGLE_FILE_BYTES,
                max_compression_ratio=MAX_BACKUP_COMPRESSION_RATIO,
                empty_error="Backup archive contains no files.",
                error_cls=BackupSecurityError,
            )

            data_stage = (staging_root / "extracted").resolve()
            data_stage.mkdir(parents=True, exist_ok=True)
            total_written = 0

            for info, parts in file_entries:
                rel_posix = "/".join(parts)
                is_manifest = rel_posix == BACKUP_MANIFEST_FILENAME
                if not is_manifest:
                    if len(parts) < 2 or parts[0] != "data":
                        raise BackupSecurityError(
                            f"Backup contains unexpected top-level path: '{rel_posix}'."
                        )
                    allowed_root_files = {
                        CONFIG_FILENAME,
                        TASKS_FILENAME,
                        HISTORY_FILENAME,
                        RELATIONSHIP_STATE_FILENAME,
                        COMPANION_MEMORY_FILENAME,
                    }
                    if len(parts) == 2:
                        if parts[1] not in allowed_root_files:
                            raise BackupSecurityError(f"Unsupported backup file: '{rel_posix}'.")
                    elif parts[1] == "characters":
                        if len(parts) < 4 or Path(rel_posix).suffix.lower() not in _ALLOWED_CHARACTER_SUFFIXES:
                            raise BackupSecurityError(
                                f"Unsupported character entry inside backup: '{rel_posix}'."
                            )
                    else:
                        raise BackupSecurityError(f"Unsupported path in backup: '{rel_posix}'.")

                total_written = stream_archive_entry(
                    zf,
                    info,
                    data_stage / Path(*parts),
                    staging_root=data_stage,
                    max_single_file_bytes=MAX_BACKUP_SINGLE_FILE_BYTES,
                    max_uncompressed_bytes=MAX_BACKUP_UNCOMPRESSED_BYTES,
                    total_written=total_written,
                    error_cls=BackupSecurityError,
                )
    except zipfile.BadZipFile as exc:
        raise BackupError("Selected file is not a valid ZIP backup archive.") from exc
    except BackupError:
        raise
    except OSError as exc:
        raise BackupError(f"Failed reading backup archive ({type(exc).__name__}).") from exc

    manifest_path = data_stage / BACKUP_MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise BackupCompatibilityError(
            "Selected ZIP does not contain a valid backup_manifest.json file."
        )

    try:
        manifest_raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError("Backup manifest JSON is unreadable or malformed.") from exc

    if not isinstance(manifest_raw, dict):
        raise BackupError("Backup manifest must be a JSON object.")

    fmt_ver = manifest_raw.get("backup_format_version")
    if isinstance(fmt_ver, bool) or not isinstance(fmt_ver, int) or fmt_ver < 1:
        raise BackupCompatibilityError("Backup manifest has an invalid format version.")
    if fmt_ver > BACKUP_FORMAT_VERSION:
        raise BackupCompatibilityError(
            f"Backup format v{fmt_ver} is newer than this version of Desktop Buddy supports (v{BACKUP_FORMAT_VERSION})."
        )

    files_table = manifest_raw.get("files")
    if not isinstance(files_table, dict):
        raise BackupError("Backup manifest is missing file checksum metadata.")

    data_root = data_stage / "data"
    actual_data_files: dict[str, Path] = {}
    if data_root.is_dir():
        for file_path in data_root.rglob("*"):
            if file_path.is_file():
                rel_key = f"data/{file_path.relative_to(data_root).as_posix()}"
                actual_data_files[rel_key] = file_path

    if set(actual_data_files.keys()) != set(files_table.keys()):
        raise BackupSecurityError(
            "Backup contents do not match the manifest file list."
        )

    for rel_key, meta in files_table.items():
        if not isinstance(meta, dict):
            raise BackupError(f"Invalid manifest entry for '{rel_key}'.")
        expected_hash = meta.get("sha256")
        expected_size = meta.get("size")
        target = actual_data_files[rel_key]
        if target.stat().st_size != expected_size or _sha256_file(target) != expected_hash:
            raise BackupSecurityError(
                f"Backup integrity checksum mismatch for '{rel_key}'."
            )

    # Validate staged settings, tasks, history, and custom character packs.
    validated_settings: dict[str, Any] | None = None
    has_settings = False
    settings_schema_ver: int | None = None
    settings_file = data_root / CONFIG_FILENAME
    if settings_file.is_file():
        try:
            raw_settings = json.loads(settings_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError("Backup settings.json is malformed.") from exc
        if not isinstance(raw_settings, dict):
            raise BackupError("Backup settings.json must contain a JSON object.")
        raw_sv = raw_settings.get("schema_version")
        if isinstance(raw_sv, int) and not isinstance(raw_sv, bool) and raw_sv > SETTINGS_SCHEMA_VERSION:
            raise BackupCompatibilityError(
                f"Backup settings schema v{raw_sv} is newer than this app supports (v{SETTINGS_SCHEMA_VERSION})."
            )
        migrated, _migrated_from, _future = migrate_settings_dict(raw_settings, app_logger=logger)
        validated_settings = validate_settings_dict(migrated, app_logger=logger)
        settings_schema_ver = int(raw_sv) if isinstance(raw_sv, int) and not isinstance(raw_sv, bool) else 0
        has_settings = True

    tasks_bytes: bytes | None = None
    task_count = 0
    tasks_file = data_root / TASKS_FILENAME
    if tasks_file.is_file():
        try:
            raw_tasks = json.loads(tasks_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError("Backup tasks.json is malformed.") from exc
        if not isinstance(raw_tasks, list):
            raise BackupError("Backup tasks.json must contain a JSON list.")
        probe_tm = TaskManager(app_data_dir=data_root)
        task_count = len(probe_tm.all_tasks())
        if probe_tm.last_load_recovered or task_count != len(raw_tasks):
            raise BackupError("Backup tasks.json contains invalid, corrupted, or duplicate task records.")
        tasks_bytes = tasks_file.read_bytes()

    history_bytes: bytes | None = None
    history_count = 0
    history_file = data_root / HISTORY_FILENAME
    if history_file.is_file():
        try:
            raw_hist = json.loads(history_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BackupError("Backup conversation_history.json is malformed.") from exc
        if not isinstance(raw_hist, list):
            raise BackupError("Backup conversation_history.json must contain a JSON list.")
        probe_hist = ConversationHistoryStore(
            app_data_dir=data_root,
            max_records=max(30, len(raw_hist) + 1),
            retention_days=365000,
        )
        loaded_hist = probe_hist.load()
        if probe_hist.last_load_recovered or len(loaded_hist) != len(raw_hist):
            raise BackupError("Backup conversation_history.json contains invalid or corrupted history records.")
        history_count = len(loaded_hist)
        history_bytes = history_file.read_bytes()

    relationship_bytes: bytes | None = None
    relationship_profile_count = 0
    relationship_file = data_root / RELATIONSHIP_STATE_FILENAME
    if relationship_file.is_file():
        try:
            rel_raw_bytes = relationship_file.read_bytes()
        except OSError as exc:
            raise BackupError("Backup relationship_state.json could not be read.") from exc
        relationship_profile_count = _validate_relationship_store_bytes(rel_raw_bytes)
        relationship_bytes = rel_raw_bytes

    companion_memory_bytes: bytes | None = None
    companion_memory_count = 0
    companion_memory_file = data_root / COMPANION_MEMORY_FILENAME
    if companion_memory_file.is_file():
        try:
            mem_raw_bytes = companion_memory_file.read_bytes()
        except OSError as exc:
            raise BackupError("Backup companion_memory.json could not be read.") from exc
        companion_memory_count = _validate_companion_memory_bytes(mem_raw_bytes)
        companion_memory_bytes = mem_raw_bytes

    chars_stage = data_root / "characters"
    builtin_registry = CharacterRegistry(builtin_dir=builtin_dir, custom_dir=staging_root / "_empty")
    builtin_ids = set(builtin_registry.discover_manifests().keys())
    custom_chars: list[tuple[str, str]] = []
    if chars_stage.is_dir():
        for entry in sorted(chars_stage.iterdir()):
            if not entry.is_dir():
                raise BackupSecurityError("Unexpected file directly inside backup characters directory.")
            try:
                cid, display_name = _validate_character_pack_folder(
                    entry,
                    allow_custom_error=BackupSecurityError,
                )
            except Exception as exc:
                raise BackupSecurityError(f"Invalid custom character in backup: {exc}") from exc
            if cid in builtin_ids:
                raise BackupSecurityError(
                    f"Backup custom character '{cid}' conflicts with a built-in companion ID."
                )
            custom_chars.append((cid, display_name))

    preview = BackupPreview(
        archive_path=src_path,
        backup_format_version=fmt_ver,
        app_version=str(manifest_raw.get("app_version", "unknown")),
        settings_schema_version=settings_schema_ver,
        created_at_utc=str(manifest_raw.get("created_at_utc", "")),
        has_settings=has_settings,
        task_count=task_count,
        history_count=history_count,
        custom_characters=tuple(custom_chars),
        total_uncompressed_bytes=total_written,
        has_relationship=relationship_bytes is not None,
        relationship_profile_count=relationship_profile_count,
        has_companion_memory=companion_memory_bytes is not None,
        companion_memory_count=companion_memory_count,
    )
    return (
        preview,
        validated_settings,
        tasks_bytes,
        history_bytes,
        relationship_bytes,
        companion_memory_bytes,
        (chars_stage if chars_stage.is_dir() else None),
    )


def inspect_backup_archive(
    archive_path: Path | str,
    *,
    builtin_dir: Path | str | None = None,
) -> BackupPreview:
    """Validate and preview an archive safely without altering any user data."""
    with tempfile.TemporaryDirectory(prefix=".db_inspect_") as tmp_dir:
        preview, *_ = _extract_and_validate_backup(
            archive_path,
            Path(tmp_dir),
            builtin_dir=builtin_dir,
        )
        return preview


def _snapshot_existing_user_data(app_data_dir: Path, snapshot_dir: Path) -> None:
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    for filename in (
        CONFIG_FILENAME,
        TASKS_FILENAME,
        HISTORY_FILENAME,
        COMPANION_MEMORY_FILENAME,
        RELATIONSHIP_STATE_FILENAME,
    ):
        src = app_data_dir / filename
        if src.is_file() and not src.is_symlink():
            shutil.copy2(src, snapshot_dir / filename)
    chars_dir = app_data_dir / "characters"
    if chars_dir.is_dir() and not chars_dir.is_symlink():
        shutil.copytree(chars_dir, snapshot_dir / "characters", symlinks=False)


def _is_transient_lock_error(exc: OSError) -> bool:
    return (
        isinstance(exc, PermissionError)
        or exc.errno in {errno.EACCES, errno.EPERM, errno.EBUSY}
        or getattr(exc, "winerror", None) in {5, 32, 33}
    )


def _retry_fs_op(op: Callable[..., Any], *args: Any, attempts: int = 3, delay_s: float = 0.02) -> Any:
    last_exc: OSError | None = None
    for idx in range(max(1, attempts)):
        try:
            return op(*args)
        except OSError as exc:
            last_exc = exc
            if idx + 1 >= max(1, attempts) or not _is_transient_lock_error(exc):
                raise
            time.sleep(delay_s)
    if last_exc is not None:
        raise last_exc
    return None


def _remove_tree_resilient(target_dir: Path, *, rel_prefix: str, errors: list[str]) -> None:
    if target_dir.is_symlink():
        try:
            _retry_fs_op(target_dir.unlink)
        except OSError as exc:
            errors.append(f"{rel_prefix} ({type(exc).__name__})")
        return
    if not target_dir.exists():
        return

    try:
        children = sorted(target_dir.iterdir())
    except OSError as exc:
        errors.append(f"{rel_prefix} ({type(exc).__name__})")
        return

    for child in children:
        child_rel = f"{rel_prefix}/{child.name}"
        if child.is_symlink() or child.is_file():
            try:
                _retry_fs_op(child.unlink)
            except OSError as exc:
                errors.append(f"{child_rel} ({type(exc).__name__})")
        elif child.is_dir():
            _remove_tree_resilient(child, rel_prefix=child_rel, errors=errors)

    try:
        _retry_fs_op(target_dir.rmdir)
    except OSError as exc:
        # Leave an empty locked directory only if no child files remain; otherwise surface lock error.
        try:
            has_children = any(target_dir.iterdir())
        except OSError:
            has_children = True
        if has_children:
            errors.append(f"{rel_prefix} ({type(exc).__name__})")


def _reconcile_characters_from_snapshot(
    chars_dir: Path,
    snap_chars: Path,
    *,
    errors: list[str],
) -> None:
    if not snap_chars.is_dir():
        _remove_tree_resilient(chars_dir, rel_prefix="characters", errors=errors)
        return

    if chars_dir.is_symlink():
        try:
            _retry_fs_op(chars_dir.unlink)
        except OSError as exc:
            errors.append(f"characters ({type(exc).__name__})")
            return
    elif chars_dir.is_file():
        try:
            _retry_fs_op(chars_dir.unlink)
        except OSError as exc:
            errors.append(f"characters ({type(exc).__name__})")
            return

    try:
        chars_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        errors.append(f"characters ({type(exc).__name__})")
        return

    expected_dirs: set[Path] = set()
    expected_files: dict[Path, Path] = {}
    for entry in sorted(snap_chars.rglob("*")):
        if entry.is_symlink():
            continue
        rel = entry.relative_to(snap_chars)
        if entry.is_dir():
            expected_dirs.add(rel)
            for parent in rel.parents:
                if parent != Path("."):
                    expected_dirs.add(parent)
        elif entry.is_file():
            expected_files[rel] = entry
            for parent in rel.parents:
                if parent != Path("."):
                    expected_dirs.add(parent)

    # First clean extraneous/stale files and directories created prior to mid-operation failure.
    try:
        existing_entries = sorted(chars_dir.rglob("*"), key=lambda p: len(p.parts), reverse=True)
    except OSError as exc:
        errors.append(f"characters ({type(exc).__name__})")
        existing_entries = []

    for existing in existing_entries:
        rel = existing.relative_to(chars_dir)
        rel_str = f"characters/{rel.as_posix()}"
        if existing.is_symlink():
            try:
                _retry_fs_op(existing.unlink)
            except OSError as exc:
                errors.append(f"{rel_str} ({type(exc).__name__})")
        elif existing.is_file():
            if rel not in expected_files:
                try:
                    _retry_fs_op(existing.unlink)
                except OSError as exc:
                    errors.append(f"{rel_str} ({type(exc).__name__})")
        elif existing.is_dir():
            if rel in expected_files:
                _remove_tree_resilient(existing, rel_prefix=rel_str, errors=errors)
            elif rel not in expected_dirs:
                try:
                    _retry_fs_op(existing.rmdir)
                except OSError as exc:
                    errors.append(f"{rel_str} ({type(exc).__name__})")

    # Restore directories and overwrite snapshot files atomically without relying on copytree alone.
    for rel_dir in sorted(expected_dirs):
        try:
            (chars_dir / rel_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            errors.append(f"characters/{rel_dir.as_posix()} ({type(exc).__name__})")

    for rel_file, snap_file in sorted(expected_files.items()):
        dest_file = chars_dir / rel_file
        try:
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            _retry_fs_op(_atomic_write_bytes, dest_file, snap_file.read_bytes())
        except OSError as exc:
            errors.append(f"characters/{rel_file.as_posix()} ({type(exc).__name__})")


def _restore_snapshot_rollback(app_data_dir: Path, snapshot_dir: Path) -> list[str]:
    """Reconcile settings, tasks, history, and custom characters back to ``snapshot_dir``.

    Returns a list of locked/failed relative paths instead of crashing with ``FileExistsError``
    or aborting recovery of remaining items.
    """
    rollback_errors: list[str] = []
    for filename in (
        CONFIG_FILENAME,
        TASKS_FILENAME,
        HISTORY_FILENAME,
        COMPANION_MEMORY_FILENAME,
        RELATIONSHIP_STATE_FILENAME,
    ):
        target = app_data_dir / filename
        snap = snapshot_dir / filename
        try:
            if snap.is_file():
                _retry_fs_op(_atomic_write_bytes, target, snap.read_bytes())
            elif target.exists() and not target.is_symlink():
                _retry_fs_op(target.unlink)
        except OSError as exc:
            rollback_errors.append(f"{filename} ({type(exc).__name__})")

    chars_dir = app_data_dir / "characters"
    snap_chars = snapshot_dir / "characters"
    _reconcile_characters_from_snapshot(chars_dir, snap_chars, errors=rollback_errors)
    return rollback_errors


def _atomic_write_bytes(dest: Path, payload: bytes) -> None:
    atomic_write_bytes(dest, payload)


def restore_backup_archive(
    archive_path: Path | str,
    *,
    app_data_dir: Path | str | None = None,
    builtin_dir: Path | str | None = None,
) -> RestoreResult:
    """Validate backup strictly, preserve rollback snapshot, and restore atomically."""
    target_dir = get_app_data_dir(app_data_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=".db_restore_", dir=str(target_dir.parent)) as tmp_dir:
        tmp_root = Path(tmp_dir)
        preview, validated_settings, tasks_bytes, history_bytes, relationship_bytes, companion_memory_bytes, staged_chars = (
            _extract_and_validate_backup(
                archive_path,
                tmp_root,
                builtin_dir=builtin_dir,
            )
        )

        rollback_dir = tmp_root / "rollback_snapshot"
        _snapshot_existing_user_data(target_dir, rollback_dir)
        restored_count = 0

        try:
            if validated_settings is not None:
                settings_payload = (json.dumps(validated_settings, indent=2, sort_keys=True) + "\n").encode("utf-8")
                _atomic_write_bytes(target_dir / CONFIG_FILENAME, settings_payload)
                restored_count += 1

            tasks_target = target_dir / TASKS_FILENAME
            if tasks_bytes is not None:
                _atomic_write_bytes(tasks_target, tasks_bytes)
                restored_count += 1
            elif tasks_target.exists():
                tasks_target.unlink(missing_ok=True)

            history_target = target_dir / HISTORY_FILENAME
            if history_bytes is not None:
                _atomic_write_bytes(history_target, history_bytes)
                restored_count += 1
            elif history_target.exists():
                history_target.unlink(missing_ok=True)

            rel_target = target_dir / RELATIONSHIP_STATE_FILENAME
            if relationship_bytes is not None:
                _atomic_write_bytes(rel_target, relationship_bytes)
                restored_count += 1
            elif rel_target.exists():
                rel_target.unlink(missing_ok=True)

            mem_target = target_dir / COMPANION_MEMORY_FILENAME
            if companion_memory_bytes is not None:
                _atomic_write_bytes(mem_target, companion_memory_bytes)
                restored_count += 1
            elif mem_target.exists():
                mem_target.unlink(missing_ok=True)

            chars_target = target_dir / "characters"
            if chars_target.is_symlink():
                raise BackupSecurityError("Refused symlinked characters directory in target AppData.")
            if chars_target.is_dir():
                for existing_pack in sorted(chars_target.iterdir()):
                    if existing_pack.is_symlink():
                        raise BackupSecurityError(
                            f"Refused symlinked entry '{existing_pack.name}' inside characters folder."
                        )
                    if existing_pack.is_dir():
                        _retry_fs_op(shutil.rmtree, existing_pack)
                    else:
                        _retry_fs_op(existing_pack.unlink)
                if staged_chars is None or not staged_chars.is_dir():
                    try:
                        _retry_fs_op(chars_target.rmdir)
                    except OSError:
                        pass
            if staged_chars is not None and staged_chars.is_dir():
                chars_target.mkdir(parents=True, exist_ok=True)
                for pack_dir in sorted(staged_chars.iterdir()):
                    if pack_dir.is_dir():
                        dest_pack = chars_target / pack_dir.name
                        shutil.copytree(pack_dir, dest_pack, symlinks=False)
                        restored_count += sum(1 for p in dest_pack.rglob("*") if p.is_file())
        except Exception as exc:
            logger.error("Backup restore failed mid-swap (%s); rolling back previous data.", type(exc).__name__)
            rollback_errors = _restore_snapshot_rollback(target_dir, rollback_dir)
            if rollback_errors:
                logger.error(
                    "Backup rollback encountered locked/failed path(s): %s",
                    ", ".join(rollback_errors[:5]),
                )
                raise BackupError(
                    f"Restore could not complete ({type(exc).__name__}) and rollback hit file locks "
                    f"({', '.join(rollback_errors[:3])})."
                ) from exc
            raise BackupError(
                f"Restore could not complete cleanly and your previous data was restored ({type(exc).__name__})."
            ) from exc

    migrated_from = (
        preview.settings_schema_version
        if preview.settings_schema_version is not None
        and preview.settings_schema_version < SETTINGS_SCHEMA_VERSION
        else None
    )
    logger.info(
        "Restored backup archive (%d restored artifacts, custom_chars=%d).",
        restored_count,
        len(preview.custom_characters),
    )
    return RestoreResult(
        preview=preview,
        restored_files_count=restored_count,
        migrated_from_version=migrated_from,
    )
