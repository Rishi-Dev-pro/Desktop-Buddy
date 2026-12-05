"""Phase 10.0 tests for dynamic mood lifecycle, unanswered escalation, and Busy mode."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import (
    BusyModeManager,
    CompanionMood,
    InteractionCategory,
    InteractionContextManager,
    InteractionController,
    InteractionEvent,
    InteractionSource,
    MoodEngine,
    SUPPORTED_BUSY_DURATIONS_MINUTES,
    UnansweredTracker,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import load_personality_profile


class _FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


class _FakeWallUtc:
    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: int) -> datetime:
        self.now = self.now + timedelta(**kwargs)
        return self.now


def _ensure_qt_app() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_mood_gradual_idle_progression_focus_protection_and_recovery() -> None:
    """Mood shifts gradually over ~5 minutes idle, protects work/focus, and recovers cleanly."""
    clock = _FakeClock(start=100.0)
    cutie_profile = load_personality_profile("cutie_gadhi")
    engine = MoodEngine(
        character_id="cutie_gadhi",
        profile=cutie_profile,
        idle_mood_threshold_seconds=300.0,
        monotonic_fn=clock,
    )
    assert engine.current.mood == CompanionMood.HAPPY

    # ~2.5 min without interaction -> curious (not abruptly sleepy)
    clock.advance(150.0)
    assert engine.evaluate(is_user_active=True).mood == CompanionMood.CURIOUS

    # ~5 min without meaningful interaction -> gradually sleepy (cutie_gadhi tendency)
    clock.advance(160.0)
    assert engine.evaluate(is_user_active=False).mood == CompanionMood.SLEEPY

    # Interaction (hug/pet/chat) recovers warmly!
    engine.record_interaction(InteractionCategory.PET)
    assert engine.current.mood == CompanionMood.SHY
    engine.record_interaction(InteractionCategory.PLAY)
    assert engine.current.mood == CompanionMood.PLAYFUL

    # Focus/typing counts as constructive companionship — NEVER turns sad or bored!
    clock.advance(400.0)
    focus_snap = engine.evaluate(is_focus_active=True, is_typing=False)
    assert focus_snap.mood in {CompanionMood.HAPPY, CompanionMood.PLAYFUL, CompanionMood.CALM, CompanionMood.CURIOUS}
    assert focus_snap.mood not in {CompanionMood.SAD, CompanionMood.BORED, CompanionMood.FRUSTRATED}

    # Byte leans bored while Boo stays sleepy/calm
    byte_engine = MoodEngine(character_id="byte", idle_mood_threshold_seconds=300.0, monotonic_fn=clock)
    clock.advance(310.0)
    assert byte_engine.evaluate(is_user_active=True).mood == CompanionMood.BORED

    # Disabled dynamic moods holds steady baseline calmly
    engine.set_policy(enabled=False)
    assert engine.current.mood == CompanionMood.HAPPY


def test_unanswered_escalation_safeguards_and_recovery() -> None:
    """Unanswered invitations escalate gently 1->2->3, cap cleanly, reset on reply, and respect protection."""
    _ensure_qt_app()
    clock = _FakeClock(start=500.0)
    wall = _FakeWallUtc()
    man = CharacterRegistry().load_manifest("cutie_gadhi")
    assert man is not None
    anim = AnimationController(man, asset_loader=CharacterAssetLoader())
    anim.start()
    tracker = UnansweredTracker(response_window_seconds=30.0, escalation_cooldown_seconds=60.0, monotonic_fn=clock)
    ctx = InteractionContextManager(
        user_name="Neha",
        buddy_display_name="cutie gadhi",
        monotonic_fn=clock,
        wall_utc_fn=wall,
        unanswered_tracker=tracker,
    )
    ctrl = InteractionController(
        anim,
        personality_profile=load_personality_profile("cutie_gadhi"),
        context_manager=ctx,
        enable_proactive_timer=False,
    )
    bubbles: list[str] = []
    ctrl.bubble_requested.connect(lambda msg, _d, _c: bubbles.append(msg))
    ctrl.start()

    try:
        # 1. Proactive check-in arms invitation cleanly -> after 35s unanswered -> stage 1 gentle check-in
        r1 = ctrl.try_buddy_initiated_interaction()
        assert r1.accepted is True and r1.show_bubble is True
        ctx.clear_active_bubble()
        clock.advance(35.0)
        ctrl.tick_lifecycle()
        assert tracker.stage == 1
        assert len(bubbles) >= 2

        # 2. Cooldown blocks immediate rapid escalation
        ctrl.tick_lifecycle()
        assert tracker.stage == 1

        # 3. Second unanswered invitation -> stage 2 sad
        ctx.clear_active_bubble()
        clock.advance(150.0)
        ctrl.try_buddy_initiated_interaction(force=True)
        ctx.clear_active_bubble()
        clock.advance(35.0)
        ctrl.tick_lifecycle()
        assert tracker.stage == 2
        assert ctrl.current_mood.mood == CompanionMood.SAD

        # 4. Third unanswered -> stage 3 cap -> fourth must NOT escalate infinitely
        ctx.clear_active_bubble()
        clock.advance(150.0)
        ctrl.try_buddy_initiated_interaction(force=True)
        ctx.clear_active_bubble()
        clock.advance(35.0)
        ctrl.tick_lifecycle()
        assert tracker.stage == 3

        clock.advance(200.0)
        ctrl.try_buddy_initiated_interaction(force=True)
        ctx.clear_active_bubble()
        clock.advance(35.0)
        ctrl.tick_lifecycle()
        assert tracker.stage == 3

        # 5. Replying in chat resets stage cleanly & triggers warm reconnect line!
        reply = ctrl.send_user_chat_message("Hey cutie gadhi, I'm back!")
        assert tracker.stage == 0
        assert "talked to me again" in reply.bubble_text.lower() or "again" in reply.bubble_text.lower()

        # 6. Busy mode & DND strictly prevent escalation
        ctrl.activate_busy_mode(15)
        assert ctx.is_protected_for_unanswered() is True
        tracker.mark_invitation_sent()
        clock.advance(60.0)
        assert tracker.evaluate(is_protected=ctx.is_protected_for_unanswered()) is None
        assert tracker.stage == 0
    finally:
        ctrl.shutdown()
        anim.shutdown()


def test_busy_mode_durations_persistence_suppression_and_expiry_without_backlog(tmp_path: Path) -> None:
    """All 6 Busy durations work, persist, suppress interruptions cleanly, cancel, and expire backlog-free."""
    _ensure_qt_app()
    assert SUPPORTED_BUSY_DURATIONS_MINUTES == (5, 10, 15, 30, 60, None)

    wall = _FakeWallUtc()
    mgr = BusyModeManager(wall_utc_fn=wall)
    for dur in SUPPORTED_BUSY_DURATIONS_MINUTES:
        st = mgr.enable(dur)
        assert st.active is True
        if dur is None:
            assert st.until_utc is None
            assert st.remaining_seconds() is None
        else:
            rem = st.remaining_seconds(now_utc=wall.now)
            assert rem is not None and abs(rem - dur * 60.0) < 1.0
        assert mgr.cancel().active is False

    # End-to-end persistence & expiry across simulated restart
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Tara",
            "character_id": "cutie_gadhi",
            "character_display_name": "cutie gadhi",
            "interaction_preference": "very_interactive",
        }
    )
    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        ctx.show_buddy(persist=False)
        assert ctx.interaction_controller is not None

        status, confirm = ctx.interaction_controller.activate_busy_mode(15)
        ctx._on_busy_state_changed(status)
        assert status.active is True
        assert "wait for you" in confirm.lower() or "focus" in confirm.lower()
        assert ctx.interaction_controller.current_mood.mood == CompanionMood.CALM

        # Proactive messages suppressed cleanly during busy mode
        pro = ctx.interaction_controller.try_buddy_initiated_interaction()
        assert pro.accepted is False and pro.rejection_reason == "busy_mode"

        # Persisted in settings.json
        saved = SettingsManager(app_data_dir=tmp_path).load()
        assert saved["busy_mode_active"] is True
        assert saved["busy_until_utc"] is not None
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()

    # Reopen with an already-expired busy timestamp -> clears smoothly with ZERO backlog
    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
    SettingsManager(app_data_dir=tmp_path).update({"busy_mode_active": True, "busy_until_utc": past_iso})
    ctx2 = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path)
    try:
        assert ctx2.interaction_controller is not None
        assert ctx2.interaction_controller.context.is_busy_mode_active() is False
        reloaded = SettingsManager(app_data_dir=tmp_path).load()
        assert reloaded["busy_mode_active"] is False
        assert reloaded["busy_until_utc"] is None
    finally:
        ctx2.close_buddy()
        ctx2.main_window.close()
        shutdown_logging()


def test_lifecycle_timer_expires_busy_and_evaluates_mood_without_activity_or_proactive(
    tmp_path: Path,
) -> None:
    """F-HIGH-02: Lifecycle ticks independently when Activity Awareness and proactive timers are off."""
    from PySide6.QtTest import QTest

    _ensure_qt_app()
    wall = _FakeWallUtc()
    clock = _FakeClock(start=100.0)
    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "activity_awareness_enabled": False,
            "proactive_interactions_enabled": False,
            "interaction_preference": "quiet",
        }
    )
    man = CharacterRegistry().load_manifest("cutie_gadhi")
    assert man is not None
    anim = AnimationController(man, asset_loader=CharacterAssetLoader())
    anim.start()
    ctx = InteractionContextManager(
        user_name="Neha",
        buddy_display_name="cutie gadhi",
        monotonic_fn=clock,
        wall_utc_fn=wall,
    )
    ctx.set_interaction_preferences(proactive_enabled=False)
    ctrl = InteractionController(
        anim,
        personality_profile=load_personality_profile("cutie_gadhi"),
        context_manager=ctx,
        enable_proactive_timer=True,
        enable_lifecycle_timer=True,
        lifecycle_interval_ms=250,
    )
    busy_events: list[bool] = []
    ctrl.busy_state_changed.connect(lambda st: busy_events.append(bool(st.active)))
    ctrl.start()
    try:
        assert ctrl.proactive_timer_active is False
        assert ctrl.lifecycle_timer_active is True

        status, _ = ctrl.activate_busy_mode(5)
        assert status.active is True

        # Advance wall clock past 5-minute Busy window; QTimer lifecycle tick expires it automatically.
        wall.advance(minutes=6)
        QTest.qWait(350)
        assert ctx.is_busy_mode_active() is False
        assert False in busy_events

        ctrl.pause()
        assert ctrl.lifecycle_timer_active is False
    finally:
        ctrl.shutdown()
        anim.shutdown()


def test_disabling_proactive_interactions_clears_stale_unanswered_invitation() -> None:
    """F-MED-12: Disabling proactive interactions cancels pending unanswered escalation."""
    _ensure_qt_app()
    clock = _FakeClock(start=200.0)
    man = CharacterRegistry().load_manifest("default_buddy")
    assert man is not None
    anim = AnimationController(man, asset_loader=CharacterAssetLoader())
    anim.start()
    tracker = UnansweredTracker(response_window_seconds=20.0, monotonic_fn=clock)
    ctx = InteractionContextManager(
        user_name="Alex",
        buddy_display_name="Mochi",
        monotonic_fn=clock,
        unanswered_tracker=tracker,
    )
    ctrl = InteractionController(
        anim,
        personality_profile=load_personality_profile("default_buddy"),
        context_manager=ctx,
        enable_proactive_timer=False,
        enable_lifecycle_timer=False,
    )
    ctrl.start()
    try:
        r = ctrl.try_buddy_initiated_interaction()
        assert r.accepted is True and r.show_bubble is True
        assert tracker.has_pending_invitation is True

        ctx.set_interaction_preferences(proactive_enabled=False)
        assert tracker.has_pending_invitation is False
        assert tracker.stage == 0

        ctx.clear_active_bubble()
        clock.advance(40.0)
        ctrl.tick_lifecycle()
        assert tracker.stage == 0
        blocked = ctrl.handle_event(
            InteractionEvent(category=InteractionCategory.UNANSWERED_PROMPT, source=InteractionSource.BUDDY, force=True)
        )
        assert blocked.accepted is False
        assert blocked.rejection_reason == "proactive_disabled"
    finally:
        ctrl.shutdown()
        anim.shutdown()
