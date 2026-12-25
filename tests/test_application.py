"""Tests for Desktop Buddy application metadata, initialization, and UI."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QApplication

from desktop_buddy import APP_NAME as PACKAGE_APP_NAME
from desktop_buddy import __version__
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application, run_application
from desktop_buddy.core.constants import (
    APP_EDITION,
    APP_IDENTIFIER,
    APP_NAME,
    APP_VERSION,
    BUDDY_EDGE_MARGIN,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_SETTINGS,
    PRIMARY_PLATFORM,
    SETTINGS_SCHEMA_VERSION,
    SUPPORTED_PLATFORMS,
    get_platform_info,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.onboarding.window import OnboardingWindow
from desktop_buddy.ui.buddy_window import BuddyWindow
from desktop_buddy.ui.main_window import MainWindow
from desktop_buddy.ui.positioning import ScreenBounds, serialize_position


def test_application_metadata_constants() -> None:
    """Centralized application metadata constants should be consistent."""
    assert APP_NAME == "Desktop Buddy"
    assert PACKAGE_APP_NAME == APP_NAME
    assert APP_VERSION == "2.0.0"
    assert APP_EDITION == "Christmas × Demon Slayer Edition"
    assert __version__ == APP_VERSION
    assert APP_IDENTIFIER == "com.desktopbuddy.desktop"
    assert PRIMARY_PLATFORM == "Windows"
    assert "win32" in SUPPORTED_PLATFORMS
    assert DEFAULT_SETTINGS["schema_version"] == SETTINGS_SCHEMA_VERSION

    platform_info = get_platform_info()
    assert platform_info["primary_platform"] == "Windows"
    assert "python_version" in platform_info

    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    pyproject_data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    assert pyproject_data["project"]["version"] == APP_VERSION


def test_initialize_application_uses_temp_dir_and_creates_ui(tmp_path: Path) -> None:
    """Initialization sets Qt metadata, creates config/logs in tmp_path, and builds UI."""
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        assert context.qt_app.applicationName() == APP_NAME
        assert context.qt_app.applicationVersion() == APP_VERSION
        assert (tmp_path / "settings.json").is_file()
        assert (tmp_path / "logs" / "desktop_buddy.log").is_file()

        window = context.main_window
        assert isinstance(window, MainWindow)
        assert window.windowTitle() == APP_NAME
        assert window.title_label.text() == APP_NAME
        assert APP_VERSION in window.version_label.text()
        assert "Welcome to Desktop Buddy" in window.welcome_label.text()
    finally:
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_main_window_handles_invalid_dimensions() -> None:
    """MainWindow falls back cleanly when configured dimensions are invalid."""
    initialize_application_qt = MainWindow(
        settings={"window_width": "not-a-number", "window_height": -10},
    )
    try:
        assert initialize_application_qt.width() == DEFAULT_SETTINGS["window_width"]
        assert initialize_application_qt.height() == DEFAULT_SETTINGS["window_height"]
    finally:
        initialize_application_qt.close()


def test_run_application_event_loop_and_shutdown_logging(tmp_path: Path) -> None:
    """run_application runs the Qt event loop and logs both startup and shutdown."""
    # Ensure a QApplication exists and schedule immediate exit once exec() begins.
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    context.main_window.close()
    shutdown_logging()

    QTimer.singleShot(0, context.qt_app.quit)
    exit_code = run_application(argv=["desktop-buddy"], app_data_dir=tmp_path)

    assert exit_code == 0
    log_contents = (tmp_path / "logs" / "desktop_buddy.log").read_text(encoding="utf-8")
    assert f"Starting {APP_NAME} v{APP_VERSION}" in log_contents
    assert f"Shutting down {APP_NAME} v{APP_VERSION} (exit_code=0)" in log_contents


def test_run_application_handles_startup_error_gracefully(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Startup exceptions return exit code 1 with a clean stderr error message."""

    def raise_startup_error(*args: object, **kwargs: object) -> object:
        raise RuntimeError("simulated startup failure")

    monkeypatch.setattr(
        "desktop_buddy.core.application.initialize_application",
        raise_startup_error,
    )

    exit_code = run_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "Desktop Buddy failed to start" in captured.err
    assert "simulated startup failure" in captured.err


