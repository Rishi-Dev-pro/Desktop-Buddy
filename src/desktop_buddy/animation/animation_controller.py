"""UI-independent animation state machine, semantic fallbacks, and live switching."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap

from desktop_buddy.animation.animation_player import AnimationPlayer
from desktop_buddy.animation.animation_state import (
    AnimationState,
    normalize_animation_state,
    resolve_fallback_state,
)

if TYPE_CHECKING:
    from desktop_buddy.characters.asset_loader import CharacterAssetLoader
    from desktop_buddy.characters.models import CharacterManifest

logger = logging.getLogger("desktop_buddy.animation.controller")


class AnimationController(QObject):
    """Coordinates character animation states, priorities, fallbacks, and runtime swaps."""

    state_changed = Signal(str)
    frame_ready = Signal(object)
    state_rejected = Signal(str, str)

    def __init__(
        self,
        manifest: CharacterManifest | None,
        *,
        asset_loader: CharacterAssetLoader | None = None,
        player: AnimationPlayer | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._manifest = manifest
        if asset_loader is None:
            from desktop_buddy.characters.asset_loader import CharacterAssetLoader as _Loader

            asset_loader = _Loader()
        self._asset_loader = asset_loader
        self._player = player or AnimationPlayer(parent=self)
        self._started: bool = False
        self._current_state: str = (
            manifest.default_animation if manifest is not None else AnimationState.IDLE.value
        )

        self._player.pixmap_changed.connect(self.frame_ready.emit)
        self._player.animation_finished.connect(self._on_animation_finished)

    @property
    def manifest(self) -> CharacterManifest | None:
        """Return the active character manifest."""
        return self._manifest

    @property
    def player(self) -> AnimationPlayer:
        """Return the underlying animation player."""
        return self._player

    @property
    def asset_loader(self) -> CharacterAssetLoader:
        """Return the character asset loader."""
        return self._asset_loader

    @property
    def current_state(self) -> str:
        """Return the active animation state name."""
        return self._current_state

    @property
    def available_states(self) -> tuple[str, ...]:
        """Return the supported animation states for the active character."""
        if self._manifest is None:
            return ()
        return self._manifest.supported_states

    def current_pixmap(self) -> QPixmap | None:
        """Return the currently active character frame QPixmap, if any."""
        return self._player.current_pixmap

    def resolve_state(self, state: str | AnimationState) -> str | None:
        """Resolve a state directly or via explicit/semantic fallbacks for this manifest."""
        if self._manifest is None:
            return None
        return resolve_fallback_state(
            state,
            self._manifest.supported_states,
            explicit_fallbacks=self._manifest.state_fallbacks,
            default_state=self._manifest.default_animation,
        )

    def start(self) -> bool:
        """Load the default animation state (typically idle) and start playback."""
        if self._manifest is None:
            logger.warning("Starting AnimationController without a valid character manifest.")
            self._started = True
            self._current_state = AnimationState.IDLE.value
            self.frame_ready.emit(None)
            return False

        return self.request_state(self._manifest.default_animation, force=True)

    def switch_character(self, new_manifest: CharacterManifest) -> bool:
        """Safely swap to ``new_manifest`` in idle without timer leaks or blank frames."""
        idle_state = new_manifest.default_animation
        idle_clip = self._asset_loader.load_animation(new_manifest, idle_state)
        if idle_clip is None or idle_clip.frame_count == 0:
            logger.error(
                "Aborting character switch to '%s': default state '%s' failed to load.",
                new_manifest.character_id,
                idle_state,
            )
            return False

        old_id = self._manifest.character_id if self._manifest is not None else None
        was_started = self._started
        previous_state = self._current_state

        self._player.stop()
        self._manifest = new_manifest
        self._current_state = idle_state
        self._started = True
        self._player.play(idle_clip)

        if old_id and old_id != new_manifest.character_id:
            self._asset_loader.evict_character(old_id)

        if not was_started or previous_state != self._current_state:
            self.state_changed.emit(self._current_state)
        return True

    def request_state(self, state: str | AnimationState, *, force: bool = False) -> bool:
        """Request transition to ``state`` respecting active state, priorities, and fallbacks."""
        requested = normalize_animation_state(state)

        if self._manifest is None:
            logger.warning("Cannot switch to state '%s': no character manifest loaded.", requested)
            self.state_rejected.emit(requested, "no_manifest")
            return False

        target = self.resolve_state(requested)
        if target is None:
            logger.warning(
                "Unsupported animation state '%s' for character '%s'; keeping '%s'.",
                requested,
                self._manifest.character_id,
                self._current_state,
            )
            self.state_rejected.emit(requested, "unsupported")
            return False

        if target != requested:
            logger.debug(
                "Mapped state '%s' -> fallback '%s' for character '%s'.",
                requested,
                target,
                self._manifest.character_id,
            )

        if not force and self._started and self._current_state == target and self._player.is_playing:
            return True

        if not force and self._started and self._player.is_playing:
            current_def = self._manifest.get_animation(self._current_state)
            target_def = self._manifest.get_animation(target)
            if current_def is not None and target_def is not None:
                if not current_def.interruptible and target_def.priority < current_def.priority:
                    logger.debug(
                        "Ignoring transition '%s' (priority=%d) during uninterruptible '%s' (priority=%d).",
                        target,
                        target_def.priority,
                        self._current_state,
                        current_def.priority,
                    )
                    self.state_rejected.emit(target, "priority")
                    return False

        clip = self._asset_loader.load_animation(self._manifest, target)
        if clip is None or clip.frame_count == 0:
            logger.error(
                "Unable to play state '%s' for character '%s'; falling back cleanly.",
                target,
                self._manifest.character_id,
            )
            self.state_rejected.emit(target, "load_failed")
            default_state = self._manifest.default_animation
            if target != default_state:
                self.request_state(default_state, force=True)
                return False
            self._player.stop()
            self._started = True
            self._current_state = default_state
            self.frame_ready.emit(None)
            return False

        previous_state = self._current_state
        was_started = self._started
        self._started = True
        self._current_state = target
        self._player.play(clip)

        if not was_started or previous_state != target:
            self.state_changed.emit(target)
        return True

    def _on_animation_finished(self, finished_state: str) -> None:
        """Return cleanly to next_state or default idle when a non-looping clip ends."""
        if self._manifest is None:
            return
        finished_def = self._manifest.get_animation(finished_state)
        next_state = (
            finished_def.next_state
            if finished_def is not None and finished_def.next_state is not None
            else self._manifest.default_animation
        )
        self.request_state(next_state, force=True)

    def pause(self) -> None:
        """Pause active animation playback."""
        self._player.pause()

    def resume(self) -> None:
        """Resume paused animation playback."""
        self._player.resume()

    def restart(self) -> None:
        """Restart the current animation from frame 0."""
        self._player.restart()

    def set_speed(self, multiplier: float) -> None:
        """Adjust playback speed multiplier."""
        self._player.set_speed(multiplier)

    def shutdown(self) -> None:
        """Stop timers and release cached resources cleanly."""
        self._player.cleanup()
        self._asset_loader.clear_cache()
        self._started = False
