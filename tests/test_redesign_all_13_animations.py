"""Comprehensive verification suite across all 13 redesigned 2.5D animated chibi companions."""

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

ALL_13_IDS: tuple[str, ...] = tuple(spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS)
REMAINING_10_IDS: tuple[str, ...] = tuple(
    cid for cid in ALL_13_IDS if cid not in {"shinobu", "mitsuri", "nezuko"}
)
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
    return QApplication.instance() or QApplication([])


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


def _open_iris_score_10(img: QImage, cid: str) -> int:
    """Count character-specific open iris colors inside eye band to confirm clean closed sleeping eyes."""
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    y0, y1 = (182, 232) if cid in {"lumi", "holly", "yuki"} else (168, 218)
    hits = 0
    for y in range(y0, y1):
        row = y * 512 * 4
        for x in range(195, 316):
            off = row + x * 4
            r, g, b, a = raw[off], raw[off + 1], raw[off + 2], raw[off + 3]
            if a < 180:
                continue
            if (
                (cid in {"giyu", "minecraft_steve"} and b > r + 28 and b > 105)
                or (
                    cid == "obanai"
                    and ((g > r + 20 and b > 105) or (r > b + 65 and b < 115 and g > 115 and 180 <= y <= 208))
                )
                or (
                    cid == "tanjiro"
                    and r > g + 36
                    and r > b + 28
                    and r < 185
                    and g < 105
                    and 184 <= y <= 212
                    and 206 <= x <= 306
                )
                or (cid in {"yuki", "lumi"} and b > r + 22 and b > 175 and r < 195)
                or (cid == "peppermint" and r > g + 42 and b > g + 15 and r > 170 and 182 <= y <= 212 and 204 <= x <= 308)
                or (
                    cid == "snowman"
                    and r < 90
                    and g < 90
                    and b < 100
                    and 177 <= y <= 186
                    and (((x - 220) ** 2 + (y - 188) ** 2 <= 121) or ((x - 288) ** 2 + (y - 188) ** 2 <= 121))
                )
                or (cid == "holly" and r > b + 60 and g > b + 25 and 196 <= y <= 228 and r < 215 and b < 115 and 208 <= x <= 304)
                or (cid == "ginger" and r > b + 75 and g > b + 35 and 186 <= y <= 209 and b < 90 and 208 <= x <= 304)
            ):
                hits += 1
    return hits


def _white_bandage_pixels(img: QImage) -> int:
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    count = 0
    for y in range(218, 240):
        row = y * 512 * 4
        for x in range(226, 286):
            off = row + x * 4
            if raw[off + 3] > 200 and raw[off] > 220 and raw[off + 1] > 220 and raw[off + 2] > 220:
                count += 1
    return count


def _carrot_nose_pixels(img: QImage) -> int:
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    count = 0
    for y in range(187, 215):
        row = y * 512 * 4
        for x in range(241, 270):
            off = row + x * 4
            if raw[off + 3] > 180 and raw[off] > raw[off + 2] + 60:
                count += 1
    return count


def test_all_13_rigs_discovered_valid_and_builtins_preserved() -> None:
    """All 13 redesigned rigs validate cleanly alongside intact 5 built-ins, prototypes, and legacy packs."""
    _ensure_qt()
    assert len(ALL_13_IDS) == 13
    assert len(REMAINING_10_IDS) == 10

    reg = CharacterRegistry(include_expansion=True)
    discovered = reg.discover_manifests()

    for cid in BUILTIN_ORDER:
        assert cid in discovered
        assert discovered[cid].is_builtin is True

    for cid in ALL_13_IDS:
        assert cid in discovered
        m = load_redesigned_character(cid)
        assert m is not None
        assert discovered[cid].root_dir.resolve() == m.root_dir.resolve()
        assert m.schema_version == 2
        assert m.rig_meta is not None and m.rig_meta["render_mode"] == "layered_2_5d"
        for st in REQUIRED_14_STATES:
            assert st in m.supported_states, f"{cid} missing {st}"

        # Prototypes and legacy expansion directories remain preserved on disk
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
            assert (proto_dir / ref_file).is_file(), f"Missing prototype {proto_dir / ref_file}"
        assert (Path("assets/expansion") / cid / "character.json").is_file()

        for pf in m.root_dir.rglob("*.png"):
            ok, reason, meta = inspect_media_file(pf, min_dim=8, max_dim=512)
            assert ok, f"{pf}: {reason}"
            assert meta[0] <= 512 and meta[1] <= 512


