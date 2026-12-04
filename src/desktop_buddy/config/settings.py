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

from desktop_buddy.core.constants import DEFAULT_SETTINGS
from desktop_buddy.utils.paths import get_config_file_path

logger = logging.getLogger("desktop_buddy.config")


class SettingsManager:
    """Loads, validates, and safely updates JSON user configuration."""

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

    def load(self) -> dict[str, Any]:
        """Load settings from disk, creating defaults if missing.

        If the existing file contains valid JSON, it is not rewritten.
        If the file contains malformed JSON or a non-object root, a warning is
        logged, the unreadable file is left untouched, and default settings are
        returned.
        """
        self.last_load_recovered = False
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

        merged = copy.deepcopy(DEFAULT_SETTINGS)
        merged.update(parsed)
        return merged

    def save(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        """Persist the provided settings dictionary atomically."""
        data = copy.deepcopy(DEFAULT_SETTINGS)
        data.update(dict(settings))
        self._backup_if_malformed()
        self._write_atomic(data)
        return data

    def get(self, key: str, default: Any = None) -> Any:
        """Read a single setting value, falling back to default if absent."""
        return self.load().get(key, default)

    def set(self, key: str, value: Any) -> dict[str, Any]:
        """Safely update a single setting without clobbering other valid keys."""
        return self.update({key: value})

    def update(self, updates: Mapping[str, Any]) -> dict[str, Any]:
        """Safely merge one or more setting updates and persist if needed."""
        current = self.load()
        changed = any(key not in current or current[key] != value for key, value in updates.items())

        merged = copy.deepcopy(current)
        merged.update(dict(updates))

        if changed or not self.config_path.exists() or self.last_load_recovered:
            self._backup_if_malformed()
            self._write_atomic(merged)

        return merged

    def _backup_if_malformed(self) -> None:
        """Preserve a malformed settings file before replacing it on write."""
        if not self.config_path.exists() or not self.last_load_recovered:
            return
        backup_path = self.config_path.with_suffix(f"{self.config_path.suffix}.corrupt")
        try:
            os.replace(self.config_path, backup_path)
            logger.warning("Backed up malformed settings file to %s.", backup_path)
        except OSError as exc:
            logger.warning(
                "Could not back up malformed settings file (%s).",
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
