"""Phase 11 tests for persistent Node.js personality engine bridge, fallback safety, and latency."""

from __future__ import annotations

import shutil
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.config.data_reset import reset_all_application_data
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import InteractionController
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import (
    RELATIONSHIP_STATE_FILENAME,
    NodeBridgeConfig,
    NodePersonalityBridge,
    load_personality_profile,
)
from desktop_buddy.ui.positioning import ScreenBounds


def test_persistent_node_sidecar_protocol_profiles_mixer_and_clean_shutdown() -> None:
    """Verify single persistent Node process handles chat, switching, mixing, async futures, and clean exit."""
    bridge = NodePersonalityBridge()
    assert bridge.is_available is True

    try:
        ping = bridge.request("ping")
        assert ping["status"] == "ready"
        assert ping["activeProfile"] == "cutie_gadhi"
        rss_mb = ping["rssBytes"] / (1024 * 1024)
        assert rss_mb < 160.0

        profiles_res = bridge.request("list_profiles")
        profile_ids = sorted(p["id"] for p in profiles_res["profiles"])
        assert profile_ids == [
            "affectionate",
            "best_friend",
            "calm_companion",
            "chaotic_gremlin",
            "cutie_gadhi",
            "playful_teaser",
            "sleepy_companion",
            "tsundere",
        ]

        # Test async non-blocking Future request
        fut = bridge.submit_request(
            "process_message",
            {"userMessage": "Hey cutie gadhi!", "userName": "Rishi", "profileId": "cutie_gadhi"},
        )
        async_payload = fut.result(timeout=2.0)
        assert async_payload["ok"] is True
        assert async_payload["result"]["onlineProviderUsed"] is False

        # Test trait mixing across presets via persistent process
        mixed = bridge.request(
            "mix_traits",
            {
                "baseProfileId": "cutie_gadhi",
                "secondaryProfileId": "tsundere",
                "blendRatio": 0.4,
                "customId": "bridge_mix_check",
                "saveCustom": True,
            },
        )
        assert mixed["profileId"] == "bridge_mix_check"

        # Measure warm persistent roundtrip latency across 10 messages (never spawning per message)
        bridge.set_profile("cutie_gadhi")
        latencies_ms: list[float] = []
        for idx in range(10):
            t0 = time.perf_counter()
            reply = bridge.generate_reply(
                f"Checking warm offline roundtrip #{idx}",
                profile_id="cutie_gadhi",
                user_name="Rishi",
                buddy_display_name="cutie gadhi",
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            assert reply is not None
            assert len(reply.text) > 0

        assert bridge.is_running is True
        assert bridge.success_count == 10
        assert statistics.median(latencies_ms) < 50.0
    finally:
        bridge.shutdown()

    assert bridge.is_running is False


def test_bridge_failure_falls_back_gracefully_without_breaking_controller(tmp_path: Path) -> None:
    """When Node binary or entrypoint is missing/broken, InteractionController falls back to offline Python seamlessly."""
    broken_bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            node_executable="nonexistent_node_binary_xyz",
            entrypoint=tmp_path / "missing_stdio.js",
        )
    )
    assert broken_bridge.is_available is False

    _app = QApplication.instance() or QApplication([])
    manifest = CharacterRegistry().load_manifest("cutie_gadhi")
    assert manifest is not None
    anim_ctrl = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    assert anim_ctrl.start() is True
    cutie_profile = load_personality_profile("cutie_gadhi", manifest=manifest)

    controller = InteractionController(
        anim_ctrl,
        personality_profile=cutie_profile,
        node_bridge=broken_bridge,
        enable_proactive_timer=False,
        enable_lifecycle_timer=False,
    )
    try:
        reaction = controller.send_user_chat_message("Hello cutie gadhi!")
        assert reaction.accepted is True
        assert len(reaction.bubble_text) > 0
        assert broken_bridge.fallback_count >= 1
    finally:
        controller.shutdown()


