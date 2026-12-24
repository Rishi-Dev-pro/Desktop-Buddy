"""Cycle 1 Audit, Hardening & Root-Cause Regression Tests."""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.config.settings import SettingsManager
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction import InteractionController
from desktop_buddy.interaction.companion_memory import CompanionMemoryStore
from desktop_buddy.interaction.history import ConversationHistoryStore
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality import NodeBridgeConfig, NodePersonalityBridge, load_personality_profile
from desktop_buddy.utilities.models import UtilitySettings
from desktop_buddy.utilities.timer import CountdownTimer
from desktop_buddy.utils.atomic_io import atomic_write_bytes, atomic_write_text
from desktop_buddy.windows.notifications import DesktopNotificationManager, NotificationPayload, SoundPlaybackBackend


def test_node_bridge_drains_heavy_stderr_without_deadlock_and_closes_streams(tmp_path: Path) -> None:
    """Heavy stderr output (>128 KiB) must not block stdio IPC and shutdown closes pipe handles cleanly."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js executable unavailable in test environment.")

    noisy_server = tmp_path / "noisy_stdio.mjs"
    noisy_server.write_text(
        """
import readline from "node:readline";
process.stderr.write("E".repeat(140000) + "\\n");
const rl = readline.createInterface({ input: process.stdin });
rl.on("line", (line) => {
  const req = JSON.parse(line);
  if (req.method === "ping") {
    process.stdout.write(JSON.stringify({ id: req.id, ok: true, result: { status: "ready" } }) + "\\n");
  } else if (req.method === "shutdown") {
    process.stdout.write(JSON.stringify({ id: req.id, ok: true, result: { shuttingDown: true } }) + "\\n");
    rl.close();
  }
});
""".strip(),
        encoding="utf-8",
    )

    bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            node_executable=node_bin,
            entrypoint=noisy_server,
            request_timeout_seconds=2.0,
        )
    )
    try:
        res = bridge.request("ping", {})
        assert res["status"] == "ready"
        proc = bridge._proc
        assert proc is not None
    finally:
        bridge.shutdown()

    assert bridge.is_running is False
    assert proc.stdin is None or proc.stdin.closed
    assert proc.stdout is None or proc.stdout.closed
    assert proc.stderr is None or proc.stderr.closed


def test_direct_buddy_close_stops_animation_and_onboarding_propagates_topmost_to_chat(tmp_path: Path) -> None:
    """Closing BuddyWindow directly halts animations cleanly; onboarding syncs chat always_on_top."""
    app_dir = tmp_path / "app"
    SettingsManager(app_data_dir=app_dir).update({"onboarding_completed": False})
    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir)
    try:
        updated = dict(ctx.settings)
        updated["onboarding_completed"] = True
        updated["always_on_top"] = False
        updated["close_to_tray_on_close"] = False
        ctx.complete_onboarding_transition(updated)

        assert ctx.chat_window is not None
        assert bool(ctx.chat_window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) is False
        assert ctx.animation_controller.player.timer_active is True

        # Direct window close without tray minimize must stop AnimationPlayer timer cleanly
        ctx.buddy_window.close()
        assert ctx.animation_controller.player.timer_active is False

        # Missing memory forget surfaces clear error state instead of silent no-op
        assert ctx.settings_window is not None
        ctx.settings_window._on_delete_companion_memory_item("missing_item_id")
        assert ctx.settings_window.status_pill.objectName() == "statusWarningPill"
    finally:
        ctx.exit_application()
        shutdown_logging()


def test_controller_without_bridge_manages_companion_memory_and_atomic_io_preserves_target(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controller falls back to disk CompanionMemoryStore without Node; failed atomic writes leave prior file intact."""
    app_dir = tmp_path / "data"
    hist = ConversationHistoryStore(app_data_dir=app_dir)
    store = CompanionMemoryStore(app_data_dir=app_dir)
    atomic_write_text(
        store.memory_path,
        """
{
  "schemaVersion": 2,
  "updatedAt": "2026-12-20T10:00:00Z",
  "characters": {
    "default_buddy": {
      "updatedAt": "2026-12-20T10:00:00Z",
      "facts": [
        {
          "id": "f_1",
          "category": "project",
          "key": "project:active",
          "subject": "Project",
          "value": "Desktop Buddy",
          "canonicalValue": "desktop buddy",
          "entityKind": "project",
          "epistemicStatus": "confirmed_fact",
          "confidence": 0.9,
          "provenance": "user_statement",
          "createdAt": "2026-12-20T10:00:00Z",
          "updatedAt": "2026-12-20T10:00:00Z",
          "lastReferencedAt": "2026-12-20T10:00:00Z",
          "active": true
        }
      ],
      "preferences": [],
      "correctionHistory": []
    }
  }
}
""".strip(),
    )

    manifest = CharacterRegistry().load_manifest("default_buddy")
    assert manifest is not None
    anim = AnimationController(manifest, asset_loader=CharacterAssetLoader())
    anim.start()
    profile = load_personality_profile("default_buddy", manifest=manifest)
    ic = InteractionController(anim, personality_profile=profile, history_store=hist, node_bridge=None)
    try:
        assert len(ic.list_companion_memory_items()) == 1
        assert ic.delete_companion_memory_item("f_1") is True
        assert ic.list_companion_memory_items() == []
        assert ic.clear_companion_memory() is True
    finally:
        ic.shutdown()
        anim.shutdown()

    target = tmp_path / "protected.json"
    atomic_write_bytes(target, b'{"safe": true}\n')

    def _fail_replace(_src: Path | str, _dst: Path | str) -> None:
        raise OSError("Simulated lock during os.replace")

    monkeypatch.setattr(os, "replace", _fail_replace)
    with pytest.raises(OSError):
        atomic_write_bytes(target, b'{"corrupted": true}\n')

    assert target.read_bytes() == b'{"safe": true}\n'
    leftover_tmps = list(tmp_path.glob("*.tmp"))
    assert leftover_tmps == []


