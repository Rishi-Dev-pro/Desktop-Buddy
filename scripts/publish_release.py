#!/usr/bin/env python
"""Build, verify and publish a Desktop Buddy Windows release.

This is the one command that turns a source tree into a published download. It
keeps every machine-checkable release fact in a single generated manifest
instead of scattering versions and checksums across files.

Typical use, from the repository root with ``.venv`` active:

    # 1. Build the installer and write the release bundle into dist/release/
    python scripts/publish_release.py

    # 2. Also copy the installer + manifest into the website repository
    python scripts/publish_release.py --site ../Desktop-Buddy-Website

    # 3. Verify version metadata and an existing build without rebuilding
    python scripts/publish_release.py --check

Nothing is uploaded and no release is created here: publishing to GitHub
Releases stays an explicit, printed step (``--print-gh-command``) so a human
decides when a build becomes public.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONSTANTS_PATH = REPO_ROOT / "src" / "desktop_buddy" / "core" / "constants.py"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
VERSION_INFO_PATH = REPO_ROOT / "packaging" / "version_info.txt"
ISS_PATH = REPO_ROOT / "packaging" / "desktop_buddy.iss"
INSTALLER_DIR = REPO_ROOT / "dist" / "installer"
ONEDIR_DIR = REPO_ROOT / "dist" / "onedir" / "Desktop Buddy"
RELEASE_DIR = REPO_ROOT / "dist" / "release"

MANIFEST_NAME = "release.manifest.json"
CHECKSUMS_NAME = "SHA256SUMS.txt"


class ReleaseError(RuntimeError):
    """A release invariant was violated."""


# --------------------------------------------------------------------------- #
# Version discovery and consistency
# --------------------------------------------------------------------------- #


def read_source_version() -> str:
    text = CONSTANTS_PATH.read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION\s*:\s*str\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise ReleaseError(f"Could not find APP_VERSION in {CONSTANTS_PATH}")
    return match.group(1)


def check_version_consistency(version: str) -> list[str]:
    """Every place that records the version must agree with ``constants.py``."""
    problems: list[str] = []

    pyproject = PYPROJECT_PATH.read_text(encoding="utf-8")
    if not re.search(rf'^version\s*=\s*"{re.escape(version)}"$', pyproject, re.MULTILINE):
        problems.append(f'pyproject.toml does not declare version = "{version}"')

    version_info = VERSION_INFO_PATH.read_text(encoding="utf-8")
    numeric = tuple(int(part) for part in version.split(".")) + (0,)
    dotted = ".".join(str(part) for part in numeric[:4])
    compact = version_info.replace(" ", "")
    if f"filevers={numeric[:4]}".replace(" ", "") not in compact:
        problems.append(f"packaging/version_info.txt filevers is not {numeric[:4]}")
    if f"'{dotted}'" not in version_info:
        problems.append(f"packaging/version_info.txt FileVersion is not {dotted}")

    iss = ISS_PATH.read_text(encoding="utf-8")
    if f'#define MyAppVersion "{version}"' not in iss:
        problems.append(f'packaging/desktop_buddy.iss MyAppVersion is not "{version}"')

    return problems


# --------------------------------------------------------------------------- #
# Hashing and size accounting
# --------------------------------------------------------------------------- #


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def directory_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def find_installer(version: str) -> Path:
    expected = INSTALLER_DIR / f"DesktopBuddy-Setup-{version}-win64.exe"
    if not expected.is_file():
        raise ReleaseError(
            f"Installer not found: {expected}\n"
            "Build it first:  python scripts/build_windows.py --mode onedir --build-installer"
        )
    return expected


# --------------------------------------------------------------------------- #
# Manifest
# --------------------------------------------------------------------------- #


def build_manifest(
    *,
    version: str,
    installer: Path,
    release_date: str,
    host: str,
    repository: str | None,
) -> dict:
    digest = sha256_file(installer)
    tag = f"v{version}"
    installed_bytes = directory_size(ONEDIR_DIR) if ONEDIR_DIR.is_dir() else None

    if host == "github":
        if not repository:
            raise ReleaseError("--host github requires --repository owner/name")
        release_url: str | None = f"https://github.com/{repository}/releases/tag/{tag}"
        download_url: str = (
            f"https://github.com/{repository}/releases/download/{tag}/{installer.name}"
        )
    else:
        release_url = f"https://github.com/{repository}/releases/tag/{tag}" if repository else None
        download_url = f"/downloads/{installer.name}"

    return {
        "schemaVersion": 1,
        "status": "available",
        "version": version,
        "releaseTag": tag,
        "releaseDate": release_date,
        "platform": "windows-x64",
        "platformLabel": "Windows 10 & 11 · 64-bit",
        "installerFilename": installer.name,
        "installerBytes": installer.stat().st_size,
        "installerSha256": digest,
        "installedBytes": installed_bytes,
        "host": host,
        "downloadUrl": download_url,
        "releaseUrl": release_url,
        "repositoryUrl": f"https://github.com/{repository}" if repository else None,
        "codeSigned": False,
    }


def write_bundle(manifest: dict, installer: Path) -> Path:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(installer, RELEASE_DIR / installer.name)
    (RELEASE_DIR / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (RELEASE_DIR / CHECKSUMS_NAME).write_text(
        f"{manifest['installerSha256']}  {installer.name}\n", encoding="utf-8"
    )
    return RELEASE_DIR


def publish_to_site(site_root: Path, manifest: dict, installer: Path) -> Path:
    """Copy the installer and manifest into the website repository."""
    if not (site_root / "package.json").is_file():
        raise ReleaseError(f"{site_root} does not look like the website repository")

    downloads = site_root / "public" / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)

    # Remove previous installers so the deployed site never serves a stale build.
    for stale in downloads.glob("*.exe"):
        if stale.name != installer.name:
            stale.unlink()

    target = downloads / installer.name
    shutil.copy2(installer, target)

    copied_digest = sha256_file(target)
    if copied_digest != manifest["installerSha256"]:
        raise ReleaseError(f"Copy corrupted: {target} hashes to {copied_digest}")

    manifest["downloadUrl"] = f"/downloads/{installer.name}"

    (site_root / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return target


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #


def print_summary(manifest: dict, bundle: Path | None) -> None:
    print()
    print("Desktop Buddy release")
    print(f"  version    {manifest['version']} ({manifest['releaseTag']})")
    print(f"  installer  {manifest['installerFilename']}")
    print(f"  size       {manifest['installerBytes']:,} bytes")
    print(f"  sha256     {manifest['installerSha256']}")
    print(f"  host       {manifest['host']}")
    print(f"  download   {manifest['downloadUrl']}")
    if manifest.get("releaseUrl"):
        print(f"  release    {manifest['releaseUrl']}")
    if bundle is not None:
        print(f"  bundle     {bundle}")
    print()


def print_github_command(manifest: dict, repository: str, bundle: Path) -> None:
    print("Publish with the GitHub CLI (run only when you intend to publish):")
    print()
    print(f"  gh release create {manifest['releaseTag']} \\")
    print(f'    "{bundle / manifest["installerFilename"]}" \\')
    print(f'    "{bundle / CHECKSUMS_NAME}" \\')
    print(f"    --repo {repository} \\")
    print(f'    --title "Desktop Buddy {manifest["version"]}" \\')
    print(f'    --notes "Unsigned Windows build. SHA-256: {manifest["installerSha256"]}"')
    print()


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify version consistency (and an existing installer) without building.",
    )
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Reuse the existing dist/installer build instead of running PyInstaller.",
    )
    parser.add_argument(
        "--site",
        type=Path,
        default=None,
        help="Website repository to publish the installer and manifest into.",
    )
    parser.add_argument(
        "--host",
        choices=("static", "github"),
        default="static",
        help="Where the installer is served from (default: static, i.e. this website).",
    )
    parser.add_argument(
        "--repository",
        default=None,
        help="GitHub repository as owner/name, used for release links.",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Release date as YYYY-MM-DD (default: today).",
    )
    parser.add_argument(
        "--print-gh-command",
        action="store_true",
        help="Print the exact gh command that would publish the release.",
    )
    args = parser.parse_args(argv)

    try:
        version = read_source_version()
        problems = check_version_consistency(version)
        if problems:
            print("Version metadata is inconsistent:", file=sys.stderr)
            for problem in problems:
                print(f"  - {problem}", file=sys.stderr)
            return 2
        print(
            f"[ok] version {version} is consistent across constants, pyproject, "
            "version_info and the installer script"
        )

        if args.check:
            try:
                installer = find_installer(version)
            except ReleaseError:
                print(
                    "[info] no installer built yet for this version; metadata checks passed.",
                    file=sys.stderr,
                )
                return 0
            manifest = build_manifest(
                version=version,
                installer=installer,
                release_date=args.date or date.today().isoformat(),
                host=args.host,
                repository=args.repository,
            )
            print_summary(manifest, None)
            return 0

        if not args.skip_build:
            cmd = [
                sys.executable,
                str(REPO_ROOT / "scripts" / "build_windows.py"),
                "--mode",
                "onedir",
                "--build-installer",
            ]
            print(f"[build] {' '.join(cmd)}")
            result = subprocess.run(cmd, cwd=str(REPO_ROOT), check=False)
            if result.returncode != 0:
                print(
                    "[error] Packaging failed. If the Inno Setup compiler is missing, install "
                    "Inno Setup 6 or 7 and retry.",
                    file=sys.stderr,
                )
                return result.returncode

        installer = find_installer(version)
        manifest = build_manifest(
            version=version,
            installer=installer,
            release_date=args.date or date.today().isoformat(),
            host=args.host,
            repository=args.repository,
        )
        bundle = write_bundle(manifest, installer)

        if args.site is not None:
            site_root = args.site.resolve()
            target = publish_to_site(site_root, manifest, installer)
            manifest = json.loads((site_root / MANIFEST_NAME).read_text(encoding="utf-8"))
            print(f"[ok] website updated: {target}")

        print_summary(manifest, bundle)

        if args.print_gh_command:
            if not args.repository:
                print(
                    "[info] pass --repository owner/name to print the publish command.",
                    file=sys.stderr,
                )
            else:
                print_github_command(manifest, args.repository, bundle)
        return 0

    except ReleaseError as error:
        print(f"[error] {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
