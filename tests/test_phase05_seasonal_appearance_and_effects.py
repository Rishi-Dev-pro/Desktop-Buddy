"""Phase 05 comprehensive tests: SeasonalThemeManager, 13-character configs, snowfall, persistence & regression."""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation import AnimationController
from desktop_buddy.characters import (
    EXPANSION_CHARACTER_DEFINITIONS,
    CharacterAssetLoader,
    CharacterRegistry,
    import_character_zip,
    load_character_manifest,
    load_prototype_character,
)
from desktop_buddy.config import (
    SettingsManager,
    create_backup_archive,
    reset_settings_to_defaults,
    restore_backup_archive,
    validate_settings_dict,
)
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import DEFAULT_SETTINGS
from desktop_buddy.interaction.events import InteractionCategory
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality.conversation import ConversationReply
from desktop_buddy.seasonal import (
    MAX_SEASONAL_PARTICLES,
    SUPPORTED_SEASONAL_THEMES,
    EnvironmentalEffectConfig,
    SeasonalEffectsEngine,
    SeasonalThemeManager,
    get_character_seasonal_profile,
    list_character_seasonal_profiles,
    preset_defaults,
)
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


def _snapshot(surface: BuddySurface) -> bytes:
    img = QImage(surface.size(), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    surface.render(img)
    return bytes(img.constBits())


# ---------------------------------------------------------------------------
# 1. SeasonalThemeManager & All 13 Expansion Character Configurations
# ---------------------------------------------------------------------------


def test_all_13_expansion_characters_have_distinct_christmas_configs() -> None:
    """Every expansion character defines silhouette-specific offsets, styles, accents, and animation bias."""
    assert "christmas" in SUPPORTED_SEASONAL_THEMES
    profiles = list_character_seasonal_profiles("christmas")
    expected_ids = {spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS}
    assert {p.character_id for p in profiles} == expected_ids
    assert len(profiles) == 13

    # Ensure offsets/styles/accents are not one identical cloned Santa hat config
    placements = {
        (p.head_accessory.attachment_id, p.head_accessory.offset, p.head_accessory.rotation, p.head_accessory.scale)
        for p in profiles
    }
    assert len(placements) == 13
    assert len({p.accessory_style for p in profiles}) == 13

    snow_prof = get_character_seasonal_profile("snowman", theme_id="christmas")
    shi_prof = get_character_seasonal_profile("shinobu", theme_id="christmas")
    obanai_prof = get_character_seasonal_profile("obanai", theme_id="christmas")
    assert snow_prof is not None and shi_prof is not None and obanai_prof is not None
    assert snow_prof.head_accessory.offset != shi_prof.head_accessory.offset
    assert snow_prof.animation_variation.bounce_scale_factor > 1.0
    assert obanai_prof.animation_variation.bounce_scale_factor < 1.0


def test_theme_manager_activation_deactivation_invalid_and_missing_fallback(tmp_path: Path) -> None:
    """Theme manager defaults OFF, handles invalid themes, per-char overrides, and missing/corrupt seasonal PNGs."""
    _ensure_qt()
    mgr = SeasonalThemeManager()
    assert mgr.state.enabled is False
    assert mgr.state.theme_id == "none"

    # Invalid theme identifier falls back cleanly to OFF/'none'
    mgr.configure(enabled=True, theme_id="halloween_invalid", snowfall_enabled=True)
    assert mgr.state.theme_id == "none"

    # Enable Christmas + disable snowfall -> accessories enabled, snowfall config disabled
    mgr.configure(enabled=True, theme_id="christmas", snowfall_enabled=False)
    snowman = load_prototype_character("snowman")
    assert snowman is not None
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(snowman)
    assert bundle is not None

    st_snow = mgr.resolve_for_character(character_id="snowman", manifest=snowman, rig_bundle=bundle)
    assert st_snow.is_christmas_active is True
    assert "santa_hat" in st_snow.resolved_accessory_ids
    assert st_snow.effect_config.is_renderable() is False

    # Per-character override cleanly disables Christmas only for Shinobu
    mgr.set_character_override("shinobu", "none")
    assert mgr.effective_theme_for_character("shinobu") == "none"
    assert mgr.effective_theme_for_character("snowman") == "christmas"

    # Corrupt/missing seasonal accessory PNG: continues displaying permanent character cleanly without borrowing art
    pack = tmp_path / "broken_seasonal"
    _write_png(pack / "idle.png")
    _write_png(pack / "parts" / "body.png")
    (pack / "seasonal" / "hat.png").parent.mkdir(parents=True, exist_ok=True)
    (pack / "seasonal" / "hat.png").write_bytes(b"CORRUPT_IMAGE_DATA")
    manifest_dict = {
        "schema_version": 2,
        "character_id": "broken_seasonal",
        "display_name": "BrokenSeasonal",
        "asset_version": "1.0.0",
        "canvas_width": 256,
        "canvas_height": 256,
        "default_scale": 1.0,
        "default_animation": "idle",
        "animations": {"idle": {"frames": ["idle.png"], "frame_duration_ms": 200, "loop": True}},
        "rig": {"render_mode": "layered_2_5d", "parts": {"body": {"image": "parts/body.png", "z": 50}}},
        "seasonal_appearance": {
            "christmas": {"attachments": {"hat": {"image": "seasonal/hat.png", "parent": "root"}}}
        },
    }
    (pack / "character.json").write_text(json.dumps(manifest_dict), encoding="utf-8")
    broken_manifest = load_character_manifest(pack / "character.json", verify_files_exist=False, is_builtin=False)
    broken_bundle = loader.load_rig_bundle(broken_manifest)
    assert broken_bundle is not None
    broken_state = mgr.resolve_for_character(
        character_id="broken_seasonal",
        manifest=broken_manifest,
        rig_bundle=broken_bundle,
    )
    assert "hat" in broken_state.missing_assets
    assert len(broken_state.resolved_accessory_ids) == 0
    loader.clear_cache()


# ---------------------------------------------------------------------------
# 2. Environmental Effects: Snowfall, Sparkle, Bounds, Resize & Timers
# ---------------------------------------------------------------------------


def test_environmental_effects_bounds_resize_presets_and_timers() -> None:
    """Particles stay bounded inside widget size across resizes, support all presets, and stop when hidden/reduced."""
    _ensure_qt()
    engine = SeasonalEffectsEngine(width=160, height=160, seed=7)
    assert engine.is_active() is False
    assert engine.particle_count == 0

    for preset in ("gentle_snow", "floating_snowflakes", "festive_sparkle", "festive_glimmer"):
        cfg = preset_defaults(preset, intensity=1.2)
        engine.configure(cfg)
        assert engine.is_active() is True
        assert 1 <= engine.particle_count <= MAX_SEASONAL_PARTICLES
        initial_y = [p.y for p in engine.particles]
        for _ in range(15):
            engine.step(33.0)
        moved_y = [p.y for p in engine.particles]
        assert moved_y != initial_y
        assert all(0.0 <= p.x <= 160.0 and 0.0 <= p.y <= 160.0 for p in engine.particles)

    # Resize keeps all particles strictly contained within smaller and larger bounds
    engine.resize(96, 96)
    engine.step(33.0)
    assert all(0.0 <= p.x <= 96.0 and 0.0 <= p.y <= 96.0 for p in engine.particles)
    engine.resize(300, 240)
    engine.step(33.0)
    assert all(0.0 <= p.x <= 300.0 and 0.0 <= p.y <= 240.0 for p in engine.particles)

    # Surface timer lifecycle: runs only while visible & active & unreduced
    surface = BuddySurface()
    surface.resize(200, 200)
    surface.show()
    QApplication.processEvents()
    surface.set_seasonal_effect_config(preset_defaults("gentle_snow"))
    assert surface.seasonal_effect_timer_active is True

    # Hiding surface immediately stops particle timer
    surface.hide()
    QApplication.processEvents()
    assert surface.seasonal_effect_timer_active is False

    # Re-showing resumes effect timer cleanly
    surface.show()
    QApplication.processEvents()
    assert surface.seasonal_effect_timer_active is True

    # Reduced effects disables particles & stops timer
    surface.set_seasonal_effect_config(
        EnvironmentalEffectConfig(enabled=True, preset="gentle_snow", max_particles=12, reduced_effects=True)
    )
    assert surface.seasonal_effect_timer_active is False
    assert surface.seasonal_effects_engine.particle_count == 0
    surface.clear_seasonal_effects()
    surface.close()


# ---------------------------------------------------------------------------
# 3. Smooth Transitions, Variations, Base Profile Restoration & Metadata
# ---------------------------------------------------------------------------


def test_seasonal_animation_variations_smooth_transition_and_base_restoration() -> None:
    """Enabling Christmas applies non-destructive seasonal variations smoothly and restores base profile cleanly."""
    _ensure_qt()
    snowman = load_prototype_character("snowman")
    assert snowman is not None
    loader = CharacterAssetLoader()
    ctrl = AnimationController(snowman, asset_loader=loader)
    ctrl.start()

    base_profile = ctrl.rig_player.base_profile
    base_happy_rot = base_profile.clips["happy"].tracks["head"]["rot"]

    # Repeated enable/disable toggles never mutate base_profile or duplicate accessories
    for _ in range(5):
        ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=True, smooth=True)
        pose_on = ctrl.active_rig_pose()
        assert pose_on is not None
        assert len(pose_on.active_accessories) == 1
        # Smooth fade starts partially translucent then ramps to 1.0 cleanly
        assert ctrl.rig_player.profile.bounce_scale > base_profile.bounce_scale
        assert ctrl.rig_player.profile.clips["happy"].tracks["head"]["rot"] != base_happy_rot
        assert base_profile.clips["happy"].tracks["head"]["rot"] == base_happy_rot
        ctrl.rig_player.advance_ms(260)

        ctrl.configure_seasonal(enabled=False, theme_id="none", snowfall_enabled=False, smooth=True)
        pose_off = ctrl.active_rig_pose()
        assert pose_off is not None
        assert len(pose_off.active_accessories) == 0
        assert ctrl.rig_player.profile is base_profile
        assert ctrl.rig_player.profile.clips["happy"].tracks["head"]["rot"] == base_happy_rot

    # Phase 03 metadata continues working normally while Christmas mode is active
    ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=False, smooth=False)
    assert ctrl.apply_response_metadata(
        {
            "characterId": "snowman",
            "emotion": "happy",
            "expression": "happy",
            "intensity": 0.9,
            "reaction": "happy_greeting",
        }
    ) is True
    assert ctrl.current_state == "happy"
    assert len(ctrl.active_rig_pose().active_accessories) == 1

    ctrl.shutdown()
    loader.clear_cache()


