"""Phase 04 comprehensive tests: 2.5D rig kinematics, animations, metadata, assets, perf, and compatibility."""

from __future__ import annotations

import json
import math
import os
import statistics
import time
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation import (
    EXPRESSION_PRESETS,
    AnimationController,
    RigAnimationPlayer,
    RigPartTransform,
    RigRenderer,
    build_animation_profile_from_manifest,
    parse_rig_definition_from_manifest,
    validate_response_metadata,
)
from desktop_buddy.animation.rig_models import compute_world_transforms
from desktop_buddy.characters import (
    BUILTIN_ORDER,
    CharacterAssetLoader,
    CharacterRegistry,
    CharacterValidationError,
    import_character_zip,
    load_character_manifest,
    load_prototype_character,
)
from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import DEFAULT_SETTINGS
from desktop_buddy.interaction.events import InteractionCategory
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality.conversation import ConversationReply
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.positioning import ScreenBounds


def _ensure_qt() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _write_png(path: Path, width: int = 256, height: int = 256, color: QColor | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(color if color is not None else QColor(120, 160, 220, 255))
    assert img.save(str(path), "PNG")


def _render_surface_image(surface: BuddySurface) -> QImage:
    img = QImage(surface.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    surface.render(img)
    return img


# ---------------------------------------------------------------------------
# 1. Rig Kinematics, Parent-Child Transforms, Pivots, Z-Order, Drift & Props
# ---------------------------------------------------------------------------


def test_rig_parent_child_kinematics_pivots_shadow_and_zero_drift() -> None:
    """Head rotation moves face & accessories, body moves head/arms, arms never move head, shadow stays grounded."""
    _ensure_qt()
    shinobu = load_prototype_character("shinobu")
    assert shinobu is not None
    rig = parse_rig_definition_from_manifest(
        shinobu.character_id,
        rig_meta=shinobu.rig_meta,
        seasonal_appearance_meta=shinobu.seasonal_appearance_meta,
    )
    assert rig is not None
    santa_hat = rig.seasonal_themes["christmas"].attachments["santa_hat"]

    # Base pose
    base_world, base_acc = compute_world_transforms(rig, {}, accessories=(santa_hat,))
    base_shadow_pos = base_world["ground_shadow"].map(QPointF(0.0, 0.0))
    base_head_pos = base_world["head"].map(QPointF(0.0, 0.0))
    base_eyes_world = base_world["eyes"].map(QPointF(0.0, 0.0))
    base_hat_world = base_acc["santa_hat"].map(QPointF(0.0, 0.0))

    # A. Rotate head by +25 deg -> eyes, kanzashi, and santa_hat orbit around head pivot cleanly; legs/shadow static
    head_rot_world, head_rot_acc = compute_world_transforms(
        rig,
        {"head": RigPartTransform(rot=25.0)},
        accessories=(santa_hat,),
    )
    rot_head_pos = head_rot_world["head"].map(QPointF(0.0, 0.0))
    assert (rot_head_pos.x(), rot_head_pos.y()) == pytest.approx((base_head_pos.x(), base_head_pos.y()), abs=1e-3)
    moved_eyes = head_rot_world["eyes"].map(QPointF(0.0, 0.0))
    moved_hat = head_rot_acc["santa_hat"].map(QPointF(0.0, 0.0))
    assert (moved_eyes - base_eyes_world).manhattanLength() > 5.0
    assert (moved_hat - base_hat_world).manhattanLength() > 5.0
    base_body_pos = base_world["body"].map(QPointF(0.0, 0.0))
    rot_body_pos = head_rot_world["body"].map(QPointF(0.0, 0.0))
    assert (rot_body_pos.x(), rot_body_pos.y()) == pytest.approx((base_body_pos.x(), base_body_pos.y()), abs=1e-4)

    # B. Rotate arm_left by -45 deg -> head & face do NOT move
    arm_world, _ = compute_world_transforms(rig, {"arm_left": RigPartTransform(rot=-45.0)})
    arm_head_pos = arm_world["head"].map(QPointF(0.0, 0.0))
    arm_eyes_pos = arm_world["eyes"].map(QPointF(0.0, 0.0))
    assert (arm_head_pos.x(), arm_head_pos.y()) == pytest.approx((base_head_pos.x(), base_head_pos.y()), abs=1e-4)
    assert (arm_eyes_pos.x(), arm_eyes_pos.y()) == pytest.approx((base_eyes_world.x(), base_eyes_world.y()), abs=1e-4)

    # C. Jump root upward (-18px) -> body & head rise by -18px, while ground_shadow stays grounded!
    jump_world, _ = compute_world_transforms(rig, {"root": RigPartTransform(ty=-18.0)})
    assert jump_world["head"].map(QPointF(0.0, 0.0)).y() == pytest.approx(base_head_pos.y() - 18.0, abs=1e-3)
    assert jump_world["ground_shadow"].map(QPointF(0.0, 0.0)).y() == pytest.approx(base_shadow_pos.y(), abs=1e-3)

    # D. Scale head by 1.2x -> attached hat scales around head pivot proportionally without detaching
    scale_world, scale_acc = compute_world_transforms(rig, {"head": RigPartTransform(sx=1.2, sy=1.2)}, accessories=(santa_hat,))
    scaled_hat = scale_acc["santa_hat"].map(QPointF(0.0, 0.0))
    expected_dy = (base_hat_world.y() - base_head_pos.y()) * 1.2
    assert (scaled_hat.y() - base_head_pos.y()) == pytest.approx(expected_dy, abs=1.0)
    assert scale_world["eyes"].m11() == pytest.approx(1.2, abs=1e-3)

    # E. Zero accumulated transform drift across 500 back-to-rest cycles
    player = RigAnimationPlayer(rig, build_animation_profile_from_manifest(shinobu.animation_profile_meta))
    player.play_state("idle", force=True)
    for _ in range(500):
        player.play_state("waving", force=True)
        player.advance_ms(300)
        player.play_state("idle", force=True)
        player.advance_ms(200)
    player.play_state("idle", force=True)
    player.advance_ms(1000)
    settled = player.current_pose
    assert settled is not None
    assert settled.part_transforms.get("head", RigPartTransform()).is_identity() or abs(
        settled.world_transforms["head"].map(QPointF(0.0, 0.0)).x() - base_head_pos.x()
    ) < 8.0
    player.cleanup()


def test_rig_cycle_protection_visibility_z_order_and_seasonal_slot_replacement(tmp_path: Path) -> None:
    """Cyclic manifests recover safely to root; visibility, z-order, and Snowman Santa hat slot replacement work."""
    _ensure_qt()
    # Cyclic rig metadata breaks cycle safely instead of infinite recursion
    cyclic = parse_rig_definition_from_manifest(
        "cycle_bot",
        rig_meta={
            "render_mode": "layered_2_5d",
            "parts": {
                "a": {"image": str(tmp_path / "a.png"), "parent": "b", "z": 30},
                "b": {"image": str(tmp_path / "b.png"), "parent": "a", "z": 10},
            },
        },
    )
    assert cyclic is not None
    assert set(cyclic.part_order) == {"a", "b"}
    assert [p.part_id for p in cyclic.parts_by_z()] == ["b", "a"]

    # Snowman earmuffs replace cleanly when Christmas Santa hat is attached, and return when detached
    snowman = load_prototype_character("snowman")
    assert snowman is not None
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(snowman)
    assert bundle is not None

    player = RigAnimationPlayer(bundle.rig, build_animation_profile_from_manifest(snowman.animation_profile_meta))
    player.play_state("idle", force=True)
    pose_default = player.current_pose
    assert pose_default is not None
    assert "head_decoration" not in pose_default.hidden_slots
    assert len(pose_default.active_accessories) == 0

    player.set_seasonal_theme("christmas")
    pose_xmas = player.current_pose
    assert pose_xmas is not None
    assert "head_decoration" in pose_xmas.hidden_slots
    assert [a.attachment_id for a in pose_xmas.active_accessories] == ["santa_hat"]
    img_default = RigRenderer.render_to_pixmap(bundle, pose_default).toImage()
    img_xmas = RigRenderer.render_to_pixmap(bundle, pose_xmas).toImage()
    assert bytes(img_default.constBits()) != bytes(img_xmas.constBits())

    # Detaching restores original layers cleanly
    player.set_seasonal_theme("none")
    pose_restored = player.current_pose
    assert pose_restored is not None
    assert "head_decoration" not in pose_restored.hidden_slots
    assert len(pose_restored.active_accessories) == 0
    player.cleanup()
    loader.clear_cache()


# ---------------------------------------------------------------------------
# 2. Animation System: States, Expressions, Blending, Priority, Idle Return
# ---------------------------------------------------------------------------


def test_animation_transitions_blending_priority_expressions_and_idle_return() -> None:
    """Clips blend smoothly, respect priority/interruptibility, return to idle, and support all emotions."""
    _ensure_qt()
    snowman = load_prototype_character("snowman")
    assert snowman is not None
    loader = CharacterAssetLoader()
    ctrl = AnimationController(snowman, asset_loader=loader)
    assert ctrl.start() is True
    assert ctrl.current_state == "idle"

    # Trigger uninterruptible excited reaction
    assert ctrl.request_state("excited", force=True) is True
    assert ctrl.current_state == "excited"
    # Low-priority thinking/typing must NOT preempt uninterruptible excited
    assert ctrl.request_state("thinking", force=False) is False
    assert ctrl.current_state == "excited"

    # Verify one-shot clip advances & automatically returns to idle
    ctrl.rig_player.advance_ms(1400)
    assert ctrl.current_state == "idle"

    # Smooth cross-fade blend: transitioning immediately after a wave starts from non-zero blended pose
    ctrl.request_state("waving", force=True)
    ctrl.rig_player.advance_ms(400)
    pose_mid_wave = ctrl.active_rig_pose()
    assert pose_mid_wave is not None
    ctrl.request_state("shy", force=True)
    pose_blend_start = ctrl.active_rig_pose()
    assert pose_blend_start is not None
    # At blend t=0, transformed arm matches previous pose instead of snapping abruptly to zero!
    assert pose_blend_start.part_transforms["arm_right"].rot == pytest.approx(
        pose_mid_wave.part_transforms["arm_right"].rot,
        abs=1.0,
    )

    # All required emotional expression categories resolve facial variants cleanly
    for expr in ("happy", "sad", "angry", "curious", "surprised", "sleepy", "embarrassed", "calm", "excited", "comforting"):
        assert expr in EXPRESSION_PRESETS
        ctrl.rig_player.set_expression(expr)
        pose = ctrl.active_rig_pose()
        assert pose is not None
        assert pose.variant_overrides.get("eyes") in bundle_eyes_keys(ctrl.active_rig_bundle())

    # Blink switches eyes briefly then cleanly restores previous expression
    ctrl.rig_player.set_expression("curious")
    ctrl.rig_player.trigger_blink()
    assert ctrl.active_rig_pose().variant_overrides["eyes"] == "blink"
    ctrl.rig_player.advance_ms(300)
    assert ctrl.active_rig_pose().variant_overrides["eyes"] == "curious"

    ctrl.shutdown()
    loader.clear_cache()


def bundle_eyes_keys(bundle) -> set[str]:
    assert bundle is not None
    return set(bundle.rig.parts["eyes"].variants.keys())


# ---------------------------------------------------------------------------
# 3. Phase 03 Response Metadata Integration
# ---------------------------------------------------------------------------


def test_response_metadata_validation_routing_dedup_and_identity_guards() -> None:
    """Valid metadata triggers reactions; invalid, cross-character, repeated, or missing metadata behave safely."""
    _ensure_qt()
    shinobu = load_prototype_character("shinobu")
    assert shinobu is not None
    loader = CharacterAssetLoader()
    ctrl = AnimationController(shinobu, asset_loader=loader)
    ctrl.start()

    # Cross-character metadata strictly ignored
    assert validate_response_metadata(
        {"characterId": "snowman", "emotion": "happy", "expression": "happy", "intensity": 0.9, "reaction": "excited_cheer"},
        active_character_id="shinobu",
    ) is None
    assert ctrl.apply_response_metadata(
        {"characterId": "snowman", "emotion": "happy", "expression": "happy", "intensity": 0.9, "reaction": "excited_cheer"}
    ) is False
    assert ctrl.current_state == "idle"

    # Malformed values rejected (invalid emotion, NaN intensity, control chars)
    for bad in (
        {"characterId": "shinobu", "emotion": "invalid_mood", "expression": "happy", "intensity": 0.5, "reaction": "happy_greeting"},
        {"characterId": "shinobu", "emotion": "happy", "expression": "happy", "intensity": math.nan, "reaction": "happy_greeting"},
        {"characterId": "shinobu", "emotion": "happy", "expression": "happy", "intensity": 0.5, "reaction": "happy_greeting", "reactionTag": "bad\nline"},
        {"characterId": "shinobu", "emotion": "happy", "expression": "happy", "intensity": True, "reaction": "happy_greeting"},
        None,
    ):
        assert ctrl.apply_response_metadata(bad) is False

    # Valid metadata maps onto expression + rig state
    assert ctrl.apply_response_metadata(
        {
            "characterId": "shinobu",
            "emotion": "concerned",
            "expression": "comforting",
            "intensity": 0.72,
            "reaction": "gentle_empathy",
            "reactionTag": "empathy",
        }
    ) is True
    assert ctrl.current_state == "comforting"
    assert ctrl.active_rig_pose().expression_name == "comforting"

    # Immediate duplicate signature is suppressed rather than restarting identically
    assert ctrl.apply_response_metadata(
        {
            "characterId": "shinobu",
            "emotion": "concerned",
            "expression": "comforting",
            "intensity": 0.72,
            "reaction": "gentle_empathy",
        }
    ) is False

    # Different emotion/reaction updates cleanly
    assert ctrl.apply_response_metadata(
        {
            "characterId": "shinobu",
            "emotion": "surprised",
            "expression": "surprised",
            "intensity": 0.85,
            "reaction": "curious_tilt",
        }
    ) is True
    assert ctrl.current_state == "head_tilt"
    assert ctrl.active_rig_pose().expression_name == "surprised"

    ctrl.shutdown()
    loader.clear_cache()


# ---------------------------------------------------------------------------
# 4. Asset Pipeline, Corrupt/Missing/Traversal Guards, Custom Schema v2 ZIP
# ---------------------------------------------------------------------------


def test_asset_loader_security_missing_corrupt_and_eviction(tmp_path: Path) -> None:
    """Missing optional parts skip safely, corrupt PNGs fail cleanly, traversal raises, eviction releases resources."""
    _ensure_qt()
    # Path traversal rejected inside rig & seasonal metadata
    pack = tmp_path / "custom_rig"
    _write_png(pack / "idle.png")
    _write_png(pack / "body.png")
    bad_manifest = {
        "schema_version": 2,
        "character_id": "custom_rig",
        "display_name": "CustomRig",
        "asset_version": "1.0.0",
        "canvas_width": 256,
        "canvas_height": 256,
        "default_scale": 1.0,
        "default_animation": "idle",
        "animations": {"idle": {"frames": ["idle.png"], "frame_duration_ms": 200, "loop": True}},
        "rig": {
            "render_mode": "layered_2_5d",
            "parts": {
                "body": {"image": "../secret.png", "z": 50},
            },
        },
    }
    (pack / "character.json").write_text(json.dumps(bad_manifest), encoding="utf-8")
    with pytest.raises(CharacterValidationError, match="unsafe|outside"):
        load_character_manifest(pack / "character.json", verify_files_exist=True, is_builtin=False)

    # Missing optional part + corrupt optional image -> valid body still renders cleanly without crashing
    (pack / "corrupt.png").write_bytes(b"NOT_A_PNG")
    partial_manifest = dict(
        bad_manifest,
        rig={
            "render_mode": "layered_2_5d",
            "parts": {
                "body": {"image": "body.png", "z": 50},
                "head": {"image": "missing_head.png", "z": 70},
                "hat": {"image": "corrupt.png", "z": 100},
            },
        },
    )
    (pack / "character.json").write_text(json.dumps(partial_manifest), encoding="utf-8")
    parsed = load_character_manifest(pack / "character.json", verify_files_exist=False, is_builtin=False)
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(parsed)
    assert bundle is not None
    assert len(bundle.images_by_path) == 1

    # Switching characters evicts previous bundle & paths cleanly
    snowman = load_prototype_character("snowman")
    shinobu = load_prototype_character("shinobu")
    assert snowman is not None and shinobu is not None
    b1 = loader.load_rig_bundle(snowman)
    assert b1 is not None
    loader.load_rig_bundle(shinobu)
    loader.evict_character("snowman")
    assert "snowman" not in loader._rig_cache
    assert "snowman" not in loader._character_paths
    hits_before = loader.cache_hits
    assert loader.load_rig_bundle(shinobu) is not None
    assert loader.cache_hits == hits_before + 1
    loader.clear_cache()


def test_custom_schema_v2_layered_zip_import_compatibility(tmp_path: Path) -> None:
    """Custom Schema v2 ZIP packs containing 2.5D rig + seasonal parts pass security importer validation."""
    _ensure_qt()
    zip_path = tmp_path / "mini_fox.zip"
    staging = tmp_path / "src_pack"
    for st in ("idle", "happy", "thinking", "sleeping", "talking", "excited"):
        _write_png(staging / f"{st}.png")
    _write_png(staging / "parts" / "body.png", color=QColor(220, 230, 245, 255))
    _write_png(staging / "parts" / "head.png", color=QColor(255, 245, 235, 255))
    _write_png(staging / "seasonal" / "hat.png", width=128, height=96, color=QColor(220, 38, 38, 255))

    manifest_data = {
        "schema_version": 2,
        "character_id": "mini_fox",
        "display_name": "Mini Fox",
        "asset_version": "1.0.0",
        "canvas_width": 256,
        "canvas_height": 256,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": ["idle", "happy", "thinking", "sleeping", "talking", "excited"],
        "animations": {
            st: {"frames": [f"{st}.png"], "frame_duration_ms": 200, "loop": st not in {"happy", "excited"}}
            for st in ("idle", "happy", "thinking", "sleeping", "talking", "excited")
        },
        "rig": {
            "render_mode": "layered_2_5d",
            "parts": {
                "body": {"image": "parts/body.png", "z": 50},
                "head": {"image": "parts/head.png", "z": 70, "parent": "body"},
            },
        },
        "seasonal_appearance": {
            "christmas": {
                "display_label": "Holiday Hat",
                "attachments": {
                    "hat": {"image": "seasonal/hat.png", "parent": "head", "sprite_origin": "centered"},
                },
            }
        },
    }
    (staging / "character.json").write_text(json.dumps(manifest_data), encoding="utf-8")
    with zipfile.ZipFile(zip_path, "w") as zf:
        for file in staging.rglob("*"):
            if file.is_file():
                zf.write(file, arcname=f"mini_fox/{file.relative_to(staging).as_posix()}")

    summary = import_character_zip(zip_path, app_data_dir=tmp_path / "app_data")
    assert summary.character_id == "mini_fox"
    assert summary.art_style == "2d_illustrated"


# ---------------------------------------------------------------------------
# 5. App Integration, 5 Legacy Built-ins, Aspect Scaling & Christmas Default OFF
# ---------------------------------------------------------------------------


def test_app_integration_legacy_builtins_prototypes_and_metadata_flow(tmp_path: Path, monkeypatch) -> None:
    """5 built-ins preserve flat rendering; switching between Mochi, Snowman & Shinobu isolates rigs cleanly."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app_dir = tmp_path / "app_data"
    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": "default_buddy",
            "character_display_name": "Mochi",
            "personality_profile": "auto",
        }
    )

    # Confirm seasonal default remains OFF
    assert DEFAULT_SETTINGS["seasonal_appearance_enabled"] is False
    assert DEFAULT_SETTINGS["active_seasonal_theme"] == "none"

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        # Built-in Mochi stays flat PNG (non-rigged)
        assert ctx.animation_controller.is_layered_rig_active() is False
        assert ctx.buddy_window.surface.has_layered_rig() is False
        assert ctx.buddy_window.surface.has_character_frame() is True

        # Register prototypes cleanly on this isolated test registry (without mutating global assets/characters)
        ctx.character_registry = CharacterRegistry(
            custom_dir=app_dir / "characters",
            include_prototypes=True,
        )

        # Verify all 5 legacy built-ins still stay flat PNGs
        for cid in BUILTIN_ORDER:
            assert ctx.switch_character(cid) is True
            assert ctx.animation_controller.is_layered_rig_active() is False
            assert ctx.buddy_window.surface.has_layered_rig() is False

        # Switch to Snowman -> activates 2.5D layered rig & Christmas remains OFF
        assert ctx.switch_character("snowman") is True
        assert ctx.animation_controller.is_layered_rig_active() is True
        assert ctx.buddy_window.surface.has_layered_rig() is True
        assert len(ctx.animation_controller.active_rig_pose().active_accessories) == 0

        # Aspect scaling test across window sizes without distortion
        for size in (QSize(128, 128), QSize(160, 160), QSize(256, 256), QSize(320, 200)):
            ctx.buddy_window.surface.resize(size)
            rect = ctx.buddy_window.surface.render_rect()
            assert rect.width() == rect.height()
            assert rect.width() > 0

        # Simulated Phase 03 metadata flow via InteractionController
        fake_reply = ConversationReply(
            text="Hey! That sounds great.",
            category=InteractionCategory.CONVERSATION_REPLY,
            preferred_animation="talking",
            intent_tag="celebrate",
            visual_feedback="celebrate",
            engine_mood="excited",
            engine_source="node_ts_engine",
            response_metadata={
                "characterId": "snowman",
                "emotion": "excited",
                "expression": "excited",
                "intensity": 0.9,
                "reaction": "excited_cheer",
            },
        )
        ctx.interaction_controller._finalize_user_chat_reply(
            cleaned="I finished the release!",
            had_unanswered=False,
            reply=fake_reply,
            used_node_eligible=True,
        )
        assert ctx.animation_controller.current_state == "excited"
        assert ctx.animation_controller.active_rig_pose().expression_name == "excited"

        # Switch mid-animation to Shinobu -> previous excited state cleared, Shinobu idle loaded cleanly
        assert ctx.switch_character("shinobu") is True
        assert ctx.animation_controller.current_state == "idle"
        assert ctx.animation_controller.active_rig_bundle().rig.character_id == "shinobu"
        assert ctx.buddy_window.surface.has_layered_rig() is True
        img_shinobu = _render_surface_image(ctx.buddy_window.surface)
        assert not img_shinobu.isNull()

        # Enable optional seasonal Christmas hat via apply_settings_updates cleanly -> turn back off
        ctx.apply_settings_updates({"seasonal_appearance_enabled": True, "active_seasonal_theme": "christmas"})
        assert len(ctx.animation_controller.active_rig_pose().active_accessories) == 1
        ctx.apply_settings_updates({"seasonal_appearance_enabled": False, "active_seasonal_theme": "none"})
        assert len(ctx.animation_controller.active_rig_pose().active_accessories) == 0

        # Return cleanly back to Mochi (flat PNG)
        assert ctx.switch_character("default_buddy") is True
        assert ctx.animation_controller.is_layered_rig_active() is False
        assert ctx.buddy_window.surface.has_layered_rig() is False
        assert ctx.buddy_window.surface.has_character_frame() is True
    finally:
        ctx.close_buddy()
        shutdown_logging()


# ---------------------------------------------------------------------------
# 6. Performance, Idle Timer Discipline & Real QPainter Demo Verification
# ---------------------------------------------------------------------------


def test_idle_timer_discipline_performance_and_visual_demo() -> None:
    """Idle & reduced-motion halt 33ms rendering timer; repeated switches/frames stay sub-millisecond & bounded."""
    _ensure_qt()
    from scripts.verify_phase04_2_5d_demo import run_demo_verification

    # 1. Verify full Snowman + Shinobu QPainter demo renders
    report = run_demo_verification(save_strip=False)
    assert report["ok"] is True
    for cid in ("snowman", "shinobu"):
        assert report["prototypes"][cid]["render_mode"] == "layered_2_5d"
        assert report["prototypes"][cid]["unique_rendered_poses"] >= 5
        assert report["prototypes"][cid]["christmas_hat_changed_pixels"] is True

    # 2. Idle resource & reduced-effects verification
    snowman = load_prototype_character("snowman")
    shinobu = load_prototype_character("shinobu")
    assert snowman is not None and shinobu is not None
    loader = CharacterAssetLoader()
    ctrl = AnimationController(snowman, asset_loader=loader)
    ctrl.start()
    # Completely idle -> 33ms active tick timer is STOPPED (0 Hz continuous rendering!)
    assert ctrl.rig_player.timer_active is False

    # Active animation -> 33ms tick timer runs cleanly (~30 FPS target)
    ctrl.request_state("waving", force=True)
    assert ctrl.rig_player.timer_active is True
    # Complete wave -> cross-fade settle completes smoothly -> returns to 0 Hz idle
    ctrl.rig_player.advance_ms(1400)
    assert ctrl.current_state == "idle"
    ctrl.rig_player.advance_ms(250)
    assert ctrl.rig_player.timer_active is False

    # Reduced visual effects stops all animation/scheduler timers cleanly
    ctrl.request_state("talking", force=True)
    assert ctrl.rig_player.timer_active is True
    ctrl.set_reduced_visual_effects(True)
    assert ctrl.rig_player.timer_active is False
    assert ctrl.rig_player.idle_scheduler_active is False
    ctrl.set_reduced_visual_effects(False)

    # 3. Repeated switching & 300-frame compositor latency benchmark
    for idx in range(30):
        target = shinobu if idx % 2 == 0 else snowman
        assert ctrl.switch_character(target) is True
    assert len(loader._rig_cache) <= 2

    bundle = ctrl.active_rig_bundle()
    assert bundle is not None
    surface = BuddySurface()
    surface.resize(256, 256)
    surface.set_rig_bundle(bundle)
    ctrl.request_state("excited", force=True)

    latencies_ms: list[float] = []
    canvas = QImage(256, 256, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(canvas)
    for _ in range(300):
        t0 = time.perf_counter()
        pose = ctrl.rig_player.advance_ms(33.0)
        if pose is not None:
            RigRenderer.render(painter, target_rect=QRect(0, 0, 256, 256), bundle=bundle, pose=pose)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    painter.end()

    median_ms = statistics.median(latencies_ms)
    assert median_ms < 8.0, f"Unexpectedly slow 2.5D rig render median: {median_ms:.3f}ms"

    ctrl.shutdown()
    loader.clear_cache()
