"""Phase 02 tests: Per-character state isolation, Schema v2 validation, v1 migration, and safety invariants."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.characters import (
    BUILTIN_ORDER,
    EXPANSION_CHARACTER_DEFINITIONS,
    CharacterRegistry,
    CharacterValidationError,
    get_expansion_character_spec,
    is_valid_character_id,
    list_expansion_character_specs,
    normalize_character_id,
    parse_character_manifest,
)
from desktop_buddy.config import (
    SettingsManager,
    inspect_backup_archive,
    validate_settings_dict,
)
from desktop_buddy.core.application import initialize_application
from desktop_buddy.core.constants import (
    DEFAULT_SETTINGS,
    ONLINE_INTELLIGENCE_ENABLED,
)
from desktop_buddy.interaction.companion_memory import (
    COMPANION_MEMORY_FILENAME,
    CompanionMemoryStore,
)
from desktop_buddy.interaction.history import (
    HISTORY_FILENAME,
    ConversationHistoryStore,
)
from desktop_buddy.interaction.mood import CompanionMood
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.onboarding.controller import OnboardingController
from desktop_buddy.personality.node_bridge import RELATIONSHIP_STATE_FILENAME
from desktop_buddy.personality.profiles import (
    build_trusted_character_identity,
    resolve_personality_routing,
)
from desktop_buddy.ui.positioning import ScreenBounds


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="DISPLAY1",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _write_png(path: Path, color: tuple[int, int, int, int] = (230, 160, 190, 255)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = QImage(32, 32, QImage.Format.Format_ARGB32)
    img.fill(QColor(*color))
    assert img.save(str(path), "PNG")


def _install_test_pack(
    root: Path,
    character_id: str,
    display_name: str,
    *,
    schema_version: int = 2,
    extra_manifest: dict | None = None,
    include_top_level_profile_id: bool = True,
) -> Path:
    pack = root / "characters" / character_id
    idle = pack / "assets" / "idle.png"
    _write_png(idle)
    anims: dict[str, object] = {}
    for st in MANDATORY_CHARACTER_STATES:
        frame = pack / "assets" / f"{st}.png"
        _write_png(frame)
        anims[st] = {
            "frames": [f"assets/{st}.png"],
            "frame_duration_ms": 180,
            "loop": st not in {"happy", "excited"},
            "next_state": "idle" if st in {"happy", "excited"} else None,
        }
    manifest: dict = {
        "schema_version": schema_version,
        "character_id": character_id,
        "display_name": display_name,
        "asset_version": "1.0.0",
        "canvas_width": 32,
        "canvas_height": 32,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "description": f"{display_name} desktop companion",
        "tagline": f"{display_name} friendly companion",
        "animations": anims,
    }
    if include_top_level_profile_id:
        manifest["personality_profile_id"] = "calm_companion"
    if extra_manifest:
        manifest.update(extra_manifest)
    (pack / "character.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return pack


def _seed_onboarded(app_dir: Path, character_id: str = "default_buddy", display_name: str = "Mochi") -> None:
    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": character_id,
            "character_display_name": display_name,
            "personality_profile": "auto",
            "conversation_history_enabled": True,
        }
    )


def test_phase02_character_id_validation_and_expansion_catalog() -> None:
    """Character ID validator enforces strict safe slugs & blocks Windows DOS device names."""
    assert is_valid_character_id("tanjiro") is True
    assert is_valid_character_id("cutie_gadhi") is True
    assert is_valid_character_id("lumi-01") is True
    assert normalize_character_id("  Nezuko  ") == "nezuko"

    for invalid in ("", "../evil", "a/b", "CON", "con", "PRN", "aux", "nul", "COM1", "LPT9", "has space", "_leading"):
        assert is_valid_character_id(invalid) is False
        assert normalize_character_id(invalid) is None

    # Confirmed Phase 02 expansion archetypes & total count (13 expansion specs)
    assert len(EXPANSION_CHARACTER_DEFINITIONS) == 13
    assert len(list_expansion_character_specs()) == 13
    assert get_expansion_character_spec("snowman").base_ts_profile_id == "best_friend"
    assert get_expansion_character_spec("nezuko").base_ts_profile_id == "affectionate"
    assert get_expansion_character_spec("lumi").base_ts_profile_id == "calm_companion"
    assert get_expansion_character_spec("shinobu").base_ts_profile_id == "calm_companion"
    assert get_expansion_character_spec("giyu").base_ts_profile_id == "calm_companion"
    assert get_expansion_character_spec("tanjiro").base_ts_profile_id == "best_friend"

    # Routing uses base archetype cleanly without touching offline lock
    for spec in list_expansion_character_specs():
        routing = resolve_personality_routing(spec.character_id, configured_personality_profile="auto")
        assert routing.resolved_ts_profile_id == spec.base_ts_profile_id
        identity = build_trusted_character_identity(spec.character_id, display_name=spec.display_name)
        assert identity["characterId"] == spec.character_id
        assert identity["displayName"] == spec.display_name

    assert ONLINE_INTELLIGENCE_ENABLED is False


def test_phase02_defaults_seasonal_off_and_compact_onboarding(tmp_path: Path) -> None:
    """Seasonal theme stays OFF by default and Onboarding remains compact even with custom packs."""
    assert DEFAULT_SETTINGS["active_seasonal_theme"] == "none"
    assert DEFAULT_SETTINGS["seasonal_appearance_enabled"] is False
    validated = validate_settings_dict({"active_seasonal_theme": "unknown_theme", "seasonal_appearance_enabled": True})
    assert validated["active_seasonal_theme"] == "none"
    assert validated["seasonal_appearance_enabled"] is True

    app_dir = tmp_path / "app_data"
    registry = CharacterRegistry(custom_dir=app_dir / "characters")
    onboarding = OnboardingController(SettingsManager(app_data_dir=app_dir), character_registry=registry)
    starter_options = onboarding.available_characters()
    assert len(starter_options) == len(BUILTIN_ORDER)
    assert {opt.character_id for opt in starter_options} == set(BUILTIN_ORDER)


def test_phase02_schema_v2_manifest_validation_and_traversal_blocking(tmp_path: Path) -> None:
    """Schema v2 accepts additive rig/animation_profile/seasonal/personality metadata and blocks traversal."""
    pack = _install_test_pack(
        tmp_path,
        "snowman",
        "Frosty",
        schema_version=2,
        include_top_level_profile_id=False,
        extra_manifest={
            "character_category": "christmas",
            "identity": {
                "universe": "original_christmas",
                "species_or_form": "Snowman chibi",
                "visual_traits": ["carrot nose", "red scarf"],
            },
            "personality": {
                "base_profile_id": "best_friend",
                "fallback_python_profile_id": "default_buddy",
                "trait_deltas": {"warmth": 0.1, "playfulness": 0.05},
                "behaviour": {"seasonal_tags": ["christmas"], "catchphrases": ["Snow day!"]},
            },
            "rig": {
                "render_mode": "layered_2_5d",
                "parts": {
                    "head": {"image": "assets/head.png", "z": 10},
                },
            },
            "animation_profile": {"preset": "bouncy_chibi", "idle_breathing": True},
            "seasonal_appearance": {
                "christmas": {
                    "display_label": "Christmas",
                    "attachments": {
                        "hat": {"image": "assets/santa_hat.png", "parent": "head"},
                    },
                }
            },
        },
    )
    _write_png(pack / "assets" / "head.png")
    _write_png(pack / "assets" / "santa_hat.png")

    raw_payload = json.loads((pack / "character.json").read_text(encoding="utf-8"))
    parsed = parse_character_manifest(
        raw_payload,
        manifest_path=pack / "character.json",
        verify_files_exist=True,
        is_builtin=False,
    )
    assert parsed.schema_version == 2
    assert parsed.character_category == "christmas"
    assert parsed.personality_profile_id == "best_friend"
    assert parsed.fallback_python_profile_id == "default_buddy"
    assert parsed.identity_meta is not None and parsed.identity_meta.species_or_form == "Snowman chibi"
    assert parsed.rig_meta is not None
    assert parsed.animation_profile_meta is not None
    assert parsed.seasonal_appearance_meta is not None

    # Schema v1 packs still parse identically
    v1_pack = _install_test_pack(tmp_path / "v1", "custom_cat", "Pebble", schema_version=1)
    v1_raw = json.loads((v1_pack / "character.json").read_text(encoding="utf-8"))
    v1_parsed = parse_character_manifest(
        v1_raw,
        manifest_path=v1_pack / "character.json",
        verify_files_exist=True,
        is_builtin=False,
    )
    assert v1_parsed.schema_version == 1
    assert v1_parsed.character_category == "custom"

    # Reject Windows DOS reserved device ID in manifest
    reserved_payload = dict(raw_payload, character_id="CON")
    with pytest.raises(CharacterValidationError, match="reserved|invalid"):
        parse_character_manifest(
            reserved_payload,
            manifest_path=pack / "character.json",
            verify_files_exist=True,
            is_builtin=False,
        )

    # Reject traversal inside v2 rig parts & seasonal_appearance
    bad_rig = json.loads(json.dumps(raw_payload))
    bad_rig["rig"]["parts"]["head"]["image"] = "../escape.png"
    with pytest.raises(CharacterValidationError, match="unsafe|outside character directory"):
        parse_character_manifest(
            bad_rig,
            manifest_path=pack / "character.json",
            verify_files_exist=True,
            is_builtin=False,
        )

    bad_season = json.loads(json.dumps(raw_payload))
    bad_season["seasonal_appearance"]["christmas"]["attachments"]["hat"]["image"] = "../../secret.png"
    with pytest.raises(CharacterValidationError, match="unsafe|outside character directory"):
        parse_character_manifest(
            bad_season,
            manifest_path=pack / "character.json",
            verify_files_exist=True,
            is_builtin=False,
        )


def test_phase02_shared_archetype_full_runtime_isolation_and_scoped_reset(tmp_path: Path) -> None:
    """Two characters sharing 'calm_companion' keep 100% isolated memory, style, mood, history, and relationship."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app_dir = tmp_path / "app_data"
    _seed_onboarded(app_dir, "shinobu", "Shinobu")
    _install_test_pack(
        app_dir,
        "shinobu",
        "Shinobu",
        schema_version=2,
        extra_manifest={"character_category": "anime", "personality": {"base_profile_id": "calm_companion"}},
    )
    _install_test_pack(
        app_dir,
        "giyu",
        "Giyu",
        schema_version=2,
        extra_manifest={"character_category": "anime", "personality": {"base_profile_id": "calm_companion"}},
    )

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None and ic.node_bridge is not None and ic.node_bridge.is_available

        # Chat via real UI pipeline with Shinobu (calm_companion) -> stores project, brief style preference, history, relationship, mood
        ctx.show_buddy()
        ctx.open_chat_window()
        ctx.chat_window._submit_text("I'm working on Project Wisteria.")
        ctx.chat_window._submit_text("Keep replies short please.")
        QApplication.processEvents()
        assert ctx.chat_window is not None
        shinobu_bubbles_before = len(ctx.chat_window._bubble_widgets)
        assert shinobu_bubbles_before >= 2
        ic.context.mood_engine.sync_external_mood(CompanionMood.EXCITED.value, reason="test", source="test")

        # Switch to Giyu (ALSO calm_companion!) -> must NOT inherit Shinobu's memory, history, mood, or bubbles
        assert ctx.switch_character("giyu", persist=True)
        assert ic.active_character_id == "giyu"
        assert ic.active_ts_profile_id == "calm_companion"
        assert len(ctx.chat_window._bubble_widgets) == 0

        giyu_recall = ic.send_user_chat_message("What project am I working on?")
        assert "Wisteria" not in giyu_recall.bubble_text

        r_g1 = ic.send_user_chat_message("I'm working on Project Waterfalls.")
        assert r_g1.accepted
        assert "Waterfalls" in ic.send_user_chat_message("What project am I working on?").bubble_text

        # Switch back to Shinobu -> Wisteria + Shinobu bubbles + excited mood restored cleanly, NOT Waterfalls!
        assert ctx.switch_character("shinobu", persist=True)
        assert ic.active_character_id == "shinobu"
        assert ic.current_mood.mood == CompanionMood.EXCITED
        assert "Wisteria" in ic.send_user_chat_message("What project am I working on?").bubble_text
        assert "Waterfalls" not in ic.send_user_chat_message("What project am I working on?").bubble_text

        # Verify persistent companion_memory.json & conversation_history.json & relationship_state.json isolation
        shinobu_items = ctx.list_companion_memory_items()
        assert any("Wisteria" in it.value for it in shinobu_items)
        assert not any("Waterfalls" in it.value for it in shinobu_items)

        # Scoped history + memory clear on Shinobu MUST leave Giyu's history, memory, and relationship intact
        ctx.clear_conversation_history()
        ctx.clear_companion_memory()
        ic.reset_relationship()

        assert ctx.list_companion_memory_items() == []
        hist_store = ConversationHistoryStore(app_data_dir=app_dir)
        assert hist_store.load(character_id="shinobu") == []
        assert len(hist_store.load(character_id="giyu")) >= 2

        assert ctx.switch_character("giyu", persist=True)
        giyu_items = ctx.list_companion_memory_items()
        assert any("Waterfalls" in it.value for it in giyu_items)
        assert len(ctx.chat_window._bubble_widgets) >= 2
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()

    # Restart under Giyu and verify disk hydration keeps Waterfalls and zero Wisteria
    ctx2 = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ic2 = ctx2.interaction_controller
        assert ic2 is not None
        assert ic2.active_character_id == "giyu"
        assert "Waterfalls" in ic2.send_user_chat_message("What project am I working on?").bubble_text
        assert "Wisteria" not in ic2.send_user_chat_message("What project am I working on?").bubble_text

        backup_zip = tmp_path / "phase02_isolated_backup.zip"
        ctx2.create_backup(backup_zip)
        preview = inspect_backup_archive(backup_zip)
        assert preview.has_companion_memory is True
        assert preview.has_relationship is True
        assert preview.companion_memory_count >= 1
        ctx2.restore_from_backup(backup_zip)
        assert "Waterfalls" in ic2.send_user_chat_message("What project am I working on?").bubble_text
    finally:
        ctx2.exit_application()
        ctx2.main_window.close()
        shutdown_logging()
        QApplication.processEvents()


