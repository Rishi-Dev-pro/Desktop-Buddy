"""Application lifecycle orchestration for Desktop Buddy."""

from __future__ import annotations

import logging
import sys
from collections.abc import Sequence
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
from desktop_buddy.ui.main_window import MainWindow
from desktop_buddy.utils.paths import get_app_data_dir


@dataclass
class ApplicationContext:
    """Holds initialized Phase 01 runtime components."""

    qt_app: QApplication
    settings_manager: SettingsManager
    settings: dict[str, Any]
    logger: logging.Logger
    main_window: MainWindow
    app_data_dir: Path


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


def initialize_application(
    argv: Sequence[str] | None = None,
    *,
    app_data_dir: Path | str | None = None,
    enable_console_logging: bool = False,
) -> ApplicationContext:
    """Initialize configuration, logging, Qt application, and the welcome window."""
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

    return ApplicationContext(
        qt_app=qt_app,
        settings_manager=settings_manager,
        settings=settings,
        logger=app_logger,
        main_window=main_window,
        app_data_dir=resolved_data_dir,
    )


def run_application(
    argv: Sequence[str] | None = None,
    *,
    app_data_dir: Path | str | None = None,
    enable_console_logging: bool = False,
) -> int:
    """Initialize Desktop Buddy, show the welcome window, and start the Qt loop."""
    context: ApplicationContext | None = None
    exit_code = 1

    try:
        context = initialize_application(
            argv=argv,
            app_data_dir=app_data_dir,
            enable_console_logging=enable_console_logging,
        )
        context.main_window.show()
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
            log_shutdown(exit_code=exit_code, app_logger=context.logger)
        shutdown_logging()
