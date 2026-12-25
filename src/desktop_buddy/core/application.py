"""Application lifecycle orchestration for Desktop Buddy."""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QRect, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from desktop_buddy.activity import (
    ActivityMonitor,
    ActivitySettings,
    ActivityStateManager,
    parse_activity_settings,
)
from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import (
    CharacterRegistry,
    library_collection_for,
)
from desktop_buddy.config import (
    AppDataOverview,
    BackupPreview,
    ResetResult,
    RestoreResult,
    SettingsManager,
    clear_companion_memory_data,
    clear_tasks_data,
    create_backup_archive,
    inspect_app_data_overview,
    inspect_backup_archive,
    remove_all_custom_characters,
    reset_all_application_data,
    reset_settings_to_defaults,
    restore_backup_archive,
    section_default_updates,
    validate_settings_dict,
)
from desktop_buddy.core.constants import (
    APP_IDENTIFIER,
    APP_NAME,
    APP_ORG_DOMAIN,
    APP_ORG_NAME,
    APP_VERSION,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    DEFAULT_PERSONALITY_PROFILE,
    ONLINE_INTELLIGENCE_ENABLED,
)
from desktop_buddy.interaction import (
    ConversationHistoryStore,
    InteractionCategory,
    InteractionContextManager,
    InteractionController,
    InteractionEvent,
    InteractionReaction,
    InteractionSource,
)
from desktop_buddy.interaction.companion_memory import (
    COMPANION_MEMORY_FILENAME,
    CompanionMemoryItem,
    CompanionMemoryStore,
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
from desktop_buddy.personality import (
    RELATIONSHIP_STATE_FILENAME,
    NodeBridgeConfig,
    NodePersonalityBridge,
    resolve_personality_routing,
)
from desktop_buddy.ui.buddy_window import BuddyWindow
from desktop_buddy.ui.character_library import BuddyCharacterLibrary
from desktop_buddy.ui.chat_window import BuddyChatWindow
from desktop_buddy.ui.interaction_menu import BuddyInteractionMenu
from desktop_buddy.ui.main_window import MainWindow
from desktop_buddy.ui.positioning import ScreenBounds, serialize_position
from desktop_buddy.ui.settings_window import BuddySettingsWindow
from desktop_buddy.ui.speech_bubble import SpeechBubble
from desktop_buddy.ui.theme import winter_global_qss
from desktop_buddy.ui.tray_icon import BuddyTrayController
from desktop_buddy.ui.utility_panel import BuddyUtilityPanel
from desktop_buddy.utilities import (
    AlarmScheduler,
    BreakReminderManager,
    CountdownTimer,
    FocusSessionManager,
    TaskManager,
    UtilitySettings,
    parse_utility_settings,
)
from desktop_buddy.utilities.break_reminder import is_in_quiet_hours
from desktop_buddy.utils.paths import get_app_data_dir, get_app_icon_path
from desktop_buddy.voice import VoiceBackendProtocol, VoiceSpeechManager
from desktop_buddy.windows import (
    CredentialResult,
    DesktopNotificationManager,
    GroqCredentialStore,
    NotificationPayload,
    SingleInstanceGuard,
    SoundEffectPlayer,
    StartupOperationResult,
    StartupStatus,
    WindowsStartupManager,
)

# Tray-host availability can lag behind process start at sign-in/autostart, so retry a
# bounded number of times instead of permanently running without any tray Exit menu.
_TRAY_RETRY_LIMIT = 10
_TRAY_RETRY_INTERVAL_MS = 3000


def _parse_cli_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse safe Desktop Buddy CLI flags without interfering with Qt arguments."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--app-data-dir", dest="app_data_dir", default=None)
    parser.add_argument("--autostart", action="store_true", default=False)
    parser.add_argument("--hidden", action="store_true", default=False)
    parser.add_argument("--smoke-test", action="store_true", default=False)
    parser.add_argument("--smoke-report", dest="smoke_report", default=None)
    effective_argv = sys.argv if argv is None else argv
    raw_args = list(effective_argv[1:]) if len(effective_argv) > 1 else []
    parsed, _unknown = parser.parse_known_args(raw_args)
    return parsed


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
    interaction_controller: InteractionController | None = None
    speech_bubble: SpeechBubble | None = None
    interaction_menu: BuddyInteractionMenu | None = None
    activity_monitor: ActivityMonitor | None = None
    activity_state_manager: ActivityStateManager | None = None
    utility_timer: CountdownTimer | None = None
    alarm_scheduler: AlarmScheduler | None = None
    focus_manager: FocusSessionManager | None = None
    break_reminder: BreakReminderManager | None = None
    task_manager: TaskManager | None = None
    utility_panel: BuddyUtilityPanel | None = None
    utility_settings: UtilitySettings | None = None
    character_registry: CharacterRegistry | None = None
    character_library: BuddyCharacterLibrary | None = None
    settings_window: Any = None
    chat_window: BuddyChatWindow | None = None
    startup_manager: WindowsStartupManager | None = None
    tray_controller: BuddyTrayController | None = None
    notification_manager: DesktopNotificationManager | None = None
    single_instance_guard: SingleInstanceGuard | None = None
    credential_store: GroqCredentialStore | None = None
    voice_manager: VoiceSpeechManager | None = None
    companion_paused: bool = False
    last_startup_result: StartupOperationResult | None = None
    _tray_managed: bool = False
    _shutting_down: bool = False
    _tray_close_tip_shown: bool = False
    _exit_completed: bool = False
    _tray_retry_timer: QTimer | None = None
    _tray_retry_attempts: int = 0

    def needs_onboarding(self) -> bool:
        """Return True when first-time onboarding has not yet been completed."""
        return not is_onboarding_completed(self.settings)

    def create_onboarding_window(
        self,
        *,
        enable_transitions: bool = True,
        character_registry: CharacterRegistry | None = None,
    ) -> OnboardingWindow:
        """Create and wire the 6-screen onboarding flow sharing our animation controller."""
        controller = OnboardingController(
            self.settings_manager,
            initial_settings=self.settings,
            character_registry=character_registry or self.character_registry,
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
        chosen_id = str(updated_settings.get("character_id", DEFAULT_CHARACTER_ID)).strip() or DEFAULT_CHARACTER_ID
        display_name = str(
            updated_settings.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME)
        )
        self.switch_character(
            chosen_id,
            persist=False,
            custom_display_name=display_name,
        )
        self.buddy_window.set_display_name(display_name)
        reduced_fx = _coerce_bool_setting(
            updated_settings.get("reduced_visual_effects", False),
            default=False,
            key="reduced_visual_effects",
            app_logger=self.logger,
        )
        seasonal_on = _coerce_bool_setting(
            updated_settings.get("seasonal_appearance_enabled", False),
            default=False,
            key="seasonal_appearance_enabled",
            app_logger=self.logger,
        )
        seasonal_theme = (
            str(updated_settings.get("active_seasonal_theme", "none") or "none")
            if seasonal_on
            else "none"
        )
        self.animation_controller.configure_seasonal(
            enabled=seasonal_on,
            theme_id=seasonal_theme,
            snowfall_enabled=bool(updated_settings.get("seasonal_snowfall_enabled", False)),
            reduced_seasonal_effects=bool(updated_settings.get("reduced_seasonal_effects", False)),
            reduced_visual_effects=reduced_fx,
            smooth=False,
        )
        if self.character_library is not None:
            self.character_library.set_seasonal_enabled(seasonal_on)
            self.character_library.set_visual_effects_enabled(not reduced_fx)
        self.main_window.set_animations_enabled(not reduced_fx)
        always_on_top = _coerce_bool_setting(
            updated_settings.get("always_on_top", True),
            default=True,
            key="always_on_top",
            app_logger=self.logger,
        )
        self._apply_always_on_top_to_all(always_on_top)
        if self.interaction_menu is not None:
            self.interaction_menu.set_buddy_display_name(display_name)
        if self.utility_panel is not None:
            self.utility_panel.set_buddy_display_name(display_name)
        if self.interaction_controller is not None:
            self.interaction_controller.update_user_preferences(
                user_name=str(updated_settings.get("user_name", "")),
                buddy_display_name=display_name,
                interaction_preference=str(updated_settings.get("interaction_preference", "balanced")),
            )
        self.set_animation_state(AnimationState.IDLE, force=True)
        if bool(updated_settings.get("start_with_windows", False)):
            self._sync_windows_startup(True, explicit_change=True)
        self._start_tray_if_configured()
        self.show_buddy()
        if self.settings_window is not None:
            self.settings_window.sync_from_settings(self.settings)
        if self.interaction_controller is not None:
            self.interaction_controller.schedule_welcome_greeting(250)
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

    def _start_tray_if_configured(self) -> bool:
        """Start tray controller cleanly, retrying while Windows' tray host is not ready."""
        self._tray_managed = True
        if self.tray_controller is None:
            return False
        active = self.tray_controller.start()
        if active:
            self._stop_tray_retry()
            self.qt_app.setQuitOnLastWindowClosed(False)
            self._sync_tray_visuals()
        else:
            self._schedule_tray_retry()
        self._refresh_close_to_tray_policy()
        return active

    def _schedule_tray_retry(self) -> None:
        """Retry tray creation so a momentarily unavailable tray host cannot hide Exit forever."""
        if self._exit_completed or self._shutting_down or self._tray_retry_timer is not None:
            return
        if self._tray_retry_attempts >= _TRAY_RETRY_LIMIT:
            self.logger.warning(
                "System Tray host stayed unavailable after %d attempts; no tray menu will be shown.",
                _TRAY_RETRY_LIMIT,
            )
            return
        timer = QTimer(self.qt_app)
        timer.setSingleShot(True)
        timer.timeout.connect(self._retry_tray_start)
        self._tray_retry_timer = timer
        timer.start(_TRAY_RETRY_INTERVAL_MS)

    def _retry_tray_start(self) -> None:
        """Attempt tray creation again once the Windows notification area exists."""
        timer = self._tray_retry_timer
        self._tray_retry_timer = None
        if timer is not None:
            timer.setParent(None)
            timer.deleteLater()
        if self._exit_completed or self._shutting_down or self.tray_controller is None:
            return
        self._tray_retry_attempts += 1
        if self.tray_controller.start():
            self.qt_app.setQuitOnLastWindowClosed(False)
            self._sync_tray_visuals()
            self._refresh_close_to_tray_policy()
            self.logger.info("System Tray became available; tray icon and Exit menu are active.")
            return
        self._schedule_tray_retry()

    def _stop_tray_retry(self) -> None:
        """Cancel any pending tray retry timer during shutdown or successful startup."""
        timer = self._tray_retry_timer
        if timer is not None:
            self._tray_retry_timer = None
            timer.stop()
            timer.setParent(None)
            timer.deleteLater()

    def _refresh_close_to_tray_policy(self) -> None:
        allow_hide = bool(self.settings.get("close_to_tray_on_close", False)) and bool(
            self.tray_controller is not None and self.tray_controller.is_active
        )
        self.buddy_window.set_close_to_tray(allow_hide)

    def _sync_tray_visuals(self) -> None:
        if self.tray_controller is None:
            return
        busy_active = bool(
            self.interaction_controller is not None
            and self.interaction_controller.context.is_busy_mode_active()
        )
        self.tray_controller.update_state(
            buddy_visible=self.buddy_window.isVisible(),
            activity_paused=self.companion_paused,
            busy_active=busy_active,
            display_name=self.buddy_window.buddy_display_name,
            avatar_pixmap=self.animation_controller.current_pixmap(),
        )

    def inspect_windows_startup_status(self) -> StartupStatus:
        """Return truthful current-user HKCU Run startup registration status."""
        pref = bool(self.settings.get("start_with_windows", False))
        if self.startup_manager is None:
            return StartupStatus(
                supported=False,
                available=False,
                enabled=False,
                preference_enabled=pref,
                value_name=APP_NAME,
                configured_command=None,
                expected_command=None,
                path_matches=False,
                duplicate_entries=(),
            )
        return self.startup_manager.inspect_status(preference_enabled=pref)

    def _sync_windows_startup(self, desired: bool, *, explicit_change: bool = False) -> StartupOperationResult | None:
        """Apply Windows startup change cleanly and keep stored state honest if OS write fails."""
        if self.startup_manager is None:
            return None
        status = self.startup_manager.inspect_status(preference_enabled=desired)
        if not status.supported:
            if explicit_change:
                self.last_startup_result = StartupOperationResult(
                    success=True,
                    enabled=False,
                    status=status,
                )
            return self.last_startup_result

        result = self.startup_manager.apply_enabled(desired)
        self.last_startup_result = result
        if not result.success:
            actual_enabled = bool(result.enabled)
            self.settings["start_with_windows"] = actual_enabled
            try:
                self.settings_manager.update({"start_with_windows": actual_enabled}, validate=False)
            except OSError:
                pass
            self.logger.warning("Windows startup sync did not succeed: %s", result.error_message)
        return result

    def _floating_popups(self) -> tuple[Any, ...]:
        """Return currently wired floating popup windows in consistent order."""
        return (
            self.interaction_menu,
            self.utility_panel,
            self.character_library,
            self.chat_window,
        )

    def _dismiss_floating_popups(self, *, exclude: Any = None, include_bubble: bool = False) -> None:
        """Dismiss visible floating popups (and optionally bubble) cleanly."""
        for popup in self._floating_popups():
            if popup is not None and popup is not exclude and popup.isVisible():
                popup.dismiss()
        if include_bubble and self.speech_bubble is not None and self.speech_bubble.isVisible():
            self.speech_bubble.hide_bubble(animated=False)

    def _apply_always_on_top_to_all(self, always_on_top: bool) -> None:
        """Propagate always_on_top uniformly to BuddyWindow and every floating popup."""
        desired = bool(always_on_top)
        self.buddy_window.set_always_on_top(desired)
        if self.speech_bubble is not None:
            self.speech_bubble.set_always_on_top(desired)
        for popup in self._floating_popups():
            if popup is not None:
                popup.set_always_on_top(desired)

    def _on_buddy_clicked(self, _point: object = None) -> None:
        """Open/toggle the compact menu and record direct click pattern reaction cleanly."""
        self.open_interaction_menu()
        if self.interaction_controller is not None and self.buddy_window.isVisible():
            self.interaction_controller.click()

    def open_interaction_menu(self) -> None:
        """Open or toggle the compact companion interaction menu near BuddyWindow."""
        if self.interaction_menu is None or not self.buddy_window.isVisible():
            return
        self._mark_direct_buddy_activity()
        if self.interaction_menu.isVisible():
            self.interaction_menu.dismiss()
            return
        self._dismiss_floating_popups(exclude=self.interaction_menu)
        if self.interaction_controller is not None:
            self.interaction_controller.context.set_runtime_flags(menu_open=True)
        self.interaction_menu.open_for_anchor(self.buddy_window.geometry())
        self._reposition_active_bubble()
        self.interaction_menu.raise_()

    def open_chat_window(self) -> None:
        """Open the dedicated two-way companion Chat panel anchored near BuddyWindow."""
        if self.chat_window is None or not self.buddy_window.isVisible():
            return
        self._mark_direct_buddy_activity()
        self._dismiss_floating_popups(exclude=self.chat_window)
        if self.interaction_controller is not None:
            self.chat_window.set_mood(self.interaction_controller.current_mood.mood)
            self.chat_window.update_busy_status(self.interaction_controller.context.busy_status())
        self.chat_window.open_for_anchor(self.buddy_window.geometry())

    def open_utility_panel(self, tab_key: str = "timer") -> None:
        """Open the compact floating companion utility panel on ``tab_key``."""
        if self.utility_panel is None or not self.buddy_window.isVisible():
            return
        self._mark_direct_buddy_activity()
        self._dismiss_floating_popups(exclude=self.utility_panel)
        self.utility_panel.open_for_anchor(self.buddy_window.geometry(), tab_key=tab_key)

    def open_character_library(self) -> None:
        """Open the compact companion Character Library & Importer near BuddyWindow."""
        if self.character_library is None or not self.buddy_window.isVisible():
            return
        self._mark_direct_buddy_activity()
        self._dismiss_floating_popups(exclude=self.character_library)
        self.character_library.open_for_anchor(self.buddy_window.geometry())

    def open_settings_dialog(self, tab_key: str = "general") -> None:
        """Open or focus the unified Companion Settings, Privacy & Data window."""
        if self.settings_window is None:
            return
        self._mark_direct_buddy_activity()
        self._dismiss_floating_popups(exclude=self.chat_window)
        self.settings_window.open_tab(tab_key)

    def switch_character(
        self,
        character_id: str,
        *,
        persist: bool = True,
        custom_display_name: str | None = None,
    ) -> bool:
        """Safely switch runtime companion character, scale, personality, and settings."""
        if self.character_registry is None:
            return False

        old_manifest = self.animation_controller.manifest
        new_manifest = self.character_registry.load_manifest(
            character_id,
            allow_fallback_to_default=False,
        )
        if new_manifest is None:
            self.logger.warning("Cannot switch to unavailable character '%s'.", character_id)
            return False

        if self.speech_bubble is not None and self.speech_bubble.isVisible():
            self.speech_bubble.hide_bubble(animated=False)
        self.buddy_window.surface.clear_feedback()
        self.buddy_window.cancel_motion_tracking()
        self.buddy_window.set_motion_character_id(new_manifest.character_id)
        if self.voice_manager is not None:
            self.voice_manager.handle_character_switched(new_manifest.character_id)
        if self.interaction_controller is not None:
            self.interaction_controller.cancel_character_transient_state()
            self.interaction_controller.end_conversation()
            self.interaction_controller.context.clear_active_bubble()

        if not self.animation_controller.switch_character(new_manifest):
            return False

        if not self.buddy_window.isVisible():
            self.animation_controller.pause()

        user_scale = float(self.settings.get("buddy_size_scale", 1.0) or 1.0)
        combined_scale = max(0.50, min(2.00, new_manifest.default_scale * user_scale))
        self.buddy_window.apply_character_scale(combined_scale)
        self.buddy_window.ensure_within_screens()

        current_name = self.buddy_window.buddy_display_name
        if custom_display_name is not None:
            resolved_name = str(custom_display_name).strip() or new_manifest.display_name
        elif old_manifest is None or current_name == old_manifest.display_name:
            resolved_name = new_manifest.display_name
        else:
            resolved_name = current_name

        self.buddy_window.set_display_name(resolved_name)
        if self.interaction_menu is not None:
            self.interaction_menu.set_buddy_display_name(resolved_name)
        if self.utility_panel is not None:
            self.utility_panel.set_buddy_display_name(resolved_name)

        configured_pp = str(self.settings.get("personality_profile", DEFAULT_PERSONALITY_PROFILE))
        routing = resolve_personality_routing(
            new_manifest.character_id,
            configured_personality_profile=configured_pp,
            display_name=resolved_name,
            manifest=new_manifest,
        )
        new_profile = routing.python_profile
        if self.interaction_controller is not None:
            self.interaction_controller.set_personality_routing(routing, preserve_context=False)
            self.interaction_controller.update_user_preferences(buddy_display_name=resolved_name)
        if self.interaction_menu is not None:
            self.interaction_menu.set_conversation_choices(new_profile.conversation_choices)

        if self.character_library is not None:
            self.character_library.set_active_character_id(new_manifest.character_id)
        if self.chat_window is not None:
            avatar_pm = self.animation_controller.current_pixmap()
            self.chat_window.set_character(
                character_id=new_manifest.character_id,
                display_name=resolved_name,
                avatar_pixmap=avatar_pm,
            )
            if self.interaction_controller is not None:
                self.chat_window.set_mood(self.interaction_controller.current_mood.mood)
                hist = self.interaction_controller.history_store
                if hist is not None and self.interaction_controller.context.conversation_history_enabled:
                    self.chat_window.load_history_records(
                        hist.load(character_id=new_manifest.character_id)
                    )
                else:
                    self.chat_window.clear_bubbles_ui()
        if self.interaction_controller is not None and self.interaction_controller.context.is_busy_mode_active():
            self.buddy_window.setToolTip(f"{resolved_name} • Quietly waiting")

        self.settings["character_id"] = new_manifest.character_id
        self.settings["character_display_name"] = resolved_name
        self._sync_tray_visuals()
        if self.settings_window is not None:
            self.settings_window.sync_from_settings(self.settings)
            self.settings_window.refresh_data_overview()
        if persist:
            updates = {
                "character_id": new_manifest.character_id,
                "character_display_name": resolved_name,
            }
            try:
                self.settings_manager.update(updates)
            except OSError as exc:
                self.logger.warning("Failed to persist selected character (%s).", type(exc).__name__)

        self.logger.info(
            "Switched active buddy to '%s' (%s).",
            resolved_name,
            new_manifest.character_id,
        )
        return True

    def _build_utility_notification(
        self,
        category: str | InteractionCategory,
        topic_tag: str = "",
    ) -> NotificationPayload | None:
        cat_str = str(category)
        name = self.buddy_window.buddy_display_name
        cleaned_tag = topic_tag.strip()
        if cat_str == InteractionCategory.UTILITY_TIMER_DONE:
            title = f"{name} • Timer finished"
            msg = f"'{cleaned_tag}' is complete." if cleaned_tag else "Your countdown timer is complete."
            return NotificationPayload(
                event_key="utility_timer_done",
                title=title,
                message=msg,
                tab_target="timer",
                priority="utility",
            )
        if cat_str == InteractionCategory.UTILITY_ALARM_DONE:
            title = f"{name} • Alarm"
            msg = f"Alarm ringing: {cleaned_tag}" if cleaned_tag else "Your scheduled companion alarm is ringing."
            return NotificationPayload(
                event_key="utility_alarm_done",
                title=title,
                message=msg,
                tab_target="timer",
                priority="utility",
            )
        if cat_str == InteractionCategory.UTILITY_FOCUS_DONE:
            return NotificationPayload(
                event_key="utility_focus_done",
                title=f"{name} • Focus complete",
                message="Focus block finished. Great effort!",
                tab_target="focus",
                priority="utility",
            )
        if cat_str == InteractionCategory.UTILITY_BREAK_START:
            return NotificationPayload(
                event_key="utility_break_start",
                title=f"{name} • Break time",
                message="Your focus break has started.",
                tab_target="focus",
                priority="utility",
            )
        if cat_str == InteractionCategory.UTILITY_BREAK_DONE:
            return NotificationPayload(
                event_key="utility_break_done",
                title=f"{name} • Break finished",
                message="Break timer finished whenever you are ready to continue.",
                tab_target="focus",
                priority="utility",
            )
        if cat_str == InteractionCategory.UTILITY_BREAK_REMINDER:
            return NotificationPayload(
                event_key="utility_break_reminder",
                title=f"{name} • Gentle break check",
                message="Consider resting your eyes and stretching for a moment.",
                tab_target="breaks",
                priority="break",
            )
        return None

    def trigger_utility_reaction(
        self,
        category: str | InteractionCategory,
        *,
        source: InteractionSource = InteractionSource.SYSTEM,
        topic_tag: str = "",
        force: bool = True,
    ) -> InteractionReaction | None:
        """Route utility feedback to both Windows desktop alerts (even when hidden) and InteractionController."""
        payload = self._build_utility_notification(category, topic_tag=topic_tag)
        if payload is not None and self.notification_manager is not None:
            self.notification_manager.notify(payload)

        if self.interaction_controller is None or not self.buddy_window.isVisible():
            return None
        return self.interaction_controller.handle_event(
            InteractionEvent(
                category=category,
                source=source,
                topic_tag=topic_tag,
                force=force,
            )
        )

    def _on_utility_timer_state_changed(self, state_value: str) -> None:
        if state_value == "running":
            self.trigger_utility_reaction(
                InteractionCategory.UTILITY_TIMER_START,
                source=InteractionSource.USER,
                force=False,
            )

    def update_utility_settings(self, updates: Mapping[str, Any]) -> UtilitySettings:
        """Validate, persist, and live-apply Phase 07 utility configuration changes."""
        merged = dict(self.settings)
        merged.update(dict(updates))
        parsed = parse_utility_settings(merged, app_logger=self.logger)

        validated_updates: dict[str, Any] = {
            "utility_default_focus_preset": parsed.default_focus_preset,
            "utility_custom_focus_minutes": parsed.custom_focus_minutes,
            "utility_custom_break_minutes": parsed.custom_break_minutes,
            "break_reminder_enabled": parsed.break_reminder_enabled,
            "break_reminder_interval_minutes": parsed.break_work_interval_minutes,
            "break_reminder_duration_minutes": parsed.break_duration_minutes,
            "break_reminder_snooze_minutes": parsed.break_snooze_minutes,
            "break_reminder_allow_during_focus": parsed.break_allow_during_focus,
            "utility_dnd_enabled": parsed.dnd_enabled,
            "utility_quiet_hours_enabled": parsed.quiet_hours_enabled,
            "utility_quiet_hours_start": parsed.quiet_hours_start,
            "utility_quiet_hours_end": parsed.quiet_hours_end,
            "utility_timer_notifications_enabled": parsed.timer_notifications_enabled,
            "utility_focus_notifications_enabled": parsed.focus_notifications_enabled,
            "utility_sound_enabled": parsed.sound_enabled,
        }
        self.utility_settings = parsed
        self.settings.update(validated_updates)
        try:
            self.settings_manager.update(validated_updates)
        except OSError as exc:
            self.logger.warning("Failed to persist utility settings (%s).", type(exc).__name__)

        self._apply_utility_runtime(parsed)
        if self.settings_window is not None:
            self.settings_window.sync_from_settings(self.settings)
        return parsed

    def _apply_utility_runtime(self, parsed: UtilitySettings) -> None:
        if parsed.dnd_enabled and self.speech_bubble is not None and self.speech_bubble.isVisible():
            self.speech_bubble.hide_bubble(animated=False)
        if self.interaction_controller is not None:
            self.interaction_controller.context.set_utility_notification_policy(
                dnd_enabled=parsed.dnd_enabled,
                timer_notifications_enabled=parsed.timer_notifications_enabled,
                focus_notifications_enabled=parsed.focus_notifications_enabled,
            )
        if self.break_reminder is not None:
            self.break_reminder.apply_settings(parsed)
        if self.utility_panel is not None:
            self.utility_panel.sync_settings(parsed)
        if self.notification_manager is not None:
            busy_active = bool(
                self.interaction_controller is not None
                and self.interaction_controller.context.is_busy_mode_active()
            )
            self.notification_manager.update_policy(
                utility_settings=parsed,
                windows_notifications_enabled=bool(
                    self.settings.get("windows_notifications_enabled", True)
                ),
                busy_mode_active=busy_active,
            )

    def trigger_user_interaction(
        self,
        category: str | InteractionCategory,
        topic_tag: str = "",
        *,
        force: bool = False,
    ) -> InteractionReaction | None:
        """Dispatch a structured user interaction event through InteractionController."""
        if self.interaction_controller is None:
            return None
        self._mark_direct_buddy_activity()
        return self.interaction_controller.handle_event(
            InteractionEvent(
                category=category,
                source=InteractionSource.USER,
                topic_tag=topic_tag,
                force=force,
            )
        )

    def dismiss_interaction(self) -> None:
        """Dismiss active speech bubble/menu cleanly and notify context suppression."""
        if self.interaction_menu is not None and self.interaction_menu.isVisible():
            self.interaction_menu.dismiss()
        if self.interaction_controller is not None:
            self.interaction_controller.handle_event(
                InteractionEvent(
                    category=InteractionCategory.DISMISS,
                    source=InteractionSource.USER,
                )
            )

    def trigger_startup_greeting(self) -> None:
        """Schedule a friendly greeting for returning users unless quiet/disabled/DND/busy."""
        if self.interaction_controller is None or not self.buddy_window.isVisible():
            return
        ctx = self.interaction_controller.context
        if (
            ctx.interaction_preference == "quiet"
            or not ctx.startup_greeting_enabled
            or not ctx.speech_bubbles_enabled
            or ctx.dnd_enabled
            or ctx.is_busy_mode_active()
            or ctx.is_in_quiet_hours()
        ):
            return
        self.interaction_controller.schedule_welcome_greeting(250)

    def _on_interaction_menu_repositioned(self) -> None:
        self._reposition_active_bubble()
        if self.interaction_menu is not None and self.interaction_menu.isVisible():
            self.interaction_menu.raise_()

    def _on_interaction_menu_closed(self, was_action_taken: bool) -> None:
        if self.speech_bubble is not None and self.buddy_window.isVisible():
            self.speech_bubble.restore_after_overlap_or_reposition(self.buddy_window.geometry())
        if self.interaction_controller is None:
            return
        self.interaction_controller.context.set_runtime_flags(menu_open=False)
        if not was_action_taken:
            self.interaction_controller.end_conversation()

    def _on_drag_state_changed(self, dragging: bool) -> None:
        if dragging:
            self._mark_direct_buddy_activity()
        if dragging and self.interaction_menu is not None and self.interaction_menu.isVisible():
            self.interaction_menu.dismiss()
        if self.interaction_controller is not None:
            self.interaction_controller.context.set_runtime_flags(is_dragging=dragging)

    def _mark_direct_buddy_activity(self) -> None:
        if self.activity_monitor is not None:
            self.activity_monitor.mark_manual_activity()
        if self.activity_state_manager is not None:
            self.activity_state_manager.notify_direct_buddy_interaction()

    def set_activity_awareness_enabled(self, enabled: bool) -> None:
        """Enable or disable desktop activity awareness and persist user preference."""
        self.update_activity_settings({"activity_awareness_enabled": bool(enabled)})

    def update_activity_settings(self, updates: Mapping[str, Any]) -> ActivitySettings:
        """Validate, persist, and live-apply Phase 06 activity configuration changes."""
        merged = dict(self.settings)
        merged.update(dict(updates))
        parsed = parse_activity_settings(merged, app_logger=self.logger)

        validated_updates = {
            "activity_awareness_enabled": parsed.enabled,
            "activity_poll_interval_ms": parsed.poll_interval_ms,
            "inactivity_threshold_seconds": parsed.inactivity_threshold_seconds,
            "extended_inactivity_threshold_seconds": parsed.extended_inactivity_threshold_seconds,
            "activity_return_greeting_enabled": parsed.return_greeting_enabled,
            "activity_return_greeting_cooldown_seconds": parsed.return_greeting_cooldown_seconds,
        }
        self.settings.update(validated_updates)
        try:
            self.settings_manager.update(validated_updates)
        except OSError as exc:
            self.logger.warning("Failed to persist activity settings (%s).", type(exc).__name__)

        self._apply_activity_runtime(parsed)
        if self.settings_window is not None:
            self.settings_window.sync_from_settings(self.settings)
        return parsed

    def _apply_activity_runtime(self, parsed: ActivitySettings) -> None:
        if self.interaction_controller is not None:
            self.interaction_controller.context.set_return_greeting_policy(
                enabled=parsed.return_greeting_enabled,
                cooldown_seconds=parsed.return_greeting_cooldown_seconds,
            )
        if self.activity_state_manager is not None:
            self.activity_state_manager.apply_settings(parsed)
        if self.activity_monitor is not None:
            self.activity_monitor.set_poll_interval_ms(parsed.poll_interval_ms)
            self.activity_monitor.set_enabled(parsed.enabled)
            if parsed.enabled and self.buddy_window.isVisible() and not self.companion_paused:
                self.activity_monitor.start()
            elif not parsed.enabled or self.companion_paused:
                self.activity_monitor.stop()

    def apply_settings_updates(
        self,
        updates: Mapping[str, Any],
        *,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Validate, persist atomically, and live-apply Phase 09 settings across controllers."""
        merged = dict(self.settings)
        merged.update(dict(updates))
        validated = validate_settings_dict(merged, app_logger=self.logger)

        if persist:
            try:
                validated = self.settings_manager.update(validated, validate=True)
            except OSError as exc:
                self.logger.warning("Failed to persist settings updates (%s).", type(exc).__name__)

        self.settings.clear()
        self.settings.update(validated)

        # General & window z-order / display name
        display_name = str(validated.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME))
        self.buddy_window.set_display_name(display_name)
        if self.interaction_controller is not None and self.interaction_controller.context.is_busy_mode_active():
            self.buddy_window.setToolTip(f"{display_name} • Quietly waiting")
        reduced_fx = bool(validated.get("reduced_visual_effects", False))
        self.buddy_window.set_visual_effects_enabled(not reduced_fx)
        seasonal_enabled = bool(validated.get("seasonal_appearance_enabled", False))
        seasonal_theme = str(validated.get("active_seasonal_theme", "none") or "none") if seasonal_enabled else "none"
        snowfall_enabled = bool(validated.get("seasonal_snowfall_enabled", False))
        reduced_seasonal = bool(validated.get("reduced_seasonal_effects", False))
        self.animation_controller.configure_seasonal(
            enabled=seasonal_enabled,
            theme_id=seasonal_theme,
            snowfall_enabled=snowfall_enabled,
            reduced_seasonal_effects=reduced_seasonal,
            reduced_visual_effects=reduced_fx,
            smooth=True,
        )
        if self.character_library is not None:
            self.character_library.set_seasonal_enabled(seasonal_enabled)
            self.character_library.set_favourites(validated.get("favourite_characters", []))
            self.character_library.set_visual_effects_enabled(not reduced_fx)
        self.main_window.set_animations_enabled(not reduced_fx)
        always_on_top = bool(validated.get("always_on_top", True))
        self._apply_always_on_top_to_all(always_on_top)
        if self.speech_bubble is not None:
            self.speech_bubble.set_animations_enabled(not reduced_fx)
            if not bool(validated.get("speech_bubbles_enabled", True)) and self.speech_bubble.isVisible():
                self.speech_bubble.hide_bubble(animated=False)
        if self.interaction_menu is not None:
            self.interaction_menu.set_buddy_display_name(display_name)
        if self.utility_panel is not None:
            self.utility_panel.set_buddy_display_name(display_name)
        if self.chat_window is not None:
            self.chat_window.set_animations_enabled(not reduced_fx)
            self.chat_window.set_character(
                character_id=str(validated.get("character_id", DEFAULT_CHARACTER_ID)),
                display_name=display_name,
                avatar_pixmap=self.animation_controller.current_pixmap(),
            )

        # Appearance (preserve selected character ratio & aspect ratio)
        manifest = self.animation_controller.manifest
        char_scale = manifest.default_scale if manifest is not None else 1.0
        combined_scale = max(0.50, min(2.00, char_scale * float(validated["buddy_size_scale"])))
        self.buddy_window.apply_character_scale(combined_scale)
        self.buddy_window.ensure_within_screens()
        self.buddy_window.set_buddy_opacity(float(validated["buddy_opacity"]))
        self.buddy_window.set_motion_detection_enabled(bool(validated["motion_detection_enabled"]))
        self.animation_controller.set_speed(float(validated["animation_speed"]))
        self._reposition_active_popups()

        # Interaction & Privacy
        if self.interaction_controller is not None:
            active_manifest = self.animation_controller.manifest
            active_char_id = (
                active_manifest.character_id
                if active_manifest is not None
                else str(validated.get("character_id", DEFAULT_CHARACTER_ID))
            )
            desired_routing = resolve_personality_routing(
                active_char_id,
                configured_personality_profile=str(validated.get("personality_profile", DEFAULT_PERSONALITY_PROFILE)),
                display_name=display_name,
                manifest=active_manifest,
            )
            if desired_routing != self.interaction_controller.personality_routing:
                self.interaction_controller.set_personality_routing(desired_routing, preserve_context=True)
            self.interaction_controller.context.set_interaction_preferences(
                proactive_enabled=bool(validated["proactive_interactions_enabled"]),
                cooldown_scale=float(validated["interaction_cooldown_scale"]),
                startup_greeting_enabled=bool(validated["startup_greeting_enabled"]),
                speech_bubbles_enabled=bool(validated["speech_bubbles_enabled"]),
                affection_bubbles_enabled=bool(validated["affection_bubbles_enabled"]),
                suppress_proactive_during_focus=bool(validated["suppress_proactive_during_focus"]),
                conversation_history_enabled=bool(validated["conversation_history_enabled"]),
                dynamic_moods_enabled=bool(validated["dynamic_moods_enabled"]),
                mood_sensitivity=str(validated["mood_sensitivity"]),
                unanswered_reactions_enabled=bool(validated["unanswered_reactions_enabled"]),
                idle_sleep_enabled=bool(validated["idle_sleep_enabled"]),
                typing_reaction_enabled=bool(validated["typing_reaction_enabled"]),
                interactive_reactions_enabled=bool(validated["interactive_reactions_enabled"]),
                spontaneous_dialogue_enabled=bool(validated["spontaneous_dialogue_enabled"]),
                attention_initiative_frequency=str(validated["attention_initiative_frequency"]),
                motion_detection_enabled=bool(validated["motion_detection_enabled"]),
                motion_sensitivity=str(validated["motion_sensitivity"]),
            )
            self.interaction_controller.motion_reaction.configure(
                motion_enabled=bool(validated["motion_detection_enabled"]),
                interactive_reactions_enabled=bool(validated["interactive_reactions_enabled"]),
                reduced_visual_effects=bool(validated["reduced_visual_effects"]),
                motion_sensitivity=str(validated["motion_sensitivity"]),
            )
            self.interaction_controller.motion_planner.set_motion_sensitivity(
                str(validated["motion_sensitivity"])
            )
            self.interaction_controller.set_companion_memory_policy(bool(validated["conversation_history_enabled"]))
            if not bool(validated["conversation_history_enabled"]) and self.chat_window is not None:
                self.chat_window.clear_bubbles_ui()
            if self.chat_window is not None:
                self.chat_window.set_mood(self.interaction_controller.current_mood.mood)
            if self.interaction_controller.history_store is not None:
                self.interaction_controller.history_store.set_retention_days(
                    int(validated["conversation_history_retention_days"])
                )
            self.interaction_controller.update_user_preferences(
                user_name=str(validated["user_name"]),
                buddy_display_name=display_name,
                interaction_preference=str(validated["interaction_preference"]),
            )
            self.interaction_controller.refresh_proactive_schedule()
            quiet_pref = str(validated.get("interaction_preference", "")) == "quiet"
            busy_now = self.interaction_controller.context.is_busy_mode_active()
            self.animation_controller.set_quiet_idle(quiet_pref or busy_now)

        # Focus defaults (never interrupts an active focus round)
        if self.focus_manager is not None:
            self.focus_manager.set_auto_continue_cycles(bool(validated["focus_auto_continue_cycles"]))

        # Activity & Utility settings
        act_parsed = parse_activity_settings(validated, app_logger=self.logger)
        self._apply_activity_runtime(act_parsed)

        util_parsed = parse_utility_settings(validated, app_logger=self.logger)
        self.utility_settings = util_parsed
        self._apply_utility_runtime(util_parsed)

        if "start_with_windows" in updates:
            self._sync_windows_startup(bool(validated["start_with_windows"]), explicit_change=True)
            validated["start_with_windows"] = bool(self.settings.get("start_with_windows", False))

        self._refresh_close_to_tray_policy()
        self._sync_tray_visuals()
        self._sync_online_conversation_settings()
        self._sync_voice_runtime_settings(validated)

        if self.settings_window is not None:
            self.settings_window.sync_from_settings(self.settings)
        return dict(self.settings)

    def save_groq_api_key(self, api_key: str) -> CredentialResult:
        """Save Groq API key securely to OS Credential Manager when online intelligence is unlocked."""
        if not ONLINE_INTELLIGENCE_ENABLED:
            return CredentialResult(
                success=False,
                source="none",
                masked_preview="Disabled",
                error_message="Online intelligence is paused in this version; Desktop Buddy runs locally offline.",
            )
        store = self.credential_store or GroqCredentialStore()
        self.credential_store = store
        res = store.save_api_key(api_key)
        if res.success:
            self._sync_online_conversation_settings()
        return res

    def delete_groq_api_key(self) -> CredentialResult:
        """Delete saved Groq API key from OS Credential Manager and clear memory immediately."""
        store = self.credential_store or GroqCredentialStore()
        self.credential_store = store
        res = store.delete_api_key()
        self._sync_online_conversation_settings(clear_api_key=True)
        return res

    def groq_credential_status(self) -> tuple[bool, str, str]:
        """Return non-sensitive ``(configured, source, masked_preview)``."""
        store = self.credential_store or GroqCredentialStore()
        self.credential_store = store
        return store.status_summary()

    def _sync_voice_runtime_settings(self, settings: Mapping[str, Any] | None = None) -> None:
        if self.voice_manager is None:
            return
        cfg = settings if settings is not None else self.settings
        self.voice_manager.apply_settings(cfg)
        quiet_pref = str(cfg.get("interaction_preference", "balanced")) == "quiet"
        busy_active = bool(
            self.interaction_controller is not None
            and self.interaction_controller.context.is_busy_mode_active()
        )
        in_qh = bool(
            self.interaction_controller is not None
            and self.interaction_controller.context.is_in_quiet_hours()
        )
        self.voice_manager.update_runtime_policy(
            quiet_mode=quiet_pref,
            busy_mode=busy_active,
            dnd_enabled=bool(cfg.get("utility_dnd_enabled", False)),
            in_quiet_hours=in_qh,
            companion_paused=self.companion_paused,
            buddy_visible=self.buddy_window.isVisible(),
        )
        if self.chat_window is not None:
            self.chat_window.set_voice_state(
                voice_available=self.voice_manager.is_available,
                voice_enabled=self.voice_manager.voice_enabled,
                is_speaking=self.voice_manager.is_speaking,
                queued_count=self.voice_manager.queued_count,
                speech_mode=self.voice_manager.speech_mode,
            )

    def _on_chat_speech_mode_changed(self, mode: str) -> None:
        clean = str(mode or "off").strip().lower()
        if clean not in {"off", "replies_only", "all"}:
            clean = "off"
        self.apply_settings_updates(
            {
                "voice_speech_mode": clean,
                "voice_auto_speak_replies": clean != "off",
            },
            persist=True,
        )

    def speak_message_for_active_character(self, text: str) -> bool:
        """Manually speak a companion response using the active character's offline voice."""
        if self.voice_manager is None:
            return False
        active_cid = (
            self.animation_controller.manifest.character_id
            if self.animation_controller.manifest is not None
            else str(self.settings.get("character_id", DEFAULT_CHARACTER_ID))
        )
        return self.voice_manager.speak(text, character_id=active_cid, source="manual", interrupt=True)

    def _on_voice_speech_started(self, _request_id: str, character_id: str) -> None:
        if self.interaction_controller is None:
            return
        active_cid = (
            self.animation_controller.manifest.character_id
            if self.animation_controller.manifest is not None
            else str(self.settings.get("character_id", DEFAULT_CHARACTER_ID))
        )
        if (
            self.buddy_window.isVisible()
            and not bool(self.settings.get("reduced_visual_effects", False))
            and character_id == active_cid
        ):
            self.interaction_controller.set_voice_speaking(True)

    def _on_voice_speech_finished(self, _request_id: str, _character_id: str) -> None:
        if self.interaction_controller is None:
            return
        if self.voice_manager is None or self.voice_manager.queued_count == 0:
            self.interaction_controller.set_voice_speaking(False)

    def _on_voice_playback_state_changed(
        self,
        is_speaking: bool,
        _active_text: str,
        queued_count: int,
    ) -> None:
        if self.chat_window is not None and self.voice_manager is not None:
            self.chat_window.set_voice_state(
                voice_available=self.voice_manager.is_available,
                voice_enabled=self.voice_manager.voice_enabled,
                is_speaking=is_speaking,
                queued_count=queued_count,
                speech_mode=self.voice_manager.speech_mode,
            )

    def _sync_online_conversation_settings(self, *, clear_api_key: bool = False) -> None:
        if not ONLINE_INTELLIGENCE_ENABLED:
            if self.interaction_controller is not None:
                self.interaction_controller.set_online_conversation_policy(
                    conversation_mode="offline",
                    consent_granted=False,
                )
                bridge = self.interaction_controller.node_bridge
                if bridge is not None:
                    bridge.configure_online(
                        enabled=False,
                        consent_granted=False,
                        api_key=None,
                        clear_api_key=True,
                        allow_history_transmission=False,
                    )
            return

        mode = str(self.settings.get("conversation_mode", "offline")).strip().lower()
        consent = bool(self.settings.get("online_consent_granted", False))
        model = str(self.settings.get("groq_model", "llama-3.1-8b-instant")).strip()
        timeout_ms = int(self.settings.get("online_timeout_ms", 8000) or 8000)
        send_history = bool(self.settings.get("online_send_history", True))
        max_rpm = int(self.settings.get("online_max_requests_per_minute", 15) or 15)

        if self.interaction_controller is not None:
            self.interaction_controller.set_online_conversation_policy(
                conversation_mode=mode,
                consent_granted=consent,
            )
            bridge = self.interaction_controller.node_bridge
            if bridge is not None:
                api_key: str | None = None
                if not clear_api_key and mode == "online" and consent:
                    store = self.credential_store or GroqCredentialStore()
                    self.credential_store = store
                    api_key, _src = store.get_api_key()
                bridge.configure_online(
                    enabled=(mode == "online" and consent),
                    consent_granted=consent,
                    api_key=api_key,
                    clear_api_key=clear_api_key or not (mode == "online" and consent),
                    model=model,
                    timeout_ms=timeout_ms,
                    allow_history_transmission=send_history,
                    max_requests_per_minute=max_rpm,
                )

    def clear_conversation_history(self, *, scope: str = "active") -> None:
        """Clear persisted local conversation history for the active character or globally."""
        if self.interaction_controller is not None:
            self.interaction_controller.clear_conversation_history(scope=scope)
        else:
            active_cid = None if scope == "all" else str(self.settings.get("character_id", DEFAULT_CHARACTER_ID)).strip()
            ConversationHistoryStore(app_data_dir=self.app_data_dir).clear(character_id=active_cid)
        if self.chat_window is not None:
            self.chat_window.clear_bubbles_ui()
        if self.voice_manager is not None:
            self.voice_manager.stop_and_clear()
        if self.settings_window is not None:
            self.settings_window.refresh_data_overview()
        self.logger.info("Cleared local conversation history at user request (scope=%s).", scope)

    def list_companion_memory_items(self, *, include_superseded: bool = False) -> list[CompanionMemoryItem]:
        """List non-PII structured companion memory records cleanly for active character."""
        if self.interaction_controller is not None:
            return self.interaction_controller.list_companion_memory_items(include_superseded=include_superseded)
        active_cid = str(self.settings.get("character_id", DEFAULT_CHARACTER_ID)).strip() or DEFAULT_CHARACTER_ID
        return CompanionMemoryStore(app_data_dir=self.app_data_dir).list_items(
            include_superseded=include_superseded,
            character_id=active_cid,
        )

    def delete_companion_memory_item(self, item_id: str) -> bool:
        """Delete one stored companion memory item for active character from disk and live engine."""
        if self.interaction_controller is not None:
            deleted = self.interaction_controller.delete_companion_memory_item(item_id)
        else:
            active_cid = str(self.settings.get("character_id", DEFAULT_CHARACTER_ID)).strip() or DEFAULT_CHARACTER_ID
            deleted = CompanionMemoryStore(app_data_dir=self.app_data_dir).delete_item(
                item_id,
                character_id=active_cid,
            )
        if deleted and self.settings_window is not None:
            self.settings_window.refresh_data_overview()
        return deleted

    def clear_companion_memory(self, *, scope: str = "active") -> bool:
        """Delete durable companion memory for active character (or globally if ``scope='all'``)."""
        if self.interaction_controller is not None:
            ok = self.interaction_controller.clear_companion_memory(scope=scope)
        else:
            active_cid = None if scope == "all" else (
                str(self.settings.get("character_id", DEFAULT_CHARACTER_ID)).strip() or DEFAULT_CHARACTER_ID
            )
            clear_companion_memory_data(self.app_data_dir, character_id=active_cid)
            ok = True
        if self.settings_window is not None:
            self.settings_window.refresh_data_overview()
        self.logger.info("Cleared durable companion memory at user request (scope=%s).", scope)
        return ok

    def _on_chat_message_submitted(self, user_text: str) -> None:
        if self.interaction_controller is None:
            return
        self._mark_direct_buddy_activity()
        reaction = self.interaction_controller.submit_user_chat_message_async(user_text)
        if reaction is None:
            if self.chat_window is not None:
                self.chat_window.set_waiting_for_reply(True)
            return
        self._render_chat_reaction_in_ui(reaction)

    def _on_async_chat_reply_ready(self, reaction: InteractionReaction) -> None:
        if self.chat_window is not None:
            self.chat_window.set_waiting_for_reply(False)
        self._render_chat_reaction_in_ui(reaction)

    def _render_chat_reaction_in_ui(self, reaction: InteractionReaction) -> None:
        if self.interaction_controller is None:
            return
        if self.chat_window is not None and reaction.accepted:
            self.chat_window.set_mood(self.interaction_controller.current_mood.mood)
            self.chat_window.display_companion_reply(reaction.bubble_text)
            if reaction.fallback_reason and self.interaction_controller.conversation_mode == "online":
                self.chat_window.show_fallback_notice(reaction.fallback_reason)
            if self.voice_manager is not None and reaction.bubble_text:
                self.voice_manager.speak_auto_reply(
                    reaction.bubble_text,
                    character_id=self.interaction_controller.active_character_id,
                )

    def _on_busy_duration_selected(self, minutes: int | None) -> None:
        if self.interaction_controller is None:
            return
        self._mark_direct_buddy_activity()
        status, confirmation = self.interaction_controller.activate_busy_mode(minutes)
        self._persist_busy_status(status)
        if self.chat_window is not None and confirmation:
            self.chat_window.display_companion_reply(confirmation)

    def _on_busy_cancelled(self) -> None:
        if self.interaction_controller is None:
            return
        self._mark_direct_buddy_activity()
        status = self.interaction_controller.cancel_busy_mode()
        self._persist_busy_status(status)

    def _on_busy_state_changed(self, status: Any) -> None:
        self._persist_busy_status(status)
        if self.notification_manager is not None:
            self.notification_manager.set_busy_mode(bool(status.active))
        if self.chat_window is not None:
            self.chat_window.update_busy_status(status)
        name = self.buddy_window.buddy_display_name
        self.buddy_window.setToolTip(f"{name} • Quietly waiting" if status.active else name)
        quiet_pref = (
            self.interaction_controller is not None
            and self.interaction_controller.context.interaction_preference == "quiet"
        )
        self.animation_controller.set_quiet_idle(bool(status.active) or quiet_pref)
        if self.voice_manager is not None:
            self.voice_manager.update_runtime_policy(busy_mode=bool(status.active), quiet_mode=quiet_pref)
        self._sync_tray_visuals()

    def _persist_busy_status(self, status: Any) -> None:
        self.settings["busy_mode_active"] = bool(status.active)
        self.settings["busy_until_utc"] = status.until_iso
        try:
            self.settings_manager.update(
                {
                    "busy_mode_active": bool(status.active),
                    "busy_until_utc": status.until_iso,
                },
                validate=False,
            )
        except OSError as exc:
            self.logger.warning("Failed to save busy state (%s).", type(exc).__name__)

    def inspect_data_overview(self) -> AppDataOverview:
        """Return safe non-mutating overview of files inside ``app_data_dir``."""
        return inspect_app_data_overview(self.app_data_dir)

    def create_backup(self, destination_path: Path | str) -> Path:
        """Export a validated local backup ZIP without interrupting timers/animations."""
        include_history = bool(self.settings.get("conversation_history_enabled", True))
        return create_backup_archive(
            destination_path,
            app_data_dir=self.app_data_dir,
            include_history=include_history,
            process_events_fn=self.qt_app.processEvents,
        )

    def preview_backup(self, archive_path: Path | str) -> BackupPreview:
        """Validate and summarize a backup archive cleanly before user confirmation."""
        builtin_dir = self.character_registry.builtin_dir if self.character_registry is not None else None
        return inspect_backup_archive(archive_path, builtin_dir=builtin_dir)

    def restore_from_backup(self, archive_path: Path | str) -> RestoreResult:
        """Atomically restore verified backup archive and resynchronize live runtime state."""
        builtin_dir = self.character_registry.builtin_dir if self.character_registry is not None else None
        result = restore_backup_archive(
            archive_path,
            app_data_dir=self.app_data_dir,
            builtin_dir=builtin_dir,
        )
        self._resync_runtime_after_storage_change()
        return result

    def clear_tasks_data_store(self) -> ResetResult:
        """Clear daily tasks cleanly on disk and refresh live TaskManager views."""
        res = clear_tasks_data(self.app_data_dir)
        if self.task_manager is not None:
            self.task_manager.load()
            self.task_manager.tasks_changed.emit()
        if self.settings_window is not None:
            self.settings_window.refresh_data_overview()
        return res

    def remove_custom_characters_store(self) -> ResetResult:
        """Switch away from custom buddy if active, then remove custom character packs."""
        active_manifest = self.animation_controller.manifest
        if active_manifest is not None and library_collection_for(active_manifest)[0] == "custom":
            self.switch_character(DEFAULT_CHARACTER_ID, persist=True, custom_display_name=DEFAULT_BUDDY_DISPLAY_NAME)
        res = remove_all_custom_characters(self.app_data_dir)
        if self.character_library is not None:
            self.character_library.refresh_catalog()
        if self.settings_window is not None:
            self.settings_window.refresh_data_overview()
        return res

    def _on_library_character_selected(self, character_id: str) -> None:
        if not self.switch_character(character_id) and self.character_library is not None:
            self.character_library.show_feedback(
                "Could not load that companion cleanly. Keeping your active buddy.",
                is_error=True,
            )

    def set_seasonal_appearance_enabled(self, enabled: bool, *, persist: bool = True) -> dict[str, Any]:
        """Toggle optional Christmas seasonal appearance cleanly across buddy, library, and settings."""
        desired = bool(enabled)
        return self.apply_settings_updates(
            {
                "seasonal_appearance_enabled": desired,
                "active_seasonal_theme": "christmas" if desired else "none",
            },
            persist=persist,
        )

    def update_favourite_characters(self, favourites: Sequence[str], *, persist: bool = True) -> dict[str, Any]:
        """Persist updated favourite companion IDs cleanly."""
        return self.apply_settings_updates({"favourite_characters": list(favourites)}, persist=persist)

    def set_personality_profile(
        self,
        personality_profile: str,
        *,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Select a conversation personality independently of the active visual character."""
        return self.apply_settings_updates({"personality_profile": personality_profile}, persist=persist)

    def reset_settings(self, *, section_key: str | None = None) -> dict[str, Any]:
        """Reset either one settings category or all settings cleanly to defaults."""
        if section_key is not None:
            defaults = section_default_updates(section_key)
            return self.apply_settings_updates(defaults, persist=True)
        reset_settings_to_defaults(self.app_data_dir, section_key=None, preserve_onboarding=True)
        return self._resync_runtime_after_storage_change()

    def reset_all_personal_data(self) -> ResetResult:
        """Safely reset user settings, tasks, history, and custom packs inside AppData."""
        active_manifest = self.animation_controller.manifest
        if active_manifest is not None and not active_manifest.is_builtin:
            self.switch_character(
                DEFAULT_CHARACTER_ID,
                persist=False,
                custom_display_name=DEFAULT_BUDDY_DISPLAY_NAME,
            )
        result = reset_all_application_data(self.app_data_dir, preserve_onboarding=False)
        if self.interaction_controller is not None:
            self.interaction_controller.context.clear_recent_memory()
            self.interaction_controller.clear_companion_memory(scope="all")
            self.interaction_controller.reset_relationship(scope="all")
            self.interaction_controller.history_updated.emit()
        self._resync_runtime_after_storage_change()
        return result

    def _resync_runtime_after_storage_change(self) -> dict[str, Any]:
        reloaded = self.settings_manager.load()
        desired_char = str(reloaded.get("character_id", DEFAULT_CHARACTER_ID)).strip() or DEFAULT_CHARACTER_ID
        desired_name = str(reloaded.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME))

        if self.interaction_controller is not None:
            self.interaction_controller._character_session_snapshots.clear()

        if self.character_registry is not None:
            if not self.switch_character(desired_char, persist=False, custom_display_name=desired_name):
                self.switch_character(
                    DEFAULT_CHARACTER_ID,
                    persist=False,
                    custom_display_name=DEFAULT_BUDDY_DISPLAY_NAME,
                )
        if self.character_library is not None:
            self.character_library.set_favourites(reloaded.get("favourite_characters", []))
            self.character_library.set_seasonal_enabled(
                bool(reloaded.get("seasonal_appearance_enabled", False))
            )
            self.character_library.refresh_catalog()
        if self.task_manager is not None:
            self.task_manager.load()
            self.task_manager.tasks_changed.emit()

        busy_active = False
        if self.interaction_controller is not None:
            ic = self.interaction_controller
            ctx = ic.context
            ic.cancel_character_transient_state()
            ic._recent_user_messages.clear()
            ctx.clear_recent_memory()
            ctx.unanswered_tracker.reset()
            if ic.node_bridge is not None and ic.node_bridge.is_running:
                ic.node_bridge.clear_context(preserve_durable_memory=False)
                ic.node_bridge.reload_relationship()
                ic.node_bridge.reload_companion_memory()
            if ic.node_bridge is not None:
                ic.node_bridge.set_memory_policy(bool(reloaded.get("conversation_history_enabled", True)))

            busy_active, busy_expired = ctx.busy_manager.restore(
                active=bool(reloaded.get("busy_mode_active", False)),
                until_iso=reloaded.get("busy_until_utc"),
            )
            if busy_expired:
                reloaded["busy_mode_active"] = False
                reloaded["busy_until_utc"] = None
                try:
                    self.settings_manager.update(
                        {"busy_mode_active": False, "busy_until_utc": None},
                        validate=False,
                    )
                except OSError as exc:
                    self.logger.warning("Failed to clear expired busy state (%s).", type(exc).__name__)

            if busy_active:
                snap = ctx.mood_engine.apply_busy_or_calm_state(reason="busy_mode")
            else:
                snap = ctx.mood_engine.set_character(ic.active_character_id, ic.profile)
            ic._emit_mood_if_changed(snap)

        applied = self.apply_settings_updates(reloaded, persist=False)

        display_name = str(applied.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME))
        self.buddy_window.setToolTip(f"{display_name} • Quietly waiting" if busy_active else display_name)

        if self.chat_window is not None:
            if self.interaction_controller is not None:
                status = self.interaction_controller.context.busy_status()
                self.chat_window.update_busy_status(status)
                if not status.active:
                    self.chat_window.busy_drawer.setVisible(False)
            retention = int(applied.get("conversation_history_retention_days", 14))
            history_store = (
                self.interaction_controller.history_store
                if (self.interaction_controller is not None and self.interaction_controller.history_store is not None)
                else ConversationHistoryStore(app_data_dir=self.app_data_dir, retention_days=retention)
            )
            history_store.set_retention_days(retention)
            resync_char = str(applied.get("character_id", DEFAULT_CHARACTER_ID)).strip() or DEFAULT_CHARACTER_ID
            if bool(applied.get("conversation_history_enabled", True)):
                self.chat_window.load_history_records(history_store.load(character_id=resync_char))
            else:
                self.chat_window.clear_bubbles_ui()

        if self.interaction_controller is not None:
            self.interaction_controller.history_updated.emit()
        if self.settings_window is not None:
            self.settings_window.refresh_data_overview()
        return applied

    def _popup_collision_avoid_rects(self) -> list[QRect]:
        rects: list[QRect] = []
        if self.interaction_menu is not None and self.interaction_menu.isVisible():
            rects.append(self.interaction_menu.geometry())
        return rects

    def _reposition_active_bubble(self) -> None:
        if self.speech_bubble is not None:
            self.speech_bubble.reposition_for_anchor(self.buddy_window.geometry())

    def _reposition_active_popups(self) -> None:
        if self.interaction_menu is not None and self.interaction_menu.isVisible():
            self.interaction_menu.reposition_for_anchor(self.buddy_window.geometry())
        self._reposition_active_bubble()
        if self.utility_panel is not None and self.utility_panel.isVisible():
            self.utility_panel.reanchor_to(self.buddy_window.geometry())
        if self.character_library is not None and self.character_library.isVisible():
            self.character_library.reanchor_to(self.buddy_window.geometry())
        if self.chat_window is not None and self.chat_window.isVisible():
            self.chat_window.reposition_near_anchor(self.buddy_window.geometry())

    def _show_speech_bubble(self, text: str, duration_ms: int, category: str) -> None:
        if self.speech_bubble is None or not self.buddy_window.isVisible():
            return
        self.speech_bubble.show_message(
            text,
            self.buddy_window.geometry(),
            duration_ms=duration_ms,
            category=category,
        )
        if self.interaction_menu is not None and self.interaction_menu.isVisible():
            self.interaction_menu.raise_()
        if self.voice_manager is not None and text and self.interaction_controller is not None:
            self.voice_manager.speak_proactive(
                text,
                character_id=self.interaction_controller.active_character_id,
                category=category,
            )

    def _on_speech_bubble_dismissed(self, category: str) -> None:
        if self.interaction_controller is not None:
            self.interaction_controller.handle_event(
                InteractionEvent(
                    category=InteractionCategory.DISMISS,
                    source=InteractionSource.USER,
                    dismissed_category=category,
                )
            )

    def _on_speech_bubble_cleared(self) -> None:
        if self.interaction_controller is not None:
            self.interaction_controller.context.clear_active_bubble()

    def _cleanup_interaction_ui(self) -> None:
        if self.break_reminder is not None:
            self.break_reminder.shutdown()
        if self.focus_manager is not None:
            self.focus_manager.shutdown()
        if self.utility_timer is not None:
            self.utility_timer.shutdown()
        if self.alarm_scheduler is not None:
            self.alarm_scheduler.shutdown()
        if self.activity_monitor is not None:
            self.activity_monitor.shutdown()
        if self.activity_state_manager is not None:
            self.activity_state_manager.shutdown()
        if self.interaction_controller is not None:
            self.interaction_controller.shutdown()
        if self.voice_manager is not None:
            self.voice_manager.shutdown()
        if self.utility_panel is not None:
            self.utility_panel.shutdown()
            self.utility_panel.close()
        if self.character_library is not None:
            self.character_library.shutdown()
            self.character_library.close()
        if self.chat_window is not None:
            self.chat_window.cleanup()
            self.chat_window.close()
        if self.settings_window is not None:
            self.settings_window.close()
        if self.interaction_menu is not None:
            self.interaction_menu.close()
        if self.speech_bubble is not None:
            self.speech_bubble.close()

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
        self.buddy_window.surface.set_seasonal_effects_paused(self.companion_paused)
        if not self.companion_paused:
            if self.interaction_controller is not None:
                self.interaction_controller.start()
            if self.activity_monitor is not None:
                self.activity_monitor.start()
            if self.break_reminder is not None:
                self.break_reminder.start()
        if persist:
            self.persist_setting("buddy_visible", True)
        else:
            self.settings["buddy_visible"] = True
        if self.voice_manager is not None:
            self.voice_manager.update_runtime_policy(buddy_visible=True)
        self._sync_tray_visuals()
        self.logger.info("Buddy window shown.")

    def hide_buddy(self, *, persist: bool = True) -> None:
        """Hide the floating buddy window while keeping utility timers and alarms alive."""
        if self.tray_controller is not None and self.tray_controller.is_active:
            self.qt_app.setQuitOnLastWindowClosed(False)
        if self.activity_monitor is not None:
            self.activity_monitor.stop()
        if self.activity_state_manager is not None:
            self.activity_state_manager.shutdown()
        if self.break_reminder is not None:
            self.break_reminder.stop()
        self._dismiss_floating_popups(include_bubble=True)
        if self.interaction_controller is not None:
            self.interaction_controller.pause()
        if self.voice_manager is not None:
            self.voice_manager.update_runtime_policy(buddy_visible=False)
        self.buddy_window.hide_buddy()
        self.buddy_window.surface.set_seasonal_effects_paused(True)
        self.animation_controller.pause()
        if persist:
            self.persist_setting("buddy_visible", False)
        else:
            self.settings["buddy_visible"] = False
        self._sync_tray_visuals()
        self.logger.info("Buddy window hidden (utility timers and alarms remain active).")

    def toggle_buddy_visibility(self) -> bool:
        """Toggle buddy visibility and return the resulting visible state."""
        if self.buddy_window.isVisible():
            self.hide_buddy()
            return False
        self.show_buddy()
        return True

    def pause_companion_activity(self) -> None:
        """Pause companion activity monitoring & ambient chatter without stopping utilities."""
        if self.companion_paused:
            return
        self.companion_paused = True
        if self.activity_monitor is not None:
            self.activity_monitor.stop()
        if self.activity_state_manager is not None:
            self.activity_state_manager.shutdown()
        if self.break_reminder is not None:
            self.break_reminder.stop()
        if self.speech_bubble is not None and self.speech_bubble.isVisible():
            self.speech_bubble.hide_bubble(animated=False)
        if self.interaction_controller is not None:
            self.interaction_controller.pause()
        if self.voice_manager is not None:
            self.voice_manager.update_runtime_policy(companion_paused=True)
        self.buddy_window.surface.set_seasonal_effects_paused(True)
        self._sync_tray_visuals()
        self.logger.info("Companion activity paused via tray/controls.")

    def resume_companion_activity(self) -> None:
        """Resume companion activity monitoring & ambient interactions."""
        if not self.companion_paused:
            return
        self.companion_paused = False
        if self.voice_manager is not None:
            self.voice_manager.update_runtime_policy(companion_paused=False)
        self.buddy_window.surface.set_seasonal_effects_paused(False)
        if self.buddy_window.isVisible():
            if self.interaction_controller is not None:
                self.interaction_controller.start()
            if self.activity_monitor is not None and bool(self.settings.get("activity_awareness_enabled", True)):
                self.activity_monitor.set_enabled(True)
                self.activity_monitor.start()
            if self.break_reminder is not None:
                self.break_reminder.start()
        self._sync_tray_visuals()
        self.logger.info("Companion activity resumed.")

    def toggle_companion_paused(self) -> bool:
        """Toggle companion runtime activity pause state and return resulting paused flag."""
        if self.companion_paused:
            self.resume_companion_activity()
        else:
            self.pause_companion_activity()
        return self.companion_paused

    def activate_from_tray(self) -> None:
        """Restore/raise the active companion (or onboarding) cleanly without duplication."""
        if self.onboarding_window is not None and self.onboarding_window.isVisible():
            self.onboarding_window.showNormal()
            self.onboarding_window.raise_()
            self.onboarding_window.activateWindow()
            return
        self.buddy_window.ensure_within_screens()
        self.show_buddy()
        self.buddy_window.raise_()

    def activate_and_open_utilities(self, tab_key: str = "timer") -> None:
        """Restore buddy if needed and open the Utility Panel on ``tab_key``."""
        self.activate_from_tray()
        self.open_utility_panel(tab_key=tab_key)

    def on_tray_notification_clicked(self) -> None:
        """Bring buddy back and show the relevant utility tab when clicking a tray toast."""
        target = self.notification_manager.last_tab_target if self.notification_manager is not None else "timer"
        self.activate_and_open_utilities(tab_key=target)

    def _on_buddy_close_to_tray_requested(self) -> None:
        """Hide buddy cleanly to tray when close-to-tray is configured."""
        self.hide_buddy()
        if (
            self.tray_controller is not None
            and self.tray_controller.is_active
            and not self._tray_close_tip_shown
        ):
            self._tray_close_tip_shown = True
            name = self.buddy_window.buddy_display_name
            self.tray_controller.show_notification(
                f"{APP_NAME} ({name})",
                f"{name} is waiting in your System Tray. Timers and alarms keep running.",
            )

    def _shutdown_runtime_components(self) -> None:
        """Stop all timers, services, tray, sound, IPC, and auxiliary windows deterministically."""
        self._stop_tray_retry()
        self._cleanup_interaction_ui()
        self.buddy_window.surface.clear_seasonal_effects()
        self.animation_controller.shutdown()
        if self.tray_controller is not None:
            self.tray_controller.cleanup()
        if self.notification_manager is not None:
            self.notification_manager.sound_player.stop()
        if self.single_instance_guard is not None:
            self.single_instance_guard.stop()
        if self.onboarding_window is not None and self.onboarding_window.isVisible():
            self.onboarding_window.close()
        if self.main_window is not None:
            self.main_window.close()

    def _on_buddy_window_closed(self) -> None:
        """Finalize position and cleanup when BuddyWindow closes directly."""
        if self._shutting_down:
            return
        self._shutting_down = True
        try:
            self.persist_buddy_position()
            self._shutdown_runtime_components()
            if self._tray_managed:
                self.qt_app.setQuitOnLastWindowClosed(True)
                self.qt_app.quit()
        finally:
            self._shutting_down = False

    def _on_buddy_visibility_changed(self, visible: bool) -> None:
        """Pause or resume 2.5D rig timers cleanly whenever BuddyWindow is directly hidden/shown."""
        if visible:
            self.animation_controller.resume()
            self.buddy_window.surface.set_seasonal_effects_paused(self.companion_paused)
        else:
            self.animation_controller.pause()
            self.buddy_window.surface.set_seasonal_effects_paused(True)

    def set_always_on_top(self, enabled: bool) -> None:
        """Update always-on-top window flag and persist preference."""
        desired = bool(enabled)
        self._apply_always_on_top_to_all(desired)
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

    def exit_application(self) -> None:
        """Perform a complete, idempotent shutdown of tray, timers, services, IPC and windows."""
        if self._shutting_down or self._exit_completed:
            return
        self._shutting_down = True
        try:
            self.persist_buddy_position()
            self._shutdown_runtime_components()
            self.qt_app.setQuitOnLastWindowClosed(True)
            self.buddy_window.force_close()
            # An explicit user exit must always terminate the process, even when no tray
            # icon was ever created and the buddy window was visible.
            self._exit_completed = True
            self.qt_app.quit()
        finally:
            self._shutting_down = False

    def close_buddy(self) -> None:
        """Persist position, shut down timers/tray/windows, and close gracefully."""
        self.exit_application()


def _execute_frozen_smoke_self_check(context: ApplicationContext) -> dict[str, Any]:
    """Run in-process release verification inside a source or frozen runtime cleanly."""
    discovered = sorted(context.character_registry.discover_manifests().keys()) if context.character_registry else []
    chat_reply_text = ""
    chat_engine_source = "none"
    node_running = False
    if context.interaction_controller is not None:
        context.switch_character("shinobu", persist=True, custom_display_name="Shinobu")
        context.qt_app.processEvents()
        reaction = context.interaction_controller.send_user_chat_message("Hello Shinobu, checking release readiness!")
        chat_reply_text = reaction.bubble_text
        chat_engine_source = reaction.engine_source
        bridge = context.interaction_controller.node_bridge
        node_running = bool(bridge is not None and bridge.is_running)

    task_count = 0
    if context.task_manager is not None:
        context.task_manager.add_task("Release smoke check")
        task_count = len(context.task_manager.all_tasks())

    timer_state = "missing"
    if context.utility_timer is not None:
        context.utility_timer.start(60, label="Smoke")
        context.utility_timer.cancel()
        timer_state = str(context.utility_timer.state.value)

    focus_ok = context.focus_manager is not None
    notif_ok = context.notification_manager is not None
    reloaded = context.settings_manager.load()
    context.show_buddy(persist=False)
    context.qt_app.processEvents()
    rig_frames_ok = context.animation_controller.current_pixmap() is not None
    voice_available = bool(context.voice_manager is not None and context.voice_manager.is_available)
    voice_engine = context.voice_manager.engine_name if context.voice_manager is not None else "none"
    voice_reason = context.voice_manager.unavailable_reason if context.voice_manager is not None else "no_manager"

    ok = (
        len(discovered) >= 18
        and bool(chat_reply_text)
        and reloaded.get("character_id") == "shinobu"
        and task_count >= 1
        and focus_ok
        and notif_ok
        and rig_frames_ok
        and ONLINE_INTELLIGENCE_ENABLED is False
    )
    return {
        "ok": ok,
        "frozen": bool(getattr(sys, "frozen", False)),
        "app_version": APP_VERSION,
        "online_intelligence_enabled": ONLINE_INTELLIGENCE_ENABLED,
        "character_count": len(discovered),
        "characters": discovered,
        "chat_engine_source": chat_engine_source,
        "node_sidecar_running": node_running,
        "chat_reply_non_empty": bool(chat_reply_text),
        "voice_available": voice_available,
        "voice_engine": voice_engine,
        "voice_unavailable_reason": voice_reason,
        "timer_status": timer_state,
        "task_count": task_count,
        "rig_frames_ok": rig_frames_ok,
    }


def _get_or_create_qt_application(argv: Sequence[str] | None = None) -> QApplication:
    """Return the active QApplication or create and configure a new instance."""
    if sys.platform == "win32" and "PYTEST_CURRENT_TEST" not in os.environ:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_IDENTIFIER)
        except (AttributeError, OSError):
            pass

    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        qt_app = existing
    else:
        qt_app = QApplication(list(argv) if argv is not None else sys.argv)

    qt_app.setApplicationName(APP_NAME)
    qt_app.setApplicationVersion(APP_VERSION)
    qt_app.setOrganizationName(APP_ORG_NAME)
    qt_app.setOrganizationDomain(APP_ORG_DOMAIN)
    icon_path = get_app_icon_path()
    if icon_path is not None:
        qt_app.setWindowIcon(QIcon(str(icon_path)))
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
    idle_seconds_provider: Callable[[], float | None] | None = None,
    startup_manager: WindowsStartupManager | None = None,
    system_tray_available_fn: Callable[[], bool] | None = None,
    sound_player: SoundEffectPlayer | None = None,
    credential_store: GroqCredentialStore | None = None,
    voice_backend: VoiceBackendProtocol | None = None,
) -> ApplicationContext:
    """Initialize configuration, logging, Qt application, character engine, and windows."""
    cli_args = _parse_cli_args(argv)
    effective_data_dir = app_data_dir if app_data_dir is not None else cli_args.app_data_dir
    resolved_data_dir = get_app_data_dir(effective_data_dir)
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
    qt_app.setStyleSheet(winter_global_qss())
    main_window = MainWindow(settings=settings)

    character_registry = CharacterRegistry(
        builtin_dir=characters_dir,
        app_data_dir=resolved_data_dir,
        include_expansion=True,
    )
    raw_character_id = settings.get("character_id")
    configured_character_id = (
        raw_character_id.strip()
        if isinstance(raw_character_id, str) and raw_character_id.strip()
        else DEFAULT_CHARACTER_ID
    )
    if character_id is not None:
        target_character_id = character_id
        manifest = character_registry.load_manifest(
            target_character_id,
            allow_fallback_to_default=False,
        )
    else:
        target_character_id = configured_character_id
        manifest = character_registry.load_manifest(
            target_character_id,
            allow_fallback_to_default=True,
        )
        if manifest is not None:
            target_character_id = manifest.character_id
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
        motion_enabled=bool(settings.get("motion_detection_enabled", True)),
        character_id=target_character_id,
    )
    profile = load_onboarding_profile(settings)
    buddy_window.set_display_name(profile.character_display_name)
    user_scale = float(settings.get("buddy_size_scale", 1.0) or 1.0)
    if manifest is not None:
        buddy_window.apply_character_scale(max(0.50, min(2.00, manifest.default_scale * user_scale)))
    else:
        buddy_window.apply_character_scale(max(0.50, min(2.00, user_scale)))
    buddy_window.set_buddy_opacity(float(settings.get("buddy_opacity", 1.0) or 1.0))
    reduced_fx = bool(settings.get("reduced_visual_effects", False))
    main_window.set_animations_enabled(not reduced_fx)
    buddy_window.set_visual_effects_enabled(not reduced_fx)
    seasonal_enabled = bool(settings.get("seasonal_appearance_enabled", False))
    seasonal_theme = str(settings.get("active_seasonal_theme", "none") or "none") if seasonal_enabled else "none"
    animation_controller.configure_seasonal(
        enabled=seasonal_enabled,
        theme_id=seasonal_theme,
        snowfall_enabled=bool(settings.get("seasonal_snowfall_enabled", False)),
        reduced_seasonal_effects=bool(settings.get("reduced_seasonal_effects", False)),
        reduced_visual_effects=reduced_fx,
        smooth=False,
    )
    animation_controller.set_speed(float(settings.get("animation_speed", 1.0) or 1.0))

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

    utility_timer = CountdownTimer()
    alarm_scheduler = AlarmScheduler()
    focus_manager = FocusSessionManager()
    focus_manager.set_auto_continue_cycles(bool(settings.get("focus_auto_continue_cycles", False)))
    configured_pp = str(settings.get("personality_profile", DEFAULT_PERSONALITY_PROFILE))
    personality_routing = resolve_personality_routing(
        target_character_id,
        configured_personality_profile=configured_pp,
        display_name=profile.character_display_name,
        manifest=manifest,
    )
    personality_profile = personality_routing.python_profile
    history_store = ConversationHistoryStore(
        app_data_dir=resolved_data_dir,
        retention_days=int(settings.get("conversation_history_retention_days", 14) or 14),
    )
    utility_settings = parse_utility_settings(settings, app_logger=app_logger)
    activity_settings = parse_activity_settings(settings, app_logger=app_logger)

    interaction_context = InteractionContextManager(
        user_name=profile.user_name,
        buddy_display_name=profile.character_display_name,
        interaction_preference=profile.interaction_preference,
        is_focus_active_fn=lambda: focus_manager.is_in_focus_work,
        is_quiet_hours_fn=lambda: bool(
            break_reminder.settings.quiet_hours_enabled
            and is_in_quiet_hours(
                datetime.now(),
                break_reminder.settings.quiet_hours_start,
                break_reminder.settings.quiet_hours_end,
            )
        ),
    )
    interaction_context.set_runtime_flags(
        buddy_visible=False,
        onboarding_active=not is_onboarding_completed(settings),
    )
    interaction_context.set_return_greeting_policy(
        enabled=activity_settings.return_greeting_enabled,
        cooldown_seconds=activity_settings.return_greeting_cooldown_seconds,
    )
    interaction_context.set_utility_notification_policy(
        dnd_enabled=utility_settings.dnd_enabled,
        timer_notifications_enabled=utility_settings.timer_notifications_enabled,
        focus_notifications_enabled=utility_settings.focus_notifications_enabled,
    )
    interaction_context.set_interaction_preferences(
        proactive_enabled=bool(settings.get("proactive_interactions_enabled", True)),
        cooldown_scale=float(settings.get("interaction_cooldown_scale", 1.0) or 1.0),
        startup_greeting_enabled=bool(settings.get("startup_greeting_enabled", True)),
        speech_bubbles_enabled=bool(settings.get("speech_bubbles_enabled", True)),
        affection_bubbles_enabled=bool(settings.get("affection_bubbles_enabled", True)),
        suppress_proactive_during_focus=bool(settings.get("suppress_proactive_during_focus", True)),
        conversation_history_enabled=bool(settings.get("conversation_history_enabled", True)),
        dynamic_moods_enabled=bool(settings.get("dynamic_moods_enabled", True)),
        mood_sensitivity=str(settings.get("mood_sensitivity", "normal")),
        unanswered_reactions_enabled=bool(settings.get("unanswered_reactions_enabled", True)),
        idle_sleep_enabled=bool(settings.get("idle_sleep_enabled", True)),
        typing_reaction_enabled=bool(settings.get("typing_reaction_enabled", True)),
        interactive_reactions_enabled=bool(settings.get("interactive_reactions_enabled", True)),
        spontaneous_dialogue_enabled=bool(settings.get("spontaneous_dialogue_enabled", True)),
        attention_initiative_frequency=str(settings.get("attention_initiative_frequency", "balanced")),
        motion_detection_enabled=bool(settings.get("motion_detection_enabled", True)),
        motion_sensitivity=str(settings.get("motion_sensitivity", "normal")),
    )
    busy_active, busy_expired = interaction_context.busy_manager.restore(
        active=bool(settings.get("busy_mode_active", False)),
        until_iso=settings.get("busy_until_utc"),
    )
    if busy_expired:
        settings["busy_mode_active"] = False
        settings["busy_until_utc"] = None
        try:
            settings_manager.update({"busy_mode_active": False, "busy_until_utc": None}, validate=False)
        except OSError:
            pass
    elif busy_active:
        buddy_window.setToolTip(f"{profile.character_display_name} • Quietly waiting")

    node_bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            relationship_state_path=resolved_data_dir / RELATIONSHIP_STATE_FILENAME,
            companion_memory_path=resolved_data_dir / COMPANION_MEMORY_FILENAME,
            memory_enabled=bool(settings.get("conversation_history_enabled", True)),
            default_character_id=target_character_id,
        )
    )
    app_logger.info(
        "Personality sidecar mode: %s (target_character=%s).",
        "node_ts_engine" if node_bridge.is_available else "python_offline_fallback",
        target_character_id,
    )
    if node_bridge.is_available and "PYTEST_CURRENT_TEST" not in os.environ:
        node_bridge.prewarm_async()

    interaction_controller = InteractionController(
        animation_controller,
        personality_profile=personality_profile,
        personality_routing=personality_routing,
        context_manager=interaction_context,
        history_store=history_store,
        node_bridge=node_bridge,
        enable_proactive_timer=True,
    )
    activity_monitor = ActivityMonitor(
        poll_interval_ms=activity_settings.poll_interval_ms,
        idle_seconds_provider=idle_seconds_provider,
    )
    activity_monitor.set_enabled(activity_settings.enabled)
    activity_state_manager = ActivityStateManager(
        activity_settings,
        is_interaction_busy_fn=interaction_controller.is_busy_with_user,
    )
    break_reminder = BreakReminderManager(
        utility_settings,
        is_focus_active_fn=lambda: focus_manager.is_in_focus_work,
        is_cooldown_active_fn=interaction_context.is_proactive_cooldown_active,
    )
    task_manager = TaskManager(app_data_dir=resolved_data_dir)
    speech_bubble = SpeechBubble(
        always_on_top=always_on_top,
        screens_provider=screens_provider,
        enable_animations=not reduced_fx,
    )
    interaction_menu = BuddyInteractionMenu(
        buddy_display_name=profile.character_display_name,
        conversation_choices=interaction_controller.conversation_choices(),
        always_on_top=always_on_top,
        screens_provider=screens_provider,
    )
    chat_window = BuddyChatWindow(
        character_id=target_character_id,
        buddy_display_name=profile.character_display_name,
        mood=interaction_controller.current_mood.mood,
        always_on_top=always_on_top,
        enable_animations=not reduced_fx,
        screens_provider=screens_provider,
    )
    chat_window.set_character(
        character_id=target_character_id,
        display_name=profile.character_display_name,
        avatar_pixmap=animation_controller.current_pixmap(),
    )
    chat_window.update_busy_status(interaction_context.busy_status())
    if interaction_context.conversation_history_enabled:
        chat_window.load_history_records(history_store.load(character_id=target_character_id))
    utility_panel = BuddyUtilityPanel(
        timer=utility_timer,
        alarm_scheduler=alarm_scheduler,
        focus_manager=focus_manager,
        break_manager=break_reminder,
        task_manager=task_manager,
        utility_settings=utility_settings,
        buddy_display_name=profile.character_display_name,
        always_on_top=always_on_top,
        screens_provider=screens_provider,
    )
    character_library = BuddyCharacterLibrary(
        character_registry,
        active_character_id=target_character_id,
        seasonal_enabled=seasonal_enabled,
        favourites=settings.get("favourite_characters", []),
        always_on_top=always_on_top,
        screens_provider=screens_provider,
    )
    character_library.set_visual_effects_enabled(not reduced_fx)

    startup_mgr = startup_manager or WindowsStartupManager(
        app_data_dir=resolved_data_dir,
        app_logger=app_logger,
    )
    tray_controller = BuddyTrayController(
        buddy_display_name=profile.character_display_name,
        system_tray_available_fn=system_tray_available_fn,
        app_logger=app_logger,
    )
    tray_controller.update_state(
        buddy_visible=False,
        activity_paused=False,
        busy_active=busy_active,
        display_name=profile.character_display_name,
        avatar_pixmap=animation_controller.current_pixmap(),
    )
    notification_manager = DesktopNotificationManager(
        tray_provider=lambda: tray_controller,
        sound_player=sound_player
        or SoundEffectPlayer(cache_dir=resolved_data_dir / "cache", app_logger=app_logger),
        app_logger=app_logger,
    )
    notification_manager.update_policy(
        utility_settings=utility_settings,
        windows_notifications_enabled=bool(settings.get("windows_notifications_enabled", True)),
        busy_mode_active=busy_active,
    )

    voice_manager = VoiceSpeechManager(backend=voice_backend, engine_preference="auto")
    voice_manager.apply_settings(settings)

    context = ApplicationContext(
        qt_app=qt_app,
        settings_manager=settings_manager,
        settings=settings,
        logger=app_logger,
        main_window=main_window,
        buddy_window=buddy_window,
        animation_controller=animation_controller,
        app_data_dir=resolved_data_dir,
        interaction_controller=interaction_controller,
        speech_bubble=speech_bubble,
        interaction_menu=interaction_menu,
        activity_monitor=activity_monitor,
        activity_state_manager=activity_state_manager,
        utility_timer=utility_timer,
        alarm_scheduler=alarm_scheduler,
        focus_manager=focus_manager,
        break_reminder=break_reminder,
        task_manager=task_manager,
        utility_panel=utility_panel,
        utility_settings=utility_settings,
        character_registry=character_registry,
        character_library=character_library,
        chat_window=chat_window,
        startup_manager=startup_mgr,
        tray_controller=tray_controller,
        notification_manager=notification_manager,
        credential_store=credential_store or GroqCredentialStore(),
        voice_manager=voice_manager,
    )
    context._sync_online_conversation_settings()
    context._sync_voice_runtime_settings(settings)
    context.last_startup_result = startup_mgr.synchronize_on_launch(
        bool(settings.get("start_with_windows", False))
    )

    settings_window = BuddySettingsWindow(context)
    context.settings_window = settings_window

    speech_bubble.set_avoid_rects_provider(context._popup_collision_avoid_rects)

    qt_app.screenAdded.connect(lambda _s: context._reposition_active_popups())
    qt_app.screenRemoved.connect(lambda _s: context._reposition_active_popups())
    qt_app.primaryScreenChanged.connect(lambda _s: context._reposition_active_popups())

    buddy_window.position_changed.connect(
        lambda x, y, name: context.persist_buddy_position(x, y, name)
    )
    buddy_window.clicked.connect(context._on_buddy_clicked)
    buddy_window.drag_state_changed.connect(context._on_drag_state_changed)
    interaction_controller.set_motion_geometry_provider(
        lambda: (
            buddy_window.geometry(),
            buddy_window._screens_provider(),
            float(buddy_window.devicePixelRatioF()),
        )
    )
    buddy_window.motion_event_detected.connect(interaction_controller.handle_motion_event)
    buddy_window.moved.connect(lambda _x, _y: context._reposition_active_popups())
    buddy_window.close_to_tray_requested.connect(context._on_buddy_close_to_tray_requested)
    buddy_window.closed.connect(context._on_buddy_window_closed)
    buddy_window.visibility_changed.connect(context._on_buddy_visibility_changed)

    tray_controller.show_requested.connect(context.activate_from_tray)
    tray_controller.hide_requested.connect(context.hide_buddy)
    tray_controller.utilities_requested.connect(lambda: context.activate_and_open_utilities("timer"))
    tray_controller.settings_requested.connect(lambda: context.open_settings_dialog("general"))
    tray_controller.toggle_activity_paused_requested.connect(context.toggle_companion_paused)
    tray_controller.exit_requested.connect(lambda: context.exit_application())
    tray_controller.message_clicked.connect(context.on_tray_notification_clicked)

    interaction_menu.interaction_requested.connect(context.trigger_user_interaction)
    interaction_menu.utility_requested.connect(context.open_utility_panel)
    interaction_menu.library_requested.connect(context.open_character_library)
    interaction_menu.settings_requested.connect(context.open_settings_dialog)
    interaction_menu.quit_requested.connect(lambda: context.exit_application())
    interaction_menu.conversation_opened.connect(interaction_controller.start_conversation)
    interaction_menu.chat_requested.connect(context.open_chat_window)
    interaction_menu.repositioned.connect(context._on_interaction_menu_repositioned)
    interaction_menu.menu_closed.connect(context._on_interaction_menu_closed)
    utility_panel.utility_settings_updated.connect(context.update_utility_settings)
    character_library.character_selected.connect(context._on_library_character_selected)
    character_library.seasonal_appearance_toggled.connect(context.set_seasonal_appearance_enabled)
    character_library.favourites_changed.connect(context.update_favourite_characters)
    character_library.character_removed.connect(lambda _cid: settings_window.refresh_data_overview())

    interaction_controller.bubble_requested.connect(context._show_speech_bubble)
    interaction_controller.bubble_dismiss_requested.connect(
        lambda: speech_bubble.hide_bubble(animated=False)
    )
    interaction_controller.visual_feedback_requested.connect(
        lambda kind, dur: buddy_window.play_visual_feedback(kind, duration_ms=dur)
    )
    interaction_controller.mood_changed.connect(lambda snap: chat_window.set_mood(snap.mood))
    interaction_controller.async_chat_reply_ready.connect(context._on_async_chat_reply_ready)
    interaction_controller.busy_state_changed.connect(context._on_busy_state_changed)
    chat_window.message_submitted.connect(context._on_chat_message_submitted)
    chat_window.busy_duration_selected.connect(context._on_busy_duration_selected)
    chat_window.busy_cancelled.connect(context._on_busy_cancelled)
    chat_window.history_clear_requested.connect(context.clear_conversation_history)
    chat_window.user_typing_in_chat.connect(activity_state_manager.notify_chat_text_edited)
    chat_window.user_typing_in_chat_stopped.connect(activity_state_manager.notify_chat_typing_stopped)
    chat_window.chat_visibility_changed.connect(
        lambda vis: interaction_controller.context.set_runtime_flags(chat_open=vis)
    )
    chat_window.speak_requested.connect(context.speak_message_for_active_character)
    chat_window.stop_speech_requested.connect(voice_manager.stop_and_clear)
    chat_window.speech_mode_changed.connect(context._on_chat_speech_mode_changed)
    voice_manager.speech_started.connect(context._on_voice_speech_started)
    voice_manager.speech_finished.connect(context._on_voice_speech_finished)
    voice_manager.playback_state_changed.connect(context._on_voice_playback_state_changed)
    voice_manager.speech_error.connect(lambda err: context.logger.warning("Offline speech error: %s", err))
    speech_bubble.dismissed.connect(context._on_speech_bubble_dismissed)
    speech_bubble.cleared.connect(context._on_speech_bubble_cleared)

    activity_monitor.activity_sampled.connect(activity_state_manager.process_idle_sample)
    activity_monitor.activity_sampled.connect(lambda _i, _t: interaction_controller.tick_lifecycle())
    activity_monitor.keyboard_activity_detected.connect(activity_state_manager.notify_keyboard_activity)
    activity_state_manager.activity_state_changed.connect(
        interaction_controller.handle_activity_state_change
    )
    activity_state_manager.typing_started.connect(interaction_controller.handle_typing_started)
    activity_state_manager.typing_stopped.connect(interaction_controller.handle_typing_stopped)
    activity_state_manager.activity_state_changed.connect(break_reminder.set_activity_state)
    activity_state_manager.sleep_requested.connect(interaction_controller.handle_activity_sleep)
    activity_state_manager.wake_requested.connect(interaction_controller.handle_activity_wake)

    utility_timer.state_changed.connect(context._on_utility_timer_state_changed)
    utility_timer.completed.connect(
        lambda label: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_TIMER_DONE,
            topic_tag=label,
            force=True,
        )
    )
    alarm_scheduler.alarm_triggered.connect(
        lambda entry: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_ALARM_DONE,
            topic_tag=getattr(entry, "label", ""),
            force=True,
        )
    )
    focus_manager.focus_started.connect(
        lambda _preset: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_FOCUS_START,
            source=InteractionSource.USER,
            force=False,
        )
    )
    focus_manager.focus_encouragement_due.connect(
        lambda: context.trigger_utility_reaction(
            InteractionCategory.BUDDY_INITIATED,
            source=InteractionSource.BUDDY,
            force=False,
        )
    )
    focus_manager.focus_completed.connect(
        lambda _count: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_FOCUS_DONE, force=True
        )
    )
    focus_manager.break_started.connect(
        lambda _mins: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_BREAK_START, force=True
        )
    )
    focus_manager.break_completed.connect(
        lambda: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_BREAK_DONE, force=True
        )
    )
    break_reminder.reminder_triggered.connect(
        lambda _payload: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_BREAK_REMINDER,
            source=InteractionSource.BUDDY,
            force=True,
        )
    )
    task_manager.task_completed.connect(
        lambda _item: context.trigger_utility_reaction(
            InteractionCategory.UTILITY_TASK_COMPLETE,
            source=InteractionSource.USER,
            force=False,
        )
    )

    return context


def run_application(
    argv: Sequence[str] | None = None,
    *,
    app_data_dir: Path | str | None = None,
    enable_console_logging: bool = False,
    screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
    characters_dir: Path | str | None = None,
    character_id: str | None = None,
    single_instance: bool = True,
    system_tray_available_fn: Callable[[], bool] | None = None,
) -> int:
    """Initialize Desktop Buddy, enforce single-instance, attach System Tray, and start Qt loop."""
    cli_args = _parse_cli_args(argv)
    effective_data_dir = app_data_dir if app_data_dir is not None else cli_args.app_data_dir
    resolved_data_dir = get_app_data_dir(effective_data_dir)

    context: ApplicationContext | None = None
    instance_guard: SingleInstanceGuard | None = None
    exit_code = 1

    try:
        _get_or_create_qt_application(argv)
        if single_instance:
            instance_guard = SingleInstanceGuard(resolved_data_dir)
            if not instance_guard.acquire():
                return 0

        context = initialize_application(
            argv=argv,
            app_data_dir=resolved_data_dir,
            enable_console_logging=enable_console_logging,
            screens_provider=screens_provider,
            characters_dir=characters_dir,
            character_id=character_id,
            system_tray_available_fn=system_tray_available_fn,
        )
        if instance_guard is not None:
            context.single_instance_guard = instance_guard
            instance_guard.activation_requested.connect(lambda _cmd: context.activate_from_tray())

        if not cli_args.hidden and context.settings.get("buddy_visible") is False:
            context.logger.info(
                "Buddy visibility was false in saved settings; showing buddy window on startup."
            )
            context.persist_setting("buddy_visible", True)

        if cli_args.smoke_test:
            report = _execute_frozen_smoke_self_check(context)
            if cli_args.smoke_report:
                import json

                report_path = Path(str(cli_args.smoke_report))
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            QTimer.singleShot(80, context.exit_application)
            exit_code = int(context.qt_app.exec())
            return exit_code if report.get("ok") else 1

        if context.needs_onboarding():
            onboarding_window = context.create_onboarding_window()
            context.logger.info("First-launch onboarding started.")
            onboarding_window.show()
            onboarding_window.raise_()
            onboarding_window.activateWindow()
        else:
            tray_active = context._start_tray_if_configured()
            if cli_args.hidden and tray_active:
                context.hide_buddy(persist=False)
                context.logger.info("Started Desktop Buddy minimized to System Tray.")
            else:
                context.show_buddy()
                context.trigger_startup_greeting()
        exit_code = int(context.qt_app.exec())
        return exit_code
    except Exception as exc:
        if context is not None:
            context.logger.exception("Unhandled runtime error in %s: %s", APP_NAME, type(exc).__name__)
        else:
            existing_logger = logging.getLogger("desktop_buddy")
            if existing_logger.handlers:
                existing_logger.exception("Startup failure in %s: %s", APP_NAME, type(exc).__name__)
        if sys.stderr is not None:
            print(f"Error: {APP_NAME} failed to start ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 1
    finally:
        if instance_guard is not None and (context is None or context.single_instance_guard is not instance_guard):
            instance_guard.stop()
        if context is not None:
            context._shutting_down = True
            context._exit_completed = True
            context._shutdown_runtime_components()
            context.qt_app.setQuitOnLastWindowClosed(True)
            if context.buddy_window.isVisible():
                context.buddy_window.force_close()
            else:
                context.persist_buddy_position()
            context._shutting_down = False
            log_shutdown(exit_code=exit_code, app_logger=context.logger)
        shutdown_logging()
