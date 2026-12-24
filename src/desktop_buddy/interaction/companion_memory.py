"""Privacy-safe durable companion memory store (`companion_memory.json`, P9-C / P9-I)."""

from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from desktop_buddy.characters.catalog import (
    is_valid_character_id,
    normalize_character_id,
)
from desktop_buddy.utils.atomic_io import atomic_write_bytes
from desktop_buddy.utils.paths import get_app_data_dir

logger = logging.getLogger("desktop_buddy.interaction.companion_memory")

COMPANION_MEMORY_FILENAME = "companion_memory.json"
COMPANION_MEMORY_SCHEMA_VERSION = 2
MAX_MEMORY_FILE_BYTES = 2 * 1024 * 1024
MAX_MEMORY_ITEMS = 64

_ALLOWED_V1_TOP_KEYS = frozenset(
    {
        "schemaVersion",
        "updatedAt",
        "facts",
        "preferences",
        "correctionHistory",
        "communicationStyle",
    }
)
_ALLOWED_V2_TOP_KEYS = frozenset(
    {
        "schemaVersion",
        "updatedAt",
        "characters",
        "legacyGlobalMemory",
    }
)
_ALLOWED_BUCKET_KEYS = frozenset(
    {
        "updatedAt",
        "facts",
        "preferences",
        "correctionHistory",
        "communicationStyle",
    }
)
_ALLOWED_LEGACY_ARCHIVE_KEYS = _ALLOWED_BUCKET_KEYS | frozenset({"archivedAt"})
_FORBIDDEN_TRANSCRIPT_OR_IDENTITY_KEYS = frozenset(
    {
        "turns",
        "recentTurns",
        "recentOutputs",
        "messages",
        "rawMessage",
        "openQuestions",
        "profiles",
        "characterIdentity",
    }
)
_ALLOWED_FACT_KEYS = frozenset(
    {
        "id",
        "category",
        "key",
        "subject",
        "value",
        "canonicalValue",
        "entityKind",
        "epistemicStatus",
        "confidence",
        "provenance",
        "createdAt",
        "updatedAt",
        "lastReferencedAt",
        "active",
        "supersededById",
        "relativeTime",
        "isTemporary",
        "expiresAt",
    }
)
_ALLOWED_PREF_KEYS = frozenset(
    {
        "id",
        "key",
        "value",
        "polarity",
        "epistemicStatus",
        "confidence",
        "provenance",
        "createdAt",
        "updatedAt",
        "active",
    }
)
_ALLOWED_CORR_KEYS = frozenset(
    {
        "id",
        "key",
        "previousFactId",
        "previousValue",
        "newFactId",
        "newValue",
        "timestampUtc",
    }
)
_ALLOWED_STYLE_KEYS = frozenset(
    {
        "lengthScore",
        "formalityScore",
        "humourAppetite",
        "technicalDepth",
        "clarificationCount",
        "observationCount",
        "preferredTopicTags",
        "explicitInstructions",
        "updatedAt",
    }
)
_ALLOWED_EXPLICIT_INSTR_KEYS = frozenset(
    {
        "preferredLength",
        "formality",
        "seriousMode",
        "avoidHumourStyles",
        "encouragementPreference",
        "prefersExamples",
        "prefersFewerQuestions",
        "dislikeExcessiveEmojis",
        "dislikeGenericMotivation",
    }
)
_VALID_FACT_CATEGORIES = frozenset(
    {"project", "activity", "learning", "preference", "problem_issue", "person_pet", "goal", "event"}
)
_VALID_ENTITY_KINDS = frozenset(
    {"project", "technology", "issue", "person", "pet", "item", "topic", "event", "activity"}
)
_VALID_EPISTEMIC_STATUSES = frozenset({"confirmed_fact", "tentative", "assumption", "superseded"})
_RAW_PII_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
    r"|(?<!\d)(?:\+?\d[\s\-().]?){8,14}\d(?!\d)"
    r"|\b(?:gsk_[A-Za-z0-9]{10,}|sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{12,}|AIza[0-9A-Za-z_-]{16,})\b"
)


