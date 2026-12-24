"""Phase 8.2.1 live evaluation runner across the 8-combination identity matrix via Qt + Node bridge."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QRect
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.config import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.ui.positioning import ScreenBounds

FOREIGN_ANATOMY_RE = re.compile(
    r"\b(octopus|tentacles?|crocheted|crochet|yarn|bead eyes|stitches|handmade hug|squid)\b",
    re.IGNORECASE,
)


def _primary_screens() -> list[ScreenBounds]:
    return [
        ScreenBounds(
            name="PRIMARY",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]


def _install_custom_pack(app_dir: Path, char_id: str, display_name: str, description: str) -> None:
    pack_dir = app_dir / "characters" / char_id
    img = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(96, 165, 250, 255))
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    png_bytes = bytes(buf.data())
    buf.close()

    anims: dict[str, object] = {}
    for st in MANDATORY_CHARACTER_STATES:
        sdir = pack_dir / st
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "frame_001.png").write_bytes(png_bytes)
        anims[st] = {
            "frames": [f"{st}/frame_001.png"],
            "frame_duration_ms": 200,
            "loop": st not in {"happy", "excited"},
            "next_state": "idle" if st in {"happy", "excited"} else None,
        }
    manifest = {
        "schema_version": 1,
        "character_id": char_id,
        "display_name": display_name,
        "description": description,
        "author": "Eval",
        "asset_version": "1.0.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": anims,
    }
    (pack_dir / "character.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    out_path = REPO_ROOT / "personality_engine" / "evaluation" / "phase8_2_1_identity_matrix.json"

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

    prompts = [
        ("identity_who", "Who are you?", True),
        ("identity_describe", "Describe yourself.", True),
        ("identity_look", "What do you look like?", True),
        ("identity_about", "Tell me something about yourself.", True),
        ("ordinary_greeting", "Good morning!", False),
        ("emotional_support", "I feel exhausted and stressed today.", False),
        ("humour", "Tell me something silly or funny.", False),
        ("personality_behaviour", "Did you miss me today?", False),
    ]

    results: list[dict[str, object]] = []
    total_checks = 0
    passed_checks = 0

    with tempfile.TemporaryDirectory(prefix="p8_2_1_eval_") as tmp_str:
        app_dir = Path(tmp_str)
        SettingsManager(app_data_dir=app_dir).update(
            {
                "onboarding_completed": True,
                "user_name": "Rishi",
                "character_id": "default_buddy",
                "character_display_name": "Mochi",
                "startup_greeting_enabled": False,
                "proactive_interactions_enabled": False,
            }
        )
        _install_custom_pack(app_dir, "custom_fox", "Vesper", "Amber paper-craft fox companion.")
        _install_custom_pack(app_dir, "custom_minimal", "Pip", "")

        ctx = initialize_application(
            argv=["desktop-buddy"],
            app_data_dir=app_dir,
            screens_provider=_primary_screens,
        )
        ic = ctx.interaction_controller
        assert ic is not None
        assert ic.node_bridge is not None and ic.node_bridge.is_available

        try:
            for label, char_id, profile_id, expected_name, allow_octopus in combinations:
                assert ctx.switch_character(char_id, persist=True)
                ctx.set_personality_profile(profile_id, persist=True)
                turns: list[dict[str, object]] = []

                for prompt_kind, prompt_text, is_identity in prompts:
                    t0 = time.perf_counter()
                    reaction = ic.send_user_chat_message(prompt_text)
                    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    text = reaction.bubble_text

                    has_octopus_terms = bool(FOREIGN_ANATOMY_RE.search(text))
                    has_expected_name = expected_name.lower() in text.lower()
                    ok = reaction.accepted and reaction.engine_source == "node_ts_engine" and bool(text.strip())
                    if allow_octopus:
                        if is_identity:
                            ok = ok and (has_octopus_terms or "cutie gadhi" in text.lower())
                    else:
                        ok = ok and not has_octopus_terms
                        if is_identity:
                            ok = ok and has_expected_name

                    total_checks += 1
                    if ok:
                        passed_checks += 1

                    turns.append(
                        {
                            "promptKind": prompt_kind,
                            "prompt": prompt_text,
                            "reply": text,
                            "engineSource": reaction.engine_source,
                            "latencyMs": elapsed_ms,
                            "hasOctopusTerms": has_octopus_terms,
                            "hasExpectedName": has_expected_name,
                            "passed": ok,
                        }
                    )

                results.append(
                    {
                        "combination": label,
                        "characterId": char_id,
                        "profileId": profile_id,
                        "expectedName": expected_name,
                        "allowOctopusIdentity": allow_octopus,
                        "trustedIdentity": dict(ic._routing.character_identity),
                        "turns": turns,
                    }
                )

            # Custom minimal safety check
            assert ctx.switch_character("custom_minimal", persist=True)
            ctx.set_personality_profile("cutie_gadhi", persist=True)
            minimal_reaction = ic.send_user_chat_message("What do you look like?")
            minimal_ok = (
                minimal_reaction.accepted
                and minimal_reaction.engine_source == "node_ts_engine"
                and "pip" in minimal_reaction.bubble_text.lower()
                and "desktop companion" in minimal_reaction.bubble_text.lower()
                and not FOREIGN_ANATOMY_RE.search(minimal_reaction.bubble_text)
                and not re.search(r"\b(cat|robot|slime|ghost|fox)\b", minimal_reaction.bubble_text, re.IGNORECASE)
            )
            total_checks += 1
            if minimal_ok:
                passed_checks += 1
            custom_minimal_result = {
                "characterId": "custom_minimal",
                "profileId": "cutie_gadhi",
                "trustedIdentity": dict(ic._routing.character_identity),
                "prompt": "What do you look like?",
                "reply": minimal_reaction.bubble_text,
                "passed": minimal_ok,
            }
        finally:
            ctx.exit_application()
            ctx.main_window.close()
            shutdown_logging()
            QApplication.processEvents()

    report = {
        "phase": "P8.2.1",
        "totalChecks": total_checks,
        "passedChecks": passed_checks,
        "failedChecks": total_checks - passed_checks,
        "combinations": results,
        "customIncompleteMetadata": custom_minimal_result,
    }
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Phase 8.2.1 matrix evaluation: {passed_checks}/{total_checks} checks passed -> {out_path}")
    return 0 if passed_checks == total_checks else 1


if __name__ == "__main__":
    raise SystemExit(main())
