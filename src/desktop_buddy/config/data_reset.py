"""Scoped, confirmation-guarded data clearing and reset operations inside AppData."""

from __future__ import annotations

import copy
import json
import logging
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from desktop_buddy.config.backup import (
    _atomic_write_bytes,
    _restore_snapshot_rollback,
    _snapshot_existing_user_data,
)
from desktop_buddy.config.preferences import (
    section_default_updates,
    validate_settings_dict,
)
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.constants import CONFIG_FILENAME, DEFAULT_SETTINGS
from desktop_buddy.interaction.companion_memory import (
    COMPANION_MEMORY_FILENAME,
    CompanionMemoryStore,
)
from desktop_buddy.interaction.history import ConversationHistoryStore
from desktop_buddy.personality.node_bridge import RELATIONSHIP_STATE_FILENAME
from desktop_buddy.utilities.task_manager import TASKS_FILENAME
from desktop_buddy.utils.paths import get_app_data_dir

logger = logging.getLogger("desktop_buddy.config.reset")


class DataResetError(OSError):
    """Raised when a scoped reset/delete operation encounters a filesystem failure."""


@dataclass(frozen=True)
class ResetResult:
    """Outcome summary returned after a scoped clear or reset operation."""

    scope: str
    cleared_items: tuple[str, ...]
    warnings: tuple[str, ...] = ()
    rollback_performed: bool = False


def _verify_inside_root(candidate: Path, root: Path) -> Path:
    if candidate.is_symlink():
        raise DataResetError(f"Refused to follow symlink inside data directory: '{candidate.name}'.")
    resolved_root = root.resolve()
    resolved_target = candidate.resolve()
    if not resolved_target.is_relative_to(resolved_root):
        raise DataResetError("Refused operation resolving outside the application data directory.")
    return resolved_target


def clear_conversation_history_data(
    app_data_dir: Path | str | None = None,
    *,
    character_id: str | None = None,
) -> ResetResult:
    """Safely clear local conversation history globally or strictly for one character."""
    store = ConversationHistoryStore(app_data_dir=app_data_dir)
    _verify_inside_root(store.history_path.parent, get_app_data_dir(app_data_dir))
    store.clear(character_id=character_id)
    logger.info("Cleared local conversation history (scope=%s).", character_id or "all")
    return ResetResult(scope="history", cleared_items=("conversation_history",))


def clear_companion_memory_data(
    app_data_dir: Path | str | None = None,
    *,
    character_id: str | None = None,
) -> ResetResult:
    """Safely clear structured companion memory globally or strictly for one character."""
    store = CompanionMemoryStore(app_data_dir=app_data_dir)
    _verify_inside_root(store.memory_path.parent, get_app_data_dir(app_data_dir))
    store.clear(character_id=character_id)
    logger.info("Cleared durable companion memory (scope=%s).", character_id or "all")
    return ResetResult(scope="companion_memory", cleared_items=("companion_memory",))


def clear_tasks_data(app_data_dir: Path | str | None = None) -> ResetResult:
    """Safely clear daily tasks inside ``app_data_dir`` without logging task titles."""
    root = get_app_data_dir(app_data_dir).resolve()
    tasks_path = root / TASKS_FILENAME
    _verify_inside_root(tasks_path.parent, root)
    _atomic_write_bytes(tasks_path, b"[]\n")
    logger.info("Cleared local daily tasks store.")
    return ResetResult(scope="tasks", cleared_items=("tasks",))


def remove_all_custom_characters(app_data_dir: Path | str | None = None) -> ResetResult:
    """Remove only custom imported character packs strictly inside ``app_data_dir/characters``."""
    root = get_app_data_dir(app_data_dir).resolve()
    chars_dir = root / "characters"
    if not chars_dir.exists():
        return ResetResult(scope="custom_characters", cleared_items=())
    if chars_dir.is_symlink():
        raise DataResetError("Refused to follow characters directory symlink outside AppData.")

    cleared: list[str] = []
    warnings: list[str] = []
    for entry in sorted(chars_dir.iterdir()):
        if entry.is_symlink():
            warnings.append(f"Skipped symlinked entry '{entry.name}' for safety.")
            continue
        try:
            target = _verify_inside_root(entry, chars_dir)
            if target.is_dir():
                shutil.rmtree(target)
                cleared.append(entry.name)
            elif target.is_file():
                target.unlink()
                cleared.append(entry.name)
        except (OSError, DataResetError) as exc:
            warnings.append(f"Could not remove '{entry.name}' ({type(exc).__name__}).")
            logger.warning("Could not remove custom entry '%s' (%s).", entry.name, type(exc).__name__)

    return ResetResult(
        scope="custom_characters",
        cleared_items=tuple(cleared),
        warnings=tuple(warnings),
    )


