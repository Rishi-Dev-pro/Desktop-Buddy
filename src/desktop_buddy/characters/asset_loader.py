"""Lazy, cached PNG/GIF frame loader and shared media validator for character packs."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtGui import QImage, QImageReader, QPixmap

from desktop_buddy.animation.animation_definition import (
    AnimationClip,
    AnimationDefinition,
)
from desktop_buddy.animation.rig_models import parse_rig_definition_from_manifest
from desktop_buddy.animation.rig_renderer import RigAssetBundle
from desktop_buddy.characters.models import CharacterManifest

logger = logging.getLogger("desktop_buddy.characters.assets")

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_GIF_SIGNATURES = (b"GIF87a", b"GIF89a")
MAX_GIF_FRAMES_PER_FILE = 64


def sniff_image_format(path: Path) -> str | None:
    """Inspect file magic header bytes cleanly; returns 'png', 'gif', or None."""
    try:
        with path.open("rb") as handle:
            header = handle.read(8)
    except OSError:
        return None
    if header.startswith(_PNG_SIGNATURE):
        return "png"
    if header[:6] in _GIF_SIGNATURES:
        return "gif"
    return None


def inspect_media_file(
    path: Path,
    *,
    expected_width: int | None = None,
    expected_height: int | None = None,
    min_dim: int = 16,
    max_dim: int = 512,
    max_frames: int = MAX_GIF_FRAMES_PER_FILE,
) -> tuple[bool, str, tuple[int, int, int]]:
    """Verify file signature, decoded image format, dimensions, and frame bounds cleanly."""
    if not path.is_file():
        return False, "Missing character frame file", (0, 0, 0)

    sniffed = sniff_image_format(path)
    if sniffed is None:
        return False, "Corrupt or unreadable character image (unsupported signature)", (0, 0, 0)

    reader = QImageReader(str(path))
    reader.setAutoTransform(False)
    decoded_fmt = bytes(reader.format()).decode("ascii", errors="ignore").lower()
    if decoded_fmt != sniffed:
        return False, f"Image header/format mismatch ({sniffed} vs {decoded_fmt or 'unknown'})", (0, 0, 0)

    size = reader.size()
    if not size.isValid() or size.width() < min_dim or size.height() < min_dim:
        return False, "Image dimensions invalid or too small", (size.width(), size.height(), 0)
    if size.width() > max_dim or size.height() > max_dim:
        return False, f"Image dimensions exceed {max_dim}x{max_dim}", (size.width(), size.height(), 0)

    if expected_width is not None and expected_height is not None:
        if size.width() != expected_width or size.height() != expected_height:
            return (
                False,
                f"Frame dimension mismatch: expected {expected_width}x{expected_height}, got {size.width()}x{size.height()}",
                (size.width(), size.height(), 0),
            )

    frame_count = 0
    while True:
        img: QImage = reader.read()
        if img.isNull():
            break
        if img.width() != size.width() or img.height() != size.height():
            return False, "Corrupt image frame dimensions inside archive", (0, 0, 0)
        frame_count += 1
        if frame_count > max_frames:
            return False, f"Image frame count exceeds limit ({max_frames})", (size.width(), size.height(), frame_count)
        if not reader.supportsAnimation():
            break

    if frame_count == 0:
        return False, "Corrupt or unreadable character image", (0, 0, 0)

    return True, "", (size.width(), size.height(), frame_count)


class CharacterAssetLoader:
    """Loads, validates, and caches PNG/GIF animation frames on demand per state."""

    def __init__(self, *, validate_dimensions: bool = True) -> None:
        self._validate_dimensions = bool(validate_dimensions)
        self._frame_cache: dict[Path, QPixmap] = {}
        self._gif_cache: dict[Path, tuple[QPixmap, ...]] = {}
        self._clip_cache: dict[tuple[str, str], AnimationClip] = {}
        self._rig_cache: dict[str, RigAssetBundle] = {}
        self._rig_roots: dict[str, Path] = {}
        self._character_paths: dict[str, set[Path]] = {}
        self.cache_hits: int = 0
        self.cache_misses: int = 0

    def load_frame(
        self,
        frame_path: Path,
        *,
        expected_width: int | None = None,
        expected_height: int | None = None,
    ) -> QPixmap | None:
        """Load and validate a single PNG (or first GIF) frame cleanly."""
        resolved = frame_path.resolve()
        if resolved in self._frame_cache:
            self.cache_hits += 1
            return self._frame_cache[resolved]

        self.cache_misses += 1
        if not resolved.is_file():
            logger.warning("Missing character frame file: %s", resolved)
            return None

        sniffed = sniff_image_format(resolved)
        if sniffed is None:
            logger.warning("Corrupt or unreadable character image: %s", resolved)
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

    def _load_gif_frames(
        self,
        frame_path: Path,
        *,
        expected_width: int | None = None,
        expected_height: int | None = None,
    ) -> tuple[QPixmap, ...] | None:
        resolved = frame_path.resolve()
        if resolved in self._gif_cache:
            self.cache_hits += 1
            return self._gif_cache[resolved]

        self.cache_misses += 1
        ok, reason, _meta = inspect_media_file(
            resolved,
            expected_width=expected_width if self._validate_dimensions else None,
            expected_height=expected_height if self._validate_dimensions else None,
        )
        if not ok:
            logger.warning("%s: %s", reason, resolved)
            return None

        reader = QImageReader(str(resolved))
        reader.setAutoTransform(False)
        frames: list[QPixmap] = []
        while len(frames) < MAX_GIF_FRAMES_PER_FILE:
            img = reader.read()
            if img.isNull():
                break
            pm = QPixmap.fromImage(img)
            if pm.isNull():
                return None
            frames.append(pm)
            if not reader.supportsAnimation():
                break

        if not frames:
            logger.warning("Corrupt or unreadable character image: %s", resolved)
            return None

        seq = tuple(frames)
        self._gif_cache[resolved] = seq
        return seq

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
        used_paths = self._character_paths.setdefault(manifest.character_id, set())
        for frame_path in definition.frame_paths:
            resolved = frame_path.resolve()
            if resolved.suffix.lower() == ".gif":
                gif_frames = self._load_gif_frames(
                    resolved,
                    expected_width=manifest.canvas_width,
                    expected_height=manifest.canvas_height,
                )
                if gif_frames:
                    used_paths.add(resolved)
                    loaded_frames.extend(gif_frames)
            else:
                pixmap = self.load_frame(
                    resolved,
                    expected_width=manifest.canvas_width,
                    expected_height=manifest.canvas_height,
                )
                if pixmap is not None:
                    used_paths.add(resolved)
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

    def load_part_pixmap(
        self,
        part_path: Path,
        *,
        min_dim: int = 8,
        max_dim: int = 512,
    ) -> QPixmap | None:
        """Load and validate a rig layer or accessory PNG cleanly within dimension bounds."""
        resolved = part_path.resolve()
        if resolved in self._frame_cache:
            self.cache_hits += 1
            return self._frame_cache[resolved]

        self.cache_misses += 1
        if not resolved.is_file():
            logger.warning("Missing character rig part file: %s", resolved)
            return None

        sniffed = sniff_image_format(resolved)
        if sniffed is None:
            logger.warning("Corrupt or unsupported rig image signature: %s", resolved)
            return None

        image = QImage(str(resolved))
        if image.isNull():
            logger.warning("Corrupt or unreadable character rig image: %s", resolved)
            return None

        if image.width() < min_dim or image.height() < min_dim or image.width() > max_dim or image.height() > max_dim:
            logger.warning(
                "Rig part dimensions %dx%d out of bounds [%d..%d] at %s.",
                image.width(),
                image.height(),
                min_dim,
                max_dim,
                resolved,
            )
            return None

        pixmap = QPixmap.fromImage(image)
        if pixmap.isNull():
            logger.warning("Failed to convert rig image to QPixmap: %s", resolved)
            return None

        self._frame_cache[resolved] = pixmap
        return pixmap

    def load_rig_bundle(self, manifest: CharacterManifest) -> RigAssetBundle | None:
        """Lazily load and cache all 2.5D rig parts, variants, and seasonal attachments for ``manifest``."""
        target_root = manifest.root_dir.resolve()
        if manifest.character_id in self._rig_cache:
            if self._rig_roots.get(manifest.character_id) == target_root:
                self.cache_hits += 1
                return self._rig_cache[manifest.character_id]
            self.evict_character(manifest.character_id)

        rig = parse_rig_definition_from_manifest(
            manifest.character_id,
            rig_meta=manifest.rig_meta,
            seasonal_appearance_meta=manifest.seasonal_appearance_meta,
            canvas_width=manifest.canvas_width,
            canvas_height=manifest.canvas_height,
        )
        if rig is None:
            return None

        used_paths = self._character_paths.setdefault(manifest.character_id, set())
        images_by_path: dict[Path, QPixmap] = {}

        def _register_image(path: Path | None) -> None:
            if path is None:
                return
            resolved = path.resolve()
            if resolved in images_by_path:
                return
            pm = self.load_part_pixmap(resolved)
            if pm is not None:
                used_paths.add(resolved)
                images_by_path[resolved] = pm

        for part in rig.parts.values():
            _register_image(part.image_path)
            for vpath in part.variants.values():
                _register_image(vpath)

        for theme in rig.seasonal_themes.values():
            for att in theme.attachments.values():
                _register_image(att.image_path)

        if not images_by_path:
            logger.warning(
                "Layered rig for '%s' yielded zero valid images; falling back cleanly.",
                manifest.character_id,
            )
            return None

        bundle = RigAssetBundle(
            character_id=manifest.character_id,
            rig=rig,
            images_by_path=images_by_path,
        )
        self._rig_cache[manifest.character_id] = bundle
        self._rig_roots[manifest.character_id] = target_root
        return bundle

    def evict_character(self, character_id: str) -> None:
        """Release cached clips, rig bundles, and unreferenced pixmaps for ``character_id`` cleanly."""
        self._rig_cache.pop(character_id, None)
        self._rig_roots.pop(character_id, None)
        keys_to_drop = [key for key in self._clip_cache if key[0] == character_id]
        for key in keys_to_drop:
            del self._clip_cache[key]

        dropped_paths = self._character_paths.pop(character_id, set())
        still_referenced: set[Path] = set()
        for other_paths in self._character_paths.values():
            still_referenced.update(other_paths)

        for path in dropped_paths - still_referenced:
            self._frame_cache.pop(path, None)
            self._gif_cache.pop(path, None)

    def clear_cache(self) -> None:
        """Release all cached QPixmaps, GIF frames, rig bundles, and animation clips."""
        self._rig_cache.clear()
        self._rig_roots.clear()
        self._clip_cache.clear()
        self._frame_cache.clear()
        self._gif_cache.clear()
        self._character_paths.clear()
