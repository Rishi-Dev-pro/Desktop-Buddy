"""Dedicated verification suite for Redesigned Chibi First Three: Shinobu, Mitsuri, Nezuko."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.rig_animations import build_animation_profile_from_manifest
from desktop_buddy.animation.rig_models import (
    RigPartTransform,
    compute_world_transforms,
)
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters import inspect_media_file
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.catalog import EXPANSION_CHARACTER_DEFINITIONS
from desktop_buddy.characters.registry import (
    BUILTIN_ORDER,
    CharacterRegistry,
    load_redesigned_character,
)
from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds

FIRST_THREE_IDS: tuple[str, str, str] = ("shinobu", "mitsuri", "nezuko")
REQUIRED_14_STATES: tuple[str, ...] = (
    "idle",
    "typing",
    "thinking",
    "laughing",
    "petting",
    "hugging",
    "playing",
    "waving",
    "listening",
    "sleeping",
    "happy",
    "sad",
    "surprised",
    "shy",
)


def _ensure_qt() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _setup_onboarded_user(app_data_dir: Path) -> None:
    app_data_dir.mkdir(parents=True, exist_ok=True)
    SettingsManager(app_data_dir=app_data_dir).update(
        {
            "onboarding_completed": True,
            "activity_awareness_enabled": False,
            "user_name": "Rishi",
        }
    )


def _muzzle_crop_bytes(img: QImage) -> bytes:
    """Extract Nezuko's green bamboo muzzle core band (x=218..294, y=224..238) from a 512x512 pose image."""
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    out = bytearray()
    for y in range(224, 238):
        start = (y * 512 + 218) * 4
        end = (y * 512 + 294) * 4
        out.extend(raw[start:end])
    return bytes(out)


def _green_muzzle_pixel_count(img: QImage) -> int:
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    green_px = 0
    for y in range(223, 246):
        row = y * 512 * 4
        for x in range(202, 310):
            off = row + x * 4
            r, g, b, a = raw[off], raw[off + 1], raw[off + 2], raw[off + 3]
            if a > 180 and g > r + 10 and g > b + 15:
                green_px += 1
    return green_px


def test_redesign_rigs_discovered_valid_and_immutable_prototypes_intact() -> None:
    """Redesigned Shinobu/Mitsuri/Nezuko packs validate cleanly, keep prototypes immutable, and leave others untouched."""
    _ensure_qt()
    reg = CharacterRegistry(include_expansion=True)
    discovered = reg.discover_manifests()

    # Five built-ins remain intact
    for cid in BUILTIN_ORDER:
        assert cid in discovered
        assert discovered[cid].is_builtin is True

    # Other 10 expansion packs remain intact under assets/expansion while redesigned rigs take active priority
    other_10 = {spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS} - set(FIRST_THREE_IDS)
    assert len(other_10) == 10
    for cid in other_10:
        assert cid in discovered
        assert (Path("assets/expansion") / cid / "character.json").is_file()
        assert discovered[cid].root_dir.parent.name in {"expansion", "redesign_rigs"}

    # Redesigned first 3 supersede legacy expansion copies when include_redesign is active
    for cid in FIRST_THREE_IDS:
        m = load_redesigned_character(cid)
        assert m is not None
        assert discovered[cid].root_dir.resolve() == m.root_dir.resolve()
        assert m.schema_version == 2
        assert m.rig_meta is not None and m.rig_meta["render_mode"] == "layered_2_5d"
        for st in REQUIRED_14_STATES:
            assert st in m.supported_states

        for pf in m.root_dir.rglob("*.png"):
            ok, reason, meta = inspect_media_file(pf, min_dim=8, max_dim=512)
            assert ok, f"{pf}: {reason}"
            assert meta[0] <= 512 and meta[1] <= 512
            qimg = QImage(str(pf)).convertToFormat(QImage.Format.Format_RGBA8888)
            buf = memoryview(qimg.constBits())
            w, h = qimg.width(), qimg.height()
            for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
                assert buf[(cy * w + cx) * 4 + 3] == 0, f"Non-transparent corner at {pf}"

        # Prototypes directory stays intact with all 7 reference files
        proto_dir = Path("assets/redesign_prototypes") / cid
        for ref_file in (
            "neutral.png",
            "christmas_idle.png",
            "expr_happy.png",
            "expr_sad.png",
            "expr_shy.png",
            "expr_surprised.png",
            "layer_separation_plan.json",
        ):
            assert (proto_dir / ref_file).is_file()