def test_application_lifecycle_cleanly_shuts_down_persistent_node_sidecar(tmp_path: Path) -> None:
    """Desktop Buddy initialization and explicit exit leave zero running Node child processes."""
    from PySide6.QtCore import QRect

    SettingsManager(app_data_dir=tmp_path).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "character_id": "cutie_gadhi",
            "character_display_name": "cutie gadhi",
        }
    )
    screens = [
        ScreenBounds(
            name="PRIMARY",
            geometry=QRect(0, 0, 1280, 720),
            available_geometry=QRect(0, 0, 1280, 680),
            is_primary=True,
        )
    ]
    ctx = initialize_application(
        argv=["desktop-buddy"],
        app_data_dir=tmp_path,
        screens_provider=lambda: screens,
    )
    try:
        assert ctx.interaction_controller is not None
        bridge = ctx.interaction_controller.node_bridge
        assert bridge is not None
        assert bridge.is_available is True

        reaction = ctx.interaction_controller.send_user_chat_message("Hey cutie gadhi, coding a test!")
        assert reaction.accepted is True
        assert bridge.is_running is True
    finally:
        ctx.exit_application()
        ctx.main_window.close()
        shutdown_logging()

    assert ctx.interaction_controller.node_bridge is not None
    assert ctx.interaction_controller.node_bridge.is_running is False
    QApplication.processEvents()


def test_bridge_startup_disabled_and_missing_components(tmp_path: Path) -> None:
    """Verify startup_enabled=False, missing binary, and missing entrypoint all fall back cleanly."""
    _app = QApplication.instance() or QApplication([])
    manifest = CharacterRegistry().load_manifest("cutie_gadhi")
    assert manifest is not None
    profile = load_personality_profile("cutie_gadhi", manifest=manifest)

    disabled_bridge = NodePersonalityBridge(NodeBridgeConfig(startup_enabled=False))
    assert disabled_bridge.is_available is False
    assert disabled_bridge.generate_reply("Hello!", profile_id="cutie_gadhi") is None
    assert disabled_bridge.fallback_count == 1

    missing_entry_bridge = NodePersonalityBridge(
        NodeBridgeConfig(node_executable=shutil.which("node"), entrypoint=tmp_path / "does_not_exist.js")
    )
    assert missing_entry_bridge.is_available is False
    fut = missing_entry_bridge.submit_request("ping", {})
    assert fut.done() is True

    missing_node_bridge = NodePersonalityBridge(NodeBridgeConfig(node_executable="missing_node_exe_zzz"))
    assert missing_node_bridge.is_available is False
    anim_ctrl = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    assert anim_ctrl.start() is True
    controller = InteractionController(
        anim_ctrl,
        personality_profile=profile,
        node_bridge=missing_node_bridge,
        enable_proactive_timer=False,
        enable_lifecycle_timer=False,
    )
    try:
        reaction = controller.send_user_chat_message("Good morning cutie gadhi!")
        assert reaction.accepted is True
        assert len(reaction.bubble_text) > 0
        assert missing_node_bridge.fallback_count >= 1
    finally:
        controller.shutdown()


def test_bridge_invalid_json_timeout_and_crash_recovery(tmp_path: Path) -> None:
    """Invalid JSON, timeouts, and process crashes never hang UI and clean up pending state."""
    node_bin = shutil.which("node")
    assert node_bin is not None

    # 1. Mock sidecar writing garbage non-JSON and never responding to request ID -> hits bounded timeout.
    garbage_script = tmp_path / "garbage_sidecar.mjs"
    garbage_script.write_text(
        "import readline from 'node:readline';\n"
        "const rl = readline.createInterface({ input: process.stdin });\n"
        "rl.on('line', () => { process.stdout.write('NOT_JSON{{{broken\\n'); });\n",
        encoding="utf-8",
    )
    garbage_bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            node_executable=node_bin,
            entrypoint=garbage_script,
            request_timeout_seconds=0.15,
        )
    )
    try:
        t0 = time.perf_counter()
        reply = garbage_bridge.generate_reply("Hello?", profile_id="cutie_gadhi")
        elapsed = time.perf_counter() - t0
        assert reply is None
        assert elapsed < 1.0
        assert garbage_bridge.fallback_count == 1
        assert len(garbage_bridge._pending) == 0  # No leaked pending Futures after timeout
    finally:
        garbage_bridge.shutdown()

    # 2. Mock sidecar crashing immediately upon request -> fail fast without waiting for timeout.
    crash_script = tmp_path / "crash_sidecar.mjs"
    crash_script.write_text(
        "import readline from 'node:readline';\n"
        "const rl = readline.createInterface({ input: process.stdin });\n"
        "rl.on('line', () => { process.exit(1); });\n",
        encoding="utf-8",
    )
    crash_bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            node_executable=node_bin,
            entrypoint=crash_script,
            request_timeout_seconds=1.5,
        )
    )
    try:
        t0 = time.perf_counter()
        reply = crash_bridge.generate_reply("Hello?", profile_id="cutie_gadhi")
        elapsed = time.perf_counter() - t0
        assert reply is None
        assert elapsed < 0.75
        assert crash_bridge.fallback_count == 1
        assert crash_bridge.is_running is False
    finally:
        crash_bridge.shutdown()

    # 3. Real sidecar killed mid-session -> next request auto-recovers cleanly with fresh persistent process.
    bridge = NodePersonalityBridge()
    try:
        first = bridge.generate_reply("Hey cutie gadhi!", profile_id="cutie_gadhi")
        assert first is not None
        assert bridge._proc is not None
        first_pid = bridge._proc.pid

        bridge._proc.kill()
        bridge._proc.wait(timeout=2.0)
        assert bridge.is_running is False

        recovered = bridge.generate_reply("Back after restart!", profile_id="cutie_gadhi")
        assert recovered is not None
        assert len(recovered.text) > 0
        assert bridge.is_running is True
        assert bridge._proc is not None
        assert bridge._proc.pid != first_pid
    finally:
        bridge.shutdown()


