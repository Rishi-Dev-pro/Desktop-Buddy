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
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
CONSTANTS_PATH = REPO_ROOT / "src" / "desktop_buddy" / "core" / "constants.py"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
VERSION_INFO_PATH = REPO_ROOT / "packaging" / "version_info.txt"
ISS_PATH = REPO_ROOT / "packaging" / "desktop_buddy.iss"
INSTALLER_DIR = REPO_ROOT / "dist" / "installer"
PORTABLE_DIR = REPO_ROOT / "dist" / "portable"
ONEDIR_DIR = REPO_ROOT / "dist" / "onedir" / "Desktop Buddy"
RELEASE_DIR = REPO_ROOT / "dist" / "release"

MANIFEST_NAME = "release.manifest.json"
CHECKSUMS_NAME = "SHA256SUMS.txt"

# Explicit allow-list for remote release URLs. Anything else (http, another
# host, javascript:, data:, credentials in the URL) is rejected.
ALLOWED_RELEASE_HOSTS: frozenset[str] = frozenset({"github.com"})
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
TAG_RE = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
INSTALLER_NAME_RE = re.compile(
    r"^DesktopBuddy-Setup-(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)-win64\.exe$"
)
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")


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
    return validate_version(match.group(1))


def validate_version(version: str) -> str:
    """Require an exact, unadorned MAJOR.MINOR.PATCH version."""
    if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
        raise ReleaseError(
            f"APP_VERSION must be an exact MAJOR.MINOR.PATCH version, received {version!r}"
        )
    return version


def tag_matches_version(tag: str, version: str) -> bool:
    """True only when ``tag`` is exactly ``v<version>`` (no suffix or extra text)."""
    if not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
        return False
    if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
        return False
    return tag == f"v{version}"


def validate_installer_filename(name: str) -> str:
    """Reject separators, traversal and any name the pipeline did not generate."""
    if not isinstance(name, str) or not INSTALLER_NAME_RE.fullmatch(name):
        raise ReleaseError(
            "Unsafe installer filename "
            f"{name!r}: expected DesktopBuddy-Setup-<major>.<minor>.<patch>-win64.exe"
        )
    if "/" in name or "\\" in name or ".." in name:
        raise ReleaseError(f"Unsafe installer filename (separators or traversal): {name!r}")
    return name


def validate_repository(repository: str) -> str:
    """Accept only a plain GitHub ``owner/name`` slug."""
    if not isinstance(repository, str) or not REPOSITORY_RE.fullmatch(repository):
        raise ReleaseError(
            f"Invalid GitHub repository {repository!r}: expected 'owner/name' "
            "with no path separators"
        )
    return repository


def is_allowed_release_url(url: str) -> bool:
    """Allow site-relative download paths and HTTPS on the explicit host allow-list."""
    if not isinstance(url, str) or not url:
        return False
    if any(character.isspace() for character in url) or "\\" in url:
        return False
    if url.startswith("/downloads/"):
        remainder = url[len("/downloads/") :]
        return bool(remainder) and "/" not in remainder and ".." not in remainder
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_RELEASE_HOSTS:
        return False
    return not (parsed.username or parsed.password)


def validate_release_url(url: str | None, *, field: str) -> str | None:
    if url is None:
        return None
    if not is_allowed_release_url(url):
        raise ReleaseError(
            f"{field} must be HTTPS on the allow-list {sorted(ALLOWED_RELEASE_HOSTS)} "
            f"or a site-relative /downloads/ path, received {url!r}"
        )
    return url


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
    validate_version(version)
    expected = INSTALLER_DIR / f"DesktopBuddy-Setup-{version}-win64.exe"
    validate_installer_filename(expected.name)
    if not expected.is_file():
        raise ReleaseError(
            f"Installer not found: {expected}\n"
            "Build it first:  python scripts/build_windows.py --mode onedir --build-installer"
        )
    return expected


