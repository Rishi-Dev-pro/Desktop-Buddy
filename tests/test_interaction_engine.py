"""Tests for interaction events, emotion integration, context cooldowns, and history."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import load_default_character
from desktop_buddy.interaction import (
    ConversationHistoryStore,
    InteractionCategory,
    InteractionContextManager,
    InteractionController,
    InteractionEvent,
    InteractionSource,
    get_preference_policy,
    resolve_emotion_and_state,
    should_record_interaction,
)
from desktop_buddy.personality import PersonalityProfile, ResponseSelector


class FakeClock:
    """Deterministic monotonic clock for zero-sleep cooldown/rate tests."""

    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_pet_hug_greeting_play_and_invalid_event_handling(tmp_path: Path) -> None:
    """Direct interactions trigger distinct emotions, varied bubbles, and safe error handling."""
    _ensure_qt_app()
    clock = FakeClock()
    manifest = load_default_character()
    assert manifest is not None
    anim = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    anim.start()
    ctx = InteractionContextManager(user_name="Sam", buddy_display_name="Mochi", monotonic_fn=clock)
    store = ConversationHistoryStore(app_data_dir=tmp_path)
    controller = InteractionController(
        anim,
        context_manager=ctx,
        history_store=store,
        selector=ResponseSelector(rng=random.Random(7)),
        enable_proactive_timer=False,
    )

    try:
        # Invalid interaction is cleanly rejected without crashing.
        invalid = controller.handle_event(InteractionEvent(category="nonexistent_action"))
        assert invalid.accepted is False
        assert invalid.rejection_reason == "invalid_category"

        # Pet triggers happy and avoids immediate message repetition.
        pet1 = controller.pet()
        assert pet1.accepted is True
        assert pet1.animation_state == AnimationState.HAPPY.value
        assert anim.current_state == AnimationState.HAPPY.value
        assert pet1.show_bubble is True

        # Non-looping happy returns cleanly to idle via AnimationController.
        for _ in range(len(manifest.animations["happy"].frame_paths)):
            anim.player.advance_frame()
        assert anim.current_state == AnimationState.IDLE.value

        clock.advance(2.0)
        pet2 = controller.pet()
        assert pet2.accepted is True
        assert pet2.bubble_text != pet1.bubble_text

        # Hug triggers excited (uninterruptible burst) -> priority blocks lower-priority state cleanly.
        clock.advance(2.0)
        hug = controller.hug()
        assert hug.accepted is True
        assert hug.animation_state == AnimationState.EXCITED.value
        assert anim.current_state == AnimationState.EXCITED.value

        # Attempting a lower-priority talk/greeting immediately during non-interruptible excited keeps excited.
        clock.advance(2.0)
        greeting = controller.greet()
        assert greeting.accepted is True
        assert greeting.animation_accepted is False
        assert anim.current_state == AnimationState.EXCITED.value

        # When excited finishes playing, it automatically transitions cleanly to idle.
        for _ in range(len(manifest.animations["excited"].frame_paths)):
            anim.player.advance_frame()
        assert anim.current_state == AnimationState.IDLE.value

        # Play also succeeds cleanly.
        clock.advance(2.0)
        play = controller.play()
        assert play.accepted is True
        assert play.animation_state == AnimationState.HAPPY.value
    finally:
        controller.shutdown()
        anim.shutdown()


def test_conversation_states_and_temporary_empathy_return_to_idle(tmp_path: Path) -> None:
    """Conversation transitions through thinking, excited, sad, talking, and returns to idle."""
    _ensure_qt_app()
    clock = FakeClock()
    manifest = load_default_character()
    anim = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    anim.start()
    ctx = InteractionContextManager(user_name="Alex", monotonic_fn=clock)
    controller = InteractionController(
        anim,
        context_manager=ctx,
        enable_proactive_timer=False,
    )

    try:
        conv = controller.start_conversation()
        assert conv.accepted is True
        assert anim.current_state == AnimationState.THINKING.value
        assert controller.followup_timer_active is True

        # Disappointing share shows sad empathy and schedules return to idle.
        neg = controller.handle_event(
            InteractionEvent(category=InteractionCategory.NEGATIVE_SHARE, topic_tag="rough_day")
        )
        assert neg.accepted is True
        assert anim.current_state == AnimationState.SAD.value
        assert controller.followup_timer_active is True
        controller._on_followup_timeout()
        assert anim.current_state == AnimationState.IDLE.value

        # Encouragement enters talking and restores idle when followup completes.
        clock.advance(2.0)
        enc = controller.handle_event(
            InteractionEvent(category=InteractionCategory.ENCOURAGEMENT, topic_tag="cheer_me")
        )
        assert enc.accepted is True
        assert anim.current_state == AnimationState.TALKING.value
        controller._on_followup_timeout()
        assert anim.current_state == AnimationState.IDLE.value

        # Ending open thinking conversation returns immediately to idle.
        controller.start_conversation()
        assert anim.current_state == AnimationState.THINKING.value
        controller.end_conversation()
        assert anim.current_state == AnimationState.IDLE.value
    finally:
        controller.shutdown()
        anim.shutdown()


def test_context_dismissal_cooldown_preferences_and_future_hug_override() -> None:
    """Dismissals suppress unsolicited messages, preferences tune frequency, and custom overrides resolve."""
    _ensure_qt_app()
    clock = FakeClock(start=500.0)
    manifest = load_default_character()
    anim = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    anim.start()

    ctx = InteractionContextManager(interaction_preference="balanced", monotonic_fn=clock)
    controller = InteractionController(anim, context_manager=ctx, enable_proactive_timer=False)

    try:
        # Cannot initiate while hidden or dragging or menu open or speaking.
        ctx.set_runtime_flags(buddy_visible=False)
        hidden_res = controller.try_buddy_initiated_interaction()
        assert hidden_res.accepted is False
        assert hidden_res.rejection_reason == "buddy_inactive"

        ctx.set_runtime_flags(buddy_visible=True, is_dragging=True)
        drag_res = controller.try_buddy_initiated_interaction()
        assert drag_res.accepted is False
        assert drag_res.rejection_reason == "user_busy"

        # Valid buddy-initiated interaction starts speaking.
        ctx.set_runtime_flags(is_dragging=False)
        pro1 = controller.try_buddy_initiated_interaction()
        assert pro1.accepted is True
        assert ctx.is_speaking() is True

        # Cannot interrupt active speech bubble with another buddy-initiated message.
        pro2 = controller.try_buddy_initiated_interaction()
        assert pro2.accepted is False
        assert pro2.rejection_reason == "already_speaking"

        # Dismiss clears speech bubble, restores idle from talking, and suppresses similar prompts.
        dismiss_signals: list[bool] = []
        controller.bubble_dismiss_requested.connect(lambda: dismiss_signals.append(True))
        dismissed = controller.handle_event(
            InteractionEvent(category=InteractionCategory.DISMISS, source=InteractionSource.USER)
        )
        assert dismissed.accepted is True
        assert dismiss_signals == [True]
        assert anim.current_state == AnimationState.IDLE.value

        suppressed = controller.try_buddy_initiated_interaction()
        assert suppressed.accepted is False
        assert suppressed.rejection_reason == "suppressed"

        # Advancing past balanced dismiss suppression (180s) & cooldown allows next proactive prompt.
        clock.advance(200.0)
        pro3 = controller.try_buddy_initiated_interaction()
        assert pro3.accepted is True

        # Quiet preference reduces proactive rate drastically compared to very_interactive.
        quiet_policy = get_preference_policy("quiet")
        vi_policy = get_preference_policy("very_interactive")
        assert quiet_policy.proactive_interval_ms > vi_policy.proactive_interval_ms
        assert quiet_policy.max_unsolicited_per_hour < vi_policy.max_unsolicited_per_hour

        # Future character pack with custom 'hug' state uses 'hug' automatically when supported.
        custom_profile = PersonalityProfile(
            character_id="future_char",
            default_display_name="Pip",
            traits=("sweet",),
            tone_summary="Sweet.",
            responses_by_category={"hug": ("Hug!",)},
            emotion_overrides={"hug": "hug"},
        )
        state_with_hug, _ = resolve_emotion_and_state(
            InteractionCategory.HUG,
            ("idle", "happy", "hug"),
            profile_overrides=custom_profile.emotion_overrides,
        )
        assert state_with_hug == "hug"
    finally:
        controller.shutdown()
        anim.shutdown()


def test_conversation_history_privacy_bounds_and_recovery(tmp_path: Path) -> None:
    """History avoids noisy click/pet entries, bounds count/retention, and survives corrupt JSON."""
    assert should_record_interaction("pet") is False
    assert should_record_interaction("click") is False
    assert should_record_interaction("dismiss") is False
    assert should_record_interaction("conversation_reply") is True
    assert should_record_interaction("positive_share") is True

    store = ConversationHistoryStore(app_data_dir=tmp_path, max_records=3, retention_days=7)
    base_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    # Corrupt file recovers safely without raising.
    store.history_path.parent.mkdir(parents=True, exist_ok=True)
    store.history_path.write_text("{corrupt-json", encoding="utf-8")
    assert store.load(now_utc=base_time) == []

    # Prunes expired entries and respects max_records cap.
    old_payload = [
        {
            "timestamp_utc": (base_time - timedelta(days=10)).isoformat(),
            "category": "encouragement",
            "speaker": "buddy",
            "message": "Old stale line",
        }
    ]
    store.history_path.write_text(json.dumps(old_payload), encoding="utf-8")
    assert store.load(now_utc=base_time) == []

    for idx in range(5):
        store.append(
            category="conversation_reply",
            message=f"Msg {idx}",
            topic_tag="chat",
            now_utc=base_time + timedelta(minutes=idx),
        )

    final_records = store.load(now_utc=base_time + timedelta(minutes=10))
    assert len(final_records) == 3
    assert [r.message for r in final_records] == ["Msg 2", "Msg 3", "Msg 4"]


def test_interaction_controller_timer_lifecycle_cleans_up() -> None:
    """Starting, pausing, and shutting down InteractionController never leaks active QTimers."""
    _ensure_qt_app()
    manifest = load_default_character()
    anim = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    anim.start()
    controller = InteractionController(anim, enable_proactive_timer=True)

    controller.start()
    assert controller.proactive_timer_active is True

    controller.pause()
    assert controller.proactive_timer_active is False
    assert controller.followup_timer_active is False

    controller.start()
    assert controller.proactive_timer_active is True
    controller.shutdown()
    assert controller.proactive_timer_active is False
    assert controller.followup_timer_active is False
    anim.shutdown()
