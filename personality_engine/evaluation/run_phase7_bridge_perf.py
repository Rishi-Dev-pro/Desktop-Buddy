"""P7 Python-to-Node persistent sidecar bridge 50-turn stress & stability benchmark."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.interaction import InteractionController
from desktop_buddy.personality import NodeBridgeConfig, NodePersonalityBridge, load_personality_profile


def main() -> int:
    _app = QApplication.instance() or QApplication([])
    repo_root = Path(__file__).resolve().parents[2]
    perf_path = repo_root / "personality_engine" / "evaluation" / "phase7_performance_report.json"

    manifest = CharacterRegistry().load_manifest("cutie_gadhi")
    assert manifest is not None
    anim_ctrl = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    assert anim_ctrl.start() is True

    bridge = NodePersonalityBridge(NodeBridgeConfig(request_timeout_seconds=1.5, startup_enabled=True))
    ctrl = InteractionController(
        anim_ctrl,
        personality_profile=load_personality_profile("cutie_gadhi", manifest=manifest),
        node_bridge=bridge,
        enable_proactive_timer=False,
        enable_lifecycle_timer=False,
    )

    prompts = [
        "hey u around",
        "working on Orion CLI",
        "idk feeling kinda tired tbh",
        "What project am I working on?",
        "haha nvm fixed the typo",
        "just drinking cold tea",
    ]
    lats: list[float] = []
    try:
        for i in range(50):
            t0 = time.perf_counter()
            r = ctrl.send_user_chat_message(prompts[i % len(prompts)])
            lats.append(round((time.perf_counter() - t0) * 1000.0, 3))
            assert r.accepted and r.bubble_text.strip()
        ping = bridge.request("ping")
        bridge_stats = {
            "turns50": 50,
            "coldFirstTurnMs": lats[0],
            "warmMedianMs": round(statistics.median(lats[1:]), 3),
            "warmP95Ms": sorted(lats[1:])[int(len(lats[1:]) * 0.95)],
            "warmMaxMs": max(lats[1:]),
            "fallbacks": bridge.fallback_count,
            "successes": bridge.success_count,
            "sidecarRssMB": round(ping["rssBytes"] / (1024 * 1024), 2),
        }
    finally:
        ctrl.shutdown()

    if perf_path.is_file():
        data = json.loads(perf_path.read_text(encoding="utf-8"))
    else:
        data = {}
    data["pythonBridge50Turns"] = bridge_stats
    perf_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(json.dumps(bridge_stats, indent=2))
    return 0 if bridge_stats["fallbacks"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