def test_remaining_10_all_14_states_and_personality_differentiation() -> None:
    """All 10 additional redesigned rigs implement distinct 14-state personality motion and preserved traits."""
    _ensure_qt()
    loader = CharacterAssetLoader()

    bounce_peaks: dict[str, float] = {}
    tilt_peaks: dict[str, float] = {}
    typing_durations: dict[str, int] = {}

    for cid in REMAINING_10_IDS:
        m = load_redesigned_character(cid)
        assert m is not None
        bundle = loader.load_rig_bundle(m)
        assert bundle is not None
        profile = build_animation_profile_from_manifest(m.animation_profile_meta)
        typing_clip = profile.get_clip("typing")
        assert typing_clip is not None
        typing_durations[cid] = typing_clip.duration_ms
        player = RigAnimationPlayer(bundle.rig, profile)

        distinct_renders: set[str] = set()
        max_bounce = 0.0
        max_tilt = 0.0

        for st in REQUIRED_14_STATES:
            assert player.play_state(st, force=True), f"{cid} rejected {st}"
            clip = profile.get_clip(st)
            assert clip is not None
            player.advance_ms(clip.duration_ms * 0.02)
            p0 = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(160, 160)).toImage()
            d0 = hashlib.sha256(bytes(p0.constBits())).hexdigest()
            player.advance_ms(clip.duration_ms * 0.36)
            mid_pose = player.current_pose
            p1 = RigRenderer.render_to_pixmap(bundle, mid_pose, size=QSize(160, 160)).toImage()
            d1 = hashlib.sha256(bytes(p1.constBits())).hexdigest()
            assert d0 != d1 or st in {"idle", "sleeping"}
            distinct_renders.add(d1)

            max_bounce = max(max_bounce, abs(mid_pose.part_transforms.get("root", RigPartTransform()).ty))
            max_tilt = max(max_tilt, abs(mid_pose.part_transforms.get("head", RigPartTransform()).rot))

        assert len(distinct_renders) >= 12, f"{cid} had only {len(distinct_renders)} distinct states"
        bounce_peaks[cid] = max_bounce
        tilt_peaks[cid] = max_tilt
        player.cleanup()

    # Personality motion differentiation contracts
    assert bounce_peaks["ginger"] > bounce_peaks["giyu"] * 3.0
    assert bounce_peaks["snowman"] > bounce_peaks["obanai"] * 2.5
    assert bounce_peaks["peppermint"] > bounce_peaks["lumi"] * 2.5
    assert bounce_peaks["holly"] > bounce_peaks["giyu"] * 2.5
    assert len(set(typing_durations.values())) >= 8

    # Obanai surgical bandages & Snowball carrot nose remain preserved across faces/states
    m_oba = load_redesigned_character("obanai")
    assert m_oba is not None
    b_oba = loader.load_rig_bundle(m_oba)
    assert b_oba is not None
    p_oba = RigAnimationPlayer(b_oba.rig, build_animation_profile_from_manifest(m_oba.animation_profile_meta))
    for st in ("idle", "sleeping", "laughing", "happy", "sad", "shy"):
        assert p_oba.play_state(st, force=True)
        p_oba.advance_ms(120.0)
        img = RigRenderer.render_to_pixmap(b_oba, p_oba.current_pose, size=QSize(512, 512)).toImage()
        assert _white_bandage_pixels(img) >= 450, f"Obanai bandage lost in {st}"
    p_oba.cleanup()

    m_snow = load_redesigned_character("snowman")
    assert m_snow is not None
    b_snow = loader.load_rig_bundle(m_snow)
    assert b_snow is not None
    p_snow = RigAnimationPlayer(b_snow.rig, build_animation_profile_from_manifest(m_snow.animation_profile_meta))
    for st in ("idle", "sleeping", "laughing", "happy", "sad", "shy"):
        assert p_snow.play_state(st, force=True)
        p_snow.advance_ms(120.0)
        img = RigRenderer.render_to_pixmap(b_snow, p_snow.current_pose, size=QSize(512, 512)).toImage()
        assert _carrot_nose_pixels(img) >= 200, f"Snowball carrot nose lost in {st}"
    p_snow.cleanup()


