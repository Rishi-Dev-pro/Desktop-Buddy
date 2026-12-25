"""Visual & technical tests for all Phase 16B 2.5D multi-part motion animations across all 13 expansion rigs."""

from __future__ import annotations

import os

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.rig_models import RigPartTransform
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import (
    CharacterRegistry,
    load_redesigned_character,
)
from desktop_buddy.interaction.motion_profiles import EXPANSION_MOTION_PROFILES

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ALL_13_IDS = (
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
BUILTIN_5_IDS = ("default_buddy", "byte", "bubbles", "boo", "cutie_gadhi")


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _render_bounds(bundle, pose) -> tuple[QImage, tuple[int, int, int, int]]:
    img = RigRenderer.render_to_pixmap(bundle, pose, size=QSize(280, 280)).toImage()
    xs: list[int] = []
    ys: list[int] = []
    for y in range(0, 280, 2):
        for x in range(0, 280, 2):
            if img.pixelColor(x, y).alpha() > 12:
                xs.append(x)
                ys.append(y)
    assert xs and ys, "Rendered frame was completely transparent"
    return img, (min(xs), min(ys), max(xs), max(ys))


def test_all_13_expansion_rigs_render_phase16b_clips_and_return_to_idle() -> None:
    _app()
    loader = CharacterAssetLoader()

    for cid in ALL_13_IDS:
        manifest = load_redesigned_character(cid)
        assert manifest is not None
        ctrl = AnimationController(manifest=manifest, asset_loader=loader)
        ctrl.start()
        bundle = ctrl.active_rig_bundle()
        assert bundle is not None and bundle.rig is not None
        player = ctrl.rig_player
        profile = player.profile
        try:
            mprof = EXPANSION_MOTION_PROFILES[cid]
            required_clips = {
                mprof.pickup_clip,
                mprof.fast_clip,
                mprof.recovery_clip,
                mprof.position_clip,
                "motion_sudden_stop",
                "motion_recovery",
            }
            if mprof.supports_fear_of_heights:
                required_clips.update({"motion_height_nervous", "motion_height_relief"})
            if mprof.supports_attention_seeking:
                required_clips.add("motion_attention_wave")

            for clip_name in sorted(required_clips):
                clip = profile.get_clip(clip_name)
                assert clip is not None, f"{cid} missing Phase 16B clip {clip_name}"
                accepted = ctrl.request_state(clip_name, force=True)
                assert accepted is True, f"{cid} rejected clip {clip_name}"
                player.advance_ms(clip.duration_ms * 0.45)
                mid_pose = player.current_pose
                assert mid_pose is not None
                _img, bbox = _render_bounds(bundle, mid_pose)
                assert (bbox[2] - bbox[0]) >= 35 and (bbox[3] - bbox[1]) >= 45

                # Advance past clip end -> AnimationController returns cleanly to neutral idle!
                player.advance_ms(clip.duration_ms + 60)
                QApplication.processEvents()
                end_pose = player.current_pose
                assert end_pose is not None
                assert ctrl.current_state == "idle", f"{cid}/{clip_name} failed to return to idle"
                root_end = end_pose.part_transforms.get("root", RigPartTransform())
                assert abs(root_end.tx) <= 1.5 and abs(root_end.ty) <= 1.5

            # Seasonal Christmas overlay compatibility on key motion clip.
            player.set_seasonal_theme("christmas", smooth=False)
            assert ctrl.request_state(mprof.pickup_clip, force=True) is True
            pickup_clip = profile.get_clip(mprof.pickup_clip)
            assert pickup_clip is not None
            player.advance_ms(pickup_clip.duration_ms * 0.35)
            seasonal_pose = player.current_pose
            assert seasonal_pose is not None
            assert len(seasonal_pose.active_accessories) >= 1, f"{cid} lost seasonal attachment during motion clip"
            _simg, sbbox = _render_bounds(bundle, seasonal_pose)
            assert (sbbox[2] - sbbox[0]) >= 35
        finally:
            player.cleanup()


def test_animation_controller_motion_clips_keep_originals_clean() -> None:
    _app()
    reg = CharacterRegistry(include_expansion=True)
    loader = CharacterAssetLoader()
    for cid in ("yuki", "lumi", "obanai", "mitsuri"):
        manifest = load_redesigned_character(cid)
        assert manifest is not None
        ctrl = AnimationController(manifest=manifest, asset_loader=loader)
        ctrl.start()
        try:
            assert ctrl.is_layered_rig_active() is True
            for clip_name in (
                "motion_pickup_graceful",
                "motion_fast_dizzy",
                "motion_height_nervous",
                "motion_height_relief",
                "motion_sudden_stop",
                "motion_position_happy",
                "motion_position_huff",
                "motion_attention_wave",
                "motion_recovery",
            ):
                assert ctrl.request_state(clip_name, force=True) is True
                assert ctrl.current_state == clip_name
        finally:
            ctrl.rig_player.cleanup()

    # Built-in originals keep canonical non-rig sprite sets unchanged.
    for bid in BUILTIN_5_IDS:
        manifest = reg.load_manifest(bid, allow_fallback_to_default=False)
        assert manifest is not None
        ctrl = AnimationController(manifest=manifest, asset_loader=loader)
        ctrl.start()
        try:
            assert ctrl.is_layered_rig_active() is False
        finally:
            ctrl.player.stop()