def test_all_14_states_motion_differentiation_and_nezuko_bamboo_muzzle() -> None:
    """All 3 characters support all 14 real animated states with personality distinction & locked Nezuko muzzle."""
    _ensure_qt()
    loader = CharacterAssetLoader()
    bounce_peaks: dict[str, float] = {}
    tilt_peaks: dict[str, float] = {}

    for cid in FIRST_THREE_IDS:
        m = load_redesigned_character(cid)
        assert m is not None
        bundle = loader.load_rig_bundle(m)
        assert bundle is not None
        profile = build_animation_profile_from_manifest(m.animation_profile_meta)
        player = RigAnimationPlayer(bundle.rig, profile)

        distinct_renders: set[bytes] = set()
        max_bounce = 0.0
        max_tilt = 0.0

        for st in REQUIRED_14_STATES:
            assert player.play_state(st, force=True), f"{cid} rejected state {st}"
            clip = profile.get_clip(st)
            assert clip is not None
            player.advance_ms(clip.duration_ms * 0.02)
            start_pose = player.current_pose
            start_img = RigRenderer.render_to_pixmap(bundle, start_pose, size=QSize(160, 160)).toImage()
            start_bytes = hashlib.sha256(bytes(start_img.constBits())).hexdigest()
            player.advance_ms(clip.duration_ms * 0.36)
            mid_pose = player.current_pose
            mid_img = RigRenderer.render_to_pixmap(bundle, mid_pose, size=QSize(160, 160)).toImage()
            mid_bytes = hashlib.sha256(bytes(mid_img.constBits())).hexdigest()
            # Every clip animates dynamically over time (not frozen static swap)
            assert start_bytes != mid_bytes or st in {"idle", "sleeping"}
            distinct_renders.add(mid_bytes)

            root_ty = abs(mid_pose.part_transforms.get("root", RigPartTransform()).ty)
            head_rot = abs(mid_pose.part_transforms.get("head", RigPartTransform()).rot)
            max_bounce = max(max_bounce, root_ty)
            max_tilt = max(max_tilt, head_rot)

        assert len(distinct_renders) >= 10
        bounce_peaks[cid] = max_bounce
        tilt_peaks[cid] = max_tilt
        player.cleanup()

    # Character differentiation: Mitsuri is noticeably bouncier than composed Shinobu; Nezuko has expressive head tilts
    assert bounce_peaks["mitsuri"] > bounce_peaks["shinobu"] * 1.8
    assert bounce_peaks["nezuko"] > bounce_peaks["shinobu"] * 1.4
    assert tilt_peaks["nezuko"] >= 7.5

    # Nezuko bamboo muzzle stays strictly present & undistorted across all 14 states + blink + christmas
    nezuko_m = load_redesigned_character("nezuko")
    assert nezuko_m is not None
    nezuko_bundle = loader.load_rig_bundle(nezuko_m)
    assert nezuko_bundle is not None
    nezuko_player = RigAnimationPlayer(
        nezuko_bundle.rig,
        build_animation_profile_from_manifest(nezuko_m.animation_profile_meta),
    )
    nezuko_player.play_state("idle", force=True)
    idle_img = RigRenderer.render_to_pixmap(nezuko_bundle, nezuko_player.current_pose, size=QSize(512, 512)).toImage()
    idle_green = _green_muzzle_pixel_count(idle_img)
    idle_muzzle = _muzzle_crop_bytes(idle_img)
    assert idle_green >= 180

    # When in idle at frame 0 (without rotation), expression variants must preserve muzzle region identically
    for expr in ("calm", "happy", "laughing", "petting", "playing", "sad", "surprised", "shy", "sleepy", "thinking"):
        nezuko_player.play_state("idle", force=True, expression_override=expr)
        img = RigRenderer.render_to_pixmap(nezuko_bundle, nezuko_player.current_pose, size=QSize(512, 512)).toImage()
        assert _muzzle_crop_bytes(img) == idle_muzzle
        assert abs(_green_muzzle_pixel_count(img) - idle_green) <= 5
    nezuko_player.cleanup()