def test_phase02_v1_legacy_migration_never_leaks_to_characters(tmp_path: Path) -> None:
    """Legacy v1 global memory, unattributed history, and v1 profiles never bleed onto any character."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app_dir = tmp_path / "app_data"
    _seed_onboarded(app_dir, "default_buddy", "Mochi")
    stamp = datetime.now(UTC).isoformat()

    # Seed legacy v1 companion_memory.json
    (app_dir / COMPANION_MEMORY_FILENAME).write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "updatedAt": stamp,
                "facts": [
                    {
                        "id": "fact_legacy_1",
                        "category": "project",
                        "key": "project:legacysecret",
                        "subject": "Current project",
                        "value": "LegacySecret",
                        "canonicalValue": "legacysecret",
                        "entityKind": "project",
                        "epistemicStatus": "confirmed_fact",
                        "confidence": 0.95,
                        "provenance": "user_statement",
                        "createdAt": stamp,
                        "updatedAt": stamp,
                        "lastReferencedAt": stamp,
                        "active": True,
                    }
                ],
                "preferences": [],
                "correctionHistory": [],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Seed legacy unattributed conversation_history.json (no character_id)
    (app_dir / HISTORY_FILENAME).write_text(
        json.dumps(
            [
                {
                    "timestamp_utc": stamp,
                    "category": "user_chat",
                    "speaker": "user",
                    "message": "Old global message",
                    "topic_tag": "casual",
                }
            ],
            indent=2,
        ),
        encoding="utf-8",
    )

    # Seed legacy v1 relationship_state.json
    (app_dir / RELATIONSHIP_STATE_FILENAME).write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "profiles": {
                    "best_friend": {
                        "profileId": "best_friend",
                        "familiarity": 0.72,
                        "trust": 0.75,
                        "comfort": 0.75,
                        "affection": 0.70,
                        "sharedInteractions": 40,
                        "positiveMoments": 32,
                        "sharedTopics": ["coding"],
                        "tier": "comfortable",
                        "updatedAt": stamp,
                    }
                },
                "updatedAt": stamp,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Verify Python stores never leak legacy unattributed records into named characters
    mem_store = CompanionMemoryStore(app_data_dir=app_dir)
    assert mem_store.list_items(character_id="default_buddy") == []
    assert len(mem_store.list_items(character_id=None)) == 1

    hist_store = ConversationHistoryStore(app_data_dir=app_dir)
    assert hist_store.load(character_id="default_buddy") == []
    assert len(hist_store.load()) == 1

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None
        assert ctx.chat_window is not None
        assert len(ctx.chat_window._bubble_widgets) == 0

        reply = ic.send_user_chat_message("What project am I working on?")
        assert "LegacySecret" not in reply.bubble_text
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()
