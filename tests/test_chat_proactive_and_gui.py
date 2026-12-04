"""Phase 10.0 tests for Chat UI, offline context conversation, proactive variety, & DPI sizing."""

from __future__ import annotations

import logging
import random
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import CompanionMood, ConversationHistoryStore
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import OfflineConversationEngine, load_personality_profile
from desktop_buddy.ui.chat_window import BuddyChatWindow
from desktop_buddy.ui.positioning import ScreenBounds


def _setup_user(tmp_path: Path, **overrides: object) -> None:
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Kavya",
            "character_id": "cutie_gadhi",
            "character_display_name": "cutie gadhi",
            "interaction_preference": "balanced",
            **overrides,
        }
    )


def test_proactive_weighted_variety_and_offline_context_replies() -> None:
    """Proactive messages rotate categories/text cleanly and offline chat reads mood & user intent."""
    engine = OfflineConversationEngine(rng=random.Random(21))
    cutie = load_personality_profile("cutie_gadhi")
    byte = load_personality_profile("byte")

    # 1. Multiple proactive selections vary wording and avoid back-to-back category repeats
    seen_cats: list[str] = []
    seen_msgs: list[str] = []
    for _ in range(6):
        cat, msg = engine.select_proactive_category_and_text(
            cutie,
            mood=CompanionMood.CURIOUS,
            user_name="Kavya",
            buddy_display_name="cutie gadhi",
            user_activity_state="active_working",
            recent_messages=seen_msgs,
            recent_categories=seen_cats,
            now_local=datetime(2026, 12, 5, 14, 0),
        )
        seen_cats.append(cat)
        seen_msgs.append(msg)

    assert len(set(seen_cats)) >= 3
    assert len(set(seen_msgs)) >= 5

    # 2. Character personalities remain genuinely distinct under same user input
    cutie_reply = engine.generate_reply(
        "How are you feeling today?",
        cutie,
        mood=CompanionMood.SLEEPY,
        user_name="Kavya",
        buddy_display_name="cutie gadhi",
    )
    byte_reply = engine.generate_reply(
        "How are you feeling today?",
        byte,
        mood=CompanionMood.SLEEPY,
        user_name="Kavya",
        buddy_display_name="Byte",
    )
    assert "sleepy" in cutie_reply.text.lower()
    assert "sleepy" in byte_reply.text.lower()
    assert cutie_reply.text != byte_reply.text

    # 3. Intent diversity across emotional inputs
    win_r = engine.generate_reply("Yay I finished my exam!", cutie, mood=CompanionMood.HAPPY, user_name="Kavya", buddy_display_name="cutie gadhi")
    assert win_r.preferred_animation == "excited"
    hug_r = engine.generate_reply("Sending a squish hug!", cutie, mood=CompanionMood.HAPPY, user_name="Kavya", buddy_display_name="cutie gadhi")
    assert hug_r.preferred_animation == "hugging"
    sad_r = engine.generate_reply("Having a really rough day...", cutie, mood=CompanionMood.CALM, user_name="Kavya", buddy_display_name="cutie gadhi")
    assert sad_r.preferred_animation == "sad"


def test_chat_window_gui_history_privacy_busy_drawer_and_dpi_layout(
    tmp_path: Path,
    caplog,
) -> None:
    """Chat panel opens cleanly from menu, sends/receives bubbles, toggles busy, honors history privacy, and cleans up."""
    _setup_user(tmp_path)
    hidpi_screens = [
        ScreenBounds(
            name="HIDPI",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=lambda: hidpi_screens,
    )
    try:
        ctx.show_buddy(persist=False)
        assert ctx.interaction_menu is not None
        assert ctx.chat_window is not None
        assert ctx.interaction_controller is not None
        ctx.chat_window.set_reply_delay_ms(0)

        # Open via BuddyInteractionMenu Chat action
        ctx.open_interaction_menu()
        assert "chat" in ctx.interaction_menu.action_buttons
        ctx.interaction_menu.action_buttons["chat"].click()
        QApplication.processEvents()

        chat = ctx.chat_window
        assert isinstance(chat, BuddyChatWindow)
        assert chat.isVisible() is True
        assert chat.name_label.text() == "cutie gadhi"
        assert "mood:" in chat.mood_badge.text().lower()
        assert hidpi_screens[0].available_geometry.contains(chat.geometry())

        # Send message -> user + buddy bubbles appear & mood updates -> privacy keeps chat text out of logs
        secret_msg = "Passed my secret guitar recital today!"
        with caplog.at_level(logging.DEBUG, logger="desktop_buddy"):
            chat.input_edit.setText(secret_msg)
            assert chat.send_btn.isEnabled() is True
            chat.send_btn.click()
            QApplication.processEvents()

        assert chat.message_count == 2  # 1 user + 1 buddy reply
        assert ctx.current_animation_state() == "excited"
        assert "Mood: Excited" in chat.mood_badge.text()

        # Verify persisted when conversation_history_enabled=True
        records = ConversationHistoryStore(app_data_dir=tmp_path).load()
        assert any(r.speaker == "user" and r.message == secret_msg for r in records)
        assert any(r.speaker == "buddy" for r in records)
        assert secret_msg not in "\n".join(caplog.messages)

        # Busy duration picker -> 15 min activates banner + calm reply -> cancel clears cleanly
        chat.busy_toggle_btn.click()
        assert chat.busy_drawer.isVisible() is True
        chat.busy_buttons[15].click()
        QApplication.processEvents()
        assert chat.busy_banner.isVisible() is True
        assert "Quietly waiting" in chat.busy_banner_label.text()
        assert "Mood: Calm" in chat.mood_badge.text()
        chat.cancel_busy_btn.click()
        QApplication.processEvents()
        assert chat.busy_banner.isVisible() is False

        # Switching character updates avatar, title, and accent cleanly inside Chat
        assert ctx.switch_character("byte") is True
        assert chat.name_label.text() == "Byte"
        assert ctx.switch_character("cutie_gadhi") is True
        assert chat.name_label.text() == "cutie gadhi"

        # History privacy disabled -> clears UI & refuses storing new messages on disk
        ctx.clear_conversation_history()
        assert chat.message_count == 0
        assert ConversationHistoryStore(app_data_dir=tmp_path).load() == []

        ctx.apply_settings_updates({"conversation_history_enabled": False}, persist=True)
        chat.input_edit.setText("Should stay private in memory only")
        chat.send_btn.click()
        QApplication.processEvents()
        assert chat.message_count == 2
        assert ConversationHistoryStore(app_data_dir=tmp_path).load() == []

        chat.dismiss()
        assert chat.isVisible() is False
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()
