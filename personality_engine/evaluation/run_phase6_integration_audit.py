"""P6 Category H & Bridge Performance Audit for Desktop Buddy Python-to-TypeScript integration."""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.interaction import InteractionController
from desktop_buddy.personality import (
    NodeBridgeConfig,
    NodePersonalityBridge,
    load_personality_profile,
)


def _count_repo_node_processes(entrypoint_name: str = "stdioServer.js") -> int:
    if os.name != "nt":
        return 0
    cmd = (
        "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{entrypoint_name}*' }} | Measure-Object | "
        "Select-Object -ExpandProperty Count"
    )
    proc = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, check=False)
    try:
        return int(proc.stdout.strip() or "0")
    except ValueError:
        return -1


def _find_raw_text_in_json(data: object, forbidden_phrases: list[str]) -> list[str]:
    serialized = json.dumps(data).lower()
    return [phrase for phrase in forbidden_phrases if phrase.lower() in serialized]


def _make_controller(character_id: str, bridge: NodePersonalityBridge | None) -> InteractionController:
    registry = CharacterRegistry()
    manifest = registry.load_manifest(character_id)
    assert manifest is not None, f"Missing manifest for {character_id}"
    anim_ctrl = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    assert anim_ctrl.start() is True
    return InteractionController(
        anim_ctrl,
        personality_profile=load_personality_profile(character_id, manifest=manifest),
        node_bridge=bridge,
        enable_proactive_timer=False,
        enable_lifecycle_timer=False,
    )


