"""Busy mode persistence & expiry manager and safe unanswered-interaction escalation."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("desktop_buddy.interaction.tracker")

SUPPORTED_BUSY_DURATIONS_MINUTES: tuple[int | None, ...] = (5, 10, 15, 30, 60, None)


@dataclass(frozen=True)
class BusyStatus:
    """Immutable snapshot of user-communicated Busy / Do-Not-Disturb mode."""

    active: bool
    until_utc: datetime | None = None
    duration_minutes: int | None = None

    @property
    def until_iso(self) -> str | None:
        """Return ISO-8601 UTC timestamp string when timed busy mode is active."""
        if not self.active or self.until_utc is None:
            return None
        return self.until_utc.isoformat()

    def remaining_seconds(self, *, now_utc: datetime | None = None) -> float | None:
        """Return positive remaining seconds for timed busy mode, or None if indefinite/off."""
        if not self.active or self.until_utc is None:
            return None
        now = now_utc or datetime.now(timezone.utc)
        return max(0.0, (self.until_utc - now).total_seconds())


class BusyModeManager:
    """Tracks user-initiated timed/indefinite Busy periods without missed-message backlogs."""

    def __init__(self, *, wall_utc_fn: Callable[[], datetime] | None = None) -> None:
        self._now_utc = wall_utc_fn or (lambda: datetime.now(timezone.utc))
        self._active: bool = False
        self._until_utc: datetime | None = None
        self._duration_minutes: int | None = None

    @property
    def active(self) -> bool:
        return self._active

    def status(self) -> BusyStatus:
        """Return current BusyStatus snapshot."""
        return BusyStatus(
            active=self._active,
            until_utc=self._until_utc,
            duration_minutes=self._duration_minutes,
        )

    def enable(self, minutes: int | None = None) -> BusyStatus:
        """Activate Busy mode for ``minutes`` (5..60 or None for manual indefinite)."""
        now = self._now_utc()
        self._active = True
        if minutes is None:
            self._until_utc = None
            self._duration_minutes = None
        else:
            mins = max(1, min(480, int(minutes)))
            self._duration_minutes = mins
            self._until_utc = now + timedelta(minutes=mins)
        logger.debug("Busy mode enabled (duration_minutes=%s).", self._duration_minutes)
        return self.status()

    def cancel(self) -> BusyStatus:
        """Turn off Busy mode manually."""
        self._active = False
        self._until_utc = None
        self._duration_minutes = None
        return self.status()

    def restore(self, *, active: bool, until_iso: str | None) -> tuple[bool, bool]:
        """Restore saved Busy state cleanly on startup.

        Returns ``(is_active_now, expired_while_away)`` cleanly without queued backlog.
        """
        if not active:
            self.cancel()
            return False, False
        if until_iso is None or not str(until_iso).strip():
            self._active = True
            self._until_utc = None
            self._duration_minutes = None
            return True, False

        try:
            parsed = datetime.fromisoformat(str(until_iso).strip())
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            self.cancel()
            return False, False

        now = self._now_utc()
        if now >= parsed:
            self.cancel()
            return False, True

        self._active = True
        self._until_utc = parsed
        self._duration_minutes = max(1, int(round((parsed - now).total_seconds() / 60.0)))
        return True, False

    def check_expiry(self) -> bool:
        """Return True once when a timed Busy window reaches expiration."""
        if not self._active or self._until_utc is None:
            return False
        if self._now_utc() >= self._until_utc:
            self.cancel()
            return True
        return False


class UnansweredTracker:
    """Gentle, non-coercive tracker for unanswered meaningful companion invitations."""

    MAX_STAGE: int = 3

    def __init__(
        self,
        *,
        enabled: bool = True,
        response_window_seconds: float = 55.0,
        escalation_cooldown_seconds: float = 120.0,
        monotonic_fn: Callable[[], float] | None = None,
    ) -> None:
        self._monotonic = monotonic_fn or time.monotonic
        self._enabled = bool(enabled)
        self._response_window = max(5.0, float(response_window_seconds))
        self._escalation_cooldown = max(10.0, float(escalation_cooldown_seconds))

        self._pending_invitation: bool = False
        self._pending_since: float = 0.0
        self._stage: int = 0
        self._last_prompt_at: float | None = None

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def stage(self) -> int:
        return self._stage

    @property
    def has_pending_invitation(self) -> bool:
        return self._pending_invitation

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        if not self._enabled:
            self.reset()

    def set_timings(
        self,
        *,
        response_window_seconds: float | None = None,
        escalation_cooldown_seconds: float | None = None,
    ) -> None:
        if response_window_seconds is not None:
            self._response_window = max(5.0, float(response_window_seconds))
        if escalation_cooldown_seconds is not None:
            self._escalation_cooldown = max(10.0, float(escalation_cooldown_seconds))

    def mark_invitation_sent(self) -> None:
        """Arm waiting window after a genuine companion-initiated conversational invitation."""
        if not self._enabled or self._stage >= self.MAX_STAGE:
            return
        self._pending_invitation = True
        self._pending_since = self._monotonic()

    def mark_user_replied(self) -> bool:
        """Reset gentle unanswered escalation once user engages back cleanly.

        Returns True when user had at least one unanswered stage to warmly acknowledge.
        """
        had_unanswered = self._stage > 0
        self.reset()
        return had_unanswered

    def reset(self) -> None:
        """Clear pending state and escalation stage cleanly."""
        self._pending_invitation = False
        self._pending_since = 0.0
        self._stage = 0
        self._last_prompt_at = None

    def evaluate(self, *, is_protected: bool) -> int | None:
        """Advance and return stage (1..3) if safe window elapsed, else None."""
        if not self._enabled or is_protected:
            # Never count quiet/busy/DND/sleep/focus periods toward unanswered escalation.
            if is_protected:
                self._pending_invitation = False
            return None

        if not self._pending_invitation or self._stage >= self.MAX_STAGE:
            return None

        now = self._monotonic()
        if (now - self._pending_since) < self._response_window:
            return None

        if self._last_prompt_at is not None and (now - self._last_prompt_at) < self._escalation_cooldown:
            return None

        self._stage += 1
        self._last_prompt_at = now
        self._pending_invitation = False
        logger.debug("Unanswered interaction reached gentle stage %d.", self._stage)
        return self._stage
