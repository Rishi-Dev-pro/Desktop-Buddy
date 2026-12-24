"""Phase 10.1 parity verification across all five built-in companions."""

from __future__ import annotations

import random
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import BUILTIN_ORDER, CharacterRegistry
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import (
    CompanionMood,
    ConversationHistoryStore,
    InteractionCategory,
    InteractionContextManager,
    InteractionController,
    InteractionEvent,
    InteractionSource,
    MoodEngine,
    UnansweredTracker,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import OfflineConversationEngine, ResponseSelector, load_personality_profile


class _FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_all_five_characters_full_interaction_and_typing_parity() -> None:
    """Every built-in buddy supports distinct Hello/Pet/Play/Hug/Compliment + non-talking typing + recovery."""
    _ensure_qt_app()
    assert tuple(BUILTIN_ORDER) == ("default_buddy", "byte", "bubbles", "boo", "cutie_gadhi")
    registry = CharacterRegistry()

    expected_typing = {
        "default_buddy": "thinking",
        "byte": "watching",
        "bubbles": "thinking",
        "boo": "listening",
        "cutie_gadhi": "typing",
    }

    for cid in BUILTIN_ORDER:
        manifest = registry.load_manifest(cid)
        assert manifest is not None
        profile = load_personality_profile(cid)
        loader = CharacterAssetLoader()
        anim = AnimationController(manifest, asset_loader=loader)
        anim.start()
        clock = _FakeClock()
        ctx = InteractionContextManager(
            user_name="Nadia",
            buddy_display_name=profile.default_display_name,
            monotonic_fn=clock,
        )
        ctrl = InteractionController(
            anim,
            personality_profile=profile,
            context_manager=ctx,
            selector=ResponseSelector(rng=random.Random(19)),
            enable_proactive_timer=False,
        )
        ctrl.start()

        try:
            reactions = []
            for cat in (
                InteractionCategory.GREETING,
                InteractionCategory.PET,
                InteractionCategory.PLAY,
                InteractionCategory.HUG,
                InteractionCategory.COMPLIMENT,
            ):
                res = ctrl.handle_event(InteractionEvent(category=cat, source=InteractionSource.USER, force=True))
                assert res.accepted is True, f"{cid} rejected {cat}"
                assert res.animation_state in manifest.supported_states, f"{cid} invalid state {res.animation_state}"
                assert anim.current_pixmap() is not None and not anim.current_pixmap().isNull()
                assert res.bubble_text.strip() != ""
                reactions.append(res)

                # Simulate both rapid repeat click & recovery back to idle
                repeat = ctrl.handle_event(InteractionEvent(category=cat, source=InteractionSource.USER, force=True))
                assert repeat.accepted is True
                anim_def = manifest.get_animation(anim.current_state)
                if anim_def is not None and not anim_def.loop:
                    for _ in range(len(anim_def.frame_paths)):
                        anim.player.advance_frame()
                if ctrl.followup_timer_active:
                    ctrl._on_followup_timeout()
                assert anim.current_state == AnimationState.IDLE.value

            # Distinct visual feedback keys across all 5 actions on EVERY character
            assert len({r.visual_feedback for r in reactions}) == 5
            # Distinct animation state variety (minimum 3-5 unique sprite animations used per character)
            min_unique_states = 4 if cid in {"bubbles", "boo", "cutie_gadhi"} else 3
            assert len({r.animation_state for r in reactions}) >= min_unique_states

            # Advance clock past active speech bubble expiration before testing calm typing start
            clock.advance(6.0)
            ctx.clear_active_bubble()

            # Typing uses character-specific non-talking state, doesn't restart on repeated signal, recovers cleanly
            assert ctrl.handle_typing_started() is True
            assert anim.current_state == expected_typing[cid]
            assert ctrl.handle_typing_started() is True  # continues cleanly without rejecting
            assert anim.current_state == expected_typing[cid]
            assert ctrl.handle_typing_stopped() is True
            assert anim.current_state == AnimationState.IDLE.value

            # Priority protection: active Hug must NOT be preempted by typing; typing stop must NOT kill Hug
            ctrl.hug(force=True)
            held = anim.current_state
            assert ctrl.handle_typing_started() is False
            assert anim.current_state == held
            ctrl.handle_typing_stopped()
            assert anim.current_state == held
        finally:
            ctrl.shutdown()
            anim.shutdown()


def test_all_five_characters_mood_unanswered_chat_busy_and_switch_isolation(tmp_path: Path) -> None:
    """All 5 buddies run mood drift/recovery, context chat, variation, unanswered reset, Busy, and clean switches."""
    _ensure_qt_app()
    engine = OfflineConversationEngine(selector=ResponseSelector(rng=random.Random(5)))
    registry = CharacterRegistry()

    chat_greetings: dict[str, str] = {}
    for cid in BUILTIN_ORDER:
        profile = load_personality_profile(cid)
        clock = _FakeClock(start=1000.0)
        mood_engine = MoodEngine(character_id=cid, profile=profile, monotonic_fn=clock)
        initial_mood = mood_engine.current.mood

        # Gradual idle progression (~5m) + active recovery
        clock.advance(145.0)
        mid = mood_engine.evaluate(is_user_active=False)
        assert mid.mood == mood_engine.tendency.idle_mid_mood
        clock.advance(175.0)
        late = mood_engine.evaluate(is_user_active=False)
        assert late.mood == mood_engine.tendency.idle_late_mood
        recovered = mood_engine.record_interaction(InteractionCategory.PET)
        assert recovered.mood != late.mood

        # Unanswered progression (1->2->3) and immediate reply reset
        tracker = UnansweredTracker(monotonic_fn=clock, response_window_seconds=8.0, escalation_cooldown_seconds=10.0)
        tracker.mark_invitation_sent()
        clock.advance(9.0)
        assert tracker.evaluate(is_protected=False) == 1
        tracker.mark_invitation_sent()
        clock.advance(11.0)
        assert tracker.evaluate(is_protected=False) == 2
        tracker.mark_invitation_sent()
        clock.advance(11.0)
        assert tracker.evaluate(is_protected=False) == 3
        assert tracker.mark_user_replied() is True
        assert tracker.stage == 0

        # Personality response variation & context-aware offline chat replies
        for check_cat in ("proactive_sleep_reminder", "unanswered_1", "busy_confirmed", "chat_thanks", "chat_mood_status"):
            assert len(profile.responses_by_category.get(check_cat, ())) >= 2, f"{cid} weak variety in {check_cat}"

        r1 = engine.generate_reply("How are you feeling right now?", profile, mood=initial_mood, user_name="Kiran", buddy_display_name=profile.default_display_name)
        r2 = engine.generate_reply("I passed my exam!!", profile, mood=initial_mood, user_name="Kiran", buddy_display_name=profile.default_display_name)
        r3 = engine.generate_reply("Feeling a bit stressed and tired...", profile, mood=initial_mood, user_name="Kiran", buddy_display_name=profile.default_display_name)
        assert "_" not in r1.text  # e.g. never leaks 'late_night'
        assert r2.preferred_animation == AnimationState.EXCITED.value
        assert r3.preferred_animation == AnimationState.SAD.value
        chat_greetings[cid] = engine.generate_reply("Hello there!", profile, mood=initial_mood, user_name="Kiran", buddy_display_name=profile.default_display_name).text

    # Every buddy speaks with its own distinct voice
    assert len(set(chat_greetings.values())) == 5

    # End-to-end runtime switching + Busy + history privacy across all 5 characters
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Kiran",
            "character_id": "default_buddy",
            "character_display_name": "Mochi",
            "interaction_preference": "balanced",
        }
    )
    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        ctx.show_buddy(persist=False)
        assert ctx.interaction_controller is not None
        assert ctx.chat_window is not None
        ctx.chat_window.set_reply_delay_ms(0)

        for cid in BUILTIN_ORDER:
            man = registry.load_manifest(cid)
            assert man is not None
            assert ctx.switch_character(cid, persist=False, custom_display_name=man.display_name) is True
            assert ctx.interaction_controller.profile.character_id == cid
            assert ctx.buddy_window.buddy_display_name == man.display_name
            assert ctx.chat_window.name_label.text() == man.display_name

            reply = ctx.interaction_controller.send_user_chat_message("Tell me how you feel right now!")
            assert reply.accepted is True and reply.bubble_text != ""

            # Busy mode suppresses proactive check-ins cleanly for every character, then cancels cleanly
            status, _confirm = ctx.interaction_controller.activate_busy_mode(10)
            ctx._on_busy_state_changed(status)
            assert ctx.interaction_controller.current_mood.mood == CompanionMood.CALM
            pro = ctx.interaction_controller.try_buddy_initiated_interaction()
            assert pro.accepted is False and pro.rejection_reason == "busy_mode"
            ctx.interaction_controller.cancel_busy_mode()
            ctx._on_busy_state_changed(ctx.interaction_controller.context.busy_status())

        # Privacy toggle stops persisting chat history cleanly & global clear removes all buckets
        ctx.clear_conversation_history()
        ctx.apply_settings_updates({"conversation_history_enabled": False}, persist=True)
        ctx.interaction_controller.send_user_chat_message("Should remain ephemeral")
        hist_store = ConversationHistoryStore(app_data_dir=tmp_path)
        assert hist_store.load(character_id="cutie_gadhi") == []
        assert all(rec.message != "Should remain ephemeral" for rec in hist_store.load())
        ctx.clear_conversation_history(scope="all")
        assert hist_store.load() == []
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()
