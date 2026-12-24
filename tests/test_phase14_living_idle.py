"""Phase 14 Living Idle System verification suite across all 13 redesigned characters."""

from __future__ import annotations

import hashlib
import math
import os
import random
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QSize
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.living_idle import (
    LivingIdleScheduler,
    build_character_idle_profiles,
    get_character_idle_profile,
)
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.catalog import EXPANSION_CHARACTER_DEFINITIONS
from desktop_buddy.characters.registry import load_redesigned_character
from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds

ALL_13_IDS: tuple[str, ...] = tuple(spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS)


def _ensure_qt() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def test_all_13_idle_profiles_breathing_head_and_secondary_motion() -> None:
    """Verify distinct character-specific idle profiles, breathing, head movement, and secondary motion."""
    _ensure_qt()
    profiles = build_character_idle_profiles()
    assert set(profiles.keys()) == set(ALL_13_IDS)
    loader = CharacterAssetLoader()

    archetypes = {p.archetype for p in profiles.values()}
    assert len(archetypes) >= 8

    for cid in ALL_13_IDS:
        prof = get_character_idle_profile(cid)
        assert prof is not None and len(prof.micro_actions) >= 3
        manifest = load_redesigned_character(cid)
        assert manifest is not None
        bundle = loader.load_rig_bundle(manifest)
        assert bundle is not None

        ctrl = AnimationController(manifest, asset_loader=loader)
        assert ctrl.start() is True
        player = ctrl.rig_player
        assert player.idle_scheduler.profile == prof

        # Breathing & shoulder motion across idle clip phases
        clip = player.profile.get_clip("idle")
        assert clip is not None and not clip.continuous
        player.advance_ms(240.0)
        assert player.timer_active is False  # 0 Hz settled idle verified

        # Evaluate clip across phases to confirm visible breathing + head sway + return to neutral
        p0 = clip.evaluate(0.0, bundle.rig)
        p25 = clip.evaluate(0.25, bundle.rig)
        assert abs(p0["body"].ty) < 1e-4 and abs(p0["head"].rot) < 1e-4
        assert abs(p25["body"].ty) >= 1.5 or abs(p25["root"].ty) >= 1.5
        assert abs(p25["head"].rot) >= 1.2 or abs(p25["head"].tx) >= 1.0
        if cid in {"lumi", "peppermint", "yuki"}:
            assert "back_accessory" in p25
        if cid == "lumi":
            assert abs(p25["halo"].ty) >= 2.0
        if cid == "nezuko" and "hair_back" in bundle.rig.parts:
            assert abs(p25["hair_back"].rot) >= 2.0

        # Trigger first micro-action cleanly, check mid-action motion & 0 Hz return on completion
        action = player.trigger_idle_action()
        assert action is not None
        assert player.timer_active is True
        player.advance_ms(action.duration_ms * 0.45)
        mid_pose = ctrl.active_rig_pose()
        assert mid_pose is not None
        mid_img = RigRenderer.render_to_pixmap(bundle, mid_pose, size=QSize(256, 256)).toImage()
        mid_hash = hashlib.sha256(bytes(mid_img.constBits())).hexdigest()

        # Finish micro-action -> settles cleanly to 0 Hz with zero transform leak
        player.advance_ms(action.duration_ms + 120.0)
        assert player.idle_scheduler.has_active_motion is False
        assert player.timer_active is False
        settled_pose = ctrl.active_rig_pose()
        assert settled_pose is not None and settled_pose.expression_name == "calm"

        player._clip_elapsed_ms = 0.0
        player._emit_current_pose()
        zero_img = RigRenderer.render_to_pixmap(bundle, ctrl.active_rig_pose(), size=QSize(256, 256)).toImage()
        assert mid_hash != hashlib.sha256(bytes(zero_img.constBits())).hexdigest()

        ctrl.shutdown()


def test_scheduler_weights_cooldowns_no_consecutive_repeats_and_double_blink() -> None:
    """Verify weighted selection avoids consecutive repeats, obeys cooldowns, and handles double blinks."""
    _ensure_qt()
    mitsuri_prof = get_character_idle_profile("mitsuri")
    assert mitsuri_prof is not None
    scheduler = LivingIdleScheduler(mitsuri_prof, rng=random.Random(1234))

    picks: list[str] = []
    for _ in range(40):
        act = scheduler.select_next_action()
        assert act is not None
        if picks:
            assert act.action_id != picks[-1], "Repeated same micro-action consecutively"
        picks.append(act.action_id)
        scheduler.advance_ms(1400.0)

    # All distinct weighted actions should have appeared across 40 cycles
    assert len(set(picks)) >= 3

    # Cooldown prevents selecting a newly used action while another non-cooled action is available
    scheduler.reset_for_character(mitsuri_prof)
    first = scheduler.select_next_action()
    assert first is not None
    for _ in range(5):
        nxt = scheduler.select_next_action()
        assert nxt is not None and nxt.action_id != first.action_id

    # Double blink triggers second blink around ~240ms cleanly on rig player
    manifest = load_redesigned_character("mitsuri")
    assert manifest is not None
    ctrl = AnimationController(manifest)
    ctrl.start()
    player = ctrl.rig_player
    player.advance_ms(240.0)
    b_spec = player.trigger_idle_action("happy_mini_bounce")
    assert b_spec is not None and b_spec.blink_mode == "double"
    assert player.is_blinking is True
    player.advance_ms(150.0)
    assert player.is_blinking is False  # first blink closed
    player.advance_ms(110.0)  # crossed ~240ms second blink mark
    assert player.is_blinking is True
    player.advance_ms(160.0)
    assert player.is_blinking is False
    player.advance_ms(b_spec.duration_ms + 100.0)
    assert player.timer_active is False

    # Large single advance_ms jump past double-blink action settles with zero stale second blink
    jump_spec = player.trigger_idle_action("happy_mini_bounce")
    assert jump_spec is not None and player.is_blinking is True
    player.advance_ms(jump_spec.duration_ms * 1.05)
    assert player.idle_scheduler.has_active_motion is False
    assert player.is_blinking is False
    assert player.timer_active is False
    ctrl.shutdown()


