"""Compact, privacy-safe local conversation history store using atomic JSON."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from desktop_buddy.characters.catalog import (
    is_valid_character_id,
    normalize_character_id,
)
from desktop_buddy.interaction.events import InteractionCategory
from desktop_buddy.utils.atomic_io import atomic_write_text
from desktop_buddy.utils.paths import get_app_data_dir

logger = logging.getLogger("desktop_buddy.interaction.history")

HISTORY_FILENAME = "conversation_history.json"
DEFAULT_MAX_HISTORY_RECORDS = 30
DEFAULT_RETENTION_DAYS = 14
MAX_TOTAL_HISTORY_CAP = 1000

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
    character_id: str = ""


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

    def record_count(self, *, character_id: str | None = None, now_utc: datetime | None = None) -> int:
        """Return count of non-expired stored interaction records."""
        return len(self.load(character_id=character_id, now_utc=now_utc))

    def load(
        self,
        *,
        character_id: str | None = None,
        now_utc: datetime | None = None,
    ) -> list[InteractionRecord]:
        """Load non-expired history entries safely, filtered strictly by character when requested."""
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

        pruned = self._prune(parsed, now_utc=now_utc)
        if character_id is None:
            return pruned
        clean_cid = normalize_character_id(character_id)
        if not clean_cid:
            return []
        return [rec for rec in pruned if rec.character_id == clean_cid]

    def append(
        self,
        *,
        category: str,
        message: str,
        speaker: str = "buddy",
        topic_tag: str = "",
        character_id: str = "",
        now_utc: datetime | None = None,
    ) -> list[InteractionRecord]:
        """Append one bounded record (partitioned by character_id) and persist atomically."""
        timestamp = (now_utc or datetime.now(timezone.utc)).isoformat()
        clean_cid = normalize_character_id(character_id) if character_id else ""
        if character_id and not clean_cid:
            raise ValueError(f"Invalid character_id for conversation history: {character_id!r}")
        records = self.load(now_utc=now_utc)
        records.append(
            InteractionRecord(
                timestamp_utc=timestamp,
                category=str(category),
                speaker=str(speaker),
                message=str(message)[:240],
                topic_tag=str(topic_tag)[:48],
                character_id=clean_cid or "",
            )
        )
        pruned = self._prune(records, now_utc=now_utc)
        self._write_atomic(pruned)
        if clean_cid:
            return [rec for rec in pruned if rec.character_id == clean_cid]
        return pruned

    def clear(self, *, character_id: str | None = None) -> None:
        """Remove persisted local conversation history globally or strictly for one character."""
        if character_id is None:
            self._write_atomic([])
            return
        clean_cid = normalize_character_id(character_id)
        if not clean_cid:
            return
        existing = self.load()
        remaining = [rec for rec in existing if rec.character_id != clean_cid]
        self._write_atomic(remaining)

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
        if len(kept) <= self._max_records and all(not r.character_id for r in kept):
            return kept

        counts_per_bucket: dict[str, int] = {}
        reversed_kept: list[InteractionRecord] = []
        for rec in reversed(kept):
            bucket_key = rec.character_id or "__legacy__"
            seen = counts_per_bucket.get(bucket_key, 0)
            if seen < self._max_records:
                reversed_kept.append(rec)
                counts_per_bucket[bucket_key] = seen + 1
        reversed_kept.reverse()
        if len(reversed_kept) > MAX_TOTAL_HISTORY_CAP:
            reversed_kept = reversed_kept[-MAX_TOTAL_HISTORY_CAP:]
        return reversed_kept

    def _write_atomic(self, records: list[InteractionRecord]) -> None:
        serialized = json.dumps([asdict(r) for r in records], indent=2, ensure_ascii=False) + "\n"
        atomic_write_text(self._history_path, serialized)


def _coerce_record(raw: Any) -> InteractionRecord | None:
    if not isinstance(raw, dict):
        return None
    ts = raw.get("timestamp_utc")
    cat = raw.get("category")
    speaker = raw.get("speaker")
    msg = raw.get("message")
    if not (
        isinstance(ts, str)
        and ts
        and isinstance(cat, str)
        and cat
        and isinstance(speaker, str)
        and speaker
        and isinstance(msg, str)
        and msg
    ):
        return None
    raw_cid = raw.get("character_id", "")
    if raw_cid is None:
        clean_cid = ""
    elif isinstance(raw_cid, str):
        if raw_cid == "":
            clean_cid = ""
        elif is_valid_character_id(raw_cid.strip().lower()):
            clean_cid = raw_cid.strip().lower()
        else:
            return None
    else:
        return None
    topic = raw.get("topic_tag")
    return InteractionRecord(
        timestamp_utc=ts,
        category=cat,
        speaker=speaker,
        message=msg,
        topic_tag=topic if isinstance(topic, str) else "",
        character_id=clean_cid,
    )
