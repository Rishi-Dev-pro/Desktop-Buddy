"""End-to-end UI, artwork expression distinctness, and lifecycle tests for Phase 05."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QImage, QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.registry import load_default_character
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import ConversationHistoryStore
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds


def _make_mouse(
    event_type: QEvent.Type,
    local_pt: QPoint,
    global_pt: QPoint,
    button: Qt.MouseButton,
    buttons: Qt.MouseButton,
) -> QMouseEvent:
    lp = QPointF(local_pt)
    gp = QPointF(global_pt)
    return QMouseEvent(event_type, lp, lp, gp, button, buttons, Qt.KeyboardModifier.NoModifier)


def test_mochi_artwork_expressions_are_visually_distinct_across_all_seven_states() -> None:
    """Audit all 7 Mochi states' rendered PNGs to verify distinct visual expressions exist."""
    manifest = load_default_character()
    assert manifest is not None

    digests: dict[str, bytes] = {}
    for state in (
        AnimationState.IDLE,
        AnimationState.HAPPY,
        AnimationState.SAD,
        AnimationState.THINKING,
        AnimationState.SLEEPING,
        AnimationState.EXCITED,
        AnimationState.TALKING,
    ):
        # Compare expressive peak frame_002 across states
        path = manifest.animations[state.value].frame_paths[1]
        img = QImage(str(path)).convertToFormat(QImage.Format.Format_ARGB32)
        assert not img.isNull()
        digests[state.value] = bytes(img.constBits())

    assert len(set(digests.values())) == 7


def test_buddy_click_menu_pet_hug_talk_escape_and_drag_tethering(tmp_path: Path) -> None:
    """Clicking Mochi opens compact menu, triggers animations/bubbles, escapes cleanly, and follows drag."""
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Jordan",
            "character_display_name": "Pebble",
            "interaction_preference": "very_interactive",
        }
    )
    screens = [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]

    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=lambda: screens,
    )

    try:
        context.show_buddy()
        assert context.interaction_menu is not None
        assert context.speech_bubble is not None
        assert context.interaction_controller is not None
        assert context.interaction_menu.isVisible() is False

        # Simple click below drag threshold opens compact interaction menu near Pebble.
        pos = context.buddy_window.pos()
        click_global = pos + QPoint(50, 50)
        context.buddy_window.mousePressEvent(
            _make_mouse(
                QEvent.Type.MouseButtonPress,
                QPoint(50, 50),
                click_global,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
            )
        )
        context.buddy_window.mouseReleaseEvent(
            _make_mouse(
                QEvent.Type.MouseButtonRelease,
                QPoint(50, 50),
                click_global,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
            )
        )

        menu = context.interaction_menu
        assert menu.isVisible() is True
        assert menu.header_label.text() == "Pebble"
        assert screens[0].available_geometry.contains(menu.geometry())
        assert not menu.geometry().intersects(context.buddy_window.geometry())

        # Clicking Pet shows happy expression + SpeechBubble without duplicate menu/bubble windows.
        menu.action_buttons["pet"].click()
        assert menu.isVisible() is False
        assert context.current_animation_state() == AnimationState.HAPPY.value
        assert context.speech_bubble.isVisible() is True
        assert context.speech_bubble.active_category == "pet"
        first_bubble_text = context.speech_bubble.message_label.text()

        # Re-open menu -> open Talk -> press Escape -> closes cleanly and returns thinking -> idle!
        context.open_interaction_menu()
        assert menu.isVisible() is True
        menu.action_buttons["talk"].click()
        assert context.current_animation_state() == AnimationState.THINKING.value
        menu.keyPressEvent(
            QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
        )
        assert menu.isVisible() is False
        assert context.current_animation_state() == AnimationState.IDLE.value

        # Talk -> Had a win! -> excited + recorded history entry!
        context.open_interaction_menu()
        menu.action_buttons["talk"].click()
        menu.choice_buttons["good_news"].click()
        assert context.current_animation_state() == AnimationState.EXCITED.value
        assert context.speech_bubble.isVisible() is True
        assert context.speech_bubble.message_label.text() != first_bubble_text

        records = ConversationHistoryStore(app_data_dir=tmp_path).load()
        assert len(records) == 1
        assert records[0].category == "positive_share"

        # Dragging Mochi keeps active SpeechBubble tethered cleanly without interference.
        bubble_start = context.speech_bubble.pos()
        start_pos = context.buddy_window.pos()
        press_pt = start_pos + QPoint(50, 50)
        move_pt = press_pt + QPoint(-140, -90)
        context.buddy_window.mousePressEvent(
            _make_mouse(
                QEvent.Type.MouseButtonPress,
                QPoint(50, 50),
                press_pt,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
            )
        )
        context.buddy_window.mouseMoveEvent(
            _make_mouse(
                QEvent.Type.MouseMove,
                QPoint(50, 50),
                move_pt,
                Qt.MouseButton.NoButton,
                Qt.MouseButton.LeftButton,
            )
        )
        context.buddy_window.mouseReleaseEvent(
            _make_mouse(
                QEvent.Type.MouseButtonRelease,
                QPoint(50, 50),
                move_pt,
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
            )
        )
        assert context.buddy_window.pos() == start_pos + QPoint(-140, -90)
        assert context.speech_bubble.pos() != bubble_start
        # Simple drag must NOT open interaction menu.
        assert menu.isVisible() is False
    finally:
        context.close_buddy()
        context.main_window.close()
        assert context.interaction_controller is not None
        assert context.interaction_controller.proactive_timer_active is False
        assert context.interaction_controller.followup_timer_active is False
        assert context.animation_controller.player.timer_active is False
        assert context.speech_bubble is not None and context.speech_bubble.isVisible() is False
        shutdown_logging()