def find_portable_zip(version: str) -> Path | None:
    validate_version(version)
    expected = PORTABLE_DIR / f"DesktopBuddy-Portable-{version}-win64.zip"
    return expected if expected.is_file() else None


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
    portable_zip: Path | None = None,
) -> dict:
    version = validate_version(version)
    installer_name = validate_installer_filename(installer.name)
    if repository is not None:
        validate_repository(repository)

    digest = sha256_file(installer)
    tag = f"v{version}"
    installed_bytes = directory_size(ONEDIR_DIR) if ONEDIR_DIR.is_dir() else None

    if host == "github":
        if not repository:
            raise ReleaseError("--host github requires --repository owner/name")
        release_url: str | None = f"https://github.com/{repository}/releases/tag/{tag}"
        download_url: str = (
            f"https://github.com/{repository}/releases/download/{tag}/{installer_name}"
        )
    else:
        release_url = f"https://github.com/{repository}/releases/tag/{tag}" if repository else None
        download_url = f"/downloads/{installer_name}"

    validate_release_url(download_url, field="downloadUrl")
    validate_release_url(release_url, field="releaseUrl")
    repository_url = f"https://github.com/{repository}" if repository else None
    validate_release_url(repository_url, field="repositoryUrl")

    manifest: dict = {
        "schemaVersion": 1,
        "status": "available",
        "version": version,
        "edition": "Christmas × Demon Slayer Edition",
        "releaseTitle": f"Desktop Buddy v{version} — Christmas × Demon Slayer Edition",
        "releaseTag": tag,
        "releaseDate": release_date,
        "platform": "windows-x64",
        "platformLabel": "Windows 10 & 11 · 64-bit",
        "installerFilename": installer_name,
        "installerBytes": installer.stat().st_size,
        "installerSha256": digest,
        "installedBytes": installed_bytes,
        "host": host,
        "downloadUrl": download_url,
        "releaseUrl": release_url,
        "repositoryUrl": repository_url,
        "codeSigned": False,
    }
    if portable_zip is not None and portable_zip.is_file():
        portable_digest = sha256_file(portable_zip)
        manifest["portableZipFilename"] = portable_zip.name
        manifest["portableZipBytes"] = portable_zip.stat().st_size
        manifest["portableZipSha256"] = portable_digest
        if host == "github" and repository:
            manifest["portableDownloadUrl"] = (
                f"https://github.com/{repository}/releases/download/{tag}/{portable_zip.name}"
            )
    return manifest


