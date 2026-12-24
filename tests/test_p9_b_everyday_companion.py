"""Phase 9-B Python integration tests: everyday life, contextual linking, and companion queries via Node bridge."""

from __future__ import annotations

import os
import re
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging
from tests.test_p8_2_multi_character_integration import (
    _install_custom_pack,
    _primary_screens,
    _seed_onboarding,
)

FOREIGN_ANATOMY_RE = re.compile(
    r"\b(octopus|tentacles?|crocheted|crochet|yarn|bead eyes|stitches|handmade hug|squid)\b",
    re.IGNORECASE,
)
INVENTED_DATE_RE = re.compile(
    r"\b(20\d{2}-\d{2}-\d{2}|(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2})\b",
    re.IGNORECASE,
)
FALSE_HUMAN_RE = re.compile(
    r"\b(i (?:just )?(?:drank|ate|tasted|walked to the store|took a walk outside)|i am a real human|my heartbeat)\b",
    re.IGNORECASE,
)


def test_p9_b_everyday_and_companion_queries_via_real_app(tmp_path: Path) -> None:
    """Verify multi-turn exam/hobby linking and companion questions across character/personality pairs."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    _seed_onboarding(tmp_path, "default_buddy", "Mochi")
    _install_custom_pack(
        tmp_path,
        "custom_fox",
        "Vesper",
        manifest_extra={"description": "Amber paper-craft fox companion."},
    )

    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=_primary_screens,
    )
    ic = ctx.interaction_controller
    assert ic is not None
    assert ic.node_bridge is not None and ic.node_bridge.is_available

    pairs = [
        ("default_buddy", "cutie_gadhi", False),
        ("byte", "tsundere", False),
        ("bubbles", "chaotic_gremlin", False),
        ("boo", "calm_companion", False),
        ("cutie_gadhi", "cutie_gadhi", True),
        ("cutie_gadhi", "tsundere", True),
        ("custom_fox", "affectionate", False),
    ]

    try:
        for char_id, profile_id, allow_octopus in pairs:
            assert ctx.switch_character(char_id, persist=True)
            ctx.set_personality_profile(profile_id, persist=True)

            for q in ("Did you miss me today?", "Do you like tea or coffee?", "Are you proud of me?"):
                r = ic.send_user_chat_message(q)
                assert r.accepted
                assert r.engine_source == "node_ts_engine"
                assert "don't want to guess without more context" not in r.bubble_text.lower()
                assert not FALSE_HUMAN_RE.search(r.bubble_text)
                if not allow_octopus:
                    assert not FOREIGN_ANATOMY_RE.search(r.bubble_text), (
                        f"Leak for {char_id}+{profile_id}: {r.bubble_text}"
                    )

        # Multi-turn everyday exam, hobby & walk continuity through Python controller -> Node TS bridge
        assert ctx.switch_character("default_buddy", persist=True)
        ctx.set_personality_profile("calm_companion", persist=True)

        r_exam = ic.send_user_chat_message("I have an exam on Friday and I am nervous.")
        assert r_exam.engine_source == "node_ts_engine"
        assert "exam on friday" in r_exam.bubble_text.lower()
        assert not INVENTED_DATE_RE.search(r_exam.bubble_text)

        r_when = ic.send_user_chat_message("When is it?")
        assert r_when.engine_source == "node_ts_engine"
        assert "exam on friday" in r_when.bubble_text.lower()
        assert not INVENTED_DATE_RE.search(r_when.bubble_text)

        r_hobby = ic.send_user_chat_message("I love listening to jazz while cooking.")
        assert r_hobby.engine_source == "node_ts_engine"
        r_hobby_recall = ic.send_user_chat_message("Wait what is my hobby?")
        assert r_hobby_recall.engine_source == "node_ts_engine"
        assert "jazz while cooking" in r_hobby_recall.bubble_text.lower()

        r_walk = ic.send_user_chat_message("I just got back from a long walk outside.")
        assert r_walk.engine_source == "node_ts_engine"
        assert r_walk.bubble_text.strip()
        assert not FOREIGN_ANATOMY_RE.search(r_walk.bubble_text)
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()
        QApplication.processEvents()