def test_remaining_10_keyboard_typing_sleeping_eyes_and_christmas() -> None:
    """Every companion has visible keyboard + matched hands in typing, clean closed sleeping eyes, and opt-in Xmas."""
    _ensure_qt()
    loader = CharacterAssetLoader()

    for cid in REMAINING_10_IDS:
        m = load_redesigned_character(cid)
        assert m is not None
        bundle = loader.load_rig_bundle(m)
        assert bundle is not None
        ctrl = AnimationController(m, asset_loader=loader)
        assert ctrl.start() is True
        assert ctrl.seasonal_manager.state.enabled is False

        # Idle baseline: no keyboard, open eyes present
        ctrl.request_state("idle", force=True)
        idle_pose = ctrl.active_rig_pose()
        assert idle_pose is not None and "keyboard" not in idle_pose.part_transforms
        idle_img = RigRenderer.render_to_pixmap(bundle, idle_pose, size=QSize(512, 512)).toImage()
        idle_digest = hashlib.sha256(bytes(idle_img.constBits())).hexdigest()
        assert _open_iris_score_10(idle_img, cid) >= 120, f"{cid} baseline eye check failed"

        # Sleeping vs Blink vs Laughing: zero open irises and three distinct expressions
        ctrl.request_state("sleeping", force=True)
        sleep_pose = ctrl.active_rig_pose()
        assert sleep_pose is not None and sleep_pose.variant_overrides.get("face_expr") == "sleepy"
        sleep_img = RigRenderer.render_to_pixmap(bundle, sleep_pose, size=QSize(512, 512)).toImage()
        assert _open_iris_score_10(sleep_img, cid) == 0, f"{cid} leaked iris colors in sleeping"

        ctrl.request_state("idle", force=True)
        ctrl._rig_player.advance_ms(220.0)
        ctrl._rig_player.trigger_blink()
        blink_pose = ctrl.active_rig_pose()
        assert blink_pose is not None and blink_pose.variant_overrides.get("face_expr") == "blink"
        blink_img = RigRenderer.render_to_pixmap(bundle, blink_pose, size=QSize(512, 512)).toImage()
        ctrl._rig_player.advance_ms(200.0)

        ctrl.request_state("laughing", force=True)
        laugh_pose = ctrl.active_rig_pose()
        assert laugh_pose is not None and laugh_pose.variant_overrides.get("face_expr") == "laughing"
        laugh_img = RigRenderer.render_to_pixmap(bundle, laugh_pose, size=QSize(512, 512)).toImage()

        sd = hashlib.sha256(bytes(sleep_img.constBits())).hexdigest()
        bd = hashlib.sha256(bytes(blink_img.constBits())).hexdigest()
        ld = hashlib.sha256(bytes(laugh_img.constBits())).hexdigest()
        assert len({sd, bd, ld}) == 3, f"{cid} sleeping/blink/laughing collided"

        # Articulated typing arms + multi-pose hand variants + focused expression across all key poses
        ctrl.request_state("typing", force=True)
        ctrl._rig_player.advance_ms(220.0)
        clip = ctrl._rig_player.profile.get_clip("typing")
        assert clip is not None
        hand_y_samples: list[tuple[float, float]] = []
        render_hashes: set[str] = set()
        for frac in (0.04, 0.18, 0.44, 0.64, 0.78):
            ctrl._rig_player._clip_elapsed_ms = clip.duration_ms * frac
            ctrl._rig_player._emit_current_pose()
            tp = ctrl.active_rig_pose()
            assert tp is not None
            assert tp.variant_overrides.get("face_expr") == "typing"
            assert tp.part_transforms["keyboard"].opacity >= 0.99
            assert tp.part_transforms["typing_arm_left"].opacity >= 0.99
            assert tp.part_transforms["typing_arm_right"].opacity >= 0.99
            if "arm_rest_left" in tp.part_transforms:
                assert tp.part_transforms["arm_rest_left"].opacity <= 0.01
            if "arm_rest_right" in tp.part_transforms:
                assert tp.part_transforms["arm_rest_right"].opacity <= 0.01
            l_variants = ("typing_hand_left", "typing_hand_left_press", "typing_hand_left_reach")
            r_variants = ("typing_hand_right", "typing_hand_right_press", "typing_hand_right_reach")
            assert sum(tp.part_transforms[k].opacity for k in l_variants) >= 0.99
            assert sum(tp.part_transforms[k].opacity for k in r_variants) >= 0.99
            active_l = max(l_variants, key=lambda k: tp.part_transforms[k].opacity)
            active_r = max(r_variants, key=lambda k: tp.part_transforms[k].opacity)
            pt_l = tp.world_transforms[active_l].map(QPointF(0.0, 0.0))
            pt_r = tp.world_transforms[active_r].map(QPointF(0.0, 0.0))
            assert 190.0 <= pt_l.x() <= 245.0 and 330.0 <= pt_l.y() <= 375.0
            assert 267.0 <= pt_r.x() <= 322.0 and 330.0 <= pt_r.y() <= 375.0
            eff_ly = sum(tp.part_transforms[k].ty * tp.part_transforms[k].opacity for k in l_variants)
            eff_ry = sum(tp.part_transforms[k].ty * tp.part_transforms[k].opacity for k in r_variants)
            hand_y_samples.append((eff_ly, eff_ry))
            t_img = RigRenderer.render_to_pixmap(bundle, tp, size=QSize(256, 256)).toImage()
            render_hashes.add(hashlib.sha256(bytes(t_img.constBits())).hexdigest())

        assert len(render_hashes) >= 4
        assert max(p[0] for p in hand_y_samples) - min(p[0] for p in hand_y_samples) >= 2.0
        assert max(p[1] for p in hand_y_samples) - min(p[1] for p in hand_y_samples) >= 2.0

        # Christmas compatibility while typing + head transform inheritance + clean restore
        ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=False, smooth=False)
        xpose = ctrl.active_rig_pose()
        assert xpose is not None and len(xpose.active_accessories) >= 1
        assert "keyboard" in xpose.part_transforms
        hat_acc = next(a for a in xpose.active_accessories if a.parent == "head")
        _, acc_a = compute_world_transforms(bundle.rig, {"head": RigPartTransform(rot=0.0)}, accessories=xpose.active_accessories)
        _, acc_b = compute_world_transforms(bundle.rig, {"head": RigPartTransform(rot=12.0)}, accessories=xpose.active_accessories)
        assert abs(acc_b[hat_acc.attachment_id].map(QPointF(0.0, -80.0)).x() - acc_a[hat_acc.attachment_id].map(QPointF(0.0, -80.0)).x()) > 10.0

        ctrl.configure_seasonal(enabled=False, theme_id="none", smooth=False)
        ctrl.request_state("idle", force=True)
        ctrl._rig_player.advance_ms(220.0)
        ctrl._rig_player._clip_elapsed_ms = 0.0
        ctrl._rig_player._emit_current_pose()
        restored_img = RigRenderer.render_to_pixmap(bundle, ctrl.active_rig_pose(), size=QSize(512, 512)).toImage()
        assert hashlib.sha256(bytes(restored_img.constBits())).hexdigest() == idle_digest
        ctrl.shutdown()


