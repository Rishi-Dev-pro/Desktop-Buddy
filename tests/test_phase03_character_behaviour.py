"""Phase 03 Python-side tests: expansion voice routing, response_metadata, and bridge compatibility."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.characters import CharacterRegistry, list_expansion_character_specs
from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality.node_bridge import (
    NodeBridgeConfig,
    NodePersonalityBridge,
)
from desktop_buddy.personality.profiles import resolve_personality_routing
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


def _install_custom_v2_pack(app_dir: Path, char_id: str, display_name: str) -> Path:
    pack = app_dir / "characters" / char_id
    img = QImage(32, 32, QImage.Format.Format_ARGB32)
    img.fill(QColor(180, 210, 240, 255))
    anims: dict[str, object] = {}
    for st in MANDATORY_CHARACTER_STATES:
        frame = pack / "assets" / f"{st}.png"
        frame.parent.mkdir(parents=True, exist_ok=True)
        assert img.save(str(frame), "PNG")
        anims[st] = {
            "frames": [f"assets/{st}.png"],
            "frame_duration_ms": 180,
            "loop": st not in {"happy", "excited"},
            "next_state": "idle" if st in {"happy", "excited"} else None,
        }
    manifest = {
        "schema_version": 2,
        "character_id": char_id,
        "display_name": display_name,
        "asset_version": "1.0.0",
        "canvas_width": 32,
        "canvas_height": 32,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "character_category": "custom",
        "personality": {
            "base_profile_id": "calm_companion",
            "behaviour": {
                "catchphrases": ["lantern light steady"],
                "avoid_phrases": ["octopus", "tentacles"],
            },
        },
        "animations": anims,
    }
    (pack / "character.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return pack


def test_phase03_bridge_expansion_voices_and_response_metadata(tmp_path: Path) -> None:
    """NodePersonalityBridge propagates CharacterBehaviour & animation-ready response_metadata cleanly."""
    bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            relationship_state_path=tmp_path / "relationship_state.json",
            companion_memory_path=tmp_path / "companion_memory.json",
        )
    )
    assert bridge.is_available
    try:
        distinct_greetings: set[str] = set()
        for spec in list_expansion_character_specs():
            routing = resolve_personality_routing(spec.character_id, configured_personality_profile="auto")
            assert routing.resolved_ts_profile_id == spec.base_ts_profile_id
            reply = bridge.generate_reply(
                "Good morning!",
                profile_id=spec.base_ts_profile_id,
                character_id=spec.character_id,
                user_name="Rishi",
                buddy_display_name=spec.display_name,
                character_identity=routing.character_identity,
            )
            assert reply is not None
            assert reply.engine_source == "node_ts_engine"
            assert reply.response_metadata is not None
            assert reply.response_metadata["characterId"] == spec.character_id
            assert isinstance(reply.response_metadata["emotion"], str)
            assert isinstance(reply.response_metadata["reaction"], str)
            distinct_greetings.add(reply.text)

        assert len(distinct_greetings) >= 12

        # Shared archetype separation via bridge: Shinobu vs Giyu (both calm_companion)
        shinobu_praise = bridge.generate_reply(
            "You're the best!",
            profile_id="calm_companion",
            character_id="shinobu",
            user_name="Rishi",
        )
        obanai_praise = bridge.generate_reply(
            "You're the best!",
            profile_id="tsundere",
            character_id="obanai",
            user_name="Rishi",
        )
        assert shinobu_praise is not None and obanai_praise is not None
        assert obanai_praise.response_metadata is not None
        assert obanai_praise.response_metadata["emotion"] == "embarrassed"
    finally:
        bridge.shutdown()


def test_phase03_custom_pack_behaviour_metadata_forward_and_app_roundtrip(tmp_path: Path) -> None:
    """Custom v2 manifest behaviour metadata flows safely through ApplicationContext without crashing."""
    app_dir = tmp_path / "app_data"
    _install_custom_v2_pack(app_dir, "custom_lantern", "Lantern")
    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": "custom_lantern",
            "character_display_name": "Lantern",
            "personality_profile": "auto",
            "conversation_history_enabled": True,
        }
    )

    manifest = CharacterRegistry(app_data_dir=app_dir).load_manifest("custom_lantern")
    assert manifest is not None and manifest.behaviour_meta is not None
    routing = resolve_personality_routing("custom_lantern", manifest=manifest)
    assert "behaviourMetadata" in routing.character_identity

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None
        reply = ic.send_user_chat_message("Good morning! Working on Rust today.")
        assert reply.accepted
        assert reply.engine_source == "node_ts_engine"
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