def test_initialize_application_positions_buddy_and_persists_across_restarts(
    tmp_path: Path,
) -> None:
    """Buddy starts at bottom-right on first run and restores saved position on restart."""
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1920, 1080),
            available_geometry=QRect(0, 0, 1920, 1040),
            is_primary=True,
        )
    ]

    first = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=lambda: screens,
    )
    try:
        assert isinstance(first.buddy_window, BuddyWindow)
        assert first.buddy_window.x() == 1920 - first.buddy_window.width() - BUDDY_EDGE_MARGIN
        assert first.buddy_window.y() == 1040 - first.buddy_window.height() - BUDDY_EDGE_MARGIN

        # Simulate completed drag emission and verify persistence via SettingsManager.
        first.buddy_window.move(310, 220)
        first.buddy_window.position_changed.emit(310, 220, "DISPLAY1")
        persisted = SettingsManager(app_data_dir=tmp_path).load()
        assert persisted["buddy_position"] == serialize_position(310, 220, "DISPLAY1")
    finally:
        first.buddy_window.close()
        first.main_window.close()
        shutdown_logging()

    second = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=lambda: screens,
    )
    try:
        assert second.buddy_window.x() == 310
        assert second.buddy_window.y() == 220
    finally:
        second.buddy_window.close()
        second.main_window.close()
        shutdown_logging()


def test_application_context_show_hide_toggle_and_always_on_top(tmp_path: Path) -> None:
    """ApplicationContext show/hide/toggle and always_on_top controls work cleanly."""
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        context.show_buddy()
        assert context.buddy_window.isVisible() is True
        assert context.settings["buddy_visible"] is True

        context.hide_buddy()
        assert context.buddy_window.isVisible() is False
        assert context.settings["buddy_visible"] is False

        restored = context.toggle_buddy_visibility()
        assert restored is True
        assert context.buddy_window.isVisible() is True

        context.set_always_on_top(False)
        assert context.buddy_window.always_on_top is False
        persisted = SettingsManager(app_data_dir=tmp_path).load()
        assert persisted["always_on_top"] is False
    finally:
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_phase_01_settings_file_remains_compatible_without_overwriting_user_keys(
    tmp_path: Path,
) -> None:
    """Pre-existing Phase 01 settings.json files migrate cleanly in memory without overwriting."""
    import json

    config_file = tmp_path / "settings.json"
    phase_01_raw = json.dumps(
        {
            "schema_version": 1,
            "log_level": "DEBUG",
            "window_width": 500,
            "window_height": 340,
        },
        indent=2,
    ) + "\n"
    config_file.write_text(phase_01_raw, encoding="utf-8")

    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        assert context.settings["log_level"] == "DEBUG"
        assert context.settings["window_width"] == 500
        assert context.settings["always_on_top"] is True
        assert context.settings["buddy_visible"] is True
        assert context.buddy_window.always_on_top is True
        assert config_file.read_text(encoding="utf-8") == phase_01_raw
    finally:
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_run_application_restores_visibility_if_saved_false_and_handles_invalid_always_on_top(
    tmp_path: Path,
) -> None:
    """Restarting recovers from saved buddy_visible=False and invalid always_on_top."""
    SettingsManager(app_data_dir=tmp_path).save(
        {"buddy_visible": False, "always_on_top": "invalid-string"}
    )
    probe_app = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    qt_app = probe_app.qt_app
    probe_app.buddy_window.close()
    probe_app.main_window.close()
    shutdown_logging()

    QTimer.singleShot(0, qt_app.quit)
    exit_code = run_application(argv=["desktop-buddy"], app_data_dir=tmp_path)

    assert exit_code == 0
    reloaded = SettingsManager(app_data_dir=tmp_path).load()
    assert reloaded["buddy_visible"] is True
    assert reloaded["buddy_position"] is not None

    log_text = (tmp_path / "logs" / "desktop_buddy.log").read_text(encoding="utf-8")
    assert "Invalid boolean setting for always_on_top" in log_text
    assert "showing buddy window on startup" in log_text


def test_close_buddy_when_hidden_quits_cleanly(tmp_path: Path) -> None:
    """Closing a hidden buddy via ApplicationContext.close_buddy quits the event loop."""
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    close_timer = QTimer(context.qt_app)
    close_timer.setSingleShot(True)
    close_timer.timeout.connect(context.close_buddy)
    failsafe_timer = QTimer(context.qt_app)
    failsafe_timer.setSingleShot(True)
    failsafe_timer.timeout.connect(lambda: context.qt_app.exit(99))
    try:
        context.show_buddy()
        context.hide_buddy()
        assert context.buddy_window.isVisible() is False

        close_timer.start(20)
        failsafe_timer.start(500)
        exit_code = context.qt_app.exec()
        assert exit_code == 0
    finally:
        close_timer.stop()
        close_timer.deleteLater()
        failsafe_timer.stop()
        failsafe_timer.deleteLater()
        context.main_window.close()
        shutdown_logging()


