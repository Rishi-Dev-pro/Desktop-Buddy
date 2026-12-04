"""End-to-end tests for activity synchronization, sleep/wake cooldowns, settings, and privacy."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer

from desktop_buddy.activity import ActivityMonitor, UserActivityState, get_os_idle_seconds
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import InteractionCategory
from desktop_buddy.logging.logger import shutdown_logging


def test_end_to_end_sleep_wake_cooldown_and_interaction_protection(tmp_path: Path) -> None:
    """Full lifecycle: short pause stays idle, extended triggers sleep, wake honors cooldown & busy interactions."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Jordan",
            "character_display_name": "Mochi",
            "interaction_preference": "balanced",
            "inactivity_threshold_seconds": 15.0,
            "extended_inactivity_threshold_seconds": 30.0,
            "activity_return_greeting_enabled": True,
            "activity_return_greeting_cooldown_seconds": 120.0,
        }
    )

    sim_idle = 0.5
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        idle_seconds_provider=lambda: sim_idle,
    )

    try:
        context.show_buddy()
        assert context.activity_monitor is not None
        assert context.activity_state_manager is not None
        assert context.interaction_controller is not None
        assert context.speech_bubble is not None
        assert context.activity_monitor.is_running is True
        assert len(context.activity_monitor.findChildren(QTimer)) == 1

        # Calling show_buddy again must not allocate duplicate timers.
        context.show_buddy()
        assert len(context.activity_monitor.findChildren(QTimer)) == 1

        # 1. Active working stays unobtrusive (idle, no bubble).
        sim_idle = 1.0
        context.activity_monitor.poll_once()
        assert context.activity_state_manager.current_state == UserActivityState.ACTIVE_WORKING
        assert context.current_animation_state() == AnimationState.IDLE.value
        assert context.speech_bubble.isVisible() is False

        # 2. Short inactivity avoids premature sleep and avoids messages.
        sim_idle = 20.0
        context.activity_monitor.poll_once()
        assert context.activity_state_manager.current_state == UserActivityState.SHORT_INACTIVE
        assert context.current_animation_state() == AnimationState.IDLE.value
        assert context.speech_bubble.isVisible() is False

        # 3. Petting/talking interaction protects against extended inactivity sleep interruption.
        sim_idle = 35.0
        context.trigger_user_interaction(InteractionCategory.CONVERSATION_START, force=True)
        assert context.current_animation_state() == AnimationState.THINKING.value
        context.activity_monitor.poll_once()
        # Still thinking; sleep deferred safely until user stops conversing.
        assert context.current_animation_state() == AnimationState.THINKING.value

        context.interaction_controller.end_conversation()
        assert context.current_animation_state() == AnimationState.IDLE.value

        # 4. Now idle & inactive past extended threshold -> enters sleeping silently without dialogue.
        context.activity_monitor.poll_once()
        assert context.activity_state_manager.current_state == UserActivityState.EXTENDED_INACTIVE
        assert context.current_animation_state() == AnimationState.SLEEPING.value
        assert context.speech_bubble.isVisible() is False

        # Proactive buddy check-ins stay suppressed while user is sleeping / away.
        proactive = context.interaction_controller.try_buddy_initiated_interaction()
        assert proactive.accepted is False
        assert proactive.rejection_reason == "user_inactive"

        # 5. Returning activity wakes Mochi cleanly into happy + greeting bubble.
        sim_idle = 0.2
        context.activity_monitor.poll_once()
        assert context.activity_state_manager.current_state == UserActivityState.ACTIVE_WORKING
        assert context.current_animation_state() == AnimationState.HAPPY.value
        assert context.speech_bubble.isVisible() is True
        first_greeting = context.speech_bubble.message_label.text()
        assert first_greeting

        # 6. Return greeting cooldown suppresses repeat speech bubbles while still waking animation.
        context.speech_bubble.hide_bubble(animated=False)
        sim_idle = 35.0
        context.set_animation_state(AnimationState.IDLE, force=True)
        context.activity_monitor.poll_once()
        assert context.current_animation_state() == AnimationState.SLEEPING.value

        sim_idle = 0.1
        context.activity_monitor.poll_once()
        assert context.activity_state_manager.current_state == UserActivityState.ACTIVE_WORKING
        assert context.current_animation_state() == AnimationState.HAPPY.value
        assert context.speech_bubble.isVisible() is False

        # 7. Petting while sleeping wakes Mochi directly without needing OS idle change first.
        sim_idle = 40.0
        context.set_animation_state(AnimationState.IDLE, force=True)
        context.activity_monitor.poll_once()
        assert context.current_animation_state() == AnimationState.SLEEPING.value

        pet = context.trigger_user_interaction(InteractionCategory.PET, force=True)
        assert pet is not None and pet.accepted is True
        assert context.current_animation_state() == AnimationState.HAPPY.value
        assert context.activity_state_manager.current_state == UserActivityState.ACTIVE_WORKING
    finally:
        context.close_buddy()
        context.main_window.close()
        assert context.activity_monitor is not None
        assert context.activity_monitor.is_running is False
        assert context.interaction_controller is not None
        assert context.interaction_controller.proactive_timer_active is False
        assert context.animation_controller.player.timer_active is False
        shutdown_logging()


