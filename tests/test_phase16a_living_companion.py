"""Phase 16A integration & runtime tests for living companion behavior, memory, initiative & settings."""

from __future__ import annotations

import random
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation import AnimationController
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import CharacterRegistry, load_default_character
from desktop_buddy.config import SettingsManager
from desktop_buddy.config.preferences import (
    parse_interaction_preferences,
    section_default_updates,
    validate_settings_dict,
)
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import DEFAULT_SETTINGS
from desktop_buddy.interaction import (
    InteractionContextManager,
    InteractionController,
    InteractionMemoryTracker,
    MotionEventType,
)
from desktop_buddy.interaction.chat_pipeline import compute_proactive_interval_ms
from desktop_buddy.personality.profiles import resolve_personality_routing
from desktop_buddy.ui.positioning import ScreenBounds


class _FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


def _ensure_qt() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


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


def test_interaction_memory_tracker_patterns_and_character_isolation() -> None:
    """Click bursts, petting lifecycle, hug/play, and inactivity state stay bounded and character-scoped."""
    tracker = InteractionMemoryTracker(character_id="shinobu")
    p1, s1 = tracker.record_click(10.0)
    assert (p1, s1) == ("click_single", 1)
    p2, s2 = tracker.record_click(11.0)
    assert (p2, s2) == ("click_repeated", 2)
    for step in range(3, 7):
        pat, streak = tracker.record_click(11.0 + step * 0.2)
    assert pat == "click_annoyed"
    assert streak == 6
    cool, cool_s = tracker.record_click(13.0)
    assert (cool, cool_s) == ("click_cool_off", 7)

    # Export/restore isolates character buckets cleanly.
    shinobu_export = tracker.export_state()
    tracker.restore_state(None, character_id="giyu")
    giyu_snap = tracker.snapshot(14.0)
    assert giyu_snap.character_id == "giyu"
    assert giyu_snap.click_streak == 0

    g1, ps1, _ = tracker.record_pet(20.0, phase="auto")
    g2, ps2, _ = tracker.record_pet(21.5, phase="auto")
    g3, ps3, _ = tracker.record_pet(28.0, phase="auto")
    gp, _, _ = tracker.record_pet(29.0, phase="paused")
    ge, _, _ = tracker.record_pet(30.0, phase="ended")
    assert g1 == "pet_gentle" and ps1 == 1
    assert g2 == "pet_repeated" and ps2 == 2
    assert g3 == "pet_long" and ps3 == 3
    assert gp == "pet_paused"
    assert ge == "pet_ended"

    # Restoring Shinobu leaves her click streak intact without inheriting Giyu's pet counts.
    tracker.restore_state(shinobu_export, character_id="shinobu")
    restored = tracker.snapshot(15.0)
    assert restored.click_streak == 7
    assert restored.pet_streak == 0


def test_controller_click_pet_hug_play_and_initiative_gates() -> None:
    """InteractionController handles click streaks, pet phases, random initiative, and suppression gates."""
    _ensure_qt()
    clock = _FakeClock(200.0)
    manifest = load_default_character()
    assert manifest is not None
    anim = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    anim.start()
    ctx = InteractionContextManager(user_name="Rishi", buddy_display_name="Mochi", monotonic_fn=clock)
    controller = InteractionController(anim, context_manager=ctx, enable_proactive_timer=False)

    try:
        # Click single -> repeated -> cool-off without crashing or identical repeats.
        c1 = controller.click()
        assert c1.accepted is True
        c2 = controller.click()
        assert c2.accepted is True
        for _ in range(5):
            c_step = controller.click()
        assert c_step.accepted is True
        assert ctx.interaction_memory.snapshot(clock.now).click_streak == 7

        # Pet phases (gentle -> repeated -> paused -> ended) + hug + play.
        pet_g = controller.pet(phase="gentle", force=True)
        pet_p = controller.pause_petting()
        pet_e = controller.end_petting()
        assert pet_g.accepted and pet_p.accepted and pet_e.accepted
        assert pet_p.bubble_text != pet_e.bubble_text

        hug_res = controller.hug(force=True)
        play_res = controller.play(force=True)
        assert hug_res.accepted and play_res.accepted

        # Disabling interactive_reactions_enabled blocks direct user interactions cleanly.
        ctx.set_interaction_preferences(interactive_reactions_enabled=False)
        blocked_click = controller.click()
        blocked_pet = controller.pet(force=True)
        assert blocked_click.accepted is False
        assert blocked_click.rejection_reason == "interactive_reactions_disabled"
        assert blocked_pet.accepted is False
        assert blocked_pet.rejection_reason == "interactive_reactions_disabled"
        ctx.set_interaction_preferences(interactive_reactions_enabled=True)

        # Quiet mode & spontaneous_dialogue_enabled=False & sleeping suppress spontaneous dialogue.
        ctx.update_user_preferences(interaction_preference="quiet")
        assert controller.try_buddy_initiated_interaction(force=True).rejection_reason == "quiet_mode"
        ctx.update_user_preferences(interaction_preference="balanced")

        ctx.set_interaction_preferences(spontaneous_dialogue_enabled=False)
        assert controller.try_buddy_initiated_interaction(force=True).rejection_reason == "spontaneous_disabled"
        ctx.set_interaction_preferences(spontaneous_dialogue_enabled=True)

        ctx.set_runtime_flags(sleeping=True)
        assert controller.try_buddy_initiated_interaction(force=True).rejection_reason == "sleeping"
        ctx.set_runtime_flags(sleeping=False)

        # Randomized proactive intervals vary naturally and scale with attention_initiative_frequency.
        routing = resolve_personality_routing("shinobu", configured_personality_profile="auto")
        intervals = {
            compute_proactive_interval_ms(
                ctx, routing.python_profile, startup_phase_pending=False, rng=random.Random(seed)
            )
            for seed in range(10)
        }
        assert len(intervals) > 3

        ctx.set_interaction_preferences(attention_initiative_frequency="low")
        low_ms = compute_proactive_interval_ms(
            ctx, routing.python_profile, startup_phase_pending=False, rng=random.Random(1)
        )
        ctx.set_interaction_preferences(attention_initiative_frequency="high")
        high_ms = compute_proactive_interval_ms(
            ctx, routing.python_profile, startup_phase_pending=False, rng=random.Random(1)
        )
        assert low_ms is not None and high_ms is not None and low_ms > high_ms
    finally:
        controller.shutdown()
        anim.shutdown()


