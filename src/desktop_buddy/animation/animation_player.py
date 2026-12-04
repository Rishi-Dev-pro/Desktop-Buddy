"""Qt-native frame-based animation player with pause, resume, speed, and cleanup."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QPixmap

from desktop_buddy.animation.animation_definition import AnimationClip

logger = logging.getLogger("desktop_buddy.animation.player")


class AnimationPlayer(QObject):
    """Plays decoded ``AnimationClip`` sequences on the Qt event loop without threads."""

    frame_changed = Signal(int)
    pixmap_changed = Signal(object)
    animation_finished = Signal(str)
    state_restarted = Signal(str)

    def __init__(
        self,
        *,
        speed_multiplier: float = 1.0,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._speed_multiplier = self._validate_speed(speed_multiplier)
        self._clip: AnimationClip | None = None
        self._current_index: int = 0
        self._playing: bool = False
        self._paused: bool = False

        self._timer = QTimer(self)
        self._timer.setTimerType(self._timer.timerType())
        self._timer.timeout.connect(self.advance_frame)

    @staticmethod
    def _validate_speed(speed_multiplier: float) -> float:
        if isinstance(speed_multiplier, bool) or not isinstance(speed_multiplier, (int, float)) or speed_multiplier <= 0:
            raise ValueError("speed_multiplier must be a positive number.")
        return float(speed_multiplier)

    @property
    def current_clip(self) -> AnimationClip | None:
        """Return the currently bound animation clip."""
        return self._clip

    @property
    def current_frame_index(self) -> int:
        """Return the current zero-based frame index."""
        return self._current_index

    @property
    def current_pixmap(self) -> QPixmap | None:
        """Return the active frame QPixmap or None if no valid frames are loaded."""
        if self._clip is None or not (0 <= self._current_index < self._clip.frame_count):
            return None
        return self._clip.frames[self._current_index]

    @property
    def is_playing(self) -> bool:
        """Return True while playback is active (even if currently paused)."""
        return self._playing

    @property
    def is_paused(self) -> bool:
        """Return True when playback is paused."""
        return self._paused

    @property
    def timer_active(self) -> bool:
        """Return whether the internal QTimer is currently running."""
        return self._timer.isActive()

    @property
    def speed_multiplier(self) -> float:
        """Return current playback speed multiplier."""
        return self._speed_multiplier

    def effective_interval_ms(self) -> int:
        """Compute timer interval in milliseconds for the active clip and speed."""
        if self._clip is None:
            return 0
        return max(16, round(self._clip.frame_duration_ms / self._speed_multiplier))

    def set_speed(self, multiplier: float) -> None:
        """Adjust playback speed cleanly and update active timer interval if running."""
        self._speed_multiplier = self._validate_speed(multiplier)
        if self._timer.isActive():
            self._timer.setInterval(self.effective_interval_ms())

    def _should_run_timer(self, clip: AnimationClip) -> bool:
        return clip.frame_count > 1 or not clip.loop

    def play(self, clip: AnimationClip) -> None:
        """Start playing ``clip`` from frame 0, cleanly stopping any prior timer."""
        self._timer.stop()

        if clip.frame_count == 0:
            logger.warning("Attempted to play empty animation clip '%s'.", clip.name)
            self._clip = None
            self._current_index = 0
            self._playing = False
            self._paused = False
            self.pixmap_changed.emit(None)
            return

        self._clip = clip
        self._current_index = 0
        self._playing = True
        self._paused = False

        self.frame_changed.emit(0)
        self.pixmap_changed.emit(clip.frames[0])

        if self._should_run_timer(clip):
            self._timer.setInterval(self.effective_interval_ms())
            self._timer.start()

    def advance_frame(self) -> None:
        """Advance playback by one frame (also directly callable in deterministic tests)."""
        if not self._playing or self._paused or self._clip is None or self._clip.frame_count == 0:
            return

        next_index = self._current_index + 1
        if next_index < self._clip.frame_count:
            self._current_index = next_index
            self.frame_changed.emit(self._current_index)
            self.pixmap_changed.emit(self._clip.frames[self._current_index])
            return

        if self._clip.loop:
            self._current_index = 0
            self.frame_changed.emit(0)
            self.pixmap_changed.emit(self._clip.frames[0])
            return

        finished_name = self._clip.name
        self._timer.stop()
        self._playing = False
        self._paused = False
        self.animation_finished.emit(finished_name)

    def pause(self) -> None:
        """Pause frame progression while retaining the current frame."""
        if self._playing and not self._paused:
            self._timer.stop()
            self._paused = True

    def resume(self) -> None:
        """Resume paused playback from the current frame."""
        if self._playing and self._paused and self._clip is not None:
            self._paused = False
            if self._should_run_timer(self._clip):
                self._timer.setInterval(self.effective_interval_ms())
                self._timer.start()

    def restart(self) -> None:
        """Restart the current clip from frame 0."""
        if self._clip is None or self._clip.frame_count == 0:
            return

        self._timer.stop()
        self._current_index = 0
        self._playing = True
        self._paused = False

        self.frame_changed.emit(0)
        self.pixmap_changed.emit(self._clip.frames[0])
        self.state_restarted.emit(self._clip.name)

        if self._should_run_timer(self._clip):
            self._timer.setInterval(self.effective_interval_ms())
            self._timer.start()

    def stop(self) -> None:
        """Stop playback and halt the internal timer cleanly."""
        self._timer.stop()
        self._playing = False
        self._paused = False

    def cleanup(self) -> None:
        """Release timer and frame references on shutdown."""
        self.stop()
        self._clip = None
        self._current_index = 0