def test_mochi_loads_lazily_animates_all_states_and_cleans_up_on_shutdown(
    tmp_path: Path,
) -> None:
    """App loads Mochi lazily in idle, switches states into BuddySurface, drags, and shuts down cleanly."""
    from PySide6.QtCore import QEvent, QPoint, QPointF
    from PySide6.QtGui import QMouseEvent

    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1920, 1080),
            available_geometry=QRect(0, 0, 1920, 1040),
            is_primary=True,
        )
    ]

    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=lambda: screens,
    )
    try:
        assert context.animation_controller.manifest is not None
        assert context.animation_controller.manifest.display_name == "Mochi"
        assert context.current_animation_state() == "idle"
        assert context.animation_controller.player.timer_active is True
        assert context.buddy_window.surface.has_character_frame() is True

        # Lazy loading: only idle clip cached at startup.
        assert context.animation_controller.asset_loader.cached_states("default_buddy") == ("idle",)

        # Trigger every required Phase 03 animation state and verify renderer updates.
        for state in ("happy", "sad", "thinking", "sleeping", "excited", "talking", "idle"):
            assert context.set_animation_state(state, force=True) is True
            assert context.current_animation_state() == state
            assert context.buddy_window.surface.current_pixmap is context.animation_controller.current_pixmap()

        # Show pauses/resumes timer cleanly on hide/restore.
        context.show_buddy()
        assert context.animation_controller.player.timer_active is True
        context.hide_buddy()
        assert context.animation_controller.player.timer_active is False
        context.show_buddy()
        assert context.animation_controller.player.timer_active is True

        # Dragging while Mochi is animating still moves and persists position.
        start = context.buddy_window.pos()
        press_global = start + QPoint(60, 60)
        move_global = press_global + QPoint(-100, -80)
        context.buddy_window.mousePressEvent(
            QMouseEvent(
                QEvent.Type.MouseButtonPress,
                QPointF(60, 60),
                QPointF(60, 60),
                QPointF(press_global),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        context.buddy_window.mouseMoveEvent(
            QMouseEvent(
                QEvent.Type.MouseMove,
                QPointF(60, 60),
                QPointF(60, 60),
                QPointF(move_global),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        context.buddy_window.mouseReleaseEvent(
            QMouseEvent(
                QEvent.Type.MouseButtonRelease,
                QPointF(60, 60),
                QPointF(60, 60),
                QPointF(move_global),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        assert context.buddy_window.pos() == start + QPoint(-100, -80)
        persisted = SettingsManager(app_data_dir=tmp_path).load()
        assert persisted["buddy_position"]["x"] == start.x() - 100
        assert persisted["buddy_position"]["y"] == start.y() - 80
    finally:
        context.buddy_window.close()
        context.main_window.close()
        assert context.animation_controller.player.timer_active is False
        assert context.animation_controller.asset_loader.cached_states() == ()
        shutdown_logging()


def test_missing_character_falls_back_gracefully_without_crashing(tmp_path: Path) -> None:
    """Application starts safely with fallback surface if configured character is missing."""
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        character_id="missing_character",
    )
    try:
        assert context.animation_controller.manifest is None
        assert context.buddy_window.surface.has_character_frame() is False
        assert not context.buddy_window.surface.grab().isNull()
    finally:
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_first_launch_onboarding_transitions_into_configured_floating_buddy(tmp_path: Path) -> None:
    """Completing 6-screen onboarding transitions smoothly into BuddyWindow with saved settings."""
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    onboarding = context.create_onboarding_window(enable_transitions=False)
    try:
        assert context.needs_onboarding() is True
        onboarding.show()
        assert onboarding.isVisible() is True
        assert context.buddy_window.isVisible() is False
        assert onboarding.preview_surface.has_character_frame() is True

        # Screen 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> Finish
        onboarding.handle_next()
        onboarding.user_name_screen.name_input.setText("  Jordan  ")
        onboarding.handle_next()
        onboarding.handle_next()
        onboarding.name_buddy_screen.buddy_name_input.setText("  Mochi Jr  ")
        onboarding.handle_next()
        onboarding.preferences_screen.start_with_windows_cb.setChecked(True)
        onboarding.preferences_screen.always_on_top_cb.setChecked(False)
        onboarding.preferences_screen.radio_buttons["quiet"].setChecked(True)
        onboarding.handle_next()
        assert "Jordan" in onboarding.meet_buddy_screen.heading_label.text()
        assert "Mochi Jr" in onboarding.meet_buddy_screen.body_label.text()

        onboarding.handle_next()

        assert context.buddy_window.isVisible() is True
        assert context.buddy_window.windowTitle() == APP_NAME
        assert context.buddy_window.buddy_display_name == "Mochi Jr"
        assert context.buddy_window.toolTip() == "Mochi Jr"
        assert context.buddy_window.always_on_top is False
        assert context.current_animation_state() == "idle"
        active_timer = (
            context.animation_controller.rig_player.timer_active
            if context.animation_controller.is_layered_rig_active()
            else context.animation_controller.player.timer_active
        )
        assert active_timer is True

        saved = SettingsManager(app_data_dir=tmp_path).load()
        assert saved["onboarding_completed"] is True
        assert saved["user_name"] == "Jordan"
        assert saved["character_id"] == "snowman"
        assert saved["character_display_name"] == "Mochi Jr"
        assert saved["start_with_windows"] is True
        assert saved["always_on_top"] is False
        assert saved["interaction_preference"] == "quiet"
    finally:
        if onboarding.isVisible():
            onboarding.close()
        context.animation_controller.shutdown()
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_returning_launch_skips_onboarding_and_shows_buddy_directly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Returning users with onboarding_completed=True launch directly into BuddyWindow."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Sam",
            "character_id": "default_buddy",
            "character_display_name": "Pebble",
            "start_with_windows": True,
            "always_on_top": False,
            "interaction_preference": "very_interactive",
        }
    )

    observed: dict[str, object] = {}

    def fake_exec(self: QApplication) -> int:
        visible_onboarding = [
            w for w in QApplication.topLevelWidgets() if isinstance(w, OnboardingWindow) and w.isVisible()
        ]
        visible_buddies = [
            w for w in QApplication.topLevelWidgets() if isinstance(w, BuddyWindow) and w.isVisible()
        ]
        observed["onboarding_count"] = len(visible_onboarding)
        observed["buddy_count"] = len(visible_buddies)
        if visible_buddies:
            observed["display_name"] = visible_buddies[0].buddy_display_name
            observed["always_on_top"] = visible_buddies[0].always_on_top
        return 0

    monkeypatch.setattr(QApplication, "exec", fake_exec)
    exit_code = run_application(argv=["desktop-buddy"], app_data_dir=tmp_path)

    assert exit_code == 0
    assert observed["onboarding_count"] == 0
    assert observed["buddy_count"] == 1
    assert observed["display_name"] == "Pebble"
    assert observed["always_on_top"] is False


def test_pre_existing_phase_03_settings_without_onboarding_preserves_position(tmp_path: Path) -> None:
    """Existing pre-Phase-04 settings run onboarding while keeping saved position and flags."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "buddy_position": serialize_position(220, 140, "DISPLAY1"),
            "always_on_top": False,
            "buddy_visible": True,
        }
    )
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1920, 1080),
            available_geometry=QRect(0, 0, 1920, 1040),
            is_primary=True,
        )
    ]

    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=lambda: screens,
    )
    try:
        assert context.needs_onboarding() is True
        assert context.buddy_window.x() == 220
        assert context.buddy_window.y() == 140
        assert context.buddy_window.always_on_top is False
        assert context.buddy_window.buddy_display_name == DEFAULT_BUDDY_DISPLAY_NAME
    finally:
        context.animation_controller.shutdown()
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_closing_onboarding_in_run_application_exits_cleanly_without_completing(tmp_path: Path) -> None:
    """Closing the onboarding window before Finish exits run_application without completing."""
    script = (
        "from pathlib import Path\n"
        "from PySide6.QtCore import QTimer\n"
        "from PySide6.QtWidgets import QApplication\n"
        "from desktop_buddy.core.application import run_application\n"
        "from desktop_buddy.onboarding.window import OnboardingWindow\n"
        "app = QApplication(['desktop-buddy'])\n"
        "def close_active() -> None:\n"
        "    for w in QApplication.topLevelWidgets():\n"
        "        if isinstance(w, OnboardingWindow) and w.isVisible():\n"
        "            w.close()\n"
        "QTimer.singleShot(30, close_active)\n"
        f"raise SystemExit(run_application(argv=['desktop-buddy'], app_data_dir=Path({str(tmp_path)!r})))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    saved = SettingsManager(app_data_dir=tmp_path).load()
    assert saved["onboarding_completed"] is False
    log_text = (tmp_path / "logs" / "desktop_buddy.log").read_text(encoding="utf-8")
    assert "Onboarding closed before completion" in log_text