def reset_settings_to_defaults(
    app_data_dir: Path | str | None = None,
    *,
    section_key: str | None = None,
    preserve_onboarding: bool = True,
) -> ResetResult:
    """Reset either one settings section or all preferences safely using atomic write."""
    root = get_app_data_dir(app_data_dir).resolve()
    manager = SettingsManager(app_data_dir=root)
    config_path = manager.config_path
    _verify_inside_root(config_path.parent, root)

    with tempfile.TemporaryDirectory(prefix=".db_reset_", dir=str(root.parent if root.parent.exists() else root)) as tmp_dir:
        snap = Path(tmp_dir) / "snap"
        _snapshot_existing_user_data(root, snap)
        try:
            if section_key is not None:
                defaults = section_default_updates(section_key)
                manager.update(defaults, validate=True)
                scope = f"settings:{section_key}"
                cleared = tuple(sorted(defaults.keys()))
            else:
                fresh: dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
                if preserve_onboarding:
                    existing = manager.load()
                    fresh["onboarding_completed"] = bool(existing.get("onboarding_completed", False))
                validated = validate_settings_dict(fresh, app_logger=logger)
                manager.save(validated, validate=True)
                scope = "settings"
                cleared = ("settings.json",)
            logger.info("Reset settings scope=%s.", scope)
            return ResetResult(scope=scope, cleared_items=cleared)
        except Exception as exc:
            rollback_errors = _restore_snapshot_rollback(root, snap)
            if rollback_errors:
                logger.error("Settings reset rollback hit locked path(s): %s", ", ".join(rollback_errors[:5]))
                raise DataResetError(
                    f"Failed to reset settings ({type(exc).__name__}) and rollback hit file locks "
                    f"({', '.join(rollback_errors[:3])})."
                ) from exc
            raise DataResetError(
                f"Failed to reset settings and previous configuration was preserved ({type(exc).__name__})."
            ) from exc


def reset_all_application_data(
    app_data_dir: Path | str | None = None,
    *,
    preserve_onboarding: bool = False,
) -> ResetResult:
    """Safely reset user settings, tasks, history, and custom characters inside ``app_data_dir``.

    Never deletes built-in assets, application code, external files, or open rotating logs.
    Maintains a temporary rollback snapshot in case a filesystem lock prevents full reset.
    """
    root = get_app_data_dir(app_data_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    cleared: list[str] = []

    stage_parent = root.parent if root.parent.exists() else root
    with tempfile.TemporaryDirectory(prefix=".db_full_reset_", dir=str(stage_parent)) as tmp_dir:
        snap_dir = Path(tmp_dir) / "rollback"
        _snapshot_existing_user_data(root, snap_dir)

        try:
            # 1. Remove custom characters strictly inside root/characters
            chars_dir = root / "characters"
            if chars_dir.exists():
                if chars_dir.is_symlink():
                    raise DataResetError("Refused symlinked characters folder.")
                shutil.rmtree(chars_dir)
                cleared.append("custom_characters")

            # 2. Remove tasks, conversation history, companion memory, and relationship state files
            for fname in (
                TASKS_FILENAME,
                ConversationHistoryStore(app_data_dir=root).history_path.name,
                COMPANION_MEMORY_FILENAME,
                RELATIONSHIP_STATE_FILENAME,
            ):
                fpath = root / fname
                if fpath.exists():
                    _verify_inside_root(fpath, root)
                    fpath.unlink()
                    cleared.append(fname)

            # 3. Clean stale settings backup/temp files strictly inside root
            for pattern in ("settings.json.corrupt", "settings.json.*.bak", ".settings-*.tmp"):
                for leftover in root.glob(pattern):
                    if not leftover.is_symlink() and leftover.is_file():
                        leftover.unlink(missing_ok=True)

            # 4. Write clean default settings atomically
            fresh = copy.deepcopy(DEFAULT_SETTINGS)
            fresh["onboarding_completed"] = bool(preserve_onboarding)
            fresh_bytes = (json.dumps(fresh, indent=2, sort_keys=True) + "\n").encode("utf-8")
            _atomic_write_bytes(root / CONFIG_FILENAME, fresh_bytes)
            cleared.append(CONFIG_FILENAME)
        except Exception as exc:
            logger.error("Full reset failed (%s); rolling back user data.", type(exc).__name__)
            rollback_errors = _restore_snapshot_rollback(root, snap_dir)
            if rollback_errors:
                logger.error("Full reset rollback hit locked path(s): %s", ", ".join(rollback_errors[:5]))
                raise DataResetError(
                    f"Full reset failed ({type(exc).__name__}) and rollback hit file locks "
                    f"({', '.join(rollback_errors[:3])})."
                ) from exc
            raise DataResetError(
                f"Full reset failed cleanly and your previous data was restored ({type(exc).__name__})."
            ) from exc

    logger.info("Completed full user data reset (preserve_onboarding=%s).", preserve_onboarding)
    return ResetResult(scope="all_data", cleared_items=tuple(cleared))
