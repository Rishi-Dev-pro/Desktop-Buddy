"""Comprehensive tests for Phase 16B motion personality profiles, geometry awareness & planner."""

from __future__ import annotations

import os
import time
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import (
    EXPANSION_MOTION_PROFILES,
    CharacterMotionProfile,
    InteractionCategory,
    InteractionEvent,
    InteractionSource,
    MotionEvent,
    MotionEventType,
    MotionReactionPlanner,
    analyze_screen_position,
    evaluate_position_comfort,
    get_character_motion_profile,
    get_neutral_motion_profile,
    list_expansion_motion_profiles,
)
from desktop_buddy.interaction.motion_tracker import MotionDirection
from desktop_buddy.ui.positioning import ScreenBounds

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

EXPANSION_IDS = (
    "shinobu",
    "mitsuri",
    "nezuko",
    "giyu",
    "tanjiro",
    "obanai",
    "yuki",
    "ginger",
    "peppermint",
    "lumi",
    "holly",
    "snowman",
    "minecraft_steve",
)
BUILTIN_ORIGINALS = ("default_buddy", "byte", "bubbles", "boo", "cutie_gadhi")


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _motion_evt(
    character_id: str,
    event_type: MotionEventType,
    *,
    direction: MotionDirection = MotionDirection.NONE,
    dx: float = 0.0,
    dy: float = 0.0,
    velocity: float = 0.0,
    acceleration: float = 0.0,
    duration_s: float = 0.25,
    position: tuple[float, float] = (880.0, 450.0),
    previous_position: tuple[float, float] = (880.0, 450.0),
    timestamp: float = 100.0,
) -> MotionEvent:
    return MotionEvent(
        character_id=character_id,
        event_type=event_type,
        direction=direction,
        dx=dx,
        dy=dy,
        velocity=velocity,
        acceleration=acceleration,
        duration_s=duration_s,
        position=position,
        previous_position=previous_position,
        timestamp=timestamp,
    )


def _single_screen() -> list[ScreenBounds]:
    return [ScreenBounds(name="PRIMARY", geometry=QRect(0, 0, 1920, 1080), available_geometry=QRect(0, 0, 1920, 1040))]


def _multi_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(name="LEFT_MAIN", geometry=QRect(0, 0, 1920, 1080), available_geometry=QRect(0, 0, 1920, 1040)),
        ScreenBounds(name="RIGHT_HD", geometry=QRect(1920, 0, 1280, 720), available_geometry=QRect(1920, 0, 1280, 680)),
    ]


def test_all_13_motion_profiles_validated_and_originals_isolated() -> None:
    profiles = list_expansion_motion_profiles()
    assert len(profiles) == 13
    assert set(profiles.keys()) == set(EXPANSION_IDS)

    for cid in EXPANSION_IDS:
        prof = get_character_motion_profile(cid)
        assert isinstance(prof, CharacterMotionProfile)
        assert prof.character_id == cid
        for attr in (
            "movement_enjoyment",
            "movement_sensitivity",
            "fast_movement_tolerance",
            "fear_of_heights",
            "attention_seeking",
            "pickup_comfort",
            "preferred_interaction_frequency",
            "talkativeness_scale",
        ):
            val = getattr(prof, attr)
            assert 0.0 <= val <= 1.0

    # Built-in originals and unknown custom IDs must return None (retained existing behavior).
    for bid in BUILTIN_ORIGINALS:
        assert get_character_motion_profile(bid) is None
    assert get_character_motion_profile("totally_unknown_custom") is None
    assert get_neutral_motion_profile("custom_companion").supports_fear_of_heights is False

    # Profiles are immutable frozen dataclasses & cross-trait invalid configs raise ValueError.
    shinobu = profiles["shinobu"]
    with pytest.raises(FrozenInstanceError):
        shinobu.fear_of_heights = 0.9  # type: ignore[misc]
    with pytest.raises(ValueError):
        CharacterMotionProfile(character_id="bad", supports_fear_of_heights=False, fear_of_heights=0.5)
    with pytest.raises(ValueError):
        CharacterMotionProfile(character_id="bad", supports_attention_seeking=False, attention_seeking=0.5)


