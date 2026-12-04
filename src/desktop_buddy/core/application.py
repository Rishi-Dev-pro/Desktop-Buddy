"""Application lifecycle orchestration for Desktop Buddy."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QApplication

from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.constants import (
    APP_NAME,
    APP_ORG_DOMAIN,
    APP_ORG_NAME,
    APP_VERSION,
)
from desktop_buddy.logging.logger import (
    configure_logging,
    log_shutdown,
    log_startup,
    shutdown_logging,
)
from desktop_buddy.ui.buddy_window import BuddyWindow
from desktop_buddy.ui.main_window import MainWindow
from desktop_buddy.ui.positioning import ScreenBounds, serialize_position
from desktop_buddy.utils.paths import get_app_data_dir


@dataclass
class ApplicationContext:
    """Holds initialized runtime components and lifecycle controllers."""

    qt_app: QApplication
    settings_manager: SettingsManager
    settings: dict[str, Any]
    logger: logging.Logger
    main_window: MainWindow
    buddy_window: BuddyWindow
    app_data_dir: Path

    def persist_setting(self, key: str, value: Any) -> None:
        """Persist a single runtime setting cleanly without crashing on I/O errors."""
        self.settings[key] = value
        try:
            self.settings_manager.set(key, value)
        except OSError as exc:
            self.logger.warning(
                "Failed to persist setting %s (%s).",
                key,
                type(exc).__name__,
            )

    def persist_buddy_position(self, x: int | None = None, y: int | None = None, screen_name: str | None = None) -> None:
        """Persist current or specified buddy window coordinates via SettingsManager."""
        pos = self.buddy_window.pos()
        resolved_x = pos.x() if x is None else int(x)
        resolved_y = pos.y() if y is None else int(y)
        resolved_screen = self.buddy_window.current_screen_name() if screen_name is None else screen_name
        payload = serialize_position(resolved_x, resolved_y, resolved_screen)
        self.persist_setting("buddy_position", payload)

    def show_buddy(self, *, persist: bool = True) -> None:
        """Show or restore the floating buddy window without stealing focus."""
        self.buddy_window.show_buddy()
        if persist:
            self.persist_setting("buddy_visible", True)
        else:
            self.settings["buddy_visible"] = True
        self.logger.info("Buddy window shown.")

    def hide_buddy(self, *, persist: bool = True) -> None:
        """Hide the floating buddy window while keeping the session running."""
        self.buddy_window.hide_buddy()
        if persist:
            self.persist_setting("buddy_visible", False)
        else:
            self.settings["buddy_visible"] = False
        self.logger.info("Buddy window hidden.")

    def toggle_buddy_visibility(self) -> bool:
        """Toggle buddy visibility and return the resulting visible state."""
        if self.buddy_window.isVisible():
            self.hide_buddy()
            return False
        self.show_buddy()
        return True

    def set_always_on_top(self, enabled: bool) -> None:
        """Update always-on-top window flag and persist preference."""
        desired = bool(enabled)
        self.buddy_window.set_always_on_top(desired)
        self.persist_setting("always_on_top", desired)
        self.logger.info("Buddy always_on_top set to %s.", desired)

    def close_buddy(self) -> None:
        """Persist position and close the floating buddy gracefully."""
        self.persist_buddy_position()
        was_hidden = not self.buddy_window.isVisible()
        self.buddy_window.close()
        if was_hidden:
            self.qt_app.quit()


def _get_or_create_qt_application(argv: Sequence[str] | None = None) -> QApplication:
    """Return the active QApplication or create and configure a new instance."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        qt_app = existing
    else:
        qt_app = QApplication(list(argv) if argv is not None else sys.argv)

    qt_app.setApplicationName(APP_NAME)
    qt_app.setApplicationVersion(APP_VERSION)
    qt_app.setOrganizationName(APP_ORG_NAME)
    qt_app.setOrganizationDomain(APP_ORG_DOMAIN)
    return qt_app


def _coerce_bool_setting(value: Any, *, default: bool, key: str, app_logger: logging.Logger) -> bool:
    """Validate boolean settings while tolerating manual config edits."""
    if isinstance(value, bool):
        return value
    app_logger.warning("Invalid boolean setting for %s; using %s.", key, default)
    return default


def initialize_application(
    argv: Sequence[str] | None = None,
    *,
    app_data_dir: Path | str | None = None,
    enable_console_logging: bool = False,
    screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
) -> ApplicationContext:
    """Initialize configuration, logging, Qt application, and windows."""
    resolved_data_dir = get_app_data_dir(app_data_dir)
    settings_manager = SettingsManager(app_data_dir=resolved_data_dir)

    # Configure logging before reading settings so malformed-config warnings are captured.
    app_logger = configure_logging(
        app_data_dir=resolved_data_dir,
        enable_console=enable_console_logging,
    )
    settings = settings_manager.load()

    configured_level = settings.get("log_level", "INFO")
    if configured_level != "INFO":
        app_logger = configure_logging(
            app_data_dir=resolved_data_dir,
            level=configured_level,
            enable_console=enable_console_logging,
        )

    log_startup(app_logger)

    qt_app = _get_or_create_qt_application(argv)
    main_window = MainWindow(settings=settings)

    always_on_top = _coerce_bool_setting(
        settings.get("always_on_top", True),
        default=True,
        key="always_on_top",
        app_logger=app_logger,
    )
    buddy_window = BuddyWindow(
        always_on_top=always_on_top,
        screens_provider=screens_provider,
    )
    resolved_x, resolved_y, screen_name = buddy_window.apply_position(settings.get("buddy_position"))
    app_logger.info(
        "Positioned buddy window at (%d, %d) on screen=%s",
        resolved_x,
        resolved_y,
        screen_name or "unknown",
    )

    context = ApplicationContext(
        qt_app=qt_app,
        settings_manager=settings_manager,
        settings=settings,
        logger=app_logger,
        main_window=main_window,
        buddy_window=buddy_window,
        app_data_dir=resolved_data_dir,
    )

    buddy_window.position_changed.connect(
        lambda x, y, name: context.persist_buddy_position(x, y, name)
    )
    buddy_window.closed.connect(lambda: context.persist_buddy_position())

    return context


def run_application(
    argv: Sequence[str] | None = None,
    *,
    app_data_dir: Path | str | None = None,
    enable_console_logging: bool = False,
    screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
) -> int:
    """Initialize Desktop Buddy, show the floating buddy, and start the Qt loop."""
    context: ApplicationContext | None = None
    exit_code = 1

    try:
        context = initialize_application(
            argv=argv,
            app_data_dir=app_data_dir,
            enable_console_logging=enable_console_logging,
            screens_provider=screens_provider,
        )
        if context.settings.get("buddy_visible") is False:
            context.logger.info(
                "Buddy visibility was false in saved settings; showing buddy window on startup."
            )
        context.show_buddy()
        exit_code = int(context.qt_app.exec())
        return exit_code
    except Exception as exc:
        if context is not None:
            context.logger.exception("Unhandled runtime error in %s: %s", APP_NAME, type(exc).__name__)
        else:
            existing_logger = logging.getLogger("desktop_buddy")
            if existing_logger.handlers:
                existing_logger.exception("Startup failure in %s: %s", APP_NAME, type(exc).__name__)
        print(f"Error: {APP_NAME} failed to start ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 1
    finally:
        if context is not None:
            if context.buddy_window.isVisible():
                context.buddy_window.close()
            else:
                context.persist_buddy_position()
            log_shutdown(exit_code=exit_code, app_logger=context.logger)
        shutdown_logging()
