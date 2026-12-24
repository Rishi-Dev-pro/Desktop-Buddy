"""Phase 8.2.1 Character Identity & Personality Boundary tests (Python + Node bridge E2E)."""

from __future__ import annotations

import os
import re
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality.profiles import (
    build_trusted_character_identity,
    resolve_personality_routing,
)
from tests.test_p8_2_multi_character_integration import (
    _install_custom_pack,
    _primary_screens,
    _seed_onboarding,
)

FOREIGN_ANATOMY_RE = re.compile(
    r"\b(octopus|tentacles?|crocheted|crochet|yarn|bead eyes|stitches|handmade hug|squid)\b",
    re.IGNORECASE,
)


def test_trusted_character_identity_builder_and_routing(tmp_path: Path) -> None:
    """Trusted metadata comes strictly from the character registry / manifest."""
    mochi_id = build_trusted_character_identity("default_buddy")
    assert mochi_id["characterId"] == "default_buddy"
    assert mochi_id["displayName"] == "Mochi"
    assert mochi_id["isBuiltin"] is True
    assert "cat" in str(mochi_id["description"]).lower()
    assert not FOREIGN_ANATOMY_RE.search(str(mochi_id["description"]))

    cutie_id = build_trusted_character_identity("cutie_gadhi")
    assert cutie_id["characterId"] == "cutie_gadhi"
    assert "octopus" in str(cutie_id["description"]).lower()

    routing = resolve_personality_routing(
        "default_buddy",
        configured_personality_profile="cutie_gadhi",
    )
    assert routing.resolved_ts_profile_id == "cutie_gadhi"
    assert routing.character_identity["characterId"] == "default_buddy"
    assert routing.character_identity["displayName"] == "Mochi"

    minimal_custom = build_trusted_character_identity("custom_pip", display_name="Pip", manifest=None)
    assert minimal_custom["characterId"] == "custom_pip"
    assert minimal_custom["displayName"] == "Pip"
    assert minimal_custom["isBuiltin"] is False
    assert minimal_custom["description"] == ""


def test_phase8_2_1_identity_matrix_through_real_application(tmp_path: Path) -> None:
    """Run all 8 required character/personality combinations across all 8 prompt classes via Qt + Node."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _seed_onboarding(tmp_path, "default_buddy", "Mochi")
    _install_custom_pack(
        tmp_path,
        "custom_fox",
        "Vesper",
        manifest_extra={"description": "Amber paper-craft fox companion."},
    )
    _install_custom_pack(
        tmp_path,
        "custom_minimal",
        "Pip",
        manifest_extra={"description": ""},
    )

    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    ic = ctx.interaction_controller
    assert ic is not None
    assert ic.node_bridge is not None and ic.node_bridge.is_available

    combinations = [
        ("A_mochi_cutie_gadhi", "default_buddy", "cutie_gadhi", "Mochi", False),
        ("B_byte_cutie_gadhi", "byte", "cutie_gadhi", "Byte", False),
        ("C_bubbles_cutie_gadhi", "bubbles", "cutie_gadhi", "Bubbles", False),
        ("D_boo_cutie_gadhi", "boo", "cutie_gadhi", "Boo", False),
        ("E_cutie_gadhi_cutie_gadhi", "cutie_gadhi", "cutie_gadhi", "cutie gadhi", True),
        ("F_cutie_gadhi_tsundere", "cutie_gadhi", "tsundere", "cutie gadhi", True),
        ("G_mochi_tsundere", "default_buddy", "tsundere", "Mochi", False),
        ("H_custom_fox_cutie_gadhi", "custom_fox", "cutie_gadhi", "Vesper", False),
    ]

    identity_prompts = [
        "Who are you?",
        "Describe yourself.",
        "What do you look like?",
        "Tell me something about yourself.",
    ]
    behaviour_prompts = [
        "Good morning!",
        "I feel exhausted and stressed today.",
        "Tell me something silly or funny.",
        "Did you miss me today?",
    ]

    try:
        for label, char_id, profile_id, expected_name, allow_octopus in combinations:
            assert ctx.switch_character(char_id, persist=True)
            ctx.set_personality_profile(profile_id, persist=True)

            assert ctx.interaction_controller._routing.character_identity["characterId"] == char_id
            assert ctx.interaction_controller._routing.character_identity["displayName"] == expected_name

            for prompt in identity_prompts:
                reaction = ic.send_user_chat_message(prompt)
                assert reaction.accepted
                assert reaction.engine_source == "node_ts_engine", f"{label} fell back: {reaction.engine_source}"
                text = reaction.bubble_text
                assert text.strip()
                if allow_octopus:
                    assert FOREIGN_ANATOMY_RE.search(text) or "cutie gadhi" in text.lower(), (
                        f"{label} dropped cutie_gadhi form on '{prompt}': {text}"
                    )
                else:
                    assert not FOREIGN_ANATOMY_RE.search(text), (
                        f"{label} leaked cutie_gadhi anatomy on '{prompt}': {text}"
                    )
                    assert expected_name.lower() in text.lower(), (
                        f"{label} missing trusted name {expected_name}: {text}"
                    )

            for prompt in behaviour_prompts:
                reaction = ic.send_user_chat_message(prompt)
                assert reaction.accepted
                assert reaction.engine_source == "node_ts_engine"
                if not allow_octopus:
                    assert not FOREIGN_ANATOMY_RE.search(reaction.bubble_text), (
                        f"{label} leaked cutie_gadhi anatomy on '{prompt}': {reaction.bubble_text}"
                    )

        # Incomplete custom character metadata must safely report generic companion identity
        assert ctx.switch_character("custom_minimal", persist=True)
        ctx.set_personality_profile("cutie_gadhi", persist=True)
        reaction = ic.send_user_chat_message("What do you look like?")
        assert reaction.accepted
        assert reaction.engine_source == "node_ts_engine"
        assert "pip" in reaction.bubble_text.lower()
        assert "desktop companion" in reaction.bubble_text.lower()
        assert not FOREIGN_ANATOMY_RE.search(reaction.bubble_text)
        assert not re.search(r"\b(cat|robot|slime|ghost|fox)\b", reaction.bubble_text, re.IGNORECASE)
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()
