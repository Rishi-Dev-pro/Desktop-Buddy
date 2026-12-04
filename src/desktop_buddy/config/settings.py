"""JSON-backed user configuration manager for Desktop Buddy."""

from __future__ import annotations

import copy
import json
import logging
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from desktop_buddy.config.preferences import migrate_settings_dict, validate_settings_dict
from desktop_buddy.core.constants import DEFAULT_SETTINGS, SETTINGS_SCHEMA_VERSION
from desktop_buddy.utils.paths import get_config_file_path

logger = logging.getLogger("desktop_buddy.config")


class SettingsManager:
    """Loads, validates, migrates, and atomically updates JSON user configuration."""

    def __init__(
        self,
        config_path: Path | str | None = None,
        *,
        app_data_dir: Path | str | None = None,
    ) -> None:
        if config_path is not None:
            self.config_path = Path(config_path)
        else:
            self.config_path = get_config_file_path(app_data_dir)
        self.last_load_recovered: bool = False
        self.last_migrated_from: int | None = None
        self.unsupported_future_version: int | None = None

    def load(self) -> dict[str, Any]:
        """Load settings from disk, creating defaults if missing and migrating cleanly.

        If the existing file contains valid JSON, it is not rewritten unnecessarily.
        Older schema versions migrate safely in memory (and persist atomically on next
        write or ``migrate_on_disk()``). Malformed JSON/non-dict files set
        ``last_load_recovered = True`` without clobbering the unreadable file.
        """
        self.last_load_recovered = False
        self.last_migrated_from = None
        self.unsupported_future_version = None
        defaults = copy.deepcopy(DEFAULT_SETTINGS)

        if not self.config_path.exists():
            self._write_atomic(defaults)
            return defaults

        try:
            raw_text = self.config_path.read_text(encoding="utf-8")
            parsed = json.loads(raw_text)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning(
                "Malformed or unreadable settings file at %s (%s); using defaults.",
                self.config_path,
                type(exc).__name__,
            )
            self.last_load_recovered = True
            return defaults

        if not isinstance(parsed, dict):
            logger.warning(
                "Invalid settings structure at %s (expected JSON object); using defaults.",
                self.config_path,
            )
            self.last_load_recovered = True
            return defaults

        migrated, migrated_from, future_ver = migrate_settings_dict(parsed, app_logger=logger)
        self.last_migrated_from = migrated_from
        self.unsupported_future_version = future_ver
        return validate_settings_dict(migrated, app_logger=logger)

    def migrate_on_disk(self) -> bool:
        """Persist a backup and upgrade legacy on-disk configuration when needed."""
        loaded = self.load()
        if self.last_migrated_from is None:
            return False
        self._backup_before_upgrade(f"v{self.last_migrated_from}")
        self._write_atomic(loaded)
        self.last_migrated_from = None
        return True

    def save(self, settings: Mapping[str, Any], *, validate: bool = False) -> dict[str, Any]:
        """Persist the provided settings dictionary atomically."""
        data = copy.deepcopy(DEFAULT_SETTINGS)
        data.update(dict(settings))
        if validate:
            data = validate_settings_dict(data, app_logger=logger)
        else:
            data["schema_version"] = data.get("schema_version", SETTINGS_SCHEMA_VERSION)
        self._backup_if_needed()
        self._write_atomic(data)
        self.last_load_recovered = False
        self.last_migrated_from = None
        self.unsupported_future_version = None
        return data

    def get(self, key: str, default: Any = None) -> Any:
        """Read a single setting value, falling back to default if absent."""
        return self.load().get(key, default)

    def set(self, key: str, value: Any) -> dict[str, Any]:
        """Safely update a single setting without clobbering other valid keys."""
        return self.update({key: value})

    def update(self, updates: Mapping[str, Any], *, validate: bool = True) -> dict[str, Any]:
        """Safely merge one or more setting updates, validate, and persist if changed."""
        current = self.load()
        candidate = copy.deepcopy(current)
        candidate.update(dict(updates))
        if validate:
            candidate = validate_settings_dict(candidate, app_logger=logger)

        changed = any(
            key not in current or current[key] != value
            for key, value in candidate.items()
        )

        if (
            changed
            or not self.config_path.exists()
            or self.last_load_recovered
            or self.last_migrated_from is not None
        ):
            self._backup_if_needed()
            self._write_atomic(candidate)
            self.last_load_recovered = False
            self.last_migrated_from = None
            self.unsupported_future_version = None

        return candidate

    def _backup_if_needed(self) -> None:
        if not self.config_path.exists():
            return
        if self.last_load_recovered:
            backup_path = self.config_path.with_suffix(f"{self.config_path.suffix}.corrupt")
            try:
                os.replace(self.config_path, backup_path)
                logger.warning("Backed up malformed settings file to %s.", backup_path)
            except OSError as exc:
                logger.warning(
                    "Could not back up malformed settings file (%s).",
                    type(exc).__name__,
                )
        elif self.unsupported_future_version is not None:
            self._backup_before_upgrade(f"v{self.unsupported_future_version}.future")
        elif self.last_migrated_from is not None:
            self._backup_before_upgrade(f"v{self.last_migrated_from}")

    def _backup_before_upgrade(self, suffix_tag: str) -> None:
        if not self.config_path.exists():
            return
        backup_path = self.config_path.with_suffix(f"{self.config_path.suffix}.{suffix_tag}.bak")
        try:
            payload = self.config_path.read_bytes()
            backup_path.write_bytes(payload)
            logger.info("Saved settings pre-migration backup to %s.", backup_path)
        except OSError as exc:
            logger.warning(
                "Could not save settings backup (%s).",
                type(exc).__name__,
            )

    def _write_atomic(self, data: Mapping[str, Any]) -> None:
        """Write JSON configuration via temporary file and atomic replace."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, indent=2, sort_keys=True) + "\n"

        fd, tmp_name = tempfile.mkstemp(
            prefix=".settings-",
            suffix=".tmp",
            dir=self.config_path.parent,
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.config_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