class CompanionMemoryError(ValueError):
    """Raised when companion_memory.json fails schema or security validation."""


class CompanionMemoryCompatibilityError(CompanionMemoryError):
    """Raised when companion_memory.json uses a newer unsupported schema version."""


@dataclass(frozen=True)
class CompanionMemoryItem:
    """One validated, display-safe companion memory record."""

    item_id: str
    item_type: str  # "fact" | "preference"
    category: str
    subject: str
    value: str
    epistemic_status: str
    confidence: float
    provenance: str
    updated_at: str
    expires_at: str | None = None
    is_temporary: bool = False
    active: bool = True


def _parse_iso(ts: Any) -> datetime | None:
    if not isinstance(ts, str) or not ts.strip() or len(ts) > 64:
        return None
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _check_safe_string(value: Any, *, field: str, max_len: int = 160, reject_pii: bool = True) -> str:
    if not isinstance(value, str):
        raise CompanionMemoryError(f"Backup companion_memory.json has invalid {field}.")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_len:
        raise CompanionMemoryError(f"Backup companion_memory.json has invalid {field} length.")
    if reject_pii and _RAW_PII_RE.search(cleaned):
        raise CompanionMemoryError(f"Backup companion_memory.json contains unmasked sensitive {field}.")
    return cleaned


