"""End-to-end P9 Python + Qt + Node integration tests for adaptive personality & durable memory."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication, QPushButton

from desktop_buddy.config import (
    BackupError,
    SettingsManager,
    inspect_app_data_overview,
    inspect_backup_archive,
)
from desktop_buddy.core.application import initialize_application
from desktop_buddy.interaction.companion_memory import (
    COMPANION_MEMORY_FILENAME,
    CompanionMemoryStore,
)
from desktop_buddy.logging.logger import shutdown_logging
from desktop_buddy.personality.node_bridge import (
    NodeBridgeConfig,
    NodePersonalityBridge,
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


def _setup_onboarded(app_dir: Path, *, user_name: str = "Rishi") -> None:
    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": user_name,
            "character_id": "default_buddy",
            "character_display_name": "Mochi",
            "personality_profile": "cutie_gadhi",
            "conversation_history_enabled": True,
        }
    )


def _rebuild_backup_zip(src_zip: Path, dst_zip: Path, rel_path: str, payload: bytes) -> None:
    with zipfile.ZipFile(src_zip, "r") as zin:
        manifest = json.loads(zin.read("backup_manifest.json").decode("utf-8"))
        entries = {n: zin.read(n) for n in zin.namelist() if n != "backup_manifest.json"}
    entries[rel_path] = payload
    manifest["files"][rel_path] = {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
    }
    with zipfile.ZipFile(dst_zip, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("backup_manifest.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        for name, data in entries.items():
            zout.writestr(name, data)


def test_p9_cross_session_restart_supersession_pause_and_character_isolation(tmp_path: Path) -> None:
    """Real app shutdown & restart preserves user facts, supersedes corrections, blocks paused backfill & keeps character identity clean."""
    app_dir = tmp_path / "app_data"
    _setup_onboarded(app_dir)

    ctx1 = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ic1 = ctx1.interaction_controller
        assert ic1 is not None and ic1.node_bridge is not None and ic1.node_bridge.is_available
        r1 = ic1.send_user_chat_message("I'm working on Project Aurora and learning Python.")
        r2 = ic1.send_user_chat_message("My dog's name is Milo.")
        r3 = ic1.send_user_chat_message("My email is secretuser@example.com and phone is +1 555 234 5678.")
        assert r1.engine_source == "node_ts_engine"
        assert r2.engine_source == "node_ts_engine"
        assert r3.engine_source == "node_ts_engine"
    finally:
        ctx1.close_buddy()
        ctx1.main_window.close()
        shutdown_logging()

    mem_file = app_dir / COMPANION_MEMORY_FILENAME
    assert mem_file.is_file()
    raw_disk = mem_file.read_text(encoding="utf-8")
    assert "Aurora" in raw_disk
    assert "Milo" in raw_disk
    assert "secretuser@example.com" not in raw_disk
    assert "555 234" not in raw_disk
    assert '"turns"' not in raw_disk and '"recentTurns"' not in raw_disk

    # Switch to a different character ('byte') -> strict Phase 02 zero-leakage isolation
    ctx2 = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ctx2.switch_character("byte", persist=True)
        ctx2.set_personality_profile("best_friend", persist=True)
        ic2 = ctx2.interaction_controller
        assert ic2 is not None

        byte_proj_reply = ic2.send_user_chat_message("What project am I working on?")
        assert "Aurora" not in byte_proj_reply.bubble_text

        # Switching back to 'default_buddy' restores Mochi's isolated memory cleanly
        ctx2.switch_character("default_buddy", persist=True)
        proj_reply = ic2.send_user_chat_message("What project am I working on?")
        assert "Aurora" in proj_reply.bubble_text
        assert not any(tok in proj_reply.bubble_text.lower() for tok in ("octopus", "crochet", "tentacle"))

        # Correction across session restart supersedes Python -> Rust cleanly
        ic2.send_user_chat_message("Actually I switched from Python to Rust.")
        lang_reply = ic2.send_user_chat_message("What programming language am I learning?")
        assert "Rust" in lang_reply.bubble_text

        # Pause memory -> chat -> resume -> verify zero backfill!
        ctx2.apply_settings_updates({"conversation_history_enabled": False}, persist=True)
        ic2.send_user_chat_message("My cat's name is Shadow.")
        ctx2.apply_settings_updates({"conversation_history_enabled": True}, persist=True)
        ic2.send_user_chat_message("Back to coding now.")
        assert "Shadow" not in mem_file.read_text(encoding="utf-8")
    finally:
        ctx2.close_buddy()
        ctx2.main_window.close()
        shutdown_logging()


def test_p9_settings_ui_individual_forget_full_clear_and_backup_validation(tmp_path: Path) -> None:
    """Privacy UI forget button, clear companion memory, untrusted backup rejection & restore sync disk and live TS context."""
    app_dir = tmp_path / "app_data"
    _setup_onboarded(app_dir)

    ctx = initialize_application(argv=["desktop-buddy"], app_data_dir=app_dir, screens_provider=_primary_screens)
    try:
        ic = ctx.interaction_controller
        assert ic is not None
        ic.send_user_chat_message("I'm working on Project Nebula.")
        ic.send_user_chat_message("My dog's name is Milo.")

        # Backup valid state
        backup_zip = tmp_path / "p9_valid.zip"
        ctx.create_backup(backup_zip)
        preview = inspect_backup_archive(backup_zip)
        assert preview.has_companion_memory is True
        assert preview.companion_memory_count >= 2
        assert "Companion memory items:" in ctx.settings_window.format_backup_preview(preview)

        overview = inspect_app_data_overview(app_dir)
        cats = {c.key: c for c in overview.categories}
        assert cats["companion_memory"].exists is True
        assert cats["companion_memory"].item_count >= 2

        # Open Privacy UI & click individual Forget button for Milo
        sw = ctx.settings_window
        assert sw is not None
        sw.select_tab("privacy")
        sw.refresh_data_overview()
        QApplication.processEvents()

        milo_item = next(it for it in ctx.list_companion_memory_items() if "Milo" in it.value)
        btn = sw.companion_memory_list_container.findChild(QPushButton, f"forgetMemBtn_{milo_item.item_id}")
        assert btn is not None
        btn.click()
        QApplication.processEvents()

        assert "Milo" not in (app_dir / COMPANION_MEMORY_FILENAME).read_text(encoding="utf-8")
        missing_reply = ic.send_user_chat_message("What is my dog's name?")
        assert "Milo" not in missing_reply.bubble_text

        # Complete deletion wipes disk and live context
        ctx.clear_companion_memory()
        assert not (app_dir / COMPANION_MEMORY_FILENAME).exists()
        missing_proj = ic.send_user_chat_message("What project am I working on?")
        assert "Nebula" not in missing_proj.bubble_text

        # Restore clean backup -> brings back Nebula + Milo into BOTH disk and live ContextManager!
        ctx.restore_from_backup(backup_zip)
        assert (app_dir / COMPANION_MEMORY_FILENAME).is_file()
        restored_reply = ic.send_user_chat_message("What project am I working on?")
        assert "Nebula" in restored_reply.bubble_text

        # Reject malformed/untrusted companion_memory.json in backups
        items = {}
        with zipfile.ZipFile(backup_zip, "r") as zf:
            items["mem"] = json.loads(zf.read(f"data/{COMPANION_MEMORY_FILENAME}").decode("utf-8"))

        bad_transcript = dict(items["mem"])
        bad_transcript["turns"] = ["raw transcript leak"]
        bad_zip_1 = tmp_path / "bad_transcript.zip"
        _rebuild_backup_zip(
            backup_zip,
            bad_zip_1,
            f"data/{COMPANION_MEMORY_FILENAME}",
            json.dumps(bad_transcript).encode("utf-8"),
        )
        with pytest.raises(BackupError, match="forbidden|disallowed"):
            inspect_backup_archive(bad_zip_1)

        bad_pii = json.loads(json.dumps(items["mem"]))
        bad_pii["characters"]["default_buddy"]["facts"][0]["value"] = "reach me at test@example.com"
        bad_zip_2 = tmp_path / "bad_pii.zip"
        _rebuild_backup_zip(
            backup_zip,
            bad_zip_2,
            f"data/{COMPANION_MEMORY_FILENAME}",
            json.dumps(bad_pii).encode("utf-8"),
        )
        with pytest.raises(BackupError, match="sensitive"):
            inspect_backup_archive(bad_zip_2)
    finally:
        ctx.close_buddy()
        ctx.main_window.close()
        shutdown_logging()


def test_p9_corrupt_memory_recovery_and_node_unavailable_fallback(tmp_path: Path) -> None:
    """Corrupt companion_memory.json and missing Node executable fail safely into Python fallback."""
    app_dir = tmp_path / "app_data"
    _setup_onboarded(app_dir)
    mem_file = app_dir / COMPANION_MEMORY_FILENAME
    mem_file.write_text("{broken json!!!", encoding="utf-8")

    store = CompanionMemoryStore(app_data_dir=app_dir)
    assert store.list_items() == []
    assert store.last_load_corrupt is True

    bridge = NodePersonalityBridge(
        NodeBridgeConfig(
            node_executable="nonexistent-node-executable-xyz",
            companion_memory_path=mem_file,
        )
    )
    assert bridge.is_available is False
    assert bridge.generate_reply("Hello", profile_id="cutie_gadhi") is None
    assert bridge.clear_companion_memory() is True
    assert not mem_file.exists()