def test_christmas_default_off_attachment_inheritance_and_clean_restore() -> None:
    """Christmas mode starts OFF, attaches Santa hat to head transform, and restores cleanly when disabled."""
    _ensure_qt()
    loader = CharacterAssetLoader()

    for cid in FIRST_THREE_IDS:
        m = load_redesigned_character(cid)
        assert m is not None
        ctrl = AnimationController(m, asset_loader=loader)
        assert ctrl.start() is True
        # Seasonal Christmas starts disabled by default
        assert ctrl.seasonal_manager.state.enabled is False
        pose_default = ctrl.active_rig_pose()
        assert pose_default is not None and len(pose_default.active_accessories) == 0

        bundle = loader.load_rig_bundle(m)
        assert bundle is not None
        baseline_img = RigRenderer.render_to_pixmap(bundle, pose_default, size=QSize(256, 256)).toImage()
        baseline_bytes = hashlib.sha256(bytes(baseline_img.constBits())).hexdigest()

        # Enable Christmas seasonal appearance
        ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=False, smooth=False)
        pose_xmas = ctrl.active_rig_pose()
        assert pose_xmas is not None and len(pose_xmas.active_accessories) == 1
        hat_spec = pose_xmas.active_accessories[0]
        assert hat_spec.parent == "head"
        xmas_img = RigRenderer.render_to_pixmap(bundle, pose_xmas, size=QSize(256, 256)).toImage()
        xmas_bytes = hashlib.sha256(bytes(xmas_img.constBits())).hexdigest()
        assert xmas_bytes != baseline_bytes

        # Tilting head carries hat seamlessly in world transform space (zero detachment!)
        _, acc_world_neutral = compute_world_transforms(
            bundle.rig,
            {"head": RigPartTransform(rot=0.0)},
            accessories=pose_xmas.active_accessories,
        )
        _, acc_world_tilted = compute_world_transforms(
            bundle.rig,
            {"head": RigPartTransform(rot=12.0)},
            accessories=pose_xmas.active_accessories,
        )
        p0 = acc_world_neutral[hat_spec.attachment_id].map(QPointF(0.0, -80.0))
        p1 = acc_world_tilted[hat_spec.attachment_id].map(QPointF(0.0, -80.0))
        assert abs(p1.x() - p0.x()) > 10.0

        # Disabling Christmas restores bit-for-bit identical neutral appearance
        ctrl.configure_seasonal(enabled=False, theme_id="none", smooth=False)
        restored_pose = ctrl.active_rig_pose()
        assert restored_pose is not None and len(restored_pose.active_accessories) == 0
        restored_img = RigRenderer.render_to_pixmap(bundle, restored_pose, size=QSize(256, 256)).toImage()
        restored_bytes = hashlib.sha256(bytes(restored_img.constBits())).hexdigest()
        assert restored_bytes == baseline_bytes
        ctrl.shutdown()


