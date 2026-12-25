# Releasing Desktop Buddy

`scripts/publish_release.py` is the single entry point. It builds, verifies,
hashes and records a release, and hands it to the website. Nothing is uploaded
and no GitHub Release is created automatically — that stays an explicit,
printed command.

## One command

```powershell
# from the repository root, with .venv active
python scripts/publish_release.py --site ..\Desktop-Buddy-Website
```

It performs, in order:

1. Reads `APP_VERSION` from `src/desktop_buddy/core/constants.py`.
2. Checks that `pyproject.toml`, `packaging/version_info.txt` and
   `packaging/desktop_buddy.iss` agree with it (exit code 2 on any mismatch).
3. Runs `scripts/build_windows.py --mode onedir --build-portable --build-installer`,
   which verifies all 18 companions, bundled TypeScript/Node runtime, offline TTS
   plugins, and compiles both the portable ZIP and Inno Setup installer.
4. Hashes `dist/installer/DesktopBuddy-Setup-<version>-win64.exe` and
   `dist/portable/DesktopBuddy-Portable-<version>-win64.zip` (SHA-256).
5. Writes `dist/release/` containing the installer `.exe`, portable `.zip`,
   `SHA256SUMS.txt` and `release.manifest.json`.
6. With `--site`, copies the installer into the website's
   `public/downloads/`, removes older installers there, re-hashes the copy, and
   writes the website's `release.manifest.json`.

## Options

| Flag | Purpose |
| --- | --- |
| `--check` | Version consistency only; reports the existing build if present. |
| `--skip-build` | Reuse `dist/installer/` instead of running PyInstaller. |
| `--site PATH` | Publish into the website repository. |
| `--host static\|github` | Where the installer is served from. Default `static`. |
| `--repository owner/name` | GitHub repository, for release links. |
| `--date YYYY-MM-DD` | Override the release date (default: today). |
| `--check-tag TAG` | Require `TAG` to equal `v<APP_VERSION>` exactly (used by CI). |
| `--withdraw` | With `--site`, mark the release withdrawn and delete its installer. |
| `--print-gh-command` | Print the exact `gh release create …` command. |

## Version bump checklist

Four files must change together; the script refuses to run if they disagree.

| File | Field |
| --- | --- |
| `src/desktop_buddy/core/constants.py` | `APP_VERSION` |
| `pyproject.toml` | `project.version` |
| `packaging/version_info.txt` | `filevers`, `prodvers`, `FileVersion`, `ProductVersion` |
| `packaging/desktop_buddy.iss` | `#define MyAppVersion` |

## Publishing on GitHub

Tag-driven CI lives in `.github/workflows/release.yml`. Pushing a `v*` tag
runs the test suite on a clean `windows-latest` runner, installs Inno Setup,
builds the installer, uploads the artefacts and attaches them to a GitHub
Release:

```bash
git tag v2.0.0
git push origin v2.0.0
```

The workflow refuses to build unless the pushed tag is exactly
`v<APP_VERSION>`; a tag such as `v0.2.0` on a `2.0.0` tree fails the job before
anything is built or published. Locally, `--check-tag v<version>` performs the
same check and `--print-gh-command` writes out the equivalent `gh` invocation so
the same release can be published by hand.

## Withdrawing a release

```powershell
python scripts/publish_release.py --withdraw --site ..\Desktop-Buddy-Website
```

This sets `status` to `withdrawn`, clears `downloadUrl`, and deletes every
`.exe` from the website's `public/downloads/` so a deep link cannot keep serving
a withdrawn installer. The website build refuses to pass while a withdrawn
manifest still ships an installer.

## What is never committed here

`dist/` and `build/` are ignored. Installers, PyInstaller caches and signing
material stay out of this repository; the single shipped installer is committed
to the website repository, where the deploy serves it.
