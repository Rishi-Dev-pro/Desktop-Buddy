"""Pomodoro-style Focus Session manager composing the shared CountdownTimer."""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from desktop_buddy.utilities.models import (
    DEFAULT_FOCUS_PRESETS,
    FocusPhase,
    FocusPreset,
)
from desktop_buddy.utilities.timer import CountdownTimer, TimerValidationError

logger = logging.getLogger("desktop_buddy.utilities.focus")


def resolve_focus_preset(
    preset_id: str,
    *,
    custom_focus_minutes: int | None = None,
    custom_break_minutes: int | None = None,
) -> FocusPreset:
    """Validate preset selection or build a validated custom focus/break configuration."""
    cleaned = str(preset_id or "classic").strip().lower()
    if cleaned not in DEFAULT_FOCUS_PRESETS:
        raise TimerValidationError(f"Unsupported focus preset: {preset_id!r}")

    base = DEFAULT_FOCUS_PRESETS[cleaned]
    if cleaned != "custom":
        return base

    focus_m = base.focus_minutes if custom_focus_minutes is None else custom_focus_minutes
    break_m = base.break_minutes if custom_break_minutes is None else custom_break_minutes

    if isinstance(focus_m, bool) or not isinstance(focus_m, int) or focus_m < 1 or focus_m > 240:
        raise TimerValidationError("Custom focus duration must be 1 to 240 minutes.")
    if isinstance(break_m, bool) or not isinstance(break_m, int) or break_m < 1 or break_m > 120:
        raise TimerValidationError("Custom break duration must be 1 to 120 minutes.")

    return FocusPreset(
        preset_id="custom",
        display_name=f"Custom ({focus_m} / {break_m})",
        focus_minutes=focus_m,
        break_minutes=break_m,
    )