def test_quiet_mode_and_disabled_switch_and_settings_persistence(tmp_path: Path) -> None:
    """Quiet mode suppresses return greeting bubbles; disabling stops monitor and persists."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "interaction_preference": "quiet",
            "inactivity_threshold_seconds": 10.0,
            "extended_inactivity_threshold_seconds": 20.0,
        }
    )

    sim_idle = 0.0
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        idle_seconds_provider=lambda: sim_idle,
    )
    try:
        context.show_buddy()
        assert context.activity_monitor is not None
        assert context.speech_bubble is not None

        sim_idle = 25.0
        context.activity_monitor.poll_once()
        assert context.current_animation_state() == AnimationState.SLEEPING.value

        # Quiet mode wakes smoothly to idle without annoying speech bubble.
        sim_idle = 0.2
        context.activity_monitor.poll_once()
        assert context.current_animation_state() == AnimationState.IDLE.value
        assert context.speech_bubble.isVisible() is False

        # Disabling stops activity polling and persists setting.
        context.set_activity_awareness_enabled(False)
        assert context.activity_monitor.is_running is False
        assert context.activity_state_manager is not None
        assert context.activity_state_manager.current_state == UserActivityState.DISABLED

        reloaded = SettingsManager(app_data_dir=tmp_path).load()
        assert reloaded["activity_awareness_enabled"] is False

        # Update custom settings and confirm validation & persistence across restart.
        context.update_activity_settings(
            {
                "activity_awareness_enabled": True,
                "activity_poll_interval_ms": 1500,
                "inactivity_threshold_seconds": 45.0,
                "extended_inactivity_threshold_seconds": 150.0,
                "activity_return_greeting_enabled": False,
            }
        )
        assert context.activity_monitor.is_running is True
        assert context.activity_monitor.poll_interval_ms == 1500
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()

    second = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        assert second.activity_state_manager is not None
        assert second.activity_state_manager.settings.inactivity_threshold_seconds == 45.0
        assert second.activity_state_manager.settings.extended_inactivity_threshold_seconds == 150.0
        assert second.activity_state_manager.settings.return_greeting_enabled is False
    finally:
        second.close_buddy()
        second.main_window.close()
        shutdown_logging()


def test_real_os_idle_provider_and_startup_baseline_offset_privacy(tmp_path: Path) -> None:
    """Windows GetLastInputInfo returns non-negative scalar, re-anchors startup idle, and stores zero input."""
    if sys.platform == "win32":
        idle_val = get_os_idle_seconds()
        assert idle_val is None or (isinstance(idle_val, float) and idle_val >= 0.0)

    # Verify default cap_stale_startup_idle anchors stale initial idle cleanly without immediate sleep.
    raw_idle = 1500.0
    monitor = ActivityMonitor(
        poll_interval_ms=2000,
        idle_seconds_provider=lambda: raw_idle,
        cap_stale_startup_idle=True,
    )
    monitor.start()
    try:
        assert monitor.current_idle_seconds == 0.0
        assert monitor.is_user_active is True

        # Elapsed 305s of real continued idleness rises cleanly above baseline (1805 - 1500 = 305).
        raw_idle = 1805.0
        sampled = monitor.poll_once()
        assert sampled == pytest.approx(305.0)
        assert monitor.is_user_active is False

        # Ensure zero raw keyboard/window/clipboard attrs or stored input lists exist on monitor.
        state_dump = json.dumps(
            {
                k: v
                for k, v in monitor.__dict__.items()
                if isinstance(v, (int, float, str, bool, list, dict))
            }
        )
        assert "key" not in state_dump.lower()
        assert "clipboard" not in state_dump.lower()
        assert "window_title" not in state_dump.lower()
    finally:
        monitor.shutdown()

    # Verify hide_buddy stops activity timer cleanly too.
    SettingsManager(app_data_dir=tmp_path).update({"onboarding_completed": True})
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        context.show_buddy()
        assert context.activity_monitor is not None and context.activity_monitor.is_running is True
        context.hide_buddy()
        assert context.activity_monitor.is_running is False
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()
