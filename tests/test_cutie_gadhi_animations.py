"""Animation controller and state transition tests for cutie gadhi."""

from __future__ import annotations

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import CharacterRegistry


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_cutie_gadhi_all_twelve_states_animate_with_distinct_frames() -> None:
    """Every canonical animation state loads cleanly and displays multi-frame visual change."""
    _ensure_qt_app()
    manifest = CharacterRegistry().load_manifest("cutie_gadhi", allow_fallback_to_default=False)
    assert manifest is not None

    loader = CharacterAssetLoader()
    ctrl = AnimationController(manifest, asset_loader=loader)
    try:
        assert ctrl.start() is True
        assert ctrl.current_state == "idle"

        for state in AnimationState:
            clip = loader.load_animation(manifest, state.value)
            assert clip is not None
            digests = {
                bytes(pm.toImage().convertToFormat(QImage.Format.Format_ARGB32).constBits())
                for pm in clip.frames
            }
            assert len(digests) >= 2, f"Expected animated frame variation in cutie_gadhi '{state.value}'"

            assert ctrl.request_state(state, force=True) is True
            assert ctrl.current_state == state.value
    finally:
        ctrl.shutdown()
        loader.clear_cache()


def test_cutie_gadhi_non_looping_emotions_return_to_idle_and_respect_priority() -> None:
    """Transient emotion clips auto-return to idle and higher-priority clips preempt cleanly."""
    _ensure_qt_app()
    manifest = CharacterRegistry().load_manifest("cutie_gadhi", allow_fallback_to_default=False)
    assert manifest is not None

    ctrl = AnimationController(manifest)
    try:
        assert ctrl.start() is True
        # Typing (priority 12) transitions cleanly, then excited (priority 30) preempts it
        assert ctrl.request_state(AnimationState.TYPING) is True
        assert ctrl.current_state == "typing"

        assert ctrl.request_state(AnimationState.EXCITED) is True
        assert ctrl.current_state == "excited"

        # Advance through all 4 frames -> natural completion returns cutie gadhi calmly to idle
        for _ in range(4):
            ctrl.player.advance_frame()
        assert ctrl.current_state == "idle"

        # Non-looping sad, happy & hugging also restore idle after advancing all 4 frames
        for transient in (AnimationState.SAD, AnimationState.HAPPY, AnimationState.HUGGING):
            assert ctrl.request_state(transient) is True
            assert ctrl.current_state == transient.value
            for _ in range(4):
                ctrl.player.advance_frame()
            assert ctrl.current_state == "idle"
    finally:
        ctrl.shutdown()