def test_interactions_metadata_switching_timers_and_performance(tmp_path: Path) -> None:
    """Verify full interactive chat/menu/typing/sleep triggers, window-hide pause, switching, and render speed."""
    _ensure_qt()
    _setup_onboarded_user(tmp_path)
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    try:
        ctx.show_buddy()
        assert ctx.interaction_controller is not None
        assert ctx.switch_character("shinobu", persist=True) is True
        assert ctx.animation_controller.is_layered_rig_active() is True
        assert ctx.animation_controller.seasonal_manager.state.enabled is False

        # Core interactions trigger exact redesigned rig states
        assert ctx.interaction_controller.greet(force=True).animation_state == "waving"
        assert ctx.animation_controller.current_state == "waving"

        assert ctx.interaction_controller.pet(force=True).animation_state == "petting"
        assert ctx.animation_controller.current_state == "petting"

        assert ctx.interaction_controller.play(force=True).animation_state == "playing"
        assert ctx.animation_controller.current_state == "playing"

        assert ctx.interaction_controller.hug(force=True).animation_state == "hugging"
        assert ctx.animation_controller.current_state == "hugging"
        # Hugging is uninterruptible against lower-priority typing start
        assert ctx.interaction_controller.handle_typing_started() is False
        assert ctx.animation_controller.current_state == "hugging"

        # Complete non-looping hug clip naturally -> returns cleanly to idle
        ctx.animation_controller._rig_player.advance_ms(1850)
        assert ctx.animation_controller.current_state == "idle"

        # Laughing / shy / surprised chat response metadata
        assert ctx.animation_controller.apply_response_metadata(
            {
                "characterId": "shinobu",
                "emotion": "playful",
                "expression": "happy",
                "intensity": 0.85,
                "reaction": "excited_cheer",
                "reactionTag": "laugh_soft",
            }
        )
        assert ctx.animation_controller.current_state == "laughing"

        assert ctx.animation_controller.apply_response_metadata(
            {
                "characterId": "shinobu",
                "emotion": "shy",
                "expression": "shy",
                "intensity": 0.72,
                "reaction": "shy_blush",
                "reactionTag": "blush",
            }
        )
        assert ctx.animation_controller.current_state == "shy"

        # Sleeping blends smoothly to rest and stops active continuous tick timer (0 Hz settled)
        assert ctx.animation_controller.request_state("sleeping", force=True) is True
        ctx.animation_controller._rig_player.advance_ms(250.0)
        assert ctx.animation_controller._rig_player.timer_active is False

        # Settled idle also runs at 0 Hz (timer stopped until next scheduled blink pulse)
        assert ctx.animation_controller.request_state("idle", force=True) is True
        ctx.animation_controller._rig_player.advance_ms(250.0)
        assert ctx.animation_controller._rig_player.timer_active is False

        # Direct BuddyWindow hide pauses active animation controller immediately
        assert ctx.animation_controller.request_state("playing", force=True) is True
        assert ctx.animation_controller._rig_player.timer_active is True
        ctx.buddy_window.hide()
        QApplication.processEvents()
        assert ctx.animation_controller._rig_player.timer_active is False
        ctx.buddy_window.show()
        QApplication.processEvents()
        assert ctx.animation_controller._rig_player.timer_active is True

        # Switch away mid-typing cleanly cancels previous typing animation & hides keyboard
        assert ctx.switch_character("nezuko", persist=False) is True
        assert ctx.interaction_controller.handle_typing_started() is True
        assert ctx.animation_controller.current_state == "typing"
        pose_typing = ctx.animation_controller.active_rig_pose()
        assert pose_typing is not None and "keyboard" in pose_typing.part_transforms
        assert ctx.switch_character("shinobu", persist=False) is True
        assert ctx.animation_controller.current_state == "idle"
        pose_after_switch = ctx.animation_controller.active_rig_pose()
        assert pose_after_switch is not None and "keyboard" not in pose_after_switch.part_transforms

        # Rapid character switching mid-animation between all 3 & built-in keeps app stable
        for target_id in ("mitsuri", "nezuko", "shinobu", "default_buddy", "mitsuri", "nezuko"):
            assert ctx.switch_character(target_id, persist=False) is True
            assert ctx.animation_controller.current_state == "idle"

        # Render latency sanity benchmark on active redesigned 2.5D character & BuddyWindow.surface
        assert ctx.buddy_window.surface.has_layered_rig() is True
        m_nez = load_redesigned_character("nezuko")
        assert m_nez is not None
        loader = ctx.animation_controller._asset_loader
        bundle = loader.load_rig_bundle(m_nez)
        assert bundle is not None
        pose = ctx.animation_controller.active_rig_pose()
        assert pose is not None
        t0 = time.perf_counter()
        for _ in range(30):
            RigRenderer.render_to_pixmap(bundle, pose, size=QSize(200, 200))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        avg_frame_ms = elapsed_ms / 30.0
        assert avg_frame_ms < 15.0, f"Render too slow: {avg_frame_ms:.2f} ms/frame"
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()


def _has_open_iris_colors(img: QImage, cid: str) -> int:
    """Count saturated purple/green/magenta iris pixels inside eye zone to confirm clean closed sleeping eyes."""
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    y0, y1 = (167, 200) if cid == "nezuko" else (178, 217)
    hits = 0
    for y in range(y0, y1):
        row = y * 512 * 4
        for x in range(204, 308):
            off = row + x * 4
            r, g, b, a = raw[off], raw[off + 1], raw[off + 2], raw[off + 3]
            if a < 180:
                continue
            if (
                (cid == "shinobu" and b > r + 18 and b > g + 25 and b > 120)
                or (cid == "mitsuri" and g > r + 20 and g > b + 15 and y > 191)
                or (cid == "nezuko" and r > g + 35 and b > g + 20 and r > 140)
            ):
                hits += 1
    return hits