def test_settings_persistence_and_qt_drag_switch_integration(tmp_path: Path) -> None:
    """Phase 16A settings persist/migrate/reset and wire end-to-end into BuddyWindow & ApplicationContext."""
    _ensure_qt()
    # 1. Schema validation & section defaults
    validated = validate_settings_dict(
        {
            "interactive_reactions_enabled": False,
            "spontaneous_dialogue_enabled": "invalid_bool",
            "attention_initiative_frequency": "HIGH",
            "motion_detection_enabled": False,
        }
    )
    assert validated["interactive_reactions_enabled"] is False
    assert validated["spontaneous_dialogue_enabled"] is True  # coerced invalid bool -> default
    assert validated["attention_initiative_frequency"] == "high"
    assert validated["motion_detection_enabled"] is False

    prefs = parse_interaction_preferences(DEFAULT_SETTINGS)
    assert prefs.interactive_reactions_enabled is True
    assert prefs.spontaneous_dialogue_enabled is True
    assert prefs.attention_initiative_frequency == "balanced"
    assert prefs.motion_detection_enabled is True
    assert "motion_detection_enabled" in section_default_updates("interaction")

    # 2. Full Qt runtime smoke test in isolated tmp_path
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Jordan",
            "character_id": "default_buddy",
            "character_display_name": "Mochi",
        }
    )
    context = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_screens,
    )
    try:
        context.show_buddy()
        bw = context.buddy_window
        sw = context.settings_window
        ic = context.interaction_controller
        assert sw is not None and ic is not None

        seen_motion: list[MotionEventType] = []
        bw.motion_event_detected.connect(lambda evt: seen_motion.append(evt.event_type))

        # Simple click below drag threshold does not trigger drag motion events.
        start_pos = bw.pos()
        bw.mousePressEvent(
            _make_mouse(
                QEvent.Type.MouseButtonPress,
                QPoint(40, 40),
                start_pos + QPoint(40, 40),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
            )
        )
        bw.mouseReleaseEvent(
            _make_mouse(
                QEvent.Type.MouseButtonRelease,
                QPoint(40, 40),
                start_pos + QPoint(40, 40),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
            )
        )
        assert seen_motion == []

        # Real left-button drag emits DRAG_STARTED + movement + DRAG_ENDED.
        drag_clock = _FakeClock(500.0)
        bw.motion_tracker._monotonic = drag_clock
        p0 = bw.pos() + QPoint(40, 40)
        bw.mousePressEvent(
            _make_mouse(QEvent.Type.MouseButtonPress, QPoint(40, 40), p0, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        )
        drag_clock.advance(0.05)
        bw.mouseMoveEvent(
            _make_mouse(QEvent.Type.MouseMove, QPoint(40, 40), p0 + QPoint(45, 5), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        )
        drag_clock.advance(0.05)
        bw.mouseReleaseEvent(
            _make_mouse(QEvent.Type.MouseButtonRelease, QPoint(40, 40), p0 + QPoint(45, 5), Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        )
        assert MotionEventType.DRAG_STARTED in seen_motion
        assert MotionEventType.DRAG_ENDED in seen_motion
        assert bw.motion_tracker.is_dragging is False

        # Mid-drag character switch cancels cleanly.
        drag_clock.advance(0.05)
        bw.mousePressEvent(
            _make_mouse(QEvent.Type.MouseButtonPress, QPoint(40, 40), p0, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        )
        drag_clock.advance(0.05)
        bw.mouseMoveEvent(
            _make_mouse(QEvent.Type.MouseMove, QPoint(40, 40), p0 + QPoint(30, 0), Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        )
        assert bw.motion_tracker.is_dragging is True
        reg = CharacterRegistry()
        if reg.load_manifest("shinobu", allow_fallback_to_default=False) is not None:
            context.switch_character("shinobu")
            assert bw.motion_tracker.is_dragging is False
            assert bw.motion_tracker.character_id == "shinobu"
            assert ic.active_character_id == "shinobu"

        # SettingsWindow toggles persist & enforce live runtime policies.
        sw.open_tab("interaction")
        sw.motion_detection_cb.setChecked(False)
        sw.interactive_reactions_cb.setChecked(False)
        sw.spontaneous_dialogue_cb.setChecked(False)
        hi_idx = sw.attention_freq_combo.findData("high")
        assert hi_idx >= 0
        sw.attention_freq_combo.setCurrentIndex(hi_idx)
        QApplication.processEvents()

        reloaded = SettingsManager(app_data_dir=tmp_path).load()
        assert reloaded["motion_detection_enabled"] is False
        assert reloaded["interactive_reactions_enabled"] is False
        assert reloaded["spontaneous_dialogue_enabled"] is False
        assert reloaded["attention_initiative_frequency"] == "high"
        assert bw.motion_tracker.enabled is False
        assert ic.context.interactive_reactions_enabled is False
        assert ic.context.spontaneous_dialogue_enabled is False
    finally:
        context.exit_application()