def test_app_switching_interactions_hidden_timers_and_performance(tmp_path: Path) -> None:
    """Verify full app interactions, mid-typing switches across batches, window-hide pause, and render budget."""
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

        for cid in ("tanjiro", "minecraft_steve", "yuki", "lumi", "holly"):
            assert ctx.switch_character(cid, persist=True) is True
            assert ctx.animation_controller.is_layered_rig_active() is True
            assert ctx.interaction_controller.pet(force=True).animation_state in {"petting", "listening"}
            assert ctx.interaction_controller.hug(force=True).animation_state in {"hugging", "happy"}
            assert ctx.interaction_controller.play(force=True).animation_state in {"playing", "playful", "happy"}

            # Typing transition + switch away cancels keyboard cleanly
            assert ctx.animation_controller.request_state("typing", force=True) is True
            tp = ctx.animation_controller.active_rig_pose()
            assert tp is not None and "keyboard" in tp.part_transforms

        assert ctx.switch_character("ginger", persist=False) is True
        after = ctx.animation_controller.active_rig_pose()
        assert after is not None and "keyboard" not in after.part_transforms

        # Hidden window pauses active timer cleanly; showing resumes
        assert ctx.animation_controller.request_state("playing", force=True) is True
        assert ctx.animation_controller._rig_player.timer_active is True
        ctx.buddy_window.hide()
        QApplication.processEvents()
        assert ctx.animation_controller._rig_player.timer_active is False
        ctx.buddy_window.show()
        QApplication.processEvents()
        assert ctx.animation_controller._rig_player.timer_active is True

        # Render speed under budget across active typing
        assert ctx.animation_controller.request_state("typing", force=True) is True
        bundle = ctx.animation_controller._rig_bundle
        pose = ctx.animation_controller.active_rig_pose()
        assert bundle is not None and pose is not None
        t0 = time.perf_counter()
        for _ in range(30):
            RigRenderer.render_to_pixmap(bundle, pose, size=QSize(256, 256))
        avg_ms = (time.perf_counter() - t0) * 1000.0 / 30.0
        assert avg_ms < 15.0, f"Render too slow: {avg_ms:.2f} ms/frame"
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()