def test_hide_buddy_pauses_interaction_timers_and_hides_popups(tmp_path: Path) -> None:
    """Hiding BuddyWindow hides active menu/bubble and pauses proactive timers cleanly."""
    SettingsManager(app_data_dir=tmp_path).update({"onboarding_completed": True})
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)

    try:
        context.show_buddy()
        assert context.interaction_controller is not None
        assert context.interaction_controller.proactive_timer_active is True

        context.trigger_user_interaction("hug", force=True)
        assert context.speech_bubble is not None
        assert context.speech_bubble.isVisible() is True

        context.hide_buddy()
        assert context.buddy_window.isVisible() is False
        assert context.speech_bubble.isVisible() is False
        assert context.interaction_controller.proactive_timer_active is False
        assert context.interaction_controller.followup_timer_active is False
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()


def test_quiet_preference_skips_startup_greeting(tmp_path: Path) -> None:
    """Quiet interaction preference avoids unsolicited startup speech bubble."""
    SettingsManager(app_data_dir=tmp_path).update(
        {"onboarding_completed": True, "interaction_preference": "quiet"}
    )
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        context.show_buddy()
        context.trigger_startup_greeting()
        QTest.qWait(300)
        assert context.speech_bubble is not None
        assert context.speech_bubble.isVisible() is False
    finally:
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()


def test_onboarding_finish_syncs_interaction_profile_and_dismissal_suppresses_proactive(
    tmp_path: Path,
) -> None:
    """Completing onboarding updates interactive menu/profile names and schedules welcome bubble."""
    context = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    onboarding = context.create_onboarding_window(enable_transitions=False)
    try:
        onboarding.show()
        onboarding.handle_next()
        onboarding.user_name_screen.name_input.setText("Morgan")
        onboarding.handle_next()
        onboarding.handle_next()
        onboarding.name_buddy_screen.buddy_name_input.setText("Mochi Puff")
        onboarding.handle_next()
        onboarding.handle_next()
        onboarding.handle_next()

        assert context.interaction_menu is not None
        assert context.interaction_menu.header_label.text() == "Mochi Puff"
        assert context.interaction_controller is not None
        assert context.interaction_controller.context.user_name == "Morgan"

        # Wait for scheduled welcome greeting bubble and dismiss it to confirm suppression.
        QTest.qWait(350)
        assert context.speech_bubble is not None
        assert context.speech_bubble.isVisible() is True

        context.speech_bubble.dismiss_button.click()
        assert context.speech_bubble.isVisible() is False
        suppressed = context.interaction_controller.try_buddy_initiated_interaction()
        assert suppressed.accepted is False
        assert suppressed.rejection_reason == "suppressed"
    finally:
        if onboarding.isVisible():
            onboarding.close()
        context.close_buddy()
        context.main_window.close()
        shutdown_logging()