# ---------------------------------------------------------------------------
# 4. Persistence, UI Settings, Reset, Backup & Legacy Compatibility
# ---------------------------------------------------------------------------


def test_settings_ui_persistence_reset_backup_and_legacy_rendering(tmp_path: Path) -> None:
    """Christmas defaults OFF; Settings UI toggles live, persists, resets, backs up, and works on legacy packs."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app_dir = tmp_path / "app_data"
    # Simulate legacy user upgrading without seasonal keys in settings.json
    SettingsManager(app_data_dir=app_dir).save(
        {
            "schema_version": 1,
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": "snowman",
            "character_display_name": "Snowball",
        },
        validate=False,
    )

    assert DEFAULT_SETTINGS["seasonal_appearance_enabled"] is False
    assert DEFAULT_SETTINGS["seasonal_snowfall_enabled"] is False
    assert DEFAULT_SETTINGS["active_seasonal_theme"] == "none"

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ctx.character_registry = CharacterRegistry(custom_dir=app_dir / "characters", include_prototypes=True)
        assert ctx.switch_character("snowman", persist=True) is True
        ctx.show_buddy()
        QApplication.processEvents()

        # Default OFF even after upgrade
        assert ctx.settings["seasonal_appearance_enabled"] is False
        assert ctx.animation_controller.seasonal_state.enabled is False
        assert ctx.buddy_window.surface.seasonal_effect_timer_active is False

        snap_off = _snapshot(ctx.buddy_window.surface)

        # Toggle via real BuddySettingsWindow Appearance controls
        sw = ctx.settings_window
        assert sw is not None
        sw.open_tab("appearance")
        assert sw.christmas_mode_cb.isChecked() is False
        sw.christmas_mode_cb.setChecked(True)
        sw.seasonal_snowfall_cb.setChecked(True)
        QApplication.processEvents()

        assert ctx.settings["seasonal_appearance_enabled"] is True
        assert ctx.settings["active_seasonal_theme"] == "christmas"
        assert ctx.settings["seasonal_snowfall_enabled"] is True
        assert len(ctx.animation_controller.active_rig_pose().active_accessories) == 1
        assert ctx.buddy_window.surface.seasonal_effect_timer_active is True

        # Switch to Shinobu while Christmas + Snowfall ON -> preserves seasonal theme, drops Snowman assets
        assert ctx.switch_character("shinobu", persist=False) is True
        assert ctx.animation_controller.seasonal_state.is_christmas_active is True
        assert ctx.buddy_window.surface.seasonal_effect_timer_active is True

        # Switch to legacy built-in Mochi -> Christmas snowfall still renders cleanly over flat sprite!
        assert ctx.switch_character("default_buddy", persist=False) is True
        assert ctx.animation_controller.is_layered_rig_active() is False
        assert ctx.buddy_window.surface.seasonal_effect_timer_active is True

        # Return to Snowman -> reduced seasonal effects stops snowfall while keeping hat!
        assert ctx.switch_character("snowman", persist=True) is True
        sw.reduced_seasonal_cb.setChecked(True)
        QApplication.processEvents()
        assert len(ctx.animation_controller.active_rig_pose().active_accessories) == 1
        assert ctx.buddy_window.surface.seasonal_effect_timer_active is False

        # Verify mood/relationship/chat are NOT wiped by seasonal toggling
        ctx.interaction_controller._finalize_user_chat_reply(
            cleaned="Hello!",
            had_unanswered=False,
            reply=ConversationReply(
                text="Hey there!",
                category=InteractionCategory.CONVERSATION_REPLY,
                preferred_animation="talking",
                intent_tag="greeting",
                engine_mood="happy",
            ),
            used_node_eligible=False,
        )
        assert len(ctx.interaction_controller.history_store.load(character_id="snowman")) >= 2

        # Create backup while seasonal settings are ON (excluding reduced seasonal so next restore shows ON)
        sw.reduced_seasonal_cb.setChecked(False)
        QApplication.processEvents()
        backup_zip = tmp_path / "seasonal_backup.zip"
        create_backup_archive(backup_zip, app_data_dir=app_dir)

        # Reset Appearance section -> restores Christmas OFF cleanly!
        ctx.reset_settings(section_key="appearance")
        ctx.buddy_window.surface.clear_feedback()
        ctx.animation_controller.request_state("idle", force=True)
        idle_clip = ctx.animation_controller.rig_player.active_clip
        ctx.animation_controller.rig_player.advance_ms(float(idle_clip.duration_ms if idle_clip is not None else 2100.0))
        QApplication.processEvents()
        assert ctx.settings["seasonal_appearance_enabled"] is False
        assert ctx.settings["seasonal_snowfall_enabled"] is False
        assert ctx.buddy_window.surface.seasonal_effect_timer_active is False
        assert len(ctx.animation_controller.active_rig_pose().active_accessories) == 0
        assert _snapshot(ctx.buddy_window.surface) == snap_off

        # Restore backup -> brings back seasonal settings cleanly
        restore_backup_archive(backup_zip, app_data_dir=app_dir)
        ctx._resync_runtime_after_storage_change()
        assert ctx.settings["seasonal_appearance_enabled"] is True
        assert ctx.settings["seasonal_snowfall_enabled"] is True
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()

    # Verify reset_settings_to_defaults restores Christmas OFF cleanly
    reset_settings_to_defaults(app_dir, preserve_onboarding=True)
    reloaded = SettingsManager(app_data_dir=app_dir).load()
    assert reloaded["seasonal_appearance_enabled"] is False
    assert reloaded["active_seasonal_theme"] == "none"
    assert reloaded["seasonal_snowfall_enabled"] is False

    # Verify invalid stored settings value coerces safely to OFF / 'none'
    invalid_val = validate_settings_dict({"active_seasonal_theme": "broken", "seasonal_appearance_enabled": "yes"})
    assert invalid_val["active_seasonal_theme"] == "none"
    assert invalid_val["seasonal_appearance_enabled"] is False


def test_phase05_visual_verification_harness_and_backup_schema_v2_zip(tmp_path: Path) -> None:
    """Visual demo harness + Schema v2 layered seasonal custom ZIP backup/restore pass cleanly."""
    _ensure_qt()
    from scripts.verify_phase05_seasonal_demo import run_seasonal_verification

    report = run_seasonal_verification(save_strip=False)
    assert report["ok"] is True
    assert report["snowman_off_vs_xmas_changed"] is True
    assert report["snowman_snowfall_changed"] is True
    assert report["shinobu_xmas_snowfall_changed"] is True
    assert report["shinobu_clean_restore_exact_match"] is True
    assert report["snowman_clean_restore_exact_match"] is True
    assert report["snowfall_step_median_ms"] < 2.0

    # Custom Schema v2 seasonal pack ZIP -> import -> backup -> restore
    app_data = tmp_path / "app_data"
    zip_path = tmp_path / "festive_custom.zip"
    staging = tmp_path / "pack"
    for st in ("idle", "happy", "thinking", "sleeping", "talking", "excited"):
        _write_png(staging / f"{st}.png")
    _write_png(staging / "parts" / "body.png", color=QColor(180, 210, 250, 255))
    _write_png(staging / "seasonal" / "hat.png", width=96, height=96, color=QColor(220, 40, 40, 255))
    manifest_data = {
        "schema_version": 2,
        "character_id": "festive_custom",
        "display_name": "FestiveCustom",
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
        "rig": {"render_mode": "layered_2_5d", "parts": {"body": {"image": "parts/body.png", "z": 50}}},
        "seasonal_appearance": {
            "christmas": {"attachments": {"hat": {"image": "seasonal/hat.png", "parent": "body", "sprite_origin": "centered"}}}
        },
    }
    (staging / "character.json").write_text(json.dumps(manifest_data), encoding="utf-8")
    with zipfile.ZipFile(zip_path, "w") as zf:
        for f in staging.rglob("*"):
            if f.is_file():
                zf.write(f, arcname=f"festive_custom/{f.relative_to(staging).as_posix()}")

    import_character_zip(zip_path, app_data_dir=app_data)
    bkp = tmp_path / "full_bkp.zip"
    create_backup_archive(bkp, app_data_dir=app_data)
    restored = restore_backup_archive(bkp, app_data_dir=tmp_path / "app_data_restored")
    assert restored.restored_files_count >= 1
    assert any(cid == "festive_custom" for cid, _ in restored.preview.custom_characters)
