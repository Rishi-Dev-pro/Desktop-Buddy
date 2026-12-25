"""Regression tests for the release tooling (scripts/publish_release.py).

Covers the release invariants the production pipeline depends on:

* exact application version and git-tag consistency (H1),
* HTTPS allow-list validation for release URLs (M4),
* rejection of unsafe filenames and path traversal (L1),
* withdrawn releases removing every downloadable installer (M3),
* stale installer cleanup and re-hashing on publish.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_release_module():
    spec = importlib.util.spec_from_file_location(
        "publish_release", REPO_ROOT / "scripts" / "publish_release.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release_mod = _load_release_module()

DEFAULT_NAME = "DesktopBuddy-Setup-2.0.0-win64.exe"


def _fake_installer(
    tmp_path: Path, name: str = DEFAULT_NAME, data: bytes = b"MZ installer bytes"
) -> Path:
    installer = tmp_path / name
    installer.write_bytes(data)
    return installer


def _make_site(tmp_path: Path, *, exe: bytes | None = b"MZ") -> Path:
    site = tmp_path / "site"
    (site / "public" / "downloads").mkdir(parents=True)
    (site / "package.json").write_text("{}", encoding="utf-8")
    if exe is not None:
        (site / "public" / "downloads" / DEFAULT_NAME).write_bytes(exe)
    return site


# --------------------------------------------------------------------------- #
# H1 — exact version and git tag consistency
# --------------------------------------------------------------------------- #


def test_read_source_version_is_exact_semver() -> None:
    assert release_mod.read_source_version() == "2.0.0"


@pytest.mark.parametrize(
    "bad",
    [
        "0.1",
        "0.1.0.0",
        "v0.1.0",
        "0.1.0-beta",
        "00.1.0",
        " 0.1.0",
        "0.1.0; rm -rf /",
        "",
    ],
)
def test_validate_version_rejects_non_exact_versions(bad: str) -> None:
    with pytest.raises(release_mod.ReleaseError):
        release_mod.validate_version(bad)


def test_check_version_consistency_passes_for_the_real_tree() -> None:
    assert release_mod.check_version_consistency("2.0.0") == []


def test_check_version_consistency_reports_a_mismatch() -> None:
    problems = release_mod.check_version_consistency("9.9.9")
    assert problems, "a version that no file declares must be reported"


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("v2.0.0", True),
        ("v0.1.0", False),
        ("2.0.0", False),
        ("v2.0", False),
        ("v2.0.0-rc1", False),
        ("v2.0.0; touch /tmp/pwned", False),
        ("V2.0.0", False),
        ("", False),
    ],
)
def test_tag_matches_version_exactly(tag: str, expected: bool) -> None:
    assert release_mod.tag_matches_version(tag, "2.0.0") is expected


def test_build_manifest_uses_the_source_version_for_the_tag(tmp_path: Path) -> None:
    installer = _fake_installer(tmp_path)
    manifest = release_mod.build_manifest(
        version="2.0.0",
        installer=installer,
        release_date="2026-12-25",
        host="static",
        repository=None,
    )
    assert manifest["version"] == "2.0.0"
    assert manifest["releaseTag"] == "v2.0.0"
    assert manifest["edition"] == "Christmas × Demon Slayer Edition"
    assert manifest["releaseTitle"] == "Desktop Buddy v2.0.0 — Christmas × Demon Slayer Edition"
    assert manifest["downloadUrl"] == f"/downloads/{DEFAULT_NAME}"
    assert len(manifest["installerSha256"]) == 64


# --------------------------------------------------------------------------- #
# M4 — explicit HTTPS allow-list
# --------------------------------------------------------------------------- #


def test_build_manifest_github_urls_are_allow_listed(tmp_path: Path) -> None:
    installer = _fake_installer(tmp_path)
    manifest = release_mod.build_manifest(
        version="2.0.0",
        installer=installer,
        release_date="2026-12-25",
        host="github",
        repository="owner/name",
    )
    assert manifest["downloadUrl"] == (
        f"https://github.com/owner/name/releases/download/v2.0.0/{DEFAULT_NAME}"
    )
    assert manifest["releaseUrl"] == "https://github.com/owner/name/releases/tag/v2.0.0"


@pytest.mark.parametrize(
    "repository",
    [
        "owner",
        "owner/name/../../x",
        "https://github.com/owner/name",
        "owner/na me",
        "owner/na%2fme",
        "-owner/name",
        "owner\\name",
        "owner/name; rm -rf /",
    ],
)
def test_build_manifest_rejects_invalid_repositories(
    tmp_path: Path, repository: str
) -> None:
    installer = _fake_installer(tmp_path)
    with pytest.raises(release_mod.ReleaseError):
        release_mod.build_manifest(
            version="2.0.0",
            installer=installer,
            release_date="2026-12-25",
            host="github",
            repository=repository,
        )


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"/downloads/{DEFAULT_NAME}", True),
        ("https://github.com/owner/name/releases/tag/v2.0.0", True),
        ("http://github.com/owner/name/releases/tag/v2.0.0", False),
        ("https://evil.example/DesktopBuddy-Setup-2.0.0-win64.exe", False),
        ("https://github.com.evil.example/owner/name", False),
        ("javascript:alert(1)", False),
        ("data:text/html,evil", False),
        ("//evil.example/x.exe", False),
        ("/downloads/../secret.exe", False),
        ("/downloads/sub/dir.exe", False),
        ("https://user:pass@github.com/owner/name", False),
        ("https://github.com/owner/name\nmore", False),
        ("", False),
    ],
)
def test_is_allowed_release_url(url: str, expected: bool) -> None:
    assert release_mod.is_allowed_release_url(url) is expected


# --------------------------------------------------------------------------- #
# L1 — unsafe filenames and path traversal
# --------------------------------------------------------------------------- #


def test_validate_installer_filename_accepts_the_generated_name() -> None:
    assert release_mod.validate_installer_filename(DEFAULT_NAME) == DEFAULT_NAME


@pytest.mark.parametrize(
    "name",
    [
        f"../{DEFAULT_NAME}",
        f"sub/{DEFAULT_NAME}",
        f"..\\{DEFAULT_NAME}",
        f"{DEFAULT_NAME}/../../x",
        f"{DEFAULT_NAME}.txt",
        "setup.exe",
        "DesktopBuddy-Setup-0.1.0-win64.EXE",
        "",
        "DesktopBuddy-Setup-01.0-win64.exe",
    ],
)
def test_validate_installer_filename_rejects_unsafe_names(name: str) -> None:
    with pytest.raises(release_mod.ReleaseError):
        release_mod.validate_installer_filename(name)


# --------------------------------------------------------------------------- #
# Publish / withdraw behaviour
# --------------------------------------------------------------------------- #


def test_publish_to_site_removes_stale_installers_and_rehashes(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    stale = site / "public" / "downloads" / "DesktopBuddy-Setup-0.0.9-win64.exe"
    stale.write_bytes(b"old")

    installer = _fake_installer(tmp_path)
    manifest = release_mod.build_manifest(
        version="2.0.0",
        installer=installer,
        release_date="2026-12-25",
        host="static",
        repository=None,
    )
    release_mod.publish_to_site(site, manifest, installer)

    assert not stale.exists()
    assert (site / "public" / "downloads" / DEFAULT_NAME).read_bytes() == installer.read_bytes()
    written = json.loads((site / "release.manifest.json").read_text(encoding="utf-8"))
    assert written["downloadUrl"] == f"/downloads/{DEFAULT_NAME}"


def test_withdraw_release_deletes_the_downloadable_installer(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    installer = _fake_installer(tmp_path)
    manifest = release_mod.build_manifest(
        version="2.0.0",
        installer=installer,
        release_date="2026-12-25",
        host="static",
        repository=None,
    )
    release_mod.publish_to_site(site, manifest, installer)

    removed = release_mod.withdraw_site_release(site)

    assert removed == [DEFAULT_NAME]
    assert not (site / "public" / "downloads" / DEFAULT_NAME).exists()
    withdrawn = json.loads((site / "release.manifest.json").read_text(encoding="utf-8"))
    assert withdrawn["status"] == "withdrawn"
    assert withdrawn["downloadUrl"] is None


def test_withdraw_release_requires_an_existing_manifest(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    with pytest.raises(release_mod.ReleaseError):
        release_mod.withdraw_site_release(site)


def test_build_manifest_and_checksums_include_portable_zip_when_present(
    tmp_path: Path, monkeypatch
) -> None:
    installer = _fake_installer(tmp_path)
    portable = tmp_path / "DesktopBuddy-Portable-2.0.0-win64.zip"
    portable.write_bytes(b"PK portable bytes")

    manifest = release_mod.build_manifest(
        version="2.0.0",
        installer=installer,
        release_date="2026-12-25",
        host="github",
        repository="Rishi-Dev-pro/Desktop-Buddy",
        portable_zip=portable,
    )
    assert manifest["portableZipFilename"] == portable.name
    assert manifest["portableDownloadUrl"] == (
        "https://github.com/Rishi-Dev-pro/Desktop-Buddy/releases/download/v2.0.0/"
        "DesktopBuddy-Portable-2.0.0-win64.zip"
    )
    assert len(manifest["portableZipSha256"]) == 64

    release_out = tmp_path / "release_out"
    (release_out).mkdir()
    stale_exe = release_out / "DesktopBuddy-Setup-0.1.4-win64.exe"
    stale_exe.write_bytes(b"old")
    monkeypatch.setattr(release_mod, "RELEASE_DIR", release_out)
    release_mod.write_bundle(manifest, installer, portable_zip=portable)
    assert not stale_exe.exists()
    checksums = (release_out / release_mod.CHECKSUMS_NAME).read_text(encoding="utf-8")
    assert DEFAULT_NAME in checksums
    assert portable.name in checksums
    assert (release_out / portable.name).is_file()
