"""Tests for P8 relationship_state.json backup, restore, validation, and offline/online reset."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from desktop_buddy.config import (
    BackupError,
    SettingsManager,
    create_backup_archive,
    inspect_app_data_overview,
    inspect_backup_archive,
    restore_backup_archive,
)
from desktop_buddy.core.constants import SETTINGS_SCHEMA_VERSION
from desktop_buddy.personality.node_bridge import (
    RELATIONSHIP_STATE_FILENAME,
    NodeBridgeConfig,
    NodePersonalityBridge,
)


def _sample_relationship_payload() -> dict[str, object]:
    return {
        "schemaVersion": 1,
        "profiles": {
            "cutie_gadhi": {
                "profileId": "cutie_gadhi",
                "familiarity": 0.42,
                "trust": 0.39,
                "comfort": 0.41,
                "affection": 0.36,
                "sharedInteractions": 14,
                "positiveMoments": 4,
                "sharedTopics": ["coding_work", "food_drink"],
                "tier": "acquainted",
                "updatedAt": "2026-12-16T12:00:00.000Z",
                "sessionCount": 2,
                "sessionStartAt": "2026-12-16T10:00:00.000Z",
                "sessionLastInteractionAt": "2026-12-16T12:00:00.000Z",
                "sessionTurns": 6,
                "sessionMeaningfulTurns": 5,
                "sessionStartFamiliarity": 0.3,
            },
            "tsundere": {
                "profileId": "tsundere",
                "familiarity": 0.28,
                "trust": 0.33,
                "comfort": 0.3,
                "affection": 0.22,
                "sharedInteractions": 5,
                "positiveMoments": 1,
                "sharedTopics": ["coding_work"],
                "tier": "acquainted",
                "updatedAt": "2026-12-16T11:00:00.000Z",
                "sessionCount": 1,
                "sessionStartAt": "2026-12-16T11:00:00.000Z",
                "sessionLastInteractionAt": "2026-12-16T11:00:00.000Z",
                "sessionTurns": 5,
                "sessionMeaningfulTurns": 4,
                "sessionStartFamiliarity": 0.15,
            },
        },
        "updatedAt": "2026-12-16T12:00:00.000Z",
    }


def _rewrite_zip_with_manifest_hash(src_zip: Path, dst_zip: Path, rel_path: str, payload: bytes) -> None:
    import hashlib

    with zipfile.ZipFile(src_zip, "r") as zin:
        manifest = json.loads(zin.read("backup_manifest.json").decode("utf-8"))
        entries = {name: zin.read(name) for name in zin.namelist() if name != "backup_manifest.json"}
    entries[rel_path] = payload
    manifest["files"][rel_path] = {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
    }
    with zipfile.ZipFile(dst_zip, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("backup_manifest.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        for name, content in entries.items():
            zout.writestr(name, content)


def test_offline_single_profile_reset_preserves_other_profiles(tmp_path: Path) -> None:
    """Offline single-profile reset clears only the target profile and keeps siblings intact."""
    rel_file = tmp_path / RELATIONSHIP_STATE_FILENAME
    rel_file.write_text(json.dumps(_sample_relationship_payload(), indent=2), encoding="utf-8")

    bridge = NodePersonalityBridge(NodeBridgeConfig(relationship_state_path=rel_file))
    assert not bridge.is_running
    assert bridge.reset_relationship("cutie_gadhi") is True

    updated = json.loads(rel_file.read_text(encoding="utf-8"))
    assert updated["profiles"]["cutie_gadhi"]["sharedInteractions"] == 0
    assert updated["profiles"]["cutie_gadhi"]["familiarity"] == 0.15
    assert updated["profiles"]["tsundere"]["familiarity"] == 0.28
    assert updated["profiles"]["tsundere"]["sharedInteractions"] == 5


def test_relationship_state_included_in_backup_preview_and_restore(tmp_path: Path) -> None:
    """Backup captures validated relationship_state.json, previews profiles, and restores atomically."""
    app_dir = tmp_path / "app_data"
    SettingsManager(app_data_dir=app_dir).update({"user_name": "Rishi", "onboarding_completed": True})
    rel_file = app_dir / RELATIONSHIP_STATE_FILENAME
    payload = _sample_relationship_payload()
    rel_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    overview = inspect_app_data_overview(app_dir)
    cats = {c.key: c for c in overview.categories}
    assert cats["relationship"].exists is True
    assert cats["relationship"].item_count == 2

    archive_path = tmp_path / "p8_backup.zip"
    create_backup_archive(archive_path, app_data_dir=app_dir)
    preview = inspect_backup_archive(archive_path)
    assert preview.has_relationship is True
    assert preview.relationship_profile_count == 2

    restore_dir = tmp_path / "restored"
    result = restore_backup_archive(archive_path, app_data_dir=restore_dir)
    assert result.preview.relationship_profile_count == 2
    restored_rel = json.loads((restore_dir / RELATIONSHIP_STATE_FILENAME).read_text(encoding="utf-8"))
    assert restored_rel["profiles"]["cutie_gadhi"]["familiarity"] == 0.42
    assert restored_rel["profiles"]["tsundere"]["familiarity"] == 0.28


def test_corrupted_or_pii_relationship_backup_rejected_without_touching_valid_state(tmp_path: Path) -> None:
    """Malformed, out-of-range, or PII-bearing relationship_state.json in backup leaves existing data untouched."""
    src_dir = tmp_path / "src"
    SettingsManager(app_data_dir=src_dir).update({"user_name": "Rishi"})
    (src_dir / RELATIONSHIP_STATE_FILENAME).write_text(json.dumps(_sample_relationship_payload()), encoding="utf-8")
    good_zip = tmp_path / "good.zip"
    create_backup_archive(good_zip, app_data_dir=src_dir)

    target_dir = tmp_path / "target"
    target_dir.mkdir(parents=True, exist_ok=True)
    SettingsManager(app_data_dir=target_dir).update({"user_name": "LiveOwner"})
    live_rel = _sample_relationship_payload()
    live_rel["profiles"]["cutie_gadhi"]["familiarity"] = 0.61  # type: ignore[index]
    (target_dir / RELATIONSHIP_STATE_FILENAME).write_text(json.dumps(live_rel), encoding="utf-8")

    # 1. Corrupt JSON syntax
    bad_syntax_zip = tmp_path / "bad_syntax.zip"
    _rewrite_zip_with_manifest_hash(good_zip, bad_syntax_zip, f"data/{RELATIONSHIP_STATE_FILENAME}", b"{not valid json")
    with pytest.raises(BackupError):
        restore_backup_archive(bad_syntax_zip, app_data_dir=target_dir)

    # 2. Disallowed raw messages / PII field
    tainted = _sample_relationship_payload()
    tainted["profiles"]["cutie_gadhi"]["rawMessages"] = ["secret user diary"]  # type: ignore[index]
    bad_pii_zip = tmp_path / "bad_pii.zip"
    _rewrite_zip_with_manifest_hash(
        good_zip, bad_pii_zip, f"data/{RELATIONSHIP_STATE_FILENAME}", json.dumps(tainted).encode("utf-8")
    )
    with pytest.raises(BackupError):
        restore_backup_archive(bad_pii_zip, app_data_dir=target_dir)

    # 3. Out-of-range familiarity
    out_of_range = _sample_relationship_payload()
    out_of_range["profiles"]["cutie_gadhi"]["familiarity"] = 4.2  # type: ignore[index]
    bad_score_zip = tmp_path / "bad_score.zip"
    _rewrite_zip_with_manifest_hash(
        good_zip, bad_score_zip, f"data/{RELATIONSHIP_STATE_FILENAME}", json.dumps(out_of_range).encode("utf-8")
    )
    with pytest.raises(BackupError):
        restore_backup_archive(bad_score_zip, app_data_dir=target_dir)

    # Valid target relationship_state.json remains completely intact
    preserved = json.loads((target_dir / RELATIONSHIP_STATE_FILENAME).read_text(encoding="utf-8"))
    assert preserved["profiles"]["cutie_gadhi"]["familiarity"] == 0.61


def test_v1_backup_without_relationship_state_still_restores_cleanly(tmp_path: Path) -> None:
    """Backups created before relationship_state.json support (v1 manifest) remain restorable."""
    import hashlib

    settings_bytes = (json.dumps({"schema_version": SETTINGS_SCHEMA_VERSION, "user_name": "LegacyUser"}) + "\n").encode("utf-8")
    manifest = {
        "backup_format_version": 1,
        "app_name": "Desktop Buddy",
        "app_version": "0.1.4",
        "settings_schema_version": SETTINGS_SCHEMA_VERSION,
        "created_at_utc": "2026-12-01T00:00:00+00:00",
        "included_sections": ["settings"],
        "custom_character_ids": [],
        "files": {
            "data/settings.json": {
                "sha256": hashlib.sha256(settings_bytes).hexdigest(),
                "size": len(settings_bytes),
            }
        },
    }
    v1_zip = tmp_path / "legacy_v1.zip"
    with zipfile.ZipFile(v1_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("backup_manifest.json", json.dumps(manifest).encode("utf-8"))
        zf.writestr("data/settings.json", settings_bytes)

    preview = inspect_backup_archive(v1_zip)
    assert preview.backup_format_version == 1
    assert preview.has_relationship is False
    restore_dir = tmp_path / "legacy_restored"
    restore_backup_archive(v1_zip, app_data_dir=restore_dir)
    assert SettingsManager(app_data_dir=restore_dir).load()["user_name"] == "LegacyUser"