def test_screen_position_multi_monitor_scaled_and_height_hysteresis() -> None:
    screens = _multi_screens()
    # Top edge on secondary scaled monitor.
    high_rect = QRect(2400, 15, 160, 180)
    high_ctx = analyze_screen_position(high_rect, screens, dpi_scale=1.5)
    assert high_ctx is not None
    assert high_ctx.screen_name == "RIGHT_HD"
    assert high_ctx.is_high_altitude is True
    assert high_ctx.dpi_scale == 1.5

    yuki = EXPANSION_MOTION_PROFILES["yuki"]
    shinobu = EXPANSION_MOTION_PROFILES["shinobu"]
    giyu = EXPANSION_MOTION_PROFILES["giyu"]
    mitsuri = EXPANSION_MOTION_PROFILES["mitsuri"]

    # Small upward nudge (< 120px) at top edge must NOT spuriously panic Yuki.
    small_nudge = evaluate_position_comfort(yuki, high_ctx, upward_travel_px=35.0, start_y_ratio=0.18)
    assert small_nudge.height_fear_triggered is False

    # Sustained upward lift into high altitude DOES trigger fear for Yuki & Lumi, never for Shinobu.
    big_lift = evaluate_position_comfort(yuki, high_ctx, upward_travel_px=260.0, start_y_ratio=0.65)
    assert big_lift.height_fear_triggered is True
    assert evaluate_position_comfort(shinobu, high_ctx, upward_travel_px=260.0, start_y_ratio=0.65).height_fear_triggered is False

    # Returning lower provides relief cleanly.
    low_rect = QRect(2400, 480, 160, 180)
    low_ctx = analyze_screen_position(low_rect, screens, dpi_scale=1.5)
    assert low_ctx is not None
    relief_eval = evaluate_position_comfort(yuki, low_ctx, upward_travel_px=0.0, was_height_frightened=True)
    assert relief_eval.height_relieved is True

    # Corner vs Centre preferences (never forced movement, reaction metadata only).
    corner_ctx = analyze_screen_position(QRect(1720, 820, 160, 180), _single_screen())
    centre_ctx = analyze_screen_position(QRect(880, 420, 160, 180), _single_screen())
    assert corner_ctx is not None and centre_ctx is not None
    assert evaluate_position_comfort(giyu, corner_ctx).preferred_position_matched is True
    assert evaluate_position_comfort(mitsuri, centre_ctx).preferred_position_matched is True
    assert evaluate_position_comfort(mitsuri, corner_ctx).uncomfortable_position is True