def test_interruption_sleeping_busy_quiet_christmas_and_zero_drift(tmp_path: Path) -> None:
    """Verify immediate interruption, quiet/busy suppression, hidden pause, Christmas tracking, and 500-cycle zero drift."""
    _ensure_qt()
    SettingsManager(app_data_dir=tmp_path).update(
        {"onboarding_completed": True, "activity_awareness_enabled": False, "user_name": "Rishi"}
    )
    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=tmp_path, screens_provider=_screens)
    try:
        ctx.show_buddy()
        assert ctx.switch_character("yuki", persist=False) is True
        player = ctx.animation_controller.rig_player
        player.advance_ms(240.0)

        # 1. Start idle action, interrupt immediately into hugging / typing -> idle action cancelled cleanly
        act = player.trigger_idle_action("fluffy_tail_sway")
        assert act is not None and player.idle_scheduler.has_active_motion is True
        assert ctx.animation_controller.request_state("typing", force=True) is True
        assert player.idle_scheduler.has_active_motion is False
        pose_typing = ctx.animation_controller.active_rig_pose()
        assert pose_typing is not None and "keyboard" in pose_typing.part_transforms

        # Switch away mid-typing -> returns to clean idle without keyboard
        assert ctx.switch_character("lumi", persist=False) is True
        pose_lumi = ctx.animation_controller.active_rig_pose()
        assert pose_lumi is not None and "keyboard" not in pose_lumi.part_transforms

        # 2. Hidden window pauses active idle action & scheduler; show resumes cleanly
        player.advance_ms(240.0)
        assert player.trigger_idle_action("serene_angel_float") is not None
        assert player.timer_active is True
        ctx.buddy_window.hide()
        QApplication.processEvents()
        assert player.timer_active is False
        assert player.idle_scheduler_active is False
        ctx.buddy_window.show()
        QApplication.processEvents()
        assert player.timer_active is True

        # 3. Busy / Quiet mode cancels spontaneous idle actions cleanly without blocking explicit reactions
        ctx.animation_controller.set_quiet_idle(True)
        assert player.quiet_idle is True
        assert player.trigger_idle_action() is None
        assert player.idle_scheduler_active is False
        assert ctx.animation_controller.request_state("happy", force=True) is True
        ctx.animation_controller.set_quiet_idle(False)
        assert ctx.animation_controller.request_state("idle", force=True) is True
        player.advance_ms(240.0)

        # 4. Sleeping cancels and refuses idle wake scheduler (0 Hz resting sleep)
        assert ctx.animation_controller.request_state("sleeping", force=True) is True
        player.advance_ms(240.0)
        assert player.timer_active is False
        assert player.idle_scheduler_active is False
        assert player.trigger_idle_action() is None

        # 5. Christmas attachment tracks head tilt & bounce during Living Idle micro-actions
        assert ctx.switch_character("shinobu", persist=False) is True
        ctx.set_seasonal_appearance_enabled(True, persist=False)
        player.advance_ms(240.0)
        pose_x0 = ctx.animation_controller.active_rig_pose()
        assert pose_x0 is not None and len(pose_x0.active_accessories) >= 1
        hat_id = next(a.attachment_id for a in pose_x0.active_accessories if a.parent == "head")
        pos0 = pose_x0.accessory_world_transforms[hat_id].map(QPointF(0.0, -70.0))
        assert player.trigger_idle_action("graceful_head_tilt") is not None
        player.advance_ms(650.0)
        pose_x1 = ctx.animation_controller.active_rig_pose()
        assert pose_x1 is not None
        pos1 = pose_x1.accessory_world_transforms[hat_id].map(QPointF(0.0, -70.0))
        assert abs(pos1.x() - pos0.x()) >= 3.0
        ctx.set_seasonal_appearance_enabled(False, persist=False)

        # 6. Transform drift check over 500 rapid micro-action -> settle cycles
        assert ctx.switch_character("peppermint", persist=False) is True
        player.advance_ms(240.0)
        for _ in range(500):
            picked = player.trigger_idle_action()
            assert picked is not None
            player.advance_ms(float(picked.duration_ms + 35.0))
        final_pose = ctx.animation_controller.active_rig_pose()
        assert final_pose is not None
        for pt in final_pose.part_transforms.values():
            assert all(math.isfinite(v) for v in (pt.tx, pt.ty, pt.rot, pt.sx, pt.sy, pt.opacity))
        player._clip_elapsed_ms = 0.0
        player._emit_current_pose()
        base_tf = ctx.animation_controller.active_rig_pose().part_transforms["body"]
        assert abs(base_tf.tx) < 1e-4 and abs(base_tf.ty) < 1e-4 and abs(base_tf.rot) < 1e-4
        assert abs(base_tf.sx - 1.0) < 1e-4 and abs(base_tf.sy - 1.0) < 1e-4
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()