def test_corrupt_relationship_recovery_keeps_companion_memory_and_bridge_healthy(tmp_path: Path) -> None:
    """Corrupt relationship_state.json recovers cleanly to stranger_new without disturbing companion memory."""
    rel_path = tmp_path / "relationship_state.json"
    mem_path = tmp_path / "companion_memory.json"
    rel_path.write_text("{broken json!!!", encoding="utf-8")

    bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            relationship_state_path=rel_path,
            companion_memory_path=mem_path,
        )
    )
    if not bridge.is_available:
        pytest.skip("Node.js sidecar unavailable.")
    try:
        reply = bridge.generate_reply(
            "I am building Atlas Engine right now.",
            profile_id="cutie_gadhi",
            user_name="Sam",
            buddy_display_name="cutie gadhi",
        )
        assert reply is not None
        assert reply.relationship_tier == "stranger_new"
        items = bridge.get_memory_items()
        assert any("Atlas Engine" in item.value for item in items)
    finally:
        bridge.shutdown()


class _FakeSoundBackend(SoundPlaybackBackend):
    def __init__(self) -> None:
        self.calls = 0

    def play_chime_async(self, wav_bytes: bytes) -> bool:
        self.calls += 1
        return True


def test_notification_quiet_hours_dedup_and_countdown_sleep_jump_single_completion() -> None:
    """Quiet hours midnight wraparound, dedup suppression, and sleep-jump single completion all hold."""
    mono_now = [100.0]
    local_now = [datetime(2026, 12, 20, 23, 30, 0)]
    sound = _FakeSoundBackend()
    mgr = DesktopNotificationManager(
        sound_player=None,
        now_provider=lambda: local_now[0],
        monotonic_provider=lambda: mono_now[0],
        dedup_window_seconds=2.5,
    )
    mgr._sound_player._backend = sound  # type: ignore[attr-defined]
    mgr.update_policy(
        utility_settings=UtilitySettings(
            quiet_hours_enabled=True,
            quiet_hours_start="22:00",
            quiet_hours_end="07:00",
            sound_enabled=True,
        ),
        windows_notifications_enabled=False,
        busy_mode_active=False,
    )
    payload = NotificationPayload(event_key="utility_timer_done", title="Done", message="Tea ready")
    assert mgr.notify(payload) == (False, False, "quiet_hours")

    # Outside quiet hours: first plays chime, rapid duplicate suppressed within 2.5s
    local_now[0] = datetime(2026, 12, 21, 10, 0, 0)
    assert mgr.notify(payload) == (False, True, "")
    assert mgr.notify(payload) == (False, False, "duplicate_suppressed")
    assert sound.calls == 1

    # CountdownTimer sleep/wake wall-clock jump + repeat check() emits completed strictly once
    wall_now = [1000.0]
    timer = CountdownTimer(monotonic_fn=lambda: mono_now[0], wall_time_fn=lambda: wall_now[0])
    completions: list[str] = []
    timer.completed.connect(completions.append)
    timer.start(60.0, label="Stretch")
    assert timer.pause() is True
    assert timer.resume() is True
    wall_now[0] += 120.0  # Simulate laptop sleep across deadline
    timer.check()
    timer.check()
    assert completions == ["Stretch"]
    timer.shutdown()
