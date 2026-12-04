"""End-to-end integration tests for Phase 07 companion utilities and Buddy UX."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import DEFAULT_SETTINGS
from desktop_buddy.interaction import InteractionCategory, InteractionEvent, InteractionSource
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds
from desktop_buddy.utilities import FocusPhase, TaskPriority, TimerState


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _setup_onboarded_dir(tmp_path: Path, **extra_settings: object) -> None:
    payload: dict[str, object] = {
        "onboarding_completed": True,
        "user_name": "Jordan",
        "character_display_name": "Mochi",
        "interaction_preference": "very_interactive",
        **extra_settings,
    }
    SettingsManager(app_data_dir=tmp_path).update(payload)


def test_interaction_menu_opens_all_utility_tabs_and_reanchors_cleanly(tmp_path: Path) -> None:
    """Utility buttons in interaction menu open each panel tab within bounds and close on Esc."""
    _setup_onboarded_dir(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        QApplication.processEvents()
        assert context.interaction_menu is not None
        assert context.utility_panel is not None

        for key in ("timer", "focus", "tasks", "breaks"):
            context.open_interaction_menu()
            QApplication.processEvents()
            assert context.interaction_menu.isVisible()

            context.interaction_menu._utility_buttons[key].click()
            QApplication.processEvents()

            assert not context.interaction_menu.isVisible()
            assert context.utility_panel.isVisible()
            assert context.utility_panel.active_tab() == key
            panel_rect = context.utility_panel.geometry()
            assert _primary_screens()[0].available_geometry.contains(panel_rect)
            assert not panel_rect.intersects(context.buddy_window.geometry())

        # Moving buddy reanchors visible utility panel inside available screen geometry.
        context.buddy_window.move(100, 120)
        QApplication.processEvents()
        assert _primary_screens()[0].available_geometry.contains(context.utility_panel.geometry())
        assert not context.utility_panel.geometry().intersects(context.buddy_window.geometry())

        # Escape dismisses cleanly and stops UI refresh timer.
        esc = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(context.utility_panel, esc)
        QApplication.processEvents()
        assert not context.utility_panel.isVisible()
        assert not context.utility_panel._ui_refresh_timer.isActive()
    finally:
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_timer_alarm_and_focus_reactions_plus_hidden_buddy_continuation(tmp_path: Path) -> None:
    """Timers continue while BuddyWindow is hidden; Focus and Alarm emit companion reactions."""
    _setup_onboarded_dir(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        context.open_utility_panel("timer")
        QApplication.processEvents()

        panel = context.utility_panel
        timer = context.utility_timer
        alarms = context.alarm_scheduler
        focus = context.focus_manager
        assert panel is not None and timer is not None and alarms is not None and focus is not None

        # 1. Start custom short countdown via UI controls & verify buddy speech/reaction.
        panel._timer_custom_label.setText("Tea Brew")
        panel._timer_custom_min.setValue(0)
        panel._timer_custom_sec.setValue(1)
        panel._timer_start_custom_btn.click()
        QApplication.processEvents()
        assert timer.state == TimerState.RUNNING
        assert timer.label == "Tea Brew"
        assert context.speech_bubble is not None and context.speech_bubble.isVisible()

        # Zero duration triggers inline validation without changing timer state.
        panel._timer_custom_sec.setValue(0)
        panel._timer_start_custom_btn.click()
        assert panel._timer_error_label.isVisible()

        # 2. Hide buddy while active timer runs: panel/break stop, timer keeps running accurately!
        context.hide_buddy()
        QApplication.processEvents()
        assert not context.buddy_window.isVisible()
        assert not panel.isVisible()
        assert context.break_reminder is not None and not context.break_reminder.timer_active
        assert timer.timer_active

        # Wait past 1s deadline while hidden -> timer finishes cleanly without hidden bubble crash.
        deadline = time.monotonic() + 2.5
        while timer.state == TimerState.RUNNING and time.monotonic() < deadline:
            QApplication.processEvents()
            time.sleep(0.05)

        assert timer.state == TimerState.COMPLETED
        assert timer.notification_pending
        assert not context.speech_bubble.isVisible()

        # Restore buddy -> UI shows Dismiss option and dismisses cleanly.
        context.show_buddy()
        context.open_utility_panel("timer")
        QApplication.processEvents()
        assert panel._timer_dismiss_btn.isVisibleTo(panel)
        panel._timer_dismiss_btn.click()
        assert not timer.notification_pending

        # 3. Alarm scheduling + trigger + dismissal through UI.
        alarms.schedule_duration_alarm(0.05, label="Standup")
        time.sleep(0.08)
        fired = alarms.check_alarms()
        QApplication.processEvents()
        assert len(fired) == 1
        assert len(alarms.pending_alarms()) == 1
        assert context.speech_bubble.isVisible()
        assert context.interaction_controller is not None
        assert (
            context.interaction_controller.context.recent_categories[-1]
            == InteractionCategory.UTILITY_ALARM_DONE.value
        )
        alarms.dismiss_alarm(fired[0].alarm_id)
        assert len(alarms.pending_alarms()) == 0

        # 4. Focus session UI flow + reactions + preset persistence.
        panel.select_tab("focus")
        short_idx = panel._focus_preset_combo.findData("short_focus")
        panel._focus_preset_combo.setCurrentIndex(short_idx)
        panel._focus_start_btn.click()
        QApplication.processEvents()
        assert focus.phase == FocusPhase.FOCUS
        assert context.settings["utility_default_focus_preset"] == "short_focus"

        panel._focus_pause_btn.click()
        assert focus.phase == FocusPhase.PAUSED
        panel._focus_pause_btn.click()
        assert focus.phase == FocusPhase.FOCUS
        focus.focus_encouragement_due.emit()
        QApplication.processEvents()
        assert context.speech_bubble.isVisible()

        panel._focus_end_btn.click()
        assert focus.phase == FocusPhase.IDLE
    finally:
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()


def test_tasks_ui_crud_validation_relaunch_persistence_and_log_privacy(tmp_path: Path) -> None:
    """Task UI validates inputs, edits, completes with celebration, persists cleanly, and logs no titles."""
    _setup_onboarded_dir(tmp_path)
    secret_title = "Pay secret electricity bill"
    edited_title = "Confirm bank transfer"

    context1 = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context1.show_buddy()
        context1.open_utility_panel("tasks")
        QApplication.processEvents()
        panel = context1.utility_panel
        tasks = context1.task_manager
        assert panel is not None and tasks is not None

        # Reject empty task title & bad HH:MM gracefully with inline feedback.
        panel._task_title_edit.setText("   ")
        panel._on_submit_task()
        assert panel._task_error_label.isVisible()
        assert len(tasks.pending_tasks()) == 0

        panel._task_title_edit.setText(secret_title)
        panel._task_due_edit.setText("99:99")
        panel._on_submit_task()
        assert panel._task_error_label.isVisible()
        assert len(tasks.pending_tasks()) == 0

        # Valid add
        panel._task_due_edit.setText("17:30")
        high_idx = panel._task_priority_combo.findData(TaskPriority.HIGH.value)
        panel._task_priority_combo.setCurrentIndex(high_idx)
        panel._on_submit_task()
        QApplication.processEvents()
        assert not panel._task_error_label.isVisible()
        created = tasks.pending_tasks()[0]
        assert created.title == secret_title
        assert created.due_time == "17:30"

        # Inline edit
        panel._begin_task_edit(created)
        panel._task_title_edit.setText(edited_title)
        panel._on_submit_task()
        QApplication.processEvents()
        assert tasks.get_task(created.task_id) is not None
        assert tasks.get_task(created.task_id).title == edited_title

        # Complete via TaskManager (checkbox action) triggers celebration & summary count.
        tasks.complete_task(created.task_id)
        QApplication.processEvents()
        assert tasks.daily_completed_count() == 1
        assert "Done today: 1" in panel._tasks_summary_label.text()
        assert context1.speech_bubble is not None and context1.speech_bubble.isVisible()
    finally:
        context1.buddy_window.close()
        context1.main_window.close()
        shutdown_logging()

    # Re-initialize against same directory -> verify persistence + zero leaked titles in log.
    context2 = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        assert context2.task_manager is not None
        completed = context2.task_manager.completed_tasks()
        assert len(completed) == 1
        assert completed[0].title == edited_title

        log_text = (tmp_path / "logs" / "desktop_buddy.log").read_text(encoding="utf-8")
        assert secret_title not in log_text
        assert edited_title not in log_text
    finally:
        context2.buddy_window.close()
        context2.main_window.close()
        shutdown_logging()


def test_dnd_quiet_hours_notification_toggles_and_clean_timer_shutdown(tmp_path: Path) -> None:
    """DND & notification toggles suppress ambient bubbles accurately and leave zero live QTimers on close."""
    _setup_onboarded_dir(tmp_path)
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        context.show_buddy()
        context.open_utility_panel("breaks")
        QApplication.processEvents()
        panel = context.utility_panel
        assert panel is not None and context.speech_bubble is not None

        # Enable DND through UI checkbox -> persists and blocks bubbles across utilities & proactive.
        panel._dnd_cb.setChecked(True)
        QApplication.processEvents()
        assert context.settings["utility_dnd_enabled"] is True
        assert context.interaction_controller is not None
        assert context.interaction_controller.context.dnd_enabled is True

        context.trigger_utility_reaction(InteractionCategory.UTILITY_TIMER_DONE, force=True)
        assert not context.speech_bubble.isVisible()

        proactive = context.interaction_controller.handle_event(
            InteractionEvent(
                category=InteractionCategory.BUDDY_INITIATED,
                source=InteractionSource.BUDDY,
            )
        )
        assert proactive.accepted is False
        assert proactive.rejection_reason == "dnd"

        # Disable DND, disable ONLY timer bubbles -> timer silent, task completion speaks.
        panel._dnd_cb.setChecked(False)
        panel._timer_notif_cb.setChecked(False)
        QApplication.processEvents()
        context.trigger_utility_reaction(InteractionCategory.UTILITY_TIMER_DONE, force=True)
        assert not context.speech_bubble.isVisible()

        context.trigger_utility_reaction(InteractionCategory.UTILITY_TASK_COMPLETE, force=True)
        assert context.speech_bubble.isVisible()
    finally:
        context.buddy_window.close()
        context.main_window.close()
        context.animation_controller.shutdown()
        shutdown_logging()

    assert context.utility_timer is not None and not context.utility_timer.timer_active
    assert context.alarm_scheduler is not None and not context.alarm_scheduler.timer_active
    assert context.focus_manager is not None and not context.focus_manager.timer.timer_active
    assert context.break_reminder is not None and not context.break_reminder.timer_active
    assert context.interaction_controller is not None
    assert not context.interaction_controller.proactive_timer_active
    assert not context.interaction_controller.followup_timer_active
    assert context.utility_panel is not None and not context.utility_panel._ui_refresh_timer.isActive()


def test_onboarding_keeps_break_reminders_paused_until_completion(tmp_path: Path) -> None:
    """First-launch onboarding stays uninterrupted by break reminders until completed."""
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        assert context.needs_onboarding()
        assert context.break_reminder is not None
        assert not context.break_reminder.timer_active

        completed_settings = dict(DEFAULT_SETTINGS)
        completed_settings.update(
            {
                "onboarding_completed": True,
                "user_name": "Alex",
                "character_display_name": "Pebble",
                "interaction_preference": "balanced",
            }
        )
        context.complete_onboarding_transition(completed_settings)
        QApplication.processEvents()

        assert context.buddy_window.isVisible()
        assert context.break_reminder.timer_active
        assert context.utility_panel is not None
        assert "Pebble" in context.utility_panel._title_label.text()
    finally:
        context.buddy_window.close()
        context.main_window.close()
        shutdown_logging()
