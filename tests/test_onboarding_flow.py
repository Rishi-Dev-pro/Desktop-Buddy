"""Tests for OnboardingController navigation, OnboardingWindow UI flow, and cancellation."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import load_default_character
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.constants import DEFAULT_BUDDY_DISPLAY_NAME, DEFAULT_CHARACTER_ID
from desktop_buddy.onboarding.controller import OnboardingController, OnboardingStep
from desktop_buddy.onboarding.profile import is_onboarding_completed
from desktop_buddy.onboarding.window import OnboardingWindow


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_onboarding_window_full_6_screen_flow_and_back_navigation(tmp_path: Path) -> None:
    """User can navigate all 6 screens, go back without losing input, and complete on Finish."""
    _ensure_qt_app()
    manager = SettingsManager(app_data_dir=tmp_path)
    controller = OnboardingController(manager)
    manifest = load_default_character()
    anim_controller = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    anim_controller.start()

    finished_payloads: list[dict] = []
    window = OnboardingWindow(
        controller,
        animation_controller=anim_controller,
        enable_transitions=False,
    )
    window.onboarding_finished.connect(finished_payloads.append)

    try:
        window.show()
        # Screen 1: Welcome
        assert controller.current_step == OnboardingStep.WELCOME
        assert window.back_button.isVisible() is False
        assert "Mochi" in window.welcome_screen.body_label.text()
        assert window.preview_surface.has_character_frame() is True

        # Screen 1 -> Screen 2 (User Name)
        window.handle_next()
        assert controller.current_step == OnboardingStep.USER_NAME
        assert window.back_button.isVisible() is True

        # Empty and whitespace-only names are rejected cleanly without advancing
        window.user_name_screen.name_input.setText("   ")
        window.handle_next()
        assert controller.current_step == OnboardingStep.USER_NAME
        assert window.user_name_screen.error_label.isVisible() is True

        # Excessively long name rejected cleanly
        window.user_name_screen.name_input.setText("X" * 40)
        window.handle_next()
        assert controller.current_step == OnboardingStep.USER_NAME
        assert window.user_name_screen.error_label.isVisible() is True

        # Valid trimmed nickname succeeds
        window.user_name_screen.name_input.setText("  Alex  ")
        window.handle_next()
        assert controller.current_step == OnboardingStep.CHOOSE_BUDDY
        assert controller.profile.user_name == "Alex"

        # Back button preserves entered nickname
        window.handle_back()
        assert controller.current_step == OnboardingStep.USER_NAME
        assert window.user_name_screen.value() == "Alex"
        window.handle_next()
        assert controller.current_step == OnboardingStep.CHOOSE_BUDDY

        # Screen 3: Choose Your Buddy (Mochi selected, coming soon slot disabled)
        assert window.choose_buddy_screen.selected_id() == DEFAULT_CHARACTER_ID
        window.handle_next()
        assert controller.current_step == OnboardingStep.NAME_BUDDY

        # Screen 4: Name Your Buddy (default is Mochi, empty rejected, custom accepted)
        assert window.name_buddy_screen.value() == DEFAULT_BUDDY_DISPLAY_NAME
        window.name_buddy_screen.buddy_name_input.setText("   ")
        window.handle_next()
        assert controller.current_step == OnboardingStep.NAME_BUDDY
        assert window.name_buddy_screen.error_label.isVisible() is True

        window.name_buddy_screen.buddy_name_input.setText("  Pebble  ")
        window.handle_next()
        assert controller.current_step == OnboardingStep.PREFERENCES

        # Screen 5: Basic Preferences (defaults: start=False, always_on_top=True, balanced)
        assert window.preferences_screen.start_with_windows_cb.isChecked() is False
        assert window.preferences_screen.always_on_top_cb.isChecked() is True
        assert window.preferences_screen.selected_interaction_preference() == "balanced"

        window.preferences_screen.start_with_windows_cb.setChecked(True)
        window.preferences_screen.always_on_top_cb.setChecked(False)
        window.preferences_screen.radio_buttons["very_interactive"].setChecked(True)
        window.handle_next()
        assert controller.current_step == OnboardingStep.MEET_BUDDY

        # Screen 6: Personalized greeting & happy animation triggered; completion still False until Finish
        assert "Alex" in window.meet_buddy_screen.heading_label.text()
        assert "Pebble" in window.meet_buddy_screen.body_label.text()
        assert window.next_button.text() == "Finish"
        assert anim_controller.current_state == "happy"
        assert is_onboarding_completed(manager.load()) is False

        # Clicking Finish persists all choices and marks completed
        window.handle_next()
        assert controller.completed is True
        assert len(finished_payloads) == 1

        saved = manager.load()
        assert saved["onboarding_completed"] is True
        assert saved["user_name"] == "Alex"
        assert saved["character_id"] == "default_buddy"
        assert saved["character_display_name"] == "Pebble"
        assert saved["start_with_windows"] is True
        assert saved["always_on_top"] is False
        assert saved["interaction_preference"] == "very_interactive"
    finally:
        window.close()
        anim_controller.shutdown()


def test_closing_onboarding_early_does_not_mark_completed(tmp_path: Path) -> None:
    """Closing OnboardingWindow before Finish leaves onboarding_completed=False."""
    _ensure_qt_app()
    manager = SettingsManager(app_data_dir=tmp_path)
    controller = OnboardingController(manager)
    canceled: list[bool] = []

    window = OnboardingWindow(controller, enable_transitions=False)
    window.onboarding_canceled.connect(lambda: canceled.append(True))

    window.show()
    window.handle_next()
    window.user_name_screen.name_input.setText("Taylor")
    window.handle_next()
    # User closes window before Finish
    window.close()

    assert canceled == [True]
    assert controller.completed is False
    saved = manager.load()
    assert is_onboarding_completed(saved) is False
    assert saved["user_name"] == ""


def test_onboarding_submit_shortcut_validates_and_advances(tmp_path: Path) -> None:
    """Pressing Enter inside name inputs validates empty entries and advances valid ones."""
    _ensure_qt_app()
    manager = SettingsManager(app_data_dir=tmp_path)
    controller = OnboardingController(manager)
    window = OnboardingWindow(controller, enable_transitions=False)

    try:
        window.show()
        window.handle_next()
        assert controller.current_step == OnboardingStep.USER_NAME

        window.user_name_screen.name_input.setText("")
        window.user_name_screen.submit_requested.emit()
        assert controller.current_step == OnboardingStep.USER_NAME
        assert window.user_name_screen.error_label.isVisible() is True

        window.user_name_screen.name_input.setText("Kai")
        window.user_name_screen.submit_requested.emit()
        assert controller.current_step == OnboardingStep.CHOOSE_BUDDY
        assert controller.profile.user_name == "Kai"
    finally:
        window.close()