def test_motion_planner_all_13_characters_capabilities_cooldowns_and_reset() -> None:
    clock = [100.0]
    cur_rect = [QRect(880, 450, 160, 180)]
    planner = MotionReactionPlanner(
        geometry_provider=lambda: (cur_rect[0], _single_screen(), 1.0),
        monotonic_fn=lambda: clock[0],
        motion_sensitivity="normal",
    )

    # Built-in character returns None cleanly (Phase 16A path untouched).
    assert planner.evaluate(_motion_evt("default_buddy", MotionEventType.DRAG_STARTED)) is None

    # All 13 characters respond to DRAG_STARTED, fast movement & drop cleanly.
    for cid in EXPANSION_IDS:
        clock[0] += 30.0
        cur_rect[0] = QRect(880, 450, 160, 180)
        d_pick = planner.evaluate(_motion_evt(cid, MotionEventType.DRAG_STARTED, timestamp=clock[0]))
        assert d_pick is not None and d_pick.handled is True
        assert d_pick.reaction_state in {"being_moved", "uncomfortable"}

        clock[0] += 5.0
        d_fast = planner.evaluate(
            _motion_evt(
                cid,
                MotionEventType.FAST_MOVEMENT,
                dx=120.0,
                dy=10.0,
                velocity=1350.0,
                acceleration=3200.0,
                direction=MotionDirection.RIGHT,
                timestamp=clock[0],
            )
        )
        assert d_fast is not None and d_fast.handled is True
        if EXPANSION_MOTION_PROFILES[cid].dizzy_reaction:
            assert d_fast.reaction_state == "dizzy"
            assert d_fast.dialogue_intent == "motion_dizzy"
            assert d_fast.preferred_animation == "motion_fast_dizzy"
        else:
            assert d_fast.reaction_state in {"surprised", "uncomfortable"}
            assert d_fast.dialogue_intent != "motion_dizzy"

        clock[0] += 5.0
        d_end = planner.evaluate(_motion_evt(cid, MotionEventType.DRAG_ENDED, timestamp=clock[0]))
        assert d_end is not None and d_end.handled is True
        if EXPANSION_MOTION_PROFILES[cid].dizzy_reaction:
            assert planner.get_state_name(cid) == "recovering"
        else:
            assert planner.get_state_name(cid) in {"recovering", "enjoying_movement", "uncomfortable", "neutral"}

    # Giyu reacts uncomfortably when exposed in the centre, and contentedly in a quiet corner.
    clock[0] += 20.0
    cur_rect[0] = QRect(880, 450, 160, 180)
    planner.evaluate(_motion_evt("giyu", MotionEventType.DRAG_STARTED, timestamp=clock[0]))
    clock[0] += 8.0
    planner.evaluate(
        _motion_evt("giyu", MotionEventType.GENTLE_MOVEMENT, dx=160.0, dy=20.0, velocity=140.0, timestamp=clock[0])
    )
    clock[0] += 0.3
    d_giyu_centre = planner.evaluate(_motion_evt("giyu", MotionEventType.DRAG_ENDED, timestamp=clock[0]))
    assert d_giyu_centre is not None and d_giyu_centre.dialogue_intent == "motion_position_uncomfortable"

    clock[0] += 20.0
    cur_rect[0] = QRect(1720, 820, 160, 180)
    planner.evaluate(_motion_evt("giyu", MotionEventType.DRAG_STARTED, timestamp=clock[0]))
    clock[0] += 8.0
    planner.evaluate(
        _motion_evt("giyu", MotionEventType.GENTLE_MOVEMENT, dx=160.0, dy=40.0, velocity=140.0, timestamp=clock[0])
    )
    clock[0] += 0.3
    d_giyu_corner = planner.evaluate(_motion_evt("giyu", MotionEventType.DRAG_ENDED, timestamp=clock[0]))
    assert d_giyu_corner is not None and d_giyu_corner.dialogue_intent == "motion_position_preferred"

    # Anti-spam: immediate back-to-back pickups suppress duplicate dialogue bubbles.
    clock[0] += 30.0
    first_pick = planner.evaluate(_motion_evt("shinobu", MotionEventType.DRAG_STARTED, timestamp=clock[0]))
    clock[0] += 0.4
    second_pick = planner.evaluate(_motion_evt("shinobu", MotionEventType.DRAG_STARTED, timestamp=clock[0]))
    assert first_pick is not None and first_pick.routed_to_dialogue is True
    assert second_pick is not None and second_pick.routed_to_dialogue is False

    # Character switch resets transient session state.
    planner.clear_character_state("shinobu")
    assert planner.get_state_name("shinobu") == "neutral"

    # Yuki height fear & relief sequence.
    clock[0] += 20.0
    cur_rect[0] = QRect(900, 760, 160, 180)
    planner.evaluate(_motion_evt("yuki", MotionEventType.DRAG_STARTED, timestamp=clock[0]))
    clock[0] += 1.2
    cur_rect[0] = QRect(900, 40, 160, 180)
    d_fear = planner.evaluate(
        _motion_evt(
            "yuki",
            MotionEventType.UPWARD_MOVEMENT,
            dx=0.0,
            dy=-320.0,
            velocity=420.0,
            direction=MotionDirection.UP,
            timestamp=clock[0],
        )
    )
    assert d_fear is not None and d_fear.handled is True
    assert d_fear.reaction_state == "frightened"
    assert d_fear.dialogue_intent == "motion_height_nervous"
    assert d_fear.preferred_animation == "motion_height_nervous"

    clock[0] += 5.0
    cur_rect[0] = QRect(900, 800, 160, 180)
    d_relief = planner.evaluate(_motion_evt("yuki", MotionEventType.DRAG_ENDED, timestamp=clock[0]))
    assert d_relief is not None and d_relief.dialogue_intent == "motion_height_relief"
    assert d_relief.preferred_animation == "motion_height_relief"


