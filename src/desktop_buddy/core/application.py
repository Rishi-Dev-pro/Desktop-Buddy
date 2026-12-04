"""Application lifecycle orchestration for Desktop Buddy."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import load_character_by_id
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.constants import (
    APP_NAME,
    APP_ORG_DOMAIN,
    APP_ORG_NAME,
    APP_VERSION,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
)
from desktop_buddy.logging.logger import (
    configure_logging,
    log_shutdown,
    log_startup,
    shutdown_logging,
)
from desktop_buddy.onboarding.controller import OnboardingController
from desktop_buddy.onboarding.profile import (
    is_onboarding_completed,
    load_onboarding_profile,
)
from desktop_buddy.onboarding.window import OnboardingWindow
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
    animation_controller: AnimationController
    app_data_dir: Path
    onboarding_window: OnboardingWindow | None = None

    def needs_onboarding(self) -> bool:
        """Return True when first-time onboarding has not yet been completed."""
        return not is_onboarding_completed(self.settings)

    def create_onboarding_window(self, *, enable_transitions: bool = True) -> OnboardingWindow:
        """Create and wire the 6-screen onboarding flow sharing our animation controller."""
        controller = OnboardingController(
            self.settings_manager,
            initial_settings=self.settings,
        )
        window = OnboardingWindow(
            controller,
            animation_controller=self.animation_controller,
            enable_transitions=enable_transitions,
        )
        window.onboarding_finished.connect(self.complete_onboarding_transition)
        window.onboarding_canceled.connect(self._on_onboarding_canceled)
        self.onboarding_window = window
        return window

    def complete_onboarding_transition(self, updated_settings: dict[str, Any]) -> None:
        """Apply completed onboarding choices and transition seamlessly into BuddyWindow."""
        self.settings.update(updated_settings)
        display_name = str(
            updated_settings.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME)
        )
        self.buddy_window.set_display_name(display_name)
        always_on_top = _coerce_bool_setting(
            updated_settings.get("always_on_top", True),
            default=True,
            key="always_on_top",
            app_logger=self.logger,
        )
        self.buddy_window.set_always_on_top(always_on_top)
        self.set_animation_state(AnimationState.IDLE, force=True)
        self.show_buddy()
        self.logger.info(
            "Onboarding finished; showing buddy '%s' (%s).",
            self.buddy_window.buddy_display_name,
            self.settings.get("character_id", DEFAULT_CHARACTER_ID),
        )

    def _on_onboarding_canceled(self) -> None:
        """Log incomplete onboarding dismissal without setting completion."""
        self.logger.info(
            "Onboarding closed before completion; onboarding_completed remains False."
        )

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

    def persist_buddy_position(
        self,
        x: int | None = None,
        y: int | None = None,
        screen_name: str | None = None,
    ) -> None:
        """Persist current or specified buddy window coordinates via SettingsManager."""
        pos = self.buddy_window.pos()
        resolved_x = pos.x() if x is None else int(x)
        resolved_y = pos.y() if y is None else int(y)
        resolved_screen = self.buddy_window.current_screen_name() if screen_name is None else screen_name
        payload = serialize_position(resolved_x, resolved_y, resolved_screen)
        self.persist_setting("buddy_position", payload)

    def show_buddy(self, *, persist: bool = True) -> None:
        """Show or restore the floating buddy window without stealing focus."""
        self.animation_controller.resume()
        self.buddy_window.show_buddy()
        if persist:
            self.persist_setting("buddy_visible", True)
        else:
            self.settings["buddy_visible"] = True
        self.logger.info("Buddy window shown.")

    def hide_buddy(self, *, persist: bool = True) -> None:
        """Hide the floating buddy window and pause animation timers to save resources."""
        self.buddy_window.hide_buddy()
        self.animation_controller.pause()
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

    def set_animation_state(
        self,
        state: str | AnimationState,
        *,
        force: bool = False,
    ) -> bool:
        """Request a character animation state transition."""
        return self.animation_controller.request_state(state, force=force)

    def current_animation_state(self) -> str:
        """Return the active animation state name."""
        return self.animation_controller.current_state

    def available_animations(self) -> tuple[str, ...]:
        """Return animation states supported by the loaded character."""
        return self.animation_controller.available_states

    def close_buddy(self) -> None:
        """Persist position, shut down animations, and close the floating buddy gracefully."""
        self.persist_buddy_position()
        was_hidden = not self.buddy_window.isVisible()
        self.animation_controller.shutdown()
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
    characters_dir: Path | str | None = None,
    character_id: str | None = None,
) -> ApplicationContext:
    """Initialize configuration, logging, Qt application, character engine, and windows."""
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

    raw_character_id = settings.get("character_id")
    configured_character_id = (
        raw_character_id.strip()
        if isinstance(raw_character_id, str) and raw_character_id.strip()
        else DEFAULT_CHARACTER_ID
    )
    target_character_id = character_id or configured_character_id
    manifest = load_character_by_id(target_character_id, characters_dir=characters_dir)
    asset_loader = CharacterAssetLoader()
    animation_controller = AnimationController(manifest, asset_loader=asset_loader)

    always_on_top = _coerce_bool_setting(
        settings.get("always_on_top", True),
        default=True,
        key="always_on_top",
        app_logger=app_logger,
    )
    buddy_window = BuddyWindow(
        always_on_top=always_on_top,
        screens_provider=screens_provider,
        animation_controller=animation_controller,
    )
    profile = load_onboarding_profile(settings)
    buddy_window.set_display_name(profile.character_display_name)
    if manifest is not None:
        buddy_window.apply_character_scale(manifest.default_scale)

    resolved_x, resolved_y, screen_name = buddy_window.apply_position(settings.get("buddy_position"))
    app_logger.info(
        "Positioned buddy window at (%d, %d) on screen=%s",
        resolved_x,
        resolved_y,
        screen_name or "unknown",
    )

    if animation_controller.start() and manifest is not None:
        app_logger.info(
            "Loaded character '%s' (%s), initial_state=%s",
            manifest.display_name,
            manifest.character_id,
            animation_controller.current_state,
        )
    else:
        app_logger.warning(
            "Character '%s' unavailable or failed idle load; using fallback visual.",
            target_character_id,
        )

    context = ApplicationContext(
        qt_app=qt_app,
        settings_manager=settings_manager,
        settings=settings,
        logger=app_logger,
        main_window=main_window,
        buddy_window=buddy_window,
        animation_controller=animation_controller,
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
    characters_dir: Path | str | None = None,
    character_id: str | None = None,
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
            characters_dir=characters_dir,
            character_id=character_id,
        )
        if context.settings.get("buddy_visible") is False:
            context.logger.info(
                "Buddy visibility was false in saved settings; showing buddy window on startup."
            )
            context.persist_setting("buddy_visible", True)
        if context.needs_onboarding():
            onboarding_window = context.create_onboarding_window()
            context.logger.info("First-launch onboarding started.")
            onboarding_window.show()
            onboarding_window.raise_()
            onboarding_window.activateWindow()
        else:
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
            context.animation_controller.shutdown()
            if context.onboarding_window is not None and context.onboarding_window.isVisible():
                context.onboarding_window.close()
            if context.buddy_window.isVisible():
                context.buddy_window.close()
            else:
                context.persist_buddy_position()
            log_shutdown(exit_code=exit_code, app_logger=context.logger)
        shutdown_logging()
