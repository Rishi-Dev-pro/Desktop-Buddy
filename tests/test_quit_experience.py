"""Regression tests for user-friendly Quit/Exit surfaces and centralized shutdown."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication, QPushButton

from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging


def test_interaction_menu_quit_action_visible_and_connected(tmp_path: Path) -> None:
    """Interaction menu exposes Quit and routes it through centralized shutdown."""
    SettingsManager(app_data_dir=tmp_path).update({"onboarding_completed": True})
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    real_exit = context.exit_application
    try:
        context.show_buddy()
        QApplication.processEvents()
        menu = context.interaction_menu
        assert menu is not None
        assert "quit" in menu.action_buttons
        quit_btn = menu.quit_button
        assert quit_btn.text() == "Quit Desktop Buddy"
        assert "pet" in menu.action_buttons

        calls: list[bool] = []
        context.exit_application = lambda: calls.append(True)  # type: ignore[method-assign]

        menu.open_for_anchor(context.buddy_window.geometry())
        quit_btn.click()
        assert calls == [True]

        # Repeated quit requests remain safe.
        quit_btn.click()
        assert calls == [True, True]
    finally:
        context.exit_application = real_exit  # type: ignore[method-assign]
        context.exit_application()
        shutdown_logging()


def test_settings_quit_action_invokes_centralized_shutdown(tmp_path: Path) -> None:
    """Settings Application section exposes Quit, uses centralized shutdown, and doesn't open Library."""
    SettingsManager(app_data_dir=tmp_path).update({"onboarding_completed": True})
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    real_exit = context.exit_application
    try:
        context.show_buddy()
        QApplication.processEvents()
        sw = context.settings_window
        assert sw is not None
        sw.select_tab("general")
        QApplication.processEvents()

        quit_btn = sw.quit_desktop_buddy_btn
        assert quit_btn.text() == "Quit Desktop Buddy"
        assert quit_btn is sw.quit_app_btn is sw.quit_btn

        calls: list[bool] = []
        context.exit_application = lambda: calls.append(True)  # type: ignore[method-assign]
        quit_btn.click()
        assert calls == [True]
        assert context.character_library is None or not context.character_library.isVisible()
    finally:
        context.exit_application = real_exit  # type: ignore[method-assign]
        context.exit_application()
        shutdown_logging()


def test_settings_choose_and_switch_buddy_open_character_library(tmp_path: Path) -> None:
    """Settings Choose Buddy and Switch Buddy buttons open the Character Library."""
    SettingsManager(app_data_dir=tmp_path).update({"onboarding_completed": True})
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        context.show_buddy()
        QApplication.processEvents()
        sw = context.settings_window
        assert sw is not None

        sw.select_tab("general")
        choose_btn = sw.findChild(QPushButton, "settingsChooseBuddyBtn")
        assert choose_btn is not None
        choose_btn.click()
        QApplication.processEvents()
        assert context.character_library is not None
        assert context.character_library.isVisible() is True

        context.character_library.hide()
        QApplication.processEvents()

        sw.select_tab("appearance")
        switch_btn = sw.findChild(QPushButton, "appearanceSwitchBuddyBtn")
        assert switch_btn is not None
        switch_btn.click()
        QApplication.processEvents()
        assert context.character_library.isVisible() is True
    finally:
        context.exit_application()
        shutdown_logging()


def test_repeated_exit_application_is_safe(tmp_path: Path) -> None:
    """Centralized shutdown can be invoked repeatedly without raising."""
    SettingsManager(app_data_dir=tmp_path).update({"onboarding_completed": True})
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        context.show_buddy()
        context.exit_application()
        context.exit_application()
    finally:
        shutdown_logging()


def test_companion_interactions_remain_available_with_quit_action(tmp_path: Path) -> None:
    """Adding Quit does not remove or break normal companion interactions."""
    SettingsManager(app_data_dir=tmp_path).update({"onboarding_completed": True})
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        context.show_buddy()
        menu = context.interaction_menu
        assert menu is not None
        assert set(menu.action_buttons) >= {"pet", "hug", "hello", "play", "chat", "talk", "quit"}
        context.trigger_user_interaction("pet", force=True)
        assert context.current_animation_state() == "happy"
    finally:
        context.exit_application()
        shutdown_logging()
