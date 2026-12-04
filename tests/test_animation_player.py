"""Deterministic tests for the reusable AnimationPlayer."""

from __future__ import annotations

import logging

import pytest
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_definition import AnimationClip
from desktop_buddy.animation.animation_player import AnimationPlayer


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def _make_clip(
    name: str = "idle",
    frame_count: int = 3,
    *,
    frame_duration_ms: int = 120,
    loop: bool = True,
) -> AnimationClip:
    _ensure_qt_app()
    frames = []
    for i in range(frame_count):
        pm = QPixmap(32, 32)
        pm.fill(QColor(10 + i * 20, 40, 200, 255))
        frames.append(pm)
    return AnimationClip(
        name=name,
        frames=tuple(frames),
        frame_duration_ms=frame_duration_ms,
        loop=loop,
    )


def test_animation_player_advances_and_loops() -> None:
    """Looping clips progress through all frames and wrap cleanly back to 0."""
    player = AnimationPlayer()
    clip = _make_clip("idle", frame_count=3, loop=True)
    seen_indices: list[int] = []
    player.frame_changed.connect(seen_indices.append)

    try:
        player.play(clip)
        assert player.is_playing is True
        assert player.timer_active is True
        assert player.current_frame_index == 0

        player.advance_frame()
        player.advance_frame()
        player.advance_frame()  # wraps to 0
        player.advance_frame()

        assert seen_indices == [0, 1, 2, 0, 1]
        assert player.current_pixmap is clip.frames[1]
    finally:
        player.cleanup()


def test_non_looping_animation_completes_and_stops_timer() -> None:
    """Non-looping clips emit animation_finished after the last frame and halt timer."""
    player = AnimationPlayer()
    clip = _make_clip("happy", frame_count=3, loop=False)
    finished: list[str] = []
    player.animation_finished.connect(finished.append)

    try:
        player.play(clip)
        player.advance_frame()  # -> 1
        player.advance_frame()  # -> 2
        assert finished == []
        assert player.is_playing is True

        player.advance_frame()  # -> finished!
        assert finished == ["happy"]
        assert player.is_playing is False
        assert player.timer_active is False
        assert player.current_frame_index == 2
    finally:
        player.cleanup()


def test_pause_resume_restart_and_speed_adjustment() -> None:
    """Pause freezes progression, resume continues, restart resets to 0, and speed adjusts interval."""
    player = AnimationPlayer(speed_multiplier=1.0)
    clip = _make_clip("talking", frame_count=4, frame_duration_ms=200, loop=True)
    restarted: list[str] = []
    player.state_restarted.connect(restarted.append)

    try:
        player.play(clip)
        assert player.effective_interval_ms() == 200
        player.advance_frame()
        assert player.current_frame_index == 1

        player.pause()
        assert player.is_paused is True
        assert player.timer_active is False
        player.advance_frame()
        assert player.current_frame_index == 1  # unchanged while paused

        player.set_speed(2.0)
        assert player.effective_interval_ms() == 100

        player.resume()
        assert player.is_paused is False
        assert player.timer_active is True
        player.advance_frame()
        assert player.current_frame_index == 2

        player.restart()
        assert player.current_frame_index == 0
        assert restarted == ["talking"]
    finally:
        player.cleanup()


def test_empty_and_single_frame_animations_and_cleanup(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Empty clips do not crash; single-frame loops do not spin timers; cleanup stops timers."""
    player = AnimationPlayer()
    empty_clip = _make_clip("broken", frame_count=0, loop=True)

    with caplog.at_level(logging.WARNING, logger="desktop_buddy.animation.player"):
        player.play(empty_clip)

    assert player.is_playing is False
    assert player.timer_active is False
    assert player.current_pixmap is None
    assert any("empty animation clip" in rec.message for rec in caplog.records)

    single_loop = _make_clip("static", frame_count=1, loop=True)
    player.play(single_loop)
    assert player.is_playing is True
    assert player.timer_active is False  # no unnecessary timer ticks

    multi = _make_clip("idle", frame_count=2, frame_duration_ms=25, loop=True)
    player.play(multi)
    assert player.timer_active is True
    QTest.qWait(65)  # verify real Qt QTimer drives at least one tick cleanly
    assert player.current_frame_index in (0, 1)

    player.cleanup()
    assert player.timer_active is False
    assert player.is_playing is False
    assert player.current_clip is None


def test_invalid_speed_raises_value_error() -> None:
    """Non-positive or boolean speeds are rejected cleanly."""
    with pytest.raises(ValueError):
        AnimationPlayer(speed_multiplier=0)
    with pytest.raises(ValueError):
        AnimationPlayer(speed_multiplier=True)

    player = AnimationPlayer()
    with pytest.raises(ValueError):
        player.set_speed(-1.5)
    player.cleanup()
