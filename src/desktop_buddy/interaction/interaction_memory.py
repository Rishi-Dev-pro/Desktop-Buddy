"""Bounded per-character interaction memory tracker for clicks, petting sessions, and inactivity cadence."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from desktop_buddy.characters.catalog import normalize_character_id

_MAX_PATTERN_HISTORY: int = 8
_CLICK_BURST_WINDOW_S: float = 12.0
_PET_BURST_WINDOW_S: float = 18.0
_LONG_PET_DURATION_S: float = 6.0
_STOPPED_IDLE_THRESHOLD_S: float = 20.0
_JUST_INTERACTED_WINDOW_S: float = 8.0


@dataclass(frozen=True)
class InteractionMemorySnapshot:
    """Read-only view of a character's current interaction cadence and state."""

    character_id: str
    state_label: str  # "just_interacted" | "repeated_interaction" | "paused_or_stopped" | "returned_after_inactivity" | "idle"
    click_streak: int
    pet_streak: int
    pet_session_active: bool
    pet_paused: bool
    pet_duration_s: float
    hug_count: int
    play_count: int
    last_category: str
    recent_patterns: tuple[str, ...]


class InteractionMemoryTracker:
    """Maintains lightweight, bounded interaction memory scoped strictly per character.

    Tracks click streaks, petting session progression (gentle/repeated/long/paused/ended),
    inactivity returns, and recent interaction patterns without persisting raw pointer frames.
    """

    def __init__(self, character_id: str = "default_buddy") -> None:
        self._character_id: str = normalize_character_id(character_id) or "default_buddy"
        self._click_streak: int = 0
        self._last_click_at: float | None = None
        self._pet_streak: int = 0
        self._last_pet_at: float | None = None
        self._pet_session_started_at: float | None = None
        self._pet_session_active: bool = False
        self._pet_paused: bool = False
        self._hug_count: int = 0
        self._play_count: int = 0
        self._last_category: str = ""
        self._last_interaction_at: float | None = None
        self._stopped_at: float | None = None
        self._returned_after_inactivity: bool = False
        self._recent_patterns: deque[str] = deque(maxlen=_MAX_PATTERN_HISTORY)

    @property
    def character_id(self) -> str:
        """Return active normalized character ID owning this memory bucket."""
        return self._character_id

    def record_click(self, now: float) -> tuple[str, int]:
        """Record a click and classify into single/repeated/mildly-annoyed/cool-off tiers."""
        self._returned_after_inactivity = False
        self._stopped_at = None
        if self._last_click_at is not None and (now - self._last_click_at) <= _CLICK_BURST_WINDOW_S:
            self._click_streak = min(20, self._click_streak + 1)
        else:
            self._click_streak = 1

        self._last_click_at = now
        self._last_interaction_at = now
        self._last_category = "click"

        if self._click_streak >= 7:
            pattern = "click_cool_off"
        elif self._click_streak >= 4:
            pattern = "click_annoyed"
        elif self._click_streak >= 2:
            pattern = "click_repeated"
        else:
            pattern = "click_single"

        self._recent_patterns.append(pattern)
        return pattern, self._click_streak

    def record_pet(self, now: float, *, phase: str = "auto") -> tuple[str, int, float]:
        """Record a petting step or explicit session phase (`gentle`, `repeated`, `long`, `paused`, `ended`)."""
        clean_phase = str(phase or "auto").strip().lower()
        self._returned_after_inactivity = False
        self._stopped_at = None

        if clean_phase == "paused":
            self._pet_paused = True
            self._last_category = "pet"
            self._last_interaction_at = now
            self._stopped_at = now
            dur = (now - self._pet_session_started_at) if self._pet_session_started_at is not None else 0.0
            self._recent_patterns.append("pet_paused")
            return "pet_paused", self._pet_streak, max(0.0, dur)

        if clean_phase == "ended":
            dur = (now - self._pet_session_started_at) if self._pet_session_started_at is not None else 0.0
            streak = self._pet_streak
            self._pet_session_active = False
            self._pet_paused = False
            self._pet_session_started_at = None
            self._last_category = "pet"
            self._last_interaction_at = now
            self._stopped_at = now
            self._recent_patterns.append("pet_ended")
            return "pet_ended", streak, max(0.0, dur)

        in_window = self._last_pet_at is not None and (now - self._last_pet_at) <= _PET_BURST_WINDOW_S
        if not in_window and clean_phase == "auto":
            self._pet_streak = 1
            self._pet_session_started_at = now
        else:
            self._pet_streak = min(25, self._pet_streak + 1)
            if self._pet_session_started_at is None:
                self._pet_session_started_at = now

        self._pet_session_active = True
        self._pet_paused = False
        self._last_pet_at = now
        self._last_interaction_at = now
        self._last_category = "pet"
        dur = max(0.0, now - self._pet_session_started_at)

        if clean_phase in {"gentle", "repeated", "long"}:
            pattern = f"pet_{clean_phase}"
        elif self._pet_streak >= 4 or dur >= _LONG_PET_DURATION_S:
            pattern = "pet_long"
        elif self._pet_streak >= 2:
            pattern = "pet_repeated"
        else:
            pattern = "pet_gentle"

        self._recent_patterns.append(pattern)
        return pattern, self._pet_streak, dur

    def record_hug(self, now: float) -> tuple[str, int]:
        """Record a hug interaction and whether it is repeated closely."""
        self._returned_after_inactivity = False
        self._stopped_at = None
        is_recent = self._last_category == "hug" and self._last_interaction_at is not None and (now - self._last_interaction_at) <= 25.0
        self._hug_count = min(999, self._hug_count + 1)
        self._last_category = "hug"
        self._last_interaction_at = now
        pattern = "hug_repeated" if is_recent else "hug_single"
        self._recent_patterns.append(pattern)
        return pattern, self._hug_count

    def record_play(self, now: float) -> tuple[str, int]:
        """Record a play interaction and whether it is repeated closely."""
        self._returned_after_inactivity = False
        self._stopped_at = None
        is_recent = self._last_category == "play" and self._last_interaction_at is not None and (now - self._last_interaction_at) <= 25.0
        self._play_count = min(999, self._play_count + 1)
        self._last_category = "play"
        self._last_interaction_at = now
        pattern = "play_repeated" if is_recent else "play_single"
        self._recent_patterns.append(pattern)
        return pattern, self._play_count

    def record_generic(self, category: str, now: float) -> None:
        """Record other direct user interaction categories cleanly."""
        self._returned_after_inactivity = False
        self._stopped_at = None
        self._last_category = str(category or "").strip().lower()
        self._last_interaction_at = now
        if self._last_category:
            self._recent_patterns.append(self._last_category[:32])

    def mark_returned_after_inactivity(self, now: float) -> None:
        """Mark that the user resumed activity after an extended idle gap."""
        self._returned_after_inactivity = True
        self._stopped_at = None
        self._last_interaction_at = now
        self._recent_patterns.append("returned_after_inactivity")

    def mark_stopped(self, now: float) -> None:
        """Mark explicit user stop/pause without erasing earlier session summaries."""
        self._pet_paused = self._pet_session_active
        self._stopped_at = now
        self._recent_patterns.append("stopped_interacting")

    def snapshot(self, now: float) -> InteractionMemorySnapshot:
        """Compute bounded high-level interaction state at ``now``."""
        if self._returned_after_inactivity and (
            self._last_interaction_at is None or (now - self._last_interaction_at) <= 30.0
        ):
            state_label = "returned_after_inactivity"
        elif self._pet_paused or (self._stopped_at is not None and (now - self._stopped_at) <= 60.0):
            state_label = "paused_or_stopped"
        elif self._click_streak >= 2 or self._pet_streak >= 2:
            if self._last_interaction_at is not None and (now - self._last_interaction_at) <= _PET_BURST_WINDOW_S:
                state_label = "repeated_interaction"
            else:
                state_label = "idle"
        elif self._last_interaction_at is not None and (now - self._last_interaction_at) <= _JUST_INTERACTED_WINDOW_S:
            state_label = "just_interacted"
        elif self._last_interaction_at is not None and (now - self._last_interaction_at) >= _STOPPED_IDLE_THRESHOLD_S:
            state_label = "paused_or_stopped"
        else:
            state_label = "idle"

        pet_dur = (
            max(0.0, now - self._pet_session_started_at)
            if self._pet_session_active and self._pet_session_started_at is not None
            else 0.0
        )
        return InteractionMemorySnapshot(
            character_id=self._character_id,
            state_label=state_label,
            click_streak=self._click_streak,
            pet_streak=self._pet_streak,
            pet_session_active=self._pet_session_active,
            pet_paused=self._pet_paused,
            pet_duration_s=round(pet_dur, 2),
            hug_count=self._hug_count,
            play_count=self._play_count,
            last_category=self._last_category,
            recent_patterns=tuple(self._recent_patterns),
        )

    def clear(self, character_id: str | None = None) -> None:
        """Reset transient interaction pattern state cleanly."""
        if character_id is not None:
            self._character_id = normalize_character_id(character_id) or self._character_id
        self._click_streak = 0
        self._last_click_at = None
        self._pet_streak = 0
        self._last_pet_at = None
        self._pet_session_started_at = None
        self._pet_session_active = False
        self._pet_paused = False
        self._hug_count = 0
        self._play_count = 0
        self._last_category = ""
        self._last_interaction_at = None
        self._stopped_at = None
        self._returned_after_inactivity = False
        self._recent_patterns.clear()

    def export_state(self) -> dict[str, Any]:
        """Serialize bounded per-character interaction state for character switches."""
        return {
            "character_id": self._character_id,
            "click_streak": self._click_streak,
            "last_click_at": self._last_click_at,
            "pet_streak": self._pet_streak,
            "last_pet_at": self._last_pet_at,
            "pet_session_started_at": self._pet_session_started_at,
            "pet_session_active": self._pet_session_active,
            "pet_paused": self._pet_paused,
            "hug_count": self._hug_count,
            "play_count": self._play_count,
            "last_category": self._last_category,
            "last_interaction_at": self._last_interaction_at,
            "stopped_at": self._stopped_at,
            "returned_after_inactivity": self._returned_after_inactivity,
            "recent_patterns": list(self._recent_patterns),
        }

    def restore_state(self, snapshot: dict[str, Any] | None, *, character_id: str) -> None:
        """Restore isolated per-character interaction state without cross-character leakage."""
        self.clear(character_id=character_id)
        if not isinstance(snapshot, dict):
            return
        self._click_streak = max(0, int(snapshot.get("click_streak", 0) or 0))
        self._last_click_at = _opt_float(snapshot.get("last_click_at"))
        self._pet_streak = max(0, int(snapshot.get("pet_streak", 0) or 0))
        self._last_pet_at = _opt_float(snapshot.get("last_pet_at"))
        self._pet_session_started_at = _opt_float(snapshot.get("pet_session_started_at"))
        self._pet_session_active = bool(snapshot.get("pet_session_active", False))
        self._pet_paused = bool(snapshot.get("pet_paused", False))
        self._hug_count = max(0, int(snapshot.get("hug_count", 0) or 0))
        self._play_count = max(0, int(snapshot.get("play_count", 0) or 0))
        self._last_category = str(snapshot.get("last_category", "") or "")
        self._last_interaction_at = _opt_float(snapshot.get("last_interaction_at"))
        self._stopped_at = _opt_float(snapshot.get("stopped_at"))
        self._returned_after_inactivity = bool(snapshot.get("returned_after_inactivity", False))
        raw_patterns = snapshot.get("recent_patterns")
        if isinstance(raw_patterns, list):
            for entry in raw_patterns[-_MAX_PATTERN_HISTORY:]:
                if isinstance(entry, str) and entry.strip():
                    self._recent_patterns.append(entry.strip())


def _opt_float(raw: Any) -> float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return None