def test_motion_sensitivity_settings_ui_and_controller_ts_fallback(tmp_path: Path) -> None:
    _app()
    context = initialize_application(
        [],
        app_data_dir=tmp_path,
        screens_provider=_single_screen,
        system_tray_available_fn=lambda: False,
    )
    try:
        settings_mgr = SettingsManager(app_data_dir=tmp_path)
        assert settings_mgr.load()["motion_sensitivity"] == "normal"

        context.show_buddy()
        sw = context.settings_window
        controller = context.interaction_controller
        anim = context.animation_controller
        assert sw is not None and controller is not None and anim is not None

        sw.open_tab("interaction")
        assert sw.motion_sensitivity_combo.currentData() == "normal"
        idx_high = sw.motion_sensitivity_combo.findData("high")
        assert idx_high >= 0
        sw.motion_sensitivity_combo.setCurrentIndex(idx_high)
        QApplication.processEvents()
        assert settings_mgr.load()["motion_sensitivity"] == "high"
        assert controller.context.motion_sensitivity == "high"

        # Switch to Obanai and verify end-to-end TS + Python motion routing & animation safety.
        assert context.switch_character("obanai") is True
        bubbles: list[str] = []
        controller.bubble_requested.connect(lambda txt, _ms, _cat: bubbles.append(txt))

        dec = controller.handle_motion_event(_motion_evt("obanai", MotionEventType.DRAG_STARTED))
        assert dec.eligible is True and dec.handled is True
        assert dec.reaction_state in {"being_moved", "uncomfortable"}
        assert len(bubbles) == 1 and len(bubbles[0]) > 4

        # Sleeping suppresses motion reactions completely.
        controller.context.set_runtime_flags(sleeping=True)
        dec_sleep = controller.handle_motion_event(_motion_evt("obanai", MotionEventType.DRAG_STARTED))
        assert dec_sleep.eligible is False
        controller.context.set_runtime_flags(sleeping=False)

        # Typing state cannot be overridden by motion animation.
        anim.request_state("typing", force=True)
        controller.handle_typing_started()
        controller.handle_motion_event(
            _motion_evt("obanai", MotionEventType.FAST_MOVEMENT, dx=90.0, velocity=1100.0, direction=MotionDirection.RIGHT)
        )
        assert anim.current_state == "typing"
        controller.handle_typing_stopped()

        # Attention-seeking proactive check-in triggers motion_attention_wave for Mitsuri.
        assert context.switch_character("mitsuri") is True
        anim.request_state("idle", force=True)
        attn_reaction = controller.handle_event(
            InteractionEvent(
                category=InteractionCategory.BUDDY_INITIATED,
                source=InteractionSource.BUDDY,
                metadata={"interaction_event_type": "motion_attention_seek"},
                force=True,
            )
        )
        assert attn_reaction.accepted is True
        assert attn_reaction.animation_state == "motion_attention_wave"
        assert controller.motion_planner.get_state_name("mitsuri") == "attention_seeking"
    finally:
        context.exit_application()


def test_application_context_keeps_originals_unchanged_and_measures_latency(tmp_path: Path) -> None:
    _app()
    app_ctx = initialize_application(
        [],
        app_data_dir=tmp_path,
        screens_provider=_single_screen,
        system_tray_available_fn=lambda: False,
    )
    try:
        app_ctx.show_buddy()
        app_ctx.switch_character("default_buddy")
        assert app_ctx.interaction_controller is not None
        orig_dec = app_ctx.interaction_controller.handle_motion_event(
            _motion_evt("default_buddy", MotionEventType.DRAG_STARTED)
        )
        assert orig_dec.eligible is True
        assert orig_dec.handled is False
        assert orig_dec.reaction_state == "neutral"  # Original 16A path unaffected by Phase 16B expansion states
        assert orig_dec.dialogue_intent == ""

        assert app_ctx.switch_character("peppermint") is True
        samples_ms: list[float] = []
        for idx in range(25):
            t0 = time.perf_counter()
            app_ctx.interaction_controller.motion_planner.evaluate(
                _motion_evt(
                    "peppermint",
                    MotionEventType.FAST_MOVEMENT if idx % 2 else MotionEventType.GENTLE_MOVEMENT,
                    dx=40.0,
                    dy=-5.0,
                    velocity=850.0 if idx % 2 else 180.0,
                    direction=MotionDirection.RIGHT,
                    timestamp=200.0 + idx,
                )
            )
            samples_ms.append((time.perf_counter() - t0) * 1000.0)
        avg_ms = sum(samples_ms) / len(samples_ms)
        assert avg_ms < 2.0, f"Motion classification/planner exceeded 2ms avg: {avg_ms:.3f}ms"
    finally:
        app_ctx.exit_application()
