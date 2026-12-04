"""Immutable animation definition and loaded frame clip models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QPixmap


@dataclass(frozen=True)
class AnimationDefinition:
    """Validated metadata and frame paths for one character animation."""

    name: str
    frame_paths: tuple[Path, ...]
    frame_duration_ms: int
    loop: bool = True
    priority: int = 0
    interruptible: bool = True
    next_state: str | None = None
    fallback_state: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Animation name must be non-empty.")
        if self.frame_duration_ms <= 0:
            raise ValueError("frame_duration_ms must be positive.")
        if self.priority < 0:
            raise ValueError("priority must be non-negative.")


@dataclass(frozen=True)
class AnimationClip:
    """Decoded, ready-to-play animation frame sequence."""

    name: str
    frames: tuple[QPixmap, ...]
    frame_duration_ms: int
    loop: bool = True
    priority: int = 0
    interruptible: bool = True
    next_state: str | None = None

    @property
    def frame_count(self) -> int:
        """Return the number of frames in this clip."""
        return len(self.frames)