def _validate_memory_bucket(
    bucket: Any,
    *,
    allowed_keys: frozenset[str] = _ALLOWED_BUCKET_KEYS,
    bucket_label: str = "bucket",
) -> int:
    """Strictly validate one companion-memory bucket and return its active item count."""
    if not isinstance(bucket, dict):
        raise CompanionMemoryError(f"Backup companion_memory.json has invalid {bucket_label}.")

    unexpected_keys = set(bucket.keys()) - allowed_keys
    if unexpected_keys:
        if any(k in _FORBIDDEN_TRANSCRIPT_OR_IDENTITY_KEYS for k in unexpected_keys):
            raise CompanionMemoryError("Backup companion_memory.json contains forbidden transcript or profile keys.")
        raise CompanionMemoryError(
            f"Backup companion_memory.json contains disallowed fields ({', '.join(sorted(unexpected_keys)[:3])})."
        )

    if "updatedAt" in bucket and _parse_iso(bucket.get("updatedAt")) is None:
        raise CompanionMemoryError("Backup companion_memory.json has an invalid updatedAt timestamp.")
    if "archivedAt" in bucket and bucket.get("archivedAt") is not None and _parse_iso(bucket.get("archivedAt")) is None:
        raise CompanionMemoryError("Backup companion_memory.json has an invalid archivedAt timestamp.")

    facts = bucket.get("facts")
    prefs = bucket.get("preferences")
    corrs = bucket.get("correctionHistory", [])
    if not isinstance(facts, list) or not isinstance(prefs, list) or not isinstance(corrs, list):
        raise CompanionMemoryError("Backup companion_memory.json must contain valid facts/preferences/corrections arrays.")
    if len(facts) > MAX_MEMORY_ITEMS or len(prefs) > MAX_MEMORY_ITEMS or len(corrs) > MAX_MEMORY_ITEMS:
        raise CompanionMemoryError("Backup companion_memory.json exceeds bounded memory limits.")

    active_count = 0
    for item in facts:
        if not isinstance(item, dict):
            raise CompanionMemoryError("Backup companion_memory.json contains an invalid fact entry.")
        extra = set(item.keys()) - _ALLOWED_FACT_KEYS
        if extra:
            raise CompanionMemoryError(
                f"Backup companion_memory.json fact has disallowed fields ({', '.join(sorted(extra)[:2])})."
            )
        _check_safe_string(item.get("id"), field="fact id", max_len=64, reject_pii=False)
        _check_safe_string(item.get("key"), field="fact key", max_len=64, reject_pii=False)
        _check_safe_string(item.get("subject"), field="fact subject", max_len=64)
        _check_safe_string(item.get("value"), field="fact value", max_len=160)
        _check_safe_string(item.get("canonicalValue"), field="fact canonicalValue", max_len=120)
        if item.get("category") not in _VALID_FACT_CATEGORIES:
            raise CompanionMemoryError("Backup companion_memory.json fact has invalid category.")
        if item.get("entityKind") not in _VALID_ENTITY_KINDS:
            raise CompanionMemoryError("Backup companion_memory.json fact has invalid entityKind.")
        if item.get("epistemicStatus") not in _VALID_EPISTEMIC_STATUSES:
            raise CompanionMemoryError("Backup companion_memory.json fact has invalid epistemicStatus.")
        conf = item.get("confidence")
        if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(conf) or conf < 0.0 or conf > 1.0:
            raise CompanionMemoryError("Backup companion_memory.json fact has invalid confidence.")
        _check_safe_string(item.get("provenance"), field="fact provenance", max_len=48)
        if _parse_iso(item.get("createdAt")) is None or _parse_iso(item.get("updatedAt")) is None:
            raise CompanionMemoryError("Backup companion_memory.json fact has invalid timestamp.")
        if "expiresAt" in item and item["expiresAt"] is not None and _parse_iso(item["expiresAt"]) is None:
            raise CompanionMemoryError("Backup companion_memory.json fact has invalid expiresAt timestamp.")
        if not isinstance(item.get("active"), bool):
            raise CompanionMemoryError("Backup companion_memory.json fact is missing boolean active flag.")
        if item["active"]:
            active_count += 1

    for pref in prefs:
        if not isinstance(pref, dict):
            raise CompanionMemoryError("Backup companion_memory.json contains an invalid preference entry.")
        extra = set(pref.keys()) - _ALLOWED_PREF_KEYS
        if extra:
            raise CompanionMemoryError("Backup companion_memory.json preference has disallowed fields.")
        _check_safe_string(pref.get("id"), field="preference id", max_len=64, reject_pii=False)
        _check_safe_string(pref.get("key"), field="preference key", max_len=64, reject_pii=False)
        _check_safe_string(pref.get("value"), field="preference value", max_len=96)
        if pref.get("polarity") not in {"prefer", "avoid"}:
            raise CompanionMemoryError("Backup companion_memory.json preference has invalid polarity.")
        if pref.get("epistemicStatus") not in _VALID_EPISTEMIC_STATUSES:
            raise CompanionMemoryError("Backup companion_memory.json preference has invalid epistemicStatus.")
        conf = pref.get("confidence")
        if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(conf) or conf < 0.0 or conf > 1.0:
            raise CompanionMemoryError("Backup companion_memory.json preference has invalid confidence.")
        _check_safe_string(pref.get("provenance"), field="preference provenance", max_len=48)
        if _parse_iso(pref.get("createdAt")) is None or _parse_iso(pref.get("updatedAt")) is None:
            raise CompanionMemoryError("Backup companion_memory.json preference has invalid timestamp.")
        if not isinstance(pref.get("active"), bool):
            raise CompanionMemoryError("Backup companion_memory.json preference has invalid active flag.")
        if pref["active"]:
            active_count += 1

    for corr in corrs:
        if not isinstance(corr, dict):
            raise CompanionMemoryError("Backup companion_memory.json contains an invalid correction entry.")
        extra = set(corr.keys()) - _ALLOWED_CORR_KEYS
        if extra:
            raise CompanionMemoryError("Backup companion_memory.json correction has disallowed fields.")
        _check_safe_string(corr.get("id"), field="correction id", max_len=64, reject_pii=False)
        _check_safe_string(corr.get("key"), field="correction key", max_len=64, reject_pii=False)
        _check_safe_string(corr.get("previousFactId"), field="correction previousFactId", max_len=64, reject_pii=False)
        _check_safe_string(corr.get("previousValue"), field="correction previousValue", max_len=96)
        _check_safe_string(corr.get("newValue"), field="correction newValue", max_len=96)
        if _parse_iso(corr.get("timestampUtc")) is None:
            raise CompanionMemoryError("Backup companion_memory.json correction has invalid timestampUtc.")

    style = bucket.get("communicationStyle")
    if style is not None:
        if not isinstance(style, dict) or (set(style.keys()) - _ALLOWED_STYLE_KEYS):
            raise CompanionMemoryError("Backup companion_memory.json has invalid communicationStyle block.")
        for score_k in ("lengthScore", "formalityScore", "humourAppetite", "technicalDepth"):
            val = style.get(score_k)
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0.0 or val > 1.0:
                raise CompanionMemoryError(f"Backup companion_memory.json style {score_k} is invalid.")
        topic_tags = style.get("preferredTopicTags")
        if topic_tags is not None:
            if not isinstance(topic_tags, list) or len(topic_tags) > 16:
                raise CompanionMemoryError("Backup companion_memory.json style preferredTopicTags is invalid.")
            for tag in topic_tags:
                _check_safe_string(tag, field="style topic tag", max_len=32)
        explicit_instr = style.get("explicitInstructions")
        if explicit_instr is not None:
            if not isinstance(explicit_instr, dict) or (set(explicit_instr.keys()) - _ALLOWED_EXPLICIT_INSTR_KEYS):
                raise CompanionMemoryError("Backup companion_memory.json style explicitInstructions is invalid.")
            avoid_humour = explicit_instr.get("avoidHumourStyles")
            if avoid_humour is not None:
                if not isinstance(avoid_humour, list) or len(avoid_humour) > 12:
                    raise CompanionMemoryError("Backup companion_memory.json style avoidHumourStyles is invalid.")
                for h_tag in avoid_humour:
                    _check_safe_string(h_tag, field="style avoidHumourStyles tag", max_len=32)
        if _parse_iso(style.get("updatedAt")) is None:
            raise CompanionMemoryError("Backup companion_memory.json style has invalid updatedAt.")

    return active_count


