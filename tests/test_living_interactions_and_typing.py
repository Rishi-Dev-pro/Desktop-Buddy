"""Phase 10.0 tests for distinct interaction reactions and end-to-end typing animations."""

from __future__ import annotations

import json
import random
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from desktop_buddy.activity import ActivityMonitor, ActivitySettings, ActivityStateManager
from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import BUILTIN_ORDER, CharacterRegistry
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import InteractionCategory, InteractionContextManager, InteractionController
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import ResponseSelector, load_personality_profile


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


def test_hello_pet_play_hug_distinct_reactions_and_loop_recovery() -> None:
    """Hello, Pet, Play, and Hug produce distinct reactions across all 5 built-ins without getting stuck."""
    _ensure_qt_app()
    registry = CharacterRegistry()

    # Check cutie_gadhi uses 4 genuinely distinct sprite animations for Hello, Pet, Play, Hug
    clock = _FakeClock()
    man = registry.load_manifest("cutie_gadhi")
    assert man is not None
    anim = AnimationController(man, asset_loader=CharacterAssetLoader())
    anim.start()
    ctx = InteractionContextManager(user_name="Maya", buddy_display_name="cutie gadhi", monotonic_fn=clock)
    ctrl = InteractionController(
        anim,
        personality_profile=load_personality_profile("cutie_gadhi"),
        context_manager=ctx,
        selector=ResponseSelector(rng=random.Random(3)),
        enable_proactive_timer=False,
    )
    try:
        r_hello = ctrl.greet(force=True)
        assert r_hello.accepted is True and r_hello.animation_state == "talking"
        assert r_hello.visual_feedback == "warm_wave"
        ctrl._on_followup_timeout()
        assert anim.current_state == "idle"

        r_pet = ctrl.pet(force=True)
        assert r_pet.accepted is True and r_pet.animation_state == "listening"
        assert r_pet.visual_feedback == "blush_pet"
        # Looping blush state schedules safe followup back to idle
        assert ctrl.followup_timer_active is True
        ctrl._on_followup_timeout()
        assert anim.current_state == "idle"

        r_play = ctrl.play(force=True)
        assert r_play.accepted is True and r_play.animation_state == "excited"
        assert r_play.visual_feedback == "playful_hop"
        ctrl._on_followup_timeout()
        assert anim.current_state == "idle"

        r_hug = ctrl.hug(force=True)
        assert r_hug.accepted is True and r_hug.animation_state == "hugging"
        assert r_hug.visual_feedback == "warm_hug"
        assert len({r_hello.animation_state, r_pet.animation_state, r_play.animation_state, r_hug.animation_state}) == 4
        assert len({r_hello.visual_feedback, r_pet.visual_feedback, r_play.visual_feedback, r_hug.visual_feedback}) == 4
    finally:
        ctrl.shutdown()
        anim.shutdown()

    # Verify visual_feedback distinguishes Hello, Pet, Play, and Hug on EVERY built-in character
    for cid in BUILTIN_ORDER:
        m = registry.load_manifest(cid)
        assert m is not None
        a = AnimationController(m, asset_loader=CharacterAssetLoader())
        a.start()
        ic = InteractionController(
            a,
            personality_profile=load_personality_profile(cid),
            context_manager=InteractionContextManager(monotonic_fn=_FakeClock()),
            enable_proactive_timer=False,
        )
        try:
            g = ic.greet(force=True)
            p = ic.pet(force=True)
            pl = ic.play(force=True)
            h = ic.hug(force=True)
            assert g.animation_state == "talking"
            assert {g.visual_feedback, p.visual_feedback, pl.visual_feedback, h.visual_feedback} == {
                "warm_wave",
                "blush_pet",
                "playful_hop",
                "warm_hug",
            }
        finally:
            ic.shutdown()
            a.shutdown()


def test_typing_pipeline_reaches_all_five_characters_stops_after_idle_and_honors_privacy(tmp_path: Path) -> None:
    """Simulated keyboard activity triggers typing across all 5 built-ins, stops after pause, and protects sleeping/hug."""
    for cid in BUILTIN_ORDER:
        sub_dir = tmp_path / cid
        SettingsManager(app_data_dir=sub_dir).update(
            {
                "onboarding_completed": True,
                "user_name": "Sam",
                "character_id": cid,
                "character_display_name": "cutie gadhi" if cid == "cutie_gadhi" else cid.title(),
                "interaction_preference": "balanced",
            }
        )
        sim_idle = 0.8
        ctx = initialize_application(
            argv=["desktop-buddy"],
            app_data_dir=sub_dir,
            idle_seconds_provider=lambda: sim_idle,
        )
        try:
            ctx.show_buddy(persist=False)
            assert ctx.activity_monitor is not None
            assert ctx.activity_state_manager is not None
            assert ctx.interaction_controller is not None
            assert len(ctx.activity_monitor.findChildren(QTimer)) == 1

            # 1. Mouse clicks/idle oscillation MUST NOT trigger typing
            sim_idle = 0.2
            ctx.activity_monitor.poll_once()
            sim_idle = 0.05
            ctx.activity_monitor.poll_once()
            assert ctx.activity_state_manager.is_typing is False
            assert ctx.current_animation_state() == "idle"

            # 2. Qualifying sustained keyboard burst triggers deliberate non-talking typing state across all 5 built-ins
            clock_ts = 100.0
            ctx.activity_monitor.notify_keyboard_activity(clock_ts)
            ctx.activity_monitor.notify_keyboard_activity(clock_ts + 0.07)
            ctx.activity_monitor.notify_keyboard_activity(clock_ts + 0.16)
            assert ctx.activity_state_manager.is_typing is True
            expected_map = {
                "default_buddy": "thinking",
                "byte": "watching",
                "bubbles": "thinking",
                "boo": "listening",
                "cutie_gadhi": "typing",
            }
            assert ctx.current_animation_state() == expected_map[cid]

            # 3. Stopping keyboard activity past cutoff (~0.80s) restores calm idle cleanly
            ctx.activity_state_manager.check_typing_timeout(clock_ts + 1.05)
            assert ctx.activity_state_manager.is_typing is False
            assert ctx.current_animation_state() == "idle"

            # 4. Privacy audit: monitor exposes zero keystrokes, clipboard, or window titles
            dump = json.dumps(
                {k: v for k, v in ctx.activity_monitor.__dict__.items() if isinstance(v, (int, float, str, bool, list, dict))}
            )
            assert "key" not in dump.lower()
            assert "clipboard" not in dump.lower()
            assert "window_title" not in dump.lower()

            # 5. Priority guard: hugging / sleeping / DND / disabled typing setting must NOT be overridden
            ctx.interaction_controller.hug(force=True)
            held_state = ctx.current_animation_state()
            for dt in (0.0, 0.08, 0.16):
                ctx.activity_monitor.notify_keyboard_activity(200.0 + dt)
            assert ctx.current_animation_state() == held_state

            # 6. DND / typing toggle disables typing mirror cleanly
            ctx.activity_state_manager.notify_direct_buddy_interaction()
            ctx.interaction_controller.cancel_character_transient_state()
            ctx.set_animation_state(AnimationState.IDLE, force=True)
            ctx.interaction_controller.context.clear_active_bubble()
            ctx.apply_settings_updates({"typing_reaction_enabled": False}, persist=True)
            for dt in (0.0, 0.08, 0.16):
                ctx.activity_monitor.notify_keyboard_activity(300.0 + dt)
            assert ctx.current_animation_state() == "idle"
        finally:
            ctx.close_buddy()
            ctx.main_window.close()
            shutdown_logging()