def test_bridge_concurrency_and_sustained_bounded_memory() -> None:
    """Concurrent callers serialize cleanly on one Node process with bounded context/memory."""
    bridge = NodePersonalityBridge()
    try:
        start_ping = bridge.request("ping", {})
        initial_pid = bridge._proc.pid if bridge._proc else None
        assert start_ping["status"] == "ready"
        assert initial_pid is not None

        def _worker(idx: int) -> str:
            r = bridge.generate_reply(f"Concurrent turn #{idx}: coding notes!", profile_id="cutie_gadhi")
            assert r is not None
            return r.text

        with ThreadPoolExecutor(max_workers=4) as pool:
            outputs = list(pool.map(_worker, range(16)))
        assert len(outputs) == 16
        assert all(bool(text.strip()) for text in outputs)

        # Sustained 120-turn sequence verifying same PID and bounded process footprint
        for idx in range(120):
            r = bridge.generate_reply(f"Turn {idx} chatting casually with tea!", profile_id="cutie_gadhi")
            assert r is not None

        end_ping = bridge.request("ping", {})
        assert bridge._proc is not None
        assert bridge._proc.pid == initial_pid
        assert len(bridge._pending) == 0
        rss_mb = end_ping["rssBytes"] / (1024 * 1024)
        assert rss_mb < 150.0
    finally:
        bridge.shutdown()


def test_phase12_relationship_persistence_and_reset(tmp_path: Path) -> None:
    """Verify Phase 12 relationship familiarity persists safely across bridge restarts and resets cleanly."""
    rel_file = tmp_path / RELATIONSHIP_STATE_FILENAME
    cfg = NodeBridgeConfig(relationship_state_path=rel_file)

    bridge_a = NodePersonalityBridge(cfg)
    try:
        for idx in range(5):
            reply = bridge_a.generate_reply(
                f"Hey cutie gadhi, turn #{idx} coding python!",
                profile_id="cutie_gadhi",
                user_name="Rishi",
            )
            assert reply is not None
        state_a = bridge_a.request("get_state", {})
        rel_a = state_a["relationship"]
        assert rel_a["sharedInteractions"] == 5
        assert rel_a["familiarity"] > 0.15
    finally:
        bridge_a.shutdown()

    assert rel_file.is_file()

    # Reload into a second persistent Node sidecar and verify continuity
    bridge_b = NodePersonalityBridge(cfg)
    try:
        state_b = bridge_b.request("get_state", {})
        assert state_b["relationship"]["sharedInteractions"] == 5
        assert state_b["relationship"]["familiarity"] == rel_a["familiarity"]

        # Switching profile does NOT wipe cutie_gadhi relationship state
        assert bridge_b.set_profile("tsundere") is True
        bridge_b.generate_reply("Hmph, checking in!", profile_id="tsundere", user_name="Rishi")
        assert bridge_b.set_profile("cutie_gadhi") is True
        after_switch = bridge_b.request("get_state", {})
        assert after_switch["relationship"]["sharedInteractions"] == 5

        assert bridge_b.reset_relationship() is True
        after_reset = bridge_b.request("get_state", {})
        assert after_reset["relationship"]["sharedInteractions"] == 0
    finally:
        bridge_b.shutdown()

    # Full AppData reset removes relationship_state.json cleanly
    rel_file.write_text('{"schemaVersion": 1, "profiles": {}}\n', encoding="utf-8")
    res = reset_all_application_data(tmp_path, preserve_onboarding=True)
    assert RELATIONSHIP_STATE_FILENAME in res.cleared_items
    assert not rel_file.exists()


