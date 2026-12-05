"""Compact, privacy-safe local conversation history store using atomic JSON."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from desktop_buddy.interaction.events import InteractionCategory
from desktop_buddy.utils.paths import get_app_data_dir

logger = logging.getLogger("desktop_buddy.interaction.history")

HISTORY_FILENAME = "conversation_history.json"
DEFAULT_MAX_HISTORY_RECORDS = 30
DEFAULT_RETENTION_DAYS = 14

_RECORDABLE_CATEGORIES: frozenset[str] = frozenset(
    {
        InteractionCategory.CONVERSATION_REPLY.value,
        InteractionCategory.POSITIVE_SHARE.value,
        InteractionCategory.NEGATIVE_SHARE.value,
        InteractionCategory.ENCOURAGEMENT.value,
        InteractionCategory.HUG.value,
    }
)


@dataclass(frozen=True)
class InteractionRecord:
    """One compact local companion memory item (strictly non-keystroke)."""

    timestamp_utc: str
    category: str
    speaker: str
    message: str
    topic_tag: str = ""


def should_record_interaction(category: str) -> bool:
    """Record meaningful companion moments while avoiding click/pet noise."""
    return str(category).strip().lower() in _RECORDABLE_CATEGORIES


class ConversationHistoryStore:
    """Manages bounded, privacy-safe companion conversation history on disk."""

    def __init__(
        self,
        app_data_dir: Path | str | None = None,
        *,
        max_records: int = DEFAULT_MAX_HISTORY_RECORDS,
        retention_days: int = DEFAULT_RETENTION_DAYS,
    ) -> None:
        self._app_data_dir = get_app_data_dir(app_data_dir)
        self._history_path = self._app_data_dir / HISTORY_FILENAME
        self._max_records = max(1, int(max_records))
        self._retention_days = max(1, int(retention_days))
        self.last_load_recovered: bool = False

    @property
    def history_path(self) -> Path:
        """Return the resolved path to conversation_history.json."""
        return self._history_path

    @property
    def retention_days(self) -> int:
        """Return current local history retention window in days."""
        return self._retention_days

    def set_retention_days(self, retention_days: int) -> None:
        """Update retention window (1..90 days) safely."""
        self._retention_days = max(1, min(90, int(retention_days)))

    def record_count(self, *, now_utc: datetime | None = None) -> int:
        """Return count of non-expired stored interaction records."""
        return len(self.load(now_utc=now_utc))

    def load(self, *, now_utc: datetime | None = None) -> list[InteractionRecord]:
        """Load non-expired history entries safely without crashing on corrupt JSON."""
        self.last_load_recovered = False
        if not self._history_path.exists():
            return []

        try:
            raw_text = self._history_path.read_text(encoding="utf-8")
            payload = json.loads(raw_text)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning(
                "Could not read conversation history %s (%s); starting empty.",
                self._history_path,
                type(exc).__name__,
            )
            self.last_load_recovered = True
            return []

        if not isinstance(payload, list):
            logger.warning("Conversation history must be a JSON list; ignoring invalid payload.")
            self.last_load_recovered = True
            return []

        parsed: list[InteractionRecord] = []
        for item in payload:
            record = _coerce_record(item)
            if record is not None:
                parsed.append(record)
            else:
                self.last_load_recovered = True

        return self._prune(parsed, now_utc=now_utc)

    def append(
        self,
        *,
        category: str,
        message: str,
        speaker: str = "buddy",
        topic_tag: str = "",
        now_utc: datetime | None = None,
    ) -> list[InteractionRecord]:
        """Append one bounded record and persist atomically."""
        timestamp = (now_utc or datetime.now(timezone.utc)).isoformat()
        records = self.load(now_utc=now_utc)
        records.append(
            InteractionRecord(
                timestamp_utc=timestamp,
                category=str(category),
                speaker=str(speaker),
                message=str(message)[:240],
                topic_tag=str(topic_tag)[:48],
            )
        )
        pruned = self._prune(records, now_utc=now_utc)
        self._write_atomic(pruned)
        return pruned

    def clear(self) -> None:
        """Remove persisted local conversation history cleanly."""
        self._write_atomic([])

    def _prune(
        self,
        records: list[InteractionRecord],
        *,
        now_utc: datetime | None = None,
    ) -> list[InteractionRecord]:
        cutoff = (now_utc or datetime.now(timezone.utc)) - timedelta(days=self._retention_days)
        kept: list[InteractionRecord] = []
        for rec in records:
            try:
                ts = datetime.fromisoformat(rec.timestamp_utc)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts >= cutoff:
                    kept.append(rec)
            except ValueError:
                self.last_load_recovered = True
                continue
        if len(kept) > self._max_records:
            kept = kept[-self._max_records :]
        return kept

    def _write_atomic(self, records: list[InteractionRecord]) -> None:
        self._history_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps([asdict(r) for r in records], indent=2, ensure_ascii=False) + "\n"
        fd, temp_name = tempfile.mkstemp(
            dir=str(self._history_path.parent),
            prefix=f".{HISTORY_FILENAME}.",
            suffix=".tmp",
        )
        temp_path = Path(temp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
            os.replace(temp_path, self._history_path)
        finally:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)


def _coerce_record(raw: Any) -> InteractionRecord | None:
    if not isinstance(raw, dict):
        return None
    ts = raw.get("timestamp_utc")
    cat = raw.get("category")
    speaker = raw.get("speaker")
    msg = raw.get("message")
    if not all(isinstance(v, str) and v for v in (ts, cat, speaker, msg)):
        return None
    topic = raw.get("topic_tag")
    return InteractionRecord(
        timestamp_utc=ts,
        category=cat,
        speaker=speaker,
        message=msg,
        topic_tag=topic if isinstance(topic, str) else "",
    )