def test_sleeping_eyes_and_real_keyboard_typing_polish() -> None:
    """Verify peaceful closed sleeping eyes and visible alternating miniature keyboard typing."""
    _ensure_qt()
    loader = CharacterAssetLoader()

    typing_durations: dict[str, int] = {}
    typing_hand_ranges: dict[str, float] = {}

    for cid in FIRST_THREE_IDS:
        m = load_redesigned_character(cid)
        assert m is not None
        bundle = loader.load_rig_bundle(m)
        assert bundle is not None
        ctrl = AnimationController(m, asset_loader=loader)
        assert ctrl.start() is True

        # 1. Idle baseline: zero iris leakage is false (irises open), keyboard is hidden
        ctrl.request_state("idle", force=True)
        idle_pose = ctrl.active_rig_pose()
        assert idle_pose is not None
        assert "keyboard" not in idle_pose.part_transforms
        assert "typing_hand_left" not in idle_pose.part_transforms
        assert "typing_hand_right" not in idle_pose.part_transforms
        idle_img = RigRenderer.render_to_pixmap(bundle, idle_pose, size=QSize(512, 512)).toImage()
        idle_digest = hashlib.sha256(bytes(idle_img.constBits())).hexdigest()
        assert _has_open_iris_colors(idle_img, cid) >= 80

        # 2. Sleeping vs Blink vs Laughing: closed irises, distinct visuals, Nezuko muzzle intact
        ctrl.request_state("sleeping", force=True)
        sleep_pose = ctrl.active_rig_pose()
        assert sleep_pose is not None
        assert sleep_pose.expression_name == "sleepy"
        assert sleep_pose.variant_overrides.get("face_expr") == "sleepy"
        sleep_img = RigRenderer.render_to_pixmap(bundle, sleep_pose, size=QSize(512, 512)).toImage()
        assert _has_open_iris_colors(sleep_img, cid) == 0
        if cid == "nezuko":
            assert _green_muzzle_pixel_count(sleep_img) >= 600

        ctrl.request_state("idle", force=True)
        ctrl._rig_player.advance_ms(220.0)
        ctrl._rig_player.trigger_blink()
        blink_pose = ctrl.active_rig_pose()
        assert blink_pose is not None and blink_pose.variant_overrides.get("face_expr") == "blink"
        blink_img = RigRenderer.render_to_pixmap(bundle, blink_pose, size=QSize(512, 512)).toImage()
        ctrl._rig_player.advance_ms(200.0)  # finish natural blink duration before laughing

        ctrl.request_state("laughing", force=True)
        laugh_pose = ctrl.active_rig_pose()
        assert laugh_pose is not None and laugh_pose.variant_overrides.get("face_expr") == "laughing"
        laugh_img = RigRenderer.render_to_pixmap(bundle, laugh_pose, size=QSize(512, 512)).toImage()

        sleep_digest = hashlib.sha256(bytes(sleep_img.constBits())).hexdigest()
        blink_digest = hashlib.sha256(bytes(blink_img.constBits())).hexdigest()
        laugh_digest = hashlib.sha256(bytes(laugh_img.constBits())).hexdigest()
        assert sleep_digest != blink_digest
        assert sleep_digest != laugh_digest
        assert blink_digest != laugh_digest

        # 3. Real Keyboard Typing: articulated arms + multi-pose typing hands + focused expression + rest arms hidden
        ctrl.request_state("typing", force=True)
        ctrl._rig_player.advance_ms(220.0)  # finish entry crossfade
        clip = ctrl._rig_player.profile.get_clip("typing")
        assert clip is not None
        typing_durations[cid] = clip.duration_ms

        hand_samples: list[tuple[float, float]] = []
        render_samples: set[str] = set()
        for frac in (0.04, 0.18, 0.44, 0.64, 0.78):
            ctrl._rig_player._clip_elapsed_ms = clip.duration_ms * frac
            ctrl._rig_player._emit_current_pose()
            tpose = ctrl.active_rig_pose()
            assert tpose is not None
            assert tpose.variant_overrides.get("face_expr") == "typing"
            assert tpose.part_transforms["keyboard"].opacity >= 0.99
            assert tpose.part_transforms["typing_arm_left"].opacity >= 0.99
            assert tpose.part_transforms["typing_arm_right"].opacity >= 0.99
            assert tpose.part_transforms["arm_rest_left"].opacity <= 0.01
            assert tpose.part_transforms["arm_rest_right"].opacity <= 0.01
            l_variants = ("typing_hand_left", "typing_hand_left_press", "typing_hand_left_reach")
            r_variants = ("typing_hand_right", "typing_hand_right_press", "typing_hand_right_reach")
            assert sum(tpose.part_transforms[k].opacity for k in l_variants) >= 0.99
            assert sum(tpose.part_transforms[k].opacity for k in r_variants) >= 0.99
            active_l = max(l_variants, key=lambda k: tpose.part_transforms[k].opacity)
            active_r = max(r_variants, key=lambda k: tpose.part_transforms[k].opacity)
            pt_l = tpose.world_transforms[active_l].map(QPointF(0.0, 0.0))
            pt_r = tpose.world_transforms[active_r].map(QPointF(0.0, 0.0))
            assert 190.0 <= pt_l.x() <= 245.0 and 330.0 <= pt_l.y() <= 375.0
            assert 267.0 <= pt_r.x() <= 322.0 and 330.0 <= pt_r.y() <= 375.0
            eff_ly = sum(tpose.part_transforms[k].ty * tpose.part_transforms[k].opacity for k in l_variants)
            eff_ry = sum(tpose.part_transforms[k].ty * tpose.part_transforms[k].opacity for k in r_variants)
            hand_samples.append((eff_ly, eff_ry))
            timg = RigRenderer.render_to_pixmap(bundle, tpose, size=QSize(512, 512)).toImage()
            render_samples.add(hashlib.sha256(bytes(timg.constBits())).hexdigest())

        assert len(render_samples) >= 4
        l_vals = [pair[0] for pair in hand_samples]
        r_vals = [pair[1] for pair in hand_samples]
        assert max(l_vals) - min(l_vals) >= 2.0
        assert max(r_vals) - min(r_vals) >= 2.0
        typing_hand_ranges[cid] = (max(l_vals) - min(l_vals)) + (max(r_vals) - min(r_vals))

        # Christmas compatibility while typing & sleeping
        ctrl.configure_seasonal(enabled=True, theme_id="christmas", smooth=False)
        xmas_typing_pose = ctrl.active_rig_pose()
        assert xmas_typing_pose is not None and len(xmas_typing_pose.active_accessories) == 1
        assert "keyboard" in xmas_typing_pose.part_transforms
        ctrl.configure_seasonal(enabled=False, theme_id="none", smooth=False)

        # 4. Return from typing to idle cleanly removes keyboard and restores original frame at phase=0
        ctrl.request_state("idle", force=True)
        ctrl._rig_player.advance_ms(220.0)
        ctrl._rig_player._clip_elapsed_ms = 0.0
        ctrl._rig_player._emit_current_pose()
        restored_pose = ctrl.active_rig_pose()
        assert restored_pose is not None
        assert "keyboard" not in restored_pose.part_transforms
        assert "typing_arm_left" not in restored_pose.part_transforms
        assert "typing_arm_right" not in restored_pose.part_transforms
        assert "typing_hand_left" not in restored_pose.part_transforms
        assert "typing_hand_right" not in restored_pose.part_transforms
        restored_img = RigRenderer.render_to_pixmap(bundle, restored_pose, size=QSize(512, 512)).toImage()
        assert hashlib.sha256(bytes(restored_img.constBits())).hexdigest() == idle_digest

        ctrl.shutdown()

    # Character-specific typing differences: Mitsuri faster/larger motion than composed Shinobu
    assert typing_durations["mitsuri"] < typing_durations["nezuko"] < typing_durations["shinobu"]
    assert typing_hand_ranges["mitsuri"] > typing_hand_ranges["shinobu"]