def write_bundle(
    manifest: dict,
    installer: Path,
    portable_zip: Path | None = None,
) -> Path:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    # Remove older release installers/archives so wildcard CI uploads never attach stale versions.
    for pattern in ("DesktopBuddy-Setup-*.exe", "DesktopBuddy-Portable-*.zip"):
        for stale in RELEASE_DIR.glob(pattern):
            if stale.name != installer.name and (portable_zip is None or stale.name != portable_zip.name):
                stale.unlink()
    shutil.copy2(installer, RELEASE_DIR / installer.name)
    checksum_lines = [f"{manifest['installerSha256']}  {installer.name}"]
    if portable_zip is not None and portable_zip.is_file() and "portableZipSha256" in manifest:
        shutil.copy2(portable_zip, RELEASE_DIR / portable_zip.name)
        checksum_lines.append(f"{manifest['portableZipSha256']}  {portable_zip.name}")
    (RELEASE_DIR / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (RELEASE_DIR / CHECKSUMS_NAME).write_text(
        "\n".join(checksum_lines) + "\n", encoding="utf-8"
    )
    return RELEASE_DIR


def publish_to_site(site_root: Path, manifest: dict, installer: Path) -> Path:
    """Copy the installer and manifest into the website repository."""
    site_root = site_root.resolve()
    if not (site_root / "package.json").is_file():
        raise ReleaseError(f"{site_root} does not look like the website repository")

    installer_name = validate_installer_filename(installer.name)
    downloads = (site_root / "public" / "downloads").resolve()
    downloads.mkdir(parents=True, exist_ok=True)

    # Remove previous installers so the deployed site never serves a stale build.
    for stale in downloads.glob("*.exe"):
        if stale.name != installer_name:
            stale.unlink()

    target = downloads / installer_name
    if target.parent != downloads:
        raise ReleaseError(f"Refusing to write outside {downloads}: {target}")

    shutil.copy2(installer, target)

    copied_digest = sha256_file(target)
    if copied_digest != manifest["installerSha256"]:
        raise ReleaseError(f"Copy corrupted: {target} hashes to {copied_digest}")

    manifest["downloadUrl"] = validate_release_url(
        f"/downloads/{installer_name}", field="downloadUrl"
    )

    (site_root / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return target


def withdraw_site_release(site_root: Path) -> list[str]:
    """Mark the website release withdrawn and delete every downloadable installer."""
    site_root = site_root.resolve()
    if not (site_root / "package.json").is_file():
        raise ReleaseError(f"{site_root} does not look like the website repository")

    manifest_path = site_root / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ReleaseError(f"Cannot read {manifest_path}: {error}") from error

    if not isinstance(manifest, dict):
        raise ReleaseError(f"{manifest_path} must contain a JSON object")

    manifest["status"] = "withdrawn"
    manifest["downloadUrl"] = None

    removed: list[str] = []
    downloads = (site_root / "public" / "downloads").resolve()
    if downloads.is_dir():
        for exe in sorted(downloads.glob("*.exe")):
            if exe.parent != downloads:
                raise ReleaseError(f"Refusing to delete outside {downloads}: {exe}")
            exe.unlink()
            removed.append(exe.name)

    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return removed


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
    if manifest.get("portableZipFilename"):
        print(f"  portable   {manifest['portableZipFilename']}")
        print(f"  sha256     {manifest['portableZipSha256']}")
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
    if manifest.get("portableZipFilename"):
        print(f'    "{bundle / manifest["portableZipFilename"]}" \\')
    print(f'    "{bundle / CHECKSUMS_NAME}" \\')
    print(f"    --repo {repository} \\")
    title = manifest.get("releaseTitle") or f"Desktop Buddy v{manifest['version']}"
    print(f'    --title "{title}" \\')
    print(f'    --notes "Unsigned Windows release ({title}). Verify checksums with SHA256SUMS.txt."')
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
    parser.add_argument(
        "--check-tag",
        default=None,
        metavar="TAG",
        help="Require a git tag of the form v<APP_VERSION> (used by CI).",
    )
    parser.add_argument(
        "--withdraw",
        action="store_true",
        help="Mark the website release withdrawn and delete its downloadable installer.",
    )
    args = parser.parse_args(argv)

    try:
        version = read_source_version()
        if args.check_tag is not None and not tag_matches_version(args.check_tag, version):
            print(
                f"[error] Git tag {args.check_tag!r} does not match APP_VERSION "
                f"{version!r} (expected 'v{version}').",
                file=sys.stderr,
            )
            return 2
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

        if args.withdraw:
            if args.site is None:
                print("[error] --withdraw requires --site PATH", file=sys.stderr)
                return 2
            removed = withdraw_site_release(args.site)
            print(
                f"[ok] release withdrawn: {args.site} now has status 'withdrawn' "
                f"and {len(removed)} installer(s) removed."
            )
            return 0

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
                portable_zip=find_portable_zip(version),
            )
            print_summary(manifest, None)
            return 0

        if not args.skip_build:
            cmd = [
                sys.executable,
                str(REPO_ROOT / "scripts" / "build_windows.py"),
                "--mode",
                "onedir",
                "--build-portable",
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
        portable_zip = find_portable_zip(version)
        manifest = build_manifest(
            version=version,
            installer=installer,
            release_date=args.date or date.today().isoformat(),
            host=args.host,
            repository=args.repository,
            portable_zip=portable_zip,
        )
        bundle = write_bundle(manifest, installer, portable_zip=portable_zip)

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
