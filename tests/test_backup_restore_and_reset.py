"""Tests for AppData overview, secure ZIP backups, rollback restore, and safe reset."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage

from desktop_buddy.animation.animation_state import MANDATORY_CHARACTER_STATES
from desktop_buddy.config import (
    BackupCompatibilityError,
    BackupError,
    BackupSecurityError,
    SettingsManager,
    clear_conversation_history_data,
    clear_tasks_data,
    create_backup_archive,
    inspect_app_data_overview,
    inspect_backup_archive,
    remove_all_custom_characters,
    reset_all_application_data,
    reset_settings_to_defaults,
    restore_backup_archive,
)
from desktop_buddy.interaction.history import ConversationHistoryStore
from desktop_buddy.utilities.task_manager import TaskManager


def _make_png_bytes(color: QColor | None = None) -> bytes:
    img = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(color or QColor(59, 130, 246, 255))
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return data


def _install_custom_character(app_data_dir: Path, char_id: str = "plum", display_name: str = "Plum") -> Path:
    pack_dir = app_data_dir / "characters" / char_id
    png = _make_png_bytes()
    anims = {}
    for st in MANDATORY_CHARACTER_STATES:
        frame_dir = pack_dir / st
        frame_dir.mkdir(parents=True, exist_ok=True)
        (frame_dir / "frame_001.png").write_bytes(png)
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
        "description": "Custom plum helper.",
        "author": "Tester",
        "asset_version": "1.0.0",
        "canvas_width": 128,
        "canvas_height": 128,
        "default_scale": 1.0,
        "default_animation": "idle",
        "supported_states": list(MANDATORY_CHARACTER_STATES),
        "animations": anims,
    }
    (pack_dir / "character.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return pack_dir


def test_backup_creation_overview_excludes_logs_and_restores_cleanly(tmp_path: Path) -> None:
    """Backup captures settings, tasks, history, custom packs while excluding logs/temps."""
    app_dir = tmp_path / "app_data"
    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Jordan",
            "character_id": "plum",
            "character_display_name": "Plumy",
            "buddy_opacity": 0.85,
        }
    )
    tm = TaskManager(app_data_dir=app_dir)
    tm.add_task("Buy oat milk")
    ConversationHistoryStore(app_data_dir=app_dir).append(
        category="conversation_reply",
        message="Remember our focus goal!",
    )
    _install_custom_character(app_dir, "plum", "Plum")

    # Add diagnostic logs, .corrupt, and .tmp files that must NOT enter the backup archive.
    logs_dir = app_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    (logs_dir / "desktop_buddy.log").write_text("log line", encoding="utf-8")
    (app_dir / "settings.json.corrupt").write_text("bad json", encoding="utf-8")
    (app_dir / ".settings-old.tmp").write_text("temp", encoding="utf-8")

    overview = inspect_app_data_overview(app_dir)
    cats = {c.key: c for c in overview.categories}
    assert cats["settings"].exists and cats["settings"].user_editable is True
    assert cats["tasks"].item_count == 1
    assert cats["history"].item_count == 1
    assert cats["characters"].item_count == 1
    assert cats["logs"].exists and cats["logs"].user_editable is False

    backup_zip = tmp_path / "my_backup.zip"
    create_backup_archive(backup_zip, app_data_dir=app_dir, include_history=True)
    assert backup_zip.is_file()

    with zipfile.ZipFile(backup_zip, "r") as zf:
        names = set(zf.namelist())
        assert "backup_manifest.json" in names
        assert "data/settings.json" in names
        assert "data/tasks.json" in names
        assert "data/conversation_history.json" in names
        assert "data/characters/plum/character.json" in names
        assert not any("logs/" in n or ".corrupt" in n or ".tmp" in n for n in names)

    preview = inspect_backup_archive(backup_zip)
    assert preview.has_settings is True
    assert preview.task_count == 1
    assert preview.history_count == 1
    assert preview.custom_characters == (("plum", "Plum"),)

    # Restore into a wiped second AppData directory
    restore_dir = tmp_path / "restored_app"
    result = restore_backup_archive(backup_zip, app_data_dir=restore_dir)
    assert result.preview.task_count == 1
    restored_settings = SettingsManager(app_data_dir=restore_dir).load()
    assert restored_settings["user_name"] == "Jordan"
    assert restored_settings["character_id"] == "plum"
    assert restored_settings["buddy_opacity"] == 0.85
    assert len(TaskManager(app_data_dir=restore_dir).all_tasks()) == 1
    assert len(ConversationHistoryStore(app_data_dir=restore_dir).load()) == 1
    assert (restore_dir / "characters" / "plum" / "character.json").is_file()

    # Verify include_history=False omits conversation_history.json
    privacy_zip = tmp_path / "no_hist.zip"
    create_backup_archive(privacy_zip, app_data_dir=app_dir, include_history=False)
    assert inspect_backup_archive(privacy_zip).history_count == 0


def test_restore_failure_rolls_back_previous_data_atomically(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """If restoring fails mid-swap, previous settings, tasks, and custom characters roll back intact."""
    source_dir = tmp_path / "src_data"
    SettingsManager(app_data_dir=source_dir).update({"user_name": "FromBackup"})
    TaskManager(app_data_dir=source_dir).add_task("Backup task")
    backup_zip = tmp_path / "good.zip"
    create_backup_archive(backup_zip, app_data_dir=source_dir)

    target_dir = tmp_path / "target_data"
    SettingsManager(app_data_dir=target_dir).update({"user_name": "OriginalOwner"})
    TaskManager(app_data_dir=target_dir).add_task("Existing local task")
    _install_custom_character(target_dir, "localpack", "LocalPack")

    call_count = 0
    real_write = __import__("desktop_buddy.config.backup", fromlist=["_atomic_write_bytes"])._atomic_write_bytes

    def _fail_on_second_write(dest: Path, payload: bytes) -> None:
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise OSError("Simulated mid-restore disk write failure")
        real_write(dest, payload)

    monkeypatch.setattr("desktop_buddy.config.backup._atomic_write_bytes", _fail_on_second_write)
    with pytest.raises(BackupError):
        restore_backup_archive(backup_zip, app_data_dir=target_dir)

    assert SettingsManager(app_data_dir=target_dir).load()["user_name"] == "OriginalOwner"
    tasks = TaskManager(app_data_dir=target_dir).all_tasks()
    assert len(tasks) == 1 and tasks[0].title == "Existing local task"
    assert (target_dir / "characters" / "localpack" / "character.json").is_file()


def test_reset_failure_rolls_back_previous_data(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """If full reset fails mid-operation, previous user settings and tasks roll back safely."""
    from desktop_buddy.config import DataResetError

    app_dir = tmp_path / "reset_rb"
    SettingsManager(app_data_dir=app_dir).update({"user_name": "BeforeReset"})
    TaskManager(app_data_dir=app_dir).add_task("Preserve on reset fail")

    def _fail_write(_dest: Path, _payload: bytes) -> None:
        raise OSError("Disk read-only simulated during reset")

    monkeypatch.setattr("desktop_buddy.config.data_reset._atomic_write_bytes", _fail_write)
    with pytest.raises(DataResetError):
        reset_all_application_data(app_dir)

    assert SettingsManager(app_data_dir=app_dir).load()["user_name"] == "BeforeReset"
    assert len(TaskManager(app_data_dir=app_dir).all_tasks()) == 1


@pytest.mark.parametrize(
    "bad_entry",
    [
        "../outside.json",
        "data/../../Windows/win.ini",
        "/etc/passwd",
        "C:\\Users\\evil.txt",
        "\\\\server\\share\\x.json",
    ],
)
def test_backup_rejects_malicious_paths_symlinks_tampering_and_versions(
    tmp_path: Path,
    bad_entry: str,
) -> None:
    """Malicious backup archives are rejected before altering any local user files."""
    evil_zip = tmp_path / "evil_path.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr(bad_entry, "evil")
    with pytest.raises(BackupSecurityError):
        inspect_backup_archive(evil_zip)

    # Encrypted & symlink entries rejected
    symlink_zip = tmp_path / "symlink.zip"
    with zipfile.ZipFile(symlink_zip, "w") as zf:
        info = zipfile.ZipInfo("data/settings.json")
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(BackupSecurityError):
        inspect_backup_archive(symlink_zip)

    # Build a clean backup then tamper with SHA-256 checksum & future version
    app_dir = tmp_path / "base_data"
    SettingsManager(app_data_dir=app_dir).update({"user_name": "Clean"})
    valid_zip = tmp_path / "valid.zip"
    create_backup_archive(valid_zip, app_data_dir=app_dir)

    tampered_zip = tmp_path / "tampered.zip"
    future_zip = tmp_path / "future.zip"
    with zipfile.ZipFile(valid_zip, "r") as src_zf:
        items = {n: src_zf.read(n) for n in src_zf.namelist()}

    # Tamper data/settings.json without updating manifest hash
    with zipfile.ZipFile(tampered_zip, "w") as zf:
        for name, data in items.items():
            if name == "data/settings.json":
                zf.writestr(name, b'{"user_name": "Hacked"}')
            else:
                zf.writestr(name, data)
    with pytest.raises(BackupSecurityError):
        inspect_backup_archive(tampered_zip)

    # Newer backup_format_version rejected cleanly
    manifest_obj = json.loads(items["backup_manifest.json"].decode("utf-8"))
    manifest_obj["backup_format_version"] = 99
    with zipfile.ZipFile(future_zip, "w") as zf:
        for name, data in items.items():
            if name == "backup_manifest.json":
                zf.writestr(name, json.dumps(manifest_obj))
            else:
                zf.writestr(name, data)
    with pytest.raises(BackupCompatibilityError):
        inspect_backup_archive(future_zip)

    # Disguised executable inside custom character frame rejected with matching checksum
    disguised_zip = tmp_path / "exe_char.zip"
    bad_png = b"MZ\x90\x00FAKE_EXECUTABLE"
    bad_char_rel = "data/characters/badbot/idle/frame_001.png"
    manifest_ok = json.loads(items["backup_manifest.json"].decode("utf-8"))
    manifest_ok["files"][bad_char_rel] = {
        "sha256": hashlib.sha256(bad_png).hexdigest(),
        "size": len(bad_png),
    }
    char_manifest = json.dumps(
        {
            "schema_version": 1,
            "character_id": "badbot",
            "display_name": "BadBot",
            "asset_version": "1.0.0",
            "canvas_width": 128,
            "canvas_height": 128,
            "default_scale": 1.0,
            "default_animation": "idle",
            "supported_states": list(MANDATORY_CHARACTER_STATES),
            "animations": {
                st: {"frames": ["idle/frame_001.png"], "frame_duration_ms": 200, "loop": True}
                for st in MANDATORY_CHARACTER_STATES
            },
        }
    ).encode("utf-8")
    manifest_ok["files"]["data/characters/badbot/character.json"] = {
        "sha256": hashlib.sha256(char_manifest).hexdigest(),
        "size": len(char_manifest),
    }
    with zipfile.ZipFile(disguised_zip, "w") as zf:
        zf.writestr("backup_manifest.json", json.dumps(manifest_ok))
        for k, v in items.items():
            if k != "backup_manifest.json":
                zf.writestr(k, v)
        zf.writestr("data/characters/badbot/character.json", char_manifest)
        zf.writestr(bad_char_rel, bad_png)
    with pytest.raises(BackupSecurityError):
        inspect_backup_archive(disguised_zip)


def test_partial_and_full_resets_protect_external_files_and_logs(tmp_path: Path) -> None:
    """Partial and full reset operations clean scoped AppData stores safely."""
    app_dir = tmp_path / "buddy_data"
    outside_sentinel = tmp_path / "important_user_doc.txt"
    outside_sentinel.write_text("do not delete", encoding="utf-8")

    SettingsManager(app_data_dir=app_dir).update(
        {
            "onboarding_completed": True,
            "user_name": "Rishi",
            "buddy_opacity": 0.72,
            "buddy_size_scale": 1.3,
        }
    )
    TaskManager(app_data_dir=app_dir).add_task("Stay focused")
    ConversationHistoryStore(app_data_dir=app_dir).append(
        category="conversation_reply",
        message="You got this!",
    )
    _install_custom_character(app_dir, "plum", "Plum")
    logs_dir = app_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    (logs_dir / "desktop_buddy.log").write_text("startup log", encoding="utf-8")

    # 1. Partial clear history
    clear_conversation_history_data(app_dir)
    assert ConversationHistoryStore(app_data_dir=app_dir).load() == []
    assert len(TaskManager(app_data_dir=app_dir).all_tasks()) == 1

    # 2. Partial clear tasks
    clear_tasks_data(app_dir)
    assert TaskManager(app_data_dir=app_dir).all_tasks() == []

    # 3. Partial section reset preserves other sections
    reset_settings_to_defaults(app_dir, section_key="appearance", preserve_onboarding=True)
    reloaded = SettingsManager(app_data_dir=app_dir).load()
    assert reloaded["buddy_opacity"] == 1.0
    assert reloaded["buddy_size_scale"] == 1.0
    assert reloaded["user_name"] == "Rishi"

    # 4. Remove custom characters only
    res_chars = remove_all_custom_characters(app_dir)
    assert "plum" in res_chars.cleared_items
    assert not (app_dir / "characters" / "plum").exists()

    # 5. Full reset restores clean defaults while keeping external files & logs untouched
    _install_custom_character(app_dir, "plum2", "Plum2")
    TaskManager(app_data_dir=app_dir).add_task("Before wipe")
    full_res = reset_all_application_data(app_dir, preserve_onboarding=False)
    assert "settings.json" in full_res.cleared_items
    assert not (app_dir / "characters").exists()
    assert not (app_dir / "tasks.json").exists()
    fresh = SettingsManager(app_data_dir=app_dir).load()
    assert fresh["onboarding_completed"] is False
    assert fresh["user_name"] == ""
    assert outside_sentinel.read_text(encoding="utf-8") == "do not delete"
    assert (logs_dir / "desktop_buddy.log").read_text(encoding="utf-8") == "startup log"


def test_backup_rejects_partially_corrupted_tasks_and_history_records(tmp_path: Path) -> None:
    """F-MED-01: Valid-JSON backup containing partial corrupt tasks or history must raise BackupError."""
    app_dir = tmp_path / "partial_src"
    SettingsManager(app_data_dir=app_dir).update({"user_name": "Alex"})
    TaskManager(app_data_dir=app_dir).add_task("Valid task")
    ConversationHistoryStore(app_data_dir=app_dir).append(
        category="conversation_reply",
        message="Valid memory",
    )
    base_zip = tmp_path / "clean.zip"
    create_backup_archive(base_zip, app_data_dir=app_dir, include_history=True)

    with zipfile.ZipFile(base_zip, "r") as zf:
        items = {n: zf.read(n) for n in zf.namelist()}

    def _rebuild_with(name: str, new_payload: bytes, out_path: Path) -> None:
        manifest_obj = json.loads(items["backup_manifest.json"].decode("utf-8"))
        manifest_obj["files"][name] = {
            "sha256": hashlib.sha256(new_payload).hexdigest(),
            "size": len(new_payload),
        }
        with zipfile.ZipFile(out_path, "w") as out_zf:
            out_zf.writestr("backup_manifest.json", json.dumps(manifest_obj))
            for k, v in items.items():
                if k == "backup_manifest.json":
                    continue
                out_zf.writestr(k, new_payload if k == name else v)

    # 1. Partial corrupt tasks.json: 1 valid task + 1 invalid object (updated SHA-256)
    tasks_list = json.loads(items["data/tasks.json"].decode("utf-8"))
    tasks_list.append({"task_id": "broken_missing_title"})
    bad_tasks_zip = tmp_path / "partial_tasks.zip"
    _rebuild_with("data/tasks.json", json.dumps(tasks_list).encode("utf-8"), bad_tasks_zip)
    with pytest.raises(BackupError, match="corrupted"):
        inspect_backup_archive(bad_tasks_zip)

    # 2. Partial corrupt conversation_history.json: 1 valid + 1 malformed timestamp
    hist_list = json.loads(items["data/conversation_history.json"].decode("utf-8"))
    hist_list.append(
        {
            "timestamp_utc": "not-a-timestamp",
            "category": "conversation_reply",
            "speaker": "buddy",
            "message": "Corrupt timestamp entry",
        }
    )
    bad_hist_zip = tmp_path / "partial_hist.zip"
    _rebuild_with("data/conversation_history.json", json.dumps(hist_list).encode("utf-8"), bad_hist_zip)
    with pytest.raises(BackupError, match="corrupted"):
        inspect_backup_archive(bad_hist_zip)


def test_restore_rollback_handles_partial_failure_locked_dir_and_real_windows_file_lock(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """F-HIGH-04: Rollback never crashes with FileExistsError and surfaces locked paths honestly."""
    import sys

    source_dir = tmp_path / "src_new"
    SettingsManager(app_data_dir=source_dir).update({"user_name": "BackupUser"})
    _install_custom_character(source_dir, "newpack", "NewPack")
    backup_zip = tmp_path / "backup_new.zip"
    create_backup_archive(backup_zip, app_data_dir=source_dir)

    target_dir = tmp_path / "existing_user"
    SettingsManager(app_data_dir=target_dir).update({"user_name": "OriginalOwner"})
    TaskManager(app_data_dir=target_dir).add_task("Keep this task")
    _install_custom_character(target_dir, "oldpack", "OldPack")

    # 1. Partial swap created extra 'characters/newpack' before failing while chars dir stays non-removable
    import shutil as _shutil

    real_copytree = _shutil.copytree

    def _fail_after_copy(src: Path, dst: Path, *args, **kwargs):
        res = real_copytree(src, dst, *args, **kwargs)
        # Trigger failure once newpack exists inside target/characters
        if "newpack" in str(dst):
            raise PermissionError("Simulated Windows sharing violation mid-pack copy")
        return res

    monkeypatch.setattr("desktop_buddy.config.backup.shutil.copytree", _fail_after_copy)
    with pytest.raises(BackupError, match="restored"):
        restore_backup_archive(backup_zip, app_data_dir=target_dir)
    monkeypatch.undo()

    # Rollback restored oldpack + removed partial newpack without FileExistsError!
    assert SettingsManager(app_data_dir=target_dir).load()["user_name"] == "OriginalOwner"
    assert (target_dir / "characters" / "oldpack" / "character.json").is_file()
    assert not (target_dir / "characters" / "newpack").exists()

    # 2. Simulate rollback hitting a locked target file in oldpack while sibling files recover
    real_atomic_write = __import__("desktop_buddy.config.backup", fromlist=["_atomic_write_bytes"])._atomic_write_bytes

    def _fail_swap_and_lock_json(dest: Path, payload: bytes) -> None:
        if dest.name == "character.json":
            raise PermissionError("Simulated persistent file lock during rollback")
        real_atomic_write(dest, payload)

    monkeypatch.setattr("desktop_buddy.config.backup._atomic_write_bytes", _fail_swap_and_lock_json)

    # Trigger failure mid-swap after characters removal starts
    def _fail_on_newpack_copy(src: Path, dst: Path, *args, **kwargs):
        if "newpack" in str(dst):
            raise OSError("Mid-restore failure")
        return real_copytree(src, dst, *args, **kwargs)

    monkeypatch.setattr("desktop_buddy.config.backup.shutil.copytree", _fail_on_newpack_copy)
    with pytest.raises(BackupError, match="file locks"):
        restore_backup_archive(backup_zip, app_data_dir=target_dir)
    monkeypatch.undo()
    assert SettingsManager(app_data_dir=target_dir).load()["user_name"] == "OriginalOwner"
    assert (target_dir / "characters" / "oldpack" / "idle" / "frame_001.png").is_file()

    # 3. Real Windows NTFS file-lock verification (unmocked open handle causing WinError 32/5 on unlink)
    if sys.platform == "win32":
        win_dir = tmp_path / "win_real_lock"
        SettingsManager(app_data_dir=win_dir).update({"user_name": "WinOwner"})
        _install_custom_character(win_dir, "winpack", "WinPack")
        locked_png = win_dir / "characters" / "winpack" / "idle" / "frame_001.png"
        with locked_png.open("rb"):
            with pytest.raises(BackupError):
                restore_backup_archive(backup_zip, app_data_dir=win_dir)
        assert SettingsManager(app_data_dir=win_dir).load()["user_name"] == "WinOwner"
        assert locked_png.is_file()