def main() -> int:
    app = QApplication.instance() or QApplication([])
    repo_root = Path(__file__).resolve().parents[2]
    report_path = repo_root / "personality_engine" / "evaluation" / "phase6_integration_report.json"

    checks: list[dict[str, object]] = []
    results: dict[str, object] = {}

    with tempfile.TemporaryDirectory() as tmpdir:
        rel_path = Path(tmpdir) / "relationship_state.json"
        bridge = NodePersonalityBridge(
            NodeBridgeConfig(
                request_timeout_seconds=1.5,
                startup_enabled=True,
                relationship_state_path=rel_path,
            )
        )

        # 1. Cutie Gadhi uses TypeScript engine, while Mochi/Byte/Bubbles/Boo stay on Python offline engine
        ctrl_cg = _make_controller("cutie_gadhi", bridge)
        checks.append({
            "name": "cutie_gadhi_uses_node_ts_engine",
            "ok": ctrl_cg.last_conversation_engine_source == "node_ts_engine",
            "actual": ctrl_cg.last_conversation_engine_source,
        })

        other_ctrls: list[InteractionController] = []
        for cid in ["default_buddy", "byte", "bubbles", "boo"]:
            ctrl_other = _make_controller(cid, bridge)
            src = ctrl_other.last_conversation_engine_source
            reply = ctrl_other.send_user_chat_message("Hello!")
            other_ctrls.append(ctrl_other)
            checks.append({
                "name": f"{cid}_retains_python_offline_engine",
                "ok": src == "python_offline_engine" and reply.accepted and bool(reply.bubble_text.strip()),
                "actual": src,
            })

        # 2. Measure 30-turn Python->Node bridge overhead & single-subprocess invariant
        latencies_ms: list[float] = []
        test_prompts = [
            "Hey good morning!",
            "I am working on SecretOmegaProject with my phone 555-123-4567.",
            "What project am I working on?",
            "Honestly feeling pretty tired tonight.",
            "Yes!! Fixed the annoying bug!",
        ]
        for i in range(30):
            t0 = time.perf_counter()
            reaction = ctrl_cg.send_user_chat_message(test_prompts[i % len(test_prompts)])
            dt_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(round(dt_ms, 3))
            assert reaction.accepted and reaction.bubble_text.strip(), f"Empty/rejected reply at turn {i}"

        proc_count = _count_repo_node_processes()
        checks.append({
            "name": "single_persistent_node_subprocess",
            "ok": proc_count == 1,
            "actual_node_processes": proc_count,
        })

        warm_lats = latencies_ms[1:]
        sorted_warm = sorted(warm_lats)
        bridge_perf = {
            "coldFirstTurnMs": latencies_ms[0],
            "warmMedianMs": round(statistics.median(warm_lats), 3),
            "warmP95Ms": sorted_warm[int(len(sorted_warm) * 0.95)],
            "warmMaxMs": max(warm_lats),
            "fallbackCountAfter30Turns": bridge.fallback_count,
            "successCount": bridge.success_count,
        }
        results["bridgePerformance30Turns"] = bridge_perf
        checks.append({
            "name": "bridge_zero_fallbacks_30_turns",
            "ok": bridge.fallback_count == 0 and bridge.success_count == 30,
            "actual": bridge_perf,
        })

        # 3. Inspect persisted relationship_state.json for zero raw messages/PII
        rel_exists = rel_path.is_file()
        rel_data = json.loads(rel_path.read_text(encoding="utf-8")) if rel_exists else {}
        leaked = _find_raw_text_in_json(
            rel_data,
            ["SecretOmegaProject", "555-123-4567", "hey good morning", "annoying bug", "feeling pretty tired"],
        )
        checks.append({
            "name": "relationship_storage_contains_zero_raw_messages_or_pii",
            "ok": rel_exists and len(leaked) == 0,
            "rel_exists": rel_exists,
            "leaked_phrases": leaked,
        })

        # 4. Crash & recovery: kill live node process mid-session -> verify fallback then clean respawn
        live_proc = bridge._proc  # noqa: SLF001
        if live_proc is not None:
            live_proc.kill()
            live_proc.wait(timeout=3.0)
        resp_after_crash = ctrl_cg.send_user_chat_message("Hello after crash test")
        resp_recover = ctrl_cg.send_user_chat_message("Feeling good now!")
        checks.append({
            "name": "bridge_recovers_after_subprocess_crash",
            "ok": (
                resp_after_crash.accepted
                and bool(resp_after_crash.bubble_text.strip())
                and resp_recover.accepted
                and bool(resp_recover.bubble_text.strip())
                and bridge.is_running
            ),
            "reply_source": ctrl_cg.last_conversation_engine_source,
            "fallback_count_after_crash": bridge.fallback_count,
            "is_running_after_recovery": bridge.is_running,
        })

        # 5. Disabled/unavailable Node falls back gracefully to Python offline engine
        unavailable_bridge = NodePersonalityBridge(
            NodeBridgeConfig(node_executable="nonexistent_node_binary_xyz", startup_enabled=True)
        )
        ctrl_fallback = _make_controller("cutie_gadhi", unavailable_bridge)
        fb_reply = ctrl_fallback.send_user_chat_message("Hey friend!")
        checks.append({
            "name": "python_fallback_when_node_unavailable",
            "ok": (
                ctrl_fallback.last_conversation_engine_source == "python_offline_fallback"
                and fb_reply.accepted
                and bool(fb_reply.bubble_text.strip())
            ),
            "source": ctrl_fallback.last_conversation_engine_source,
            "text": fb_reply.bubble_text,
        })

        # 6. Timeout handling with bounded future cleanup (no UI hang / leaked pending futures)
        hang_script = Path(tmpdir) / "hang_sidecar.mjs"
        hang_script.write_text(
            "import readline from 'node:readline';\n"
            "const rl = readline.createInterface({ input: process.stdin });\n"
            "rl.on('line', () => {});\n",
            encoding="utf-8",
        )
        import shutil
        timeout_bridge = NodePersonalityBridge(
            NodeBridgeConfig(
                node_executable=shutil.which("node"),
                entrypoint=hang_script,
                request_timeout_seconds=0.12,
            )
        )
        t_to = time.perf_counter()
        to_reply = timeout_bridge.generate_reply("Hello?", profile_id="cutie_gadhi")
        to_elapsed_ms = round((time.perf_counter() - t_to) * 1000.0, 2)
        pending_remaining = len(timeout_bridge._pending)  # noqa: SLF001
        timeout_bridge.shutdown()
        checks.append({
            "name": "timeout_recovery_bounded_and_clean",
            "ok": to_reply is None and to_elapsed_ms < 800.0 and pending_remaining == 0,
            "to_elapsed_ms": to_elapsed_ms,
            "pending_remaining": pending_remaining,
        })

        # 7. Clean shutdown leaves zero lingering processes
        ctrl_cg.shutdown()
        ctrl_fallback.shutdown()
        unavailable_bridge.shutdown()
        time.sleep(0.15)
        after_shutdown_count = _count_repo_node_processes()
        checks.append({
            "name": "clean_shutdown_zero_orphaned_node_processes",
            "ok": after_shutdown_count == 0 and not bridge.is_running,
            "remaining_processes": after_shutdown_count,
            "is_running": bridge.is_running,
        })

    app.processEvents()
    passed = sum(1 for c in checks if c["ok"])
    payload = {
        "passedChecks": passed,
        "totalChecks": len(checks),
        "checks": checks,
        "results": results,
    }
    report_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