class FocusSessionManager(QObject):
    """Coordinates focus -> break -> next focus cycles using the shared CountdownTimer."""

    phase_changed = Signal(str)
    tick = Signal(float)
    focus_started = Signal(object)  # FocusPreset
    focus_encouragement_due = Signal()
    focus_completed = Signal(int)  # completed_sessions total
    break_started = Signal(int)  # break_minutes
    break_completed = Signal()
    session_ended = Signal()

    def __init__(
        self,
        *,
        timer: CountdownTimer | None = None,
        monotonic_fn: Callable[[], float] | None = None,
        wall_time_fn: Callable[[], float] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._timer = timer or CountdownTimer(
            monotonic_fn=monotonic_fn,
            wall_time_fn=wall_time_fn,
            parent=self,
        )
        self._phase: FocusPhase = FocusPhase.IDLE
        self._paused_from: FocusPhase | None = None
        self._active_preset: FocusPreset = DEFAULT_FOCUS_PRESETS["classic"]
        self._auto_continue_cycles: bool = False
        self._completed_sessions: int = 0
        self._encouragement_sent_this_round: bool = False

        self._timer.tick.connect(self._on_timer_tick)
        self._timer.completed.connect(self._on_timer_completed)

    @property
    def timer(self) -> CountdownTimer:
        """Return underlying shared CountdownTimer instance."""
        return self._timer

    @property
    def phase(self) -> FocusPhase:
        """Return active focus lifecycle phase."""
        return self._phase

    @property
    def is_active(self) -> bool:
        """Return True during focus, break, or paused session states."""
        return self._phase in {FocusPhase.FOCUS, FocusPhase.BREAK, FocusPhase.PAUSED}

    @property
    def is_in_focus_work(self) -> bool:
        """Return True when actively focusing (or paused inside a focus round)."""
        return self._phase == FocusPhase.FOCUS or (
            self._phase == FocusPhase.PAUSED and self._paused_from == FocusPhase.FOCUS
        )

    @property
    def active_preset(self) -> FocusPreset:
        """Return current preset/custom duration configuration."""
        return self._active_preset

    @property
    def completed_sessions(self) -> int:
        """Return total completed focus sessions in this session."""
        return self._completed_sessions

    @property
    def auto_continue_cycles(self) -> bool:
        """Return whether continuous focus cycles are enabled."""
        return self._auto_continue_cycles

    def set_auto_continue_cycles(self, enabled: bool) -> None:
        """Update auto-continue preference cleanly without interrupting an active round."""
        self._auto_continue_cycles = bool(enabled)

    def remaining_seconds(self) -> float:
        """Return exact remaining seconds for active focus or break phase."""
        return self._timer.remaining_seconds()

    def start_session(
        self,
        preset_id: str = "classic",
        *,
        custom_focus_minutes: int | None = None,
        custom_break_minutes: int | None = None,
        auto_continue_cycles: bool = False,
    ) -> FocusPreset:
        """Validate preset and start a focus countdown using the composed timer."""
        preset = resolve_focus_preset(
            preset_id,
            custom_focus_minutes=custom_focus_minutes,
            custom_break_minutes=custom_break_minutes,
        )
        self._active_preset = preset
        self._auto_continue_cycles = bool(auto_continue_cycles)
        self._start_focus_round()
        return preset

    def start_next_focus(self) -> bool:
        """Begin another focus cycle using the current preset."""
        if self._phase not in {FocusPhase.BREAK, FocusPhase.COMPLETED, FocusPhase.IDLE}:
            return False
        self._start_focus_round()
        return True

    def restart_session(self) -> bool:
        """Restart the active focus preset from the beginning of a focus round."""
        self._start_focus_round()
        return True

    def pause(self) -> bool:
        """Pause active focus or break countdown accurately."""
        if self._phase not in {FocusPhase.FOCUS, FocusPhase.BREAK}:
            return False
        if not self._timer.pause():
            return False
        self._paused_from = self._phase
        self._set_phase(FocusPhase.PAUSED)
        return True

    def resume(self) -> bool:
        """Resume paused focus or break countdown cleanly."""
        if self._phase != FocusPhase.PAUSED or self._paused_from is None:
            return False
        if not self._timer.resume():
            return False
        target = self._paused_from
        self._paused_from = None
        self._set_phase(target)
        return True

    def skip_break(self, *, start_next_focus: bool = True) -> bool:
        """Skip an active break and optionally begin the next focus session immediately."""
        paused_break = self._phase == FocusPhase.PAUSED and self._paused_from == FocusPhase.BREAK
        if self._phase != FocusPhase.BREAK and not paused_break:
            return False
        self._timer.cancel()
        self._paused_from = None
        if start_next_focus:
            self._start_focus_round()
        else:
            self._set_phase(FocusPhase.COMPLETED)
            self.break_completed.emit()
        return True

    def end_early(self) -> bool:
        """Stop an active focus/break session cleanly while preserving completed count."""
        if not self.is_active:
            return False
        self._timer.cancel()
        self._paused_from = None
        self._set_phase(FocusPhase.IDLE)
        self.session_ended.emit()
        return True

    def check(self) -> None:
        """Forward explicit clock check to underlying shared timer."""
        self._timer.check()

    def shutdown(self) -> None:
        """Clean up composed timer cleanly during application shutdown."""
        self._timer.shutdown()

    def _start_focus_round(self) -> None:
        self._paused_from = None
        self._encouragement_sent_this_round = False
        self._set_phase(FocusPhase.FOCUS)
        self._timer.start(
            self._active_preset.focus_minutes * 60.0,
            label=f"Focus: {self._active_preset.display_name}",
        )
        self.focus_started.emit(self._active_preset)

    def _start_break_round(self) -> None:
        self._paused_from = None
        self._set_phase(FocusPhase.BREAK)
        self._timer.start(
            self._active_preset.break_minutes * 60.0,
            label="Focus Break",
        )
        self.break_started.emit(self._active_preset.break_minutes)

    def _on_timer_tick(self, remaining_s: float) -> None:
        self.tick.emit(remaining_s)
        if (
            self._phase == FocusPhase.FOCUS
            and not self._encouragement_sent_this_round
            and self._active_preset.focus_minutes >= 10
        ):
            total = self._active_preset.focus_minutes * 60.0
            if remaining_s > 60.0 and remaining_s <= (total * 0.5):
                self._encouragement_sent_this_round = True
                self.focus_encouragement_due.emit()

    def _on_timer_completed(self, _label: str) -> None:
        if self._phase == FocusPhase.FOCUS:
            self._completed_sessions += 1
            self.focus_completed.emit(self._completed_sessions)
            self._start_break_round()
        elif self._phase == FocusPhase.BREAK:
            if self._auto_continue_cycles:
                self.break_completed.emit()
                self._start_focus_round()
            else:
                self._set_phase(FocusPhase.COMPLETED)
                self.break_completed.emit()

    def _set_phase(self, new_phase: FocusPhase) -> None:
        if new_phase != self._phase:
            self._phase = new_phase
            self.phase_changed.emit(new_phase.value)