def validate_companion_memory_bytes(raw_bytes: bytes) -> tuple[dict[str, Any], int]:
    """Strictly validate companion_memory.json (v1 or v2) and return `(parsed_dict, active_item_count)`."""
    if len(raw_bytes) > MAX_MEMORY_FILE_BYTES:
        raise CompanionMemoryError("Backup companion_memory.json exceeds maximum allowed size.")
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CompanionMemoryError("Backup companion_memory.json is malformed.") from exc

    if not isinstance(parsed, dict):
        raise CompanionMemoryError("Backup companion_memory.json must contain a JSON object.")

    sv = parsed.get("schemaVersion")
    if isinstance(sv, bool) or not isinstance(sv, int):
        raise CompanionMemoryError("Backup companion_memory.json has an invalid schemaVersion.")
    if sv > COMPANION_MEMORY_SCHEMA_VERSION:
        raise CompanionMemoryCompatibilityError(
            f"Backup companion_memory.json schema v{sv} is newer than this app supports "
            f"(v{COMPANION_MEMORY_SCHEMA_VERSION})."
        )
    if sv < 1:
        raise CompanionMemoryError("Backup companion_memory.json has an unsupported schemaVersion.")

    if _parse_iso(parsed.get("updatedAt")) is None:
        raise CompanionMemoryError("Backup companion_memory.json has an invalid updatedAt timestamp.")

    if sv == 1:
        unexpected_top = set(parsed.keys()) - _ALLOWED_V1_TOP_KEYS
        if unexpected_top:
            if any(k in _FORBIDDEN_TRANSCRIPT_OR_IDENTITY_KEYS for k in unexpected_top):
                raise CompanionMemoryError("Backup companion_memory.json contains forbidden transcript or profile keys.")
            raise CompanionMemoryError(
                f"Backup companion_memory.json contains disallowed fields ({', '.join(sorted(unexpected_top)[:3])})."
            )
        active_count = _validate_memory_bucket(
            parsed,
            allowed_keys=_ALLOWED_V1_TOP_KEYS,
            bucket_label="v1 root",
        )
        return parsed, active_count

    unexpected_top = set(parsed.keys()) - _ALLOWED_V2_TOP_KEYS
    if unexpected_top:
        if any(k in _FORBIDDEN_TRANSCRIPT_OR_IDENTITY_KEYS for k in unexpected_top):
            raise CompanionMemoryError("Backup companion_memory.json contains forbidden transcript or profile keys.")
        raise CompanionMemoryError(
            f"Backup companion_memory.json contains disallowed fields ({', '.join(sorted(unexpected_top)[:3])})."
        )

    characters = parsed.get("characters")
    if not isinstance(characters, dict):
        raise CompanionMemoryError("Backup companion_memory.json v2 is missing a valid 'characters' map.")

    total_active = 0
    for char_key, raw_bucket in characters.items():
        if not isinstance(char_key, str) or not is_valid_character_id(char_key):
            raise CompanionMemoryError("Backup companion_memory.json contains an invalid character ID key.")
        total_active += _validate_memory_bucket(raw_bucket, bucket_label=f"character '{char_key}'")

    if "legacyGlobalMemory" in parsed and parsed["legacyGlobalMemory"] is not None:
        _validate_memory_bucket(
            parsed["legacyGlobalMemory"],
            allowed_keys=_ALLOWED_LEGACY_ARCHIVE_KEYS,
            bucket_label="legacyGlobalMemory",
        )

    return parsed, total_active


