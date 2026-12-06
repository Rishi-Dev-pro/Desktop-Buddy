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
3. Runs `scripts/build_windows.py --mode onedir --build-installer`, which
   verifies the bundle contents and compiles the Inno Setup installer.
4. Hashes `dist/installer/DesktopBuddy-Setup-<version>-win64.exe` (SHA-256).
5. Writes `dist/release/` containing the installer, `SHA256SUMS.txt` and
   `release.manifest.json`.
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
git tag v0.1.0
git push origin v0.1.0
```

Locally, `--print-gh-command` writes out the equivalent `gh` invocation so the
same release can be published by hand.

## What is never committed here

`dist/` and `build/` are ignored. Installers, PyInstaller caches and signing
material stay out of this repository; the single shipped installer is committed
to the website repository, where the deploy serves it.
