"""Configuration schema and defensive validation for Phase 06 activity awareness."""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from desktop_buddy.activity.monitor import MAX_POLL_INTERVAL_MS, MIN_POLL_INTERVAL_MS

logger = logging.getLogger("desktop_buddy.activity.config")

DEFAULT_ACTIVITY_AWARENESS_ENABLED: bool = True
DEFAULT_ACTIVITY_POLL_INTERVAL_MS: int = 2000
DEFAULT_INACTIVITY_THRESHOLD_SECONDS: float = 90.0
DEFAULT_EXTENDED_INACTIVITY_THRESHOLD_SECONDS: float = 300.0
DEFAULT_RETURN_GREETING_ENABLED: bool = True
DEFAULT_RETURN_GREETING_COOLDOWN_SECONDS: float = 180.0


@dataclass(frozen=True)
class ActivitySettings:
    """Validated Phase 06 activity awareness configuration values."""

    enabled: bool = DEFAULT_ACTIVITY_AWARENESS_ENABLED
    poll_interval_ms: int = DEFAULT_ACTIVITY_POLL_INTERVAL_MS
    inactivity_threshold_seconds: float = DEFAULT_INACTIVITY_THRESHOLD_SECONDS
    extended_inactivity_threshold_seconds: float = DEFAULT_EXTENDED_INACTIVITY_THRESHOLD_SECONDS
    return_greeting_enabled: bool = DEFAULT_RETURN_GREETING_ENABLED
    return_greeting_cooldown_seconds: float = DEFAULT_RETURN_GREETING_COOLDOWN_SECONDS


def _coerce_bool(raw: Any, *, key: str, default: bool, log: logging.Logger) -> bool:
    if isinstance(raw, bool):
        return raw
    log.warning("Invalid boolean value for %s (%r); using %s.", key, raw, default)
    return default


def _coerce_int(
    raw: Any,
    *,
    key: str,
    default: int,
    minimum: int,
    maximum: int,
    log: logging.Logger,
) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        log.warning("Invalid integer value for %s (%r); using %d.", key, raw, default)
        return default
    clamped = max(minimum, min(maximum, raw))
    if clamped != raw:
        log.warning("Out-of-range %s=%d clamped cleanly to %d.", key, raw, clamped)
    return clamped


def _coerce_float(
    raw: Any,
    *,
    key: str,
    default: float,
    minimum: float,
    maximum: float,
    log: logging.Logger,
) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        log.warning("Invalid numeric value for %s (%r); using %.1f.", key, raw, default)
        return default
    val = float(raw)
    if not math.isfinite(val):
        log.warning("Non-finite value for %s (%r); using %.1f.", key, raw, default)
        return default
    clamped = max(minimum, min(maximum, val))
    if clamped != val:
        log.warning("Out-of-range %s=%.2f clamped cleanly to %.2f.", key, val, clamped)
    return clamped


def parse_activity_settings(
    raw_settings: Mapping[str, Any] | None,
    *,
    app_logger: logging.Logger | None = None,
) -> ActivitySettings:
    """Validate and normalize Phase 06 activity settings cleanly with safe fallbacks."""
    log = app_logger or logger
    data = raw_settings or {}

    enabled = _coerce_bool(
        data.get("activity_awareness_enabled", DEFAULT_ACTIVITY_AWARENESS_ENABLED),
        key="activity_awareness_enabled",
        default=DEFAULT_ACTIVITY_AWARENESS_ENABLED,
        log=log,
    )
    poll_ms = _coerce_int(
        data.get("activity_poll_interval_ms", DEFAULT_ACTIVITY_POLL_INTERVAL_MS),
        key="activity_poll_interval_ms",
        default=DEFAULT_ACTIVITY_POLL_INTERVAL_MS,
        minimum=MIN_POLL_INTERVAL_MS,
        maximum=MAX_POLL_INTERVAL_MS,
        log=log,
    )
    short_s = _coerce_float(
        data.get("inactivity_threshold_seconds", DEFAULT_INACTIVITY_THRESHOLD_SECONDS),
        key="inactivity_threshold_seconds",
        default=DEFAULT_INACTIVITY_THRESHOLD_SECONDS,
        minimum=5.0,
        maximum=3600.0,
        log=log,
    )
    extended_s = _coerce_float(
        data.get(
            "extended_inactivity_threshold_seconds",
            DEFAULT_EXTENDED_INACTIVITY_THRESHOLD_SECONDS,
        ),
        key="extended_inactivity_threshold_seconds",
        default=DEFAULT_EXTENDED_INACTIVITY_THRESHOLD_SECONDS,
        minimum=10.0,
        maximum=14400.0,
        log=log,
    )
    if extended_s < short_s:
        extended_s = max(short_s, min(14400.0, short_s * 2.0))
        log.warning(
            "extended_inactivity_threshold_seconds was below short threshold; adjusted to %.1fs.",
            extended_s,
        )

    greeting_enabled = _coerce_bool(
        data.get("activity_return_greeting_enabled", DEFAULT_RETURN_GREETING_ENABLED),
        key="activity_return_greeting_enabled",
        default=DEFAULT_RETURN_GREETING_ENABLED,
        log=log,
    )
    greeting_cooldown = _coerce_float(
        data.get(
            "activity_return_greeting_cooldown_seconds",
            DEFAULT_RETURN_GREETING_COOLDOWN_SECONDS,
        ),
        key="activity_return_greeting_cooldown_seconds",
        default=DEFAULT_RETURN_GREETING_COOLDOWN_SECONDS,
        minimum=10.0,
        maximum=3600.0,
        log=log,
    )

    return ActivitySettings(
        enabled=enabled,
        poll_interval_ms=poll_ms,
        inactivity_threshold_seconds=short_s,
        extended_inactivity_threshold_seconds=extended_s,
        return_greeting_enabled=greeting_enabled,
        return_greeting_cooldown_seconds=greeting_cooldown,
    )
