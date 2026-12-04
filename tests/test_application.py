"""Tests for Desktop Buddy application metadata, initialization, and UI."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from PySide6.QtCore import QRect, QTimer

from desktop_buddy import APP_NAME as PACKAGE_APP_NAME
from desktop_buddy import __version__
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application, run_application
from desktop_buddy.core.constants import (
    APP_IDENTIFIER,
    APP_NAME,
    APP_VERSION,
    BUDDY_EDGE_MARGIN,
    DEFAULT_SETTINGS,
    PRIMARY_PLATFORM,
    SUPPORTED_PLATFORMS,
    get_platform_info,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.buddy_window import BuddyWindow
from desktop_buddy.ui.main_window import MainWindow
from desktop_buddy.ui.positioning import ScreenBounds, serialize_position


def test_application_metadata_constants() -> None:
    """Centralized application metadata constants should be consistent."""
    assert APP_NAME == "Desktop Buddy"
    assert PACKAGE_APP_NAME == APP_NAME
    assert APP_VERSION == "0.1.0"
    assert __version__ == APP_VERSION
    assert APP_IDENTIFIER == "com.desktopbuddy.desktop"
    assert PRIMARY_PLATFORM == "Windows"
    assert "win32" in SUPPORTED_PLATFORMS
    assert DEFAULT_SETTINGS["schema_version"] == 1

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
    try:
        context.show_buddy()
        context.hide_buddy()
        assert context.buddy_window.isVisible() is False

        QTimer.singleShot(20, context.close_buddy)
        QTimer.singleShot(500, lambda: context.qt_app.exit(99))
        exit_code = context.qt_app.exec()
        assert exit_code == 0
    finally:
        context.main_window.close()
        shutdown_logging()