def _extract_bucket_items(
    bucket: dict[str, Any],
    *,
    include_superseded: bool,
    now: datetime,
) -> list[CompanionMemoryItem]:
    items: list[CompanionMemoryItem] = []
    for f in bucket.get("facts", []):
        exp_dt = _parse_iso(f.get("expiresAt")) if f.get("expiresAt") else None
        if exp_dt is not None and exp_dt <= now:
            continue
        active = bool(f.get("active", False))
        if not include_superseded and not active:
            continue
        items.append(
            CompanionMemoryItem(
                item_id=str(f["id"]),
                item_type="fact",
                category=str(f["category"]),
                subject=str(f["subject"]),
                value=str(f["value"]),
                epistemic_status=str(f["epistemicStatus"]),
                confidence=float(f["confidence"]),
                provenance=str(f["provenance"]),
                updated_at=str(f["updatedAt"]),
                expires_at=str(f["expiresAt"]) if f.get("expiresAt") else None,
                is_temporary=bool(f.get("isTemporary", False)),
                active=active,
            )
        )
    for p in bucket.get("preferences", []):
        active = bool(p.get("active", False))
        if not active:
            continue
        items.append(
            CompanionMemoryItem(
                item_id=str(p["id"]),
                item_type="preference",
                category="preference",
                subject="Likes" if p["polarity"] == "prefer" else "Dislikes",
                value=str(p["value"]),
                epistemic_status=str(p["epistemicStatus"]),
                confidence=float(p["confidence"]),
                provenance=str(p["provenance"]),
                updated_at=str(p["updatedAt"]),
                active=active,
            )
        )
    return items


