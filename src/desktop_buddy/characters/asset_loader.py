"""Lazy, cached PNG frame loader for Desktop Buddy character animations."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtGui import QImage, QPixmap

from desktop_buddy.animation.animation_definition import AnimationClip, AnimationDefinition
from desktop_buddy.characters.models import CharacterManifest

logger = logging.getLogger("desktop_buddy.characters.assets")


class CharacterAssetLoader:
    """Loads, validates, and caches animation frames on demand per state."""

    def __init__(self, *, validate_dimensions: bool = True) -> None:
        self._validate_dimensions = bool(validate_dimensions)
        self._frame_cache: dict[Path, QPixmap] = {}
        self._clip_cache: dict[tuple[str, str], AnimationClip] = {}
        self.cache_hits: int = 0
        self.cache_misses: int = 0

    def load_frame(
        self,
        frame_path: Path,
        *,
        expected_width: int | None = None,
        expected_height: int | None = None,
    ) -> QPixmap | None:
        """Load and validate a single PNG frame, returning a cached QPixmap or None."""
        resolved = frame_path.resolve()
        if resolved in self._frame_cache:
            self.cache_hits += 1
            return self._frame_cache[resolved]

        self.cache_misses += 1
        if not resolved.is_file():
            logger.warning("Missing character frame file: %s", resolved)
            return None

        image = QImage(str(resolved))
        if image.isNull():
            logger.warning("Corrupt or unreadable character image: %s", resolved)
            return None

        if self._validate_dimensions and expected_width is not None and expected_height is not None:
            if image.width() != expected_width or image.height() != expected_height:
                logger.warning(
                    "Frame dimension mismatch at %s: expected %dx%d, got %dx%d.",
                    resolved,
                    expected_width,
                    expected_height,
                    image.width(),
                    image.height(),
                )
                return None

        pixmap = QPixmap.fromImage(image)
        if pixmap.isNull():
            logger.warning("Failed to convert image to QPixmap: %s", resolved)
            return None

        self._frame_cache[resolved] = pixmap
        return pixmap

    def load_animation(self, manifest: CharacterManifest, state: str) -> AnimationClip | None:
        """Lazily load and cache all valid frames for a single character animation state."""
        cache_key = (manifest.character_id, state)
        if cache_key in self._clip_cache:
            self.cache_hits += 1
            return self._clip_cache[cache_key]

        definition: AnimationDefinition | None = manifest.get_animation(state)
        if definition is None:
            logger.warning(
                "Requested missing animation state '%s' for character '%s'.",
                state,
                manifest.character_id,
            )
            return None

        loaded_frames: list[QPixmap] = []
        for frame_path in definition.frame_paths:
            pixmap = self.load_frame(
                frame_path,
                expected_width=manifest.canvas_width,
                expected_height=manifest.canvas_height,
            )
            if pixmap is not None:
                loaded_frames.append(pixmap)

        if not loaded_frames:
            logger.error(
                "No valid frames loaded for animation '%s' of character '%s'.",
                state,
                manifest.character_id,
            )
            return None

        clip = AnimationClip(
            name=definition.name,
            frames=tuple(loaded_frames),
            frame_duration_ms=definition.frame_duration_ms,
            loop=definition.loop,
            priority=definition.priority,
            interruptible=definition.interruptible,
            next_state=definition.next_state,
        )
        self._clip_cache[cache_key] = clip
        return clip

    def cached_states(self, character_id: str | None = None) -> tuple[str, ...]:
        """Return currently cached animation state names."""
        if character_id is None:
            return tuple(state for _, state in self._clip_cache)
        return tuple(state for cid, state in self._clip_cache if cid == character_id)

    def clear_cache(self) -> None:
        """Release cached QPixmaps and animation clips."""
        self._clip_cache.clear()
        self._frame_cache.clear()