class CompanionMemoryStore:
    """Manages reading, validating, single-item deleting, and clearing companion_memory.json."""

    def __init__(self, app_data_dir: Path | str | None = None) -> None:
        self._app_data_dir = get_app_data_dir(app_data_dir)
        self._memory_path = self._app_data_dir / COMPANION_MEMORY_FILENAME
        self.last_load_corrupt: bool = False

    @property
    def memory_path(self) -> Path:
        """Return resolved path to companion_memory.json."""
        return self._memory_path

    def list_items(
        self,
        *,
        include_superseded: bool = False,
        now_utc: datetime | None = None,
        character_id: str | None = None,
    ) -> list[CompanionMemoryItem]:
        """Return validated, non-expired companion memory items without crashing on corruption."""
        self.last_load_corrupt = False
        if not self._memory_path.is_file():
            return []
        try:
            parsed, _count = validate_companion_memory_bytes(self._memory_path.read_bytes())
        except (OSError, CompanionMemoryError) as exc:
            logger.warning("Could not read companion memory (%s); recovering empty view.", type(exc).__name__)
            self.last_load_corrupt = True
            return []

        now = now_utc or datetime.now(UTC)
        clean_cid = normalize_character_id(character_id) if character_id is not None else None
        if character_id is not None and clean_cid is None:
            return []

        if parsed.get("schemaVersion") == 1:
            if clean_cid is not None:
                # Never assign legacy global v1 memory to any specific character.
                return []
            return _extract_bucket_items(parsed, include_superseded=include_superseded, now=now)

        characters = parsed.get("characters", {})
        if clean_cid is not None:
            bucket = characters.get(clean_cid)
            if not isinstance(bucket, dict):
                return []
            return _extract_bucket_items(bucket, include_superseded=include_superseded, now=now)

        aggregated: list[CompanionMemoryItem] = []
        for char_key in sorted(characters.keys()):
            bucket = characters.get(char_key)
            if isinstance(bucket, dict):
                aggregated.extend(_extract_bucket_items(bucket, include_superseded=include_superseded, now=now))
        return aggregated

    def delete_item(self, item_id: str, *, character_id: str | None = None) -> bool:
        """Atomically remove one fact or preference by ID from companion_memory.json."""
        clean_id = str(item_id or "").strip()
        if not clean_id or not self._memory_path.is_file():
            return False
        clean_cid = normalize_character_id(character_id) if character_id is not None else None
        if character_id is not None and clean_cid is None:
            return False
        try:
            parsed, _ = validate_companion_memory_bytes(self._memory_path.read_bytes())
        except (OSError, CompanionMemoryError):
            return False

        now_iso = datetime.now(UTC).isoformat()
        changed = False
        if parsed.get("schemaVersion") == 1:
            if clean_cid is not None:
                return False
            orig_f = len(parsed["facts"])
            orig_p = len(parsed["preferences"])
            parsed["facts"] = [f for f in parsed["facts"] if f.get("id") != clean_id]
            parsed["preferences"] = [p for p in parsed["preferences"] if p.get("id") != clean_id]
            changed = len(parsed["facts"]) != orig_f or len(parsed["preferences"]) != orig_p
        else:
            characters = parsed.get("characters", {})
            target_keys = [clean_cid] if clean_cid is not None else list(characters.keys())
            for key in target_keys:
                bucket = characters.get(key)
                if not isinstance(bucket, dict):
                    continue
                orig_f = len(bucket["facts"])
                orig_p = len(bucket["preferences"])
                bucket["facts"] = [f for f in bucket["facts"] if f.get("id") != clean_id]
                bucket["preferences"] = [p for p in bucket["preferences"] if p.get("id") != clean_id]
                if len(bucket["facts"]) != orig_f or len(bucket["preferences"]) != orig_p:
                    bucket["updatedAt"] = now_iso
                    changed = True

        if not changed:
            return False

        parsed["updatedAt"] = now_iso
        payload = (json.dumps(parsed, indent=2) + "\n").encode("utf-8")
        self._atomic_write(payload)
        return True

    def clear(self, *, character_id: str | None = None) -> None:
        """Clear all companion memory or strictly one character's bucket."""
        self.last_load_corrupt = False
        if character_id is None:
            if self._memory_path.is_file() and not self._memory_path.is_symlink():
                self._memory_path.unlink(missing_ok=True)
            return

        clean_cid = normalize_character_id(character_id)
        if not clean_cid or not self._memory_path.is_file():
            return
        try:
            parsed, _ = validate_companion_memory_bytes(self._memory_path.read_bytes())
        except (OSError, CompanionMemoryError):
            return
        if parsed.get("schemaVersion") == 1:
            return
        characters = parsed.get("characters", {})
        if clean_cid not in characters:
            return
        characters.pop(clean_cid, None)
        if not characters and not parsed.get("legacyGlobalMemory"):
            self._memory_path.unlink(missing_ok=True)
            return
        parsed["updatedAt"] = datetime.now(UTC).isoformat()
        payload = (json.dumps(parsed, indent=2) + "\n").encode("utf-8")
        self._atomic_write(payload)

    def _atomic_write(self, payload: bytes) -> None:
        atomic_write_bytes(self._memory_path, payload)
