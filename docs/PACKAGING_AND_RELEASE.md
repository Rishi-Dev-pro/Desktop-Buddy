# Desktop Buddy — Windows Packaging & Release Guide

## 1. Packaging Strategy

- **Application Bundler:** PyInstaller (`>=6.0,<7.0`, reproducible via [desktop_buddy.spec](../packaging/desktop_buddy.spec)).
  - **Primary layout (`onedir`):** Fast startup without extracting binaries into `%TEMP%\_MEI*`, deterministic layout alongside `_internal\`, and clean per-user Inno Setup installation under `%LOCALAPPDATA%\Programs\Desktop Buddy\`.
  - **Secondary validation layout (`onefile`):** Supported by the same spec via `DESKTOP_BUDDY_BUILD_MODE=onefile` for standalone smoke verification.
  - Heavy unused Qt submodules (`QtWebEngine*`, `QtPdf*`, `QtQml`, `QtQuick*`, `Qt3D*`, `QtMultimedia*`, `QtSql`, `QtTest`, plus `pytest`, `hypothesis`, and `tkinter`) are excluded while keeping `QtCore`, `QtGui`, `QtWidgets`, `QtNetwork`, `platforms\qwindows.dll`, and image format plugins (`qgif`, `qico`, `qjpeg`).
- **Windows Installer:** Inno Setup 6 or 7 (`ISCC.exe` using [desktop_buddy.iss](../packaging/desktop_buddy.iss); `scripts/build_windows.py` auto-detects the compiler on `PATH` or in the standard Inno Setup 6/7 install directories).
  - Installs per-user (`PrivilegesRequired=lowest`, zero administrator elevation required) to `%LOCALAPPDATA%\Programs\Desktop Buddy\`.
  - Separates read-only application binaries completely from writable user data under `%LOCALAPPDATA%\DesktopBuddy\` (`settings.json`, `tasks.json`, `conversation_history.json`, custom characters, backups, `logs\`, and cached completion chime WAV).
  - Uninstalling removes installed binaries, shortcuts, and Desktop Buddy's own `HKCU\...\Run` entry (`Desktop Buddy` / `DesktopBuddy`), **preserving `%LOCALAPPDATA%\DesktopBuddy\` untouched**.
  - The optional `Start Desktop Buddy automatically` task writes its `HKCU\...\Run` value with the `noerror` flag: some hosts (endpoint AV / OS policy) deny an unsigned `setup.exe` write to that key, and a denied write is skipped instead of aborting and rolling back the installation. The task label names that permission dependency, and the in-app Settings → startup toggle remains the fallback that reports its own permission errors.

---

## 2. Artifact Naming Convention & Version Metadata

- **Version Source:** [constants.py](../src/desktop_buddy/core/constants.py) (`APP_VERSION = "0.1.0"`), [pyproject.toml](../pyproject.toml), [version_info.txt](../packaging/version_info.txt), and [desktop_buddy.iss](../packaging/desktop_buddy.iss).
- **Executable:** `dist\onedir\Desktop Buddy\Desktop Buddy.exe` (and standalone `dist\onefile\Desktop Buddy.exe`).
- **Installer:** `dist\installer\DesktopBuddy-Setup-0.1.0-win64.exe` (compiled with Inno Setup 7.1.1 on this host).

---

## 3. Reproducible Build Commands

From an activated `.venv` with `[build]` installed (`python -m pip install -e ".[build]"`):

1. **Generate/refresh app icons:**
   ```powershell
   .\.venv\Scripts\python.exe scripts\generate_app_icon.py
   ```
2. **Build & verify the one-folder bundle (`dist\onedir\Desktop Buddy\`):**
   ```powershell
   .\.venv\Scripts\python.exe scripts\build_windows.py --mode onedir
   ```
3. **Optional one-file executable build (`dist\onefile\Desktop Buddy.exe`):**
   ```powershell
   .\.venv\Scripts\python.exe scripts\build_windows.py --mode onefile
   ```
4. **Build Windows Installer (requires Inno Setup 6 or 7):**
   - Download & install **Inno Setup 6 or 7** (https://jrsoftware.org/isdl.php). `ISCC.exe` is auto-detected on `PATH` or in `Inno Setup 6` / `Inno Setup 7` under `Program Files (x86)`, `Program Files`, or `%LOCALAPPDATA%\Programs`.
   - Run:
     ```powershell
     .\.venv\Scripts\python.exe scripts\build_windows.py --mode onedir --build-installer
     ```

---

## 4. Code Signing & Windows SmartScreen Honesty Notice

- No Authenticode code-signing certificate is configured in this repository; **both `Desktop Buddy.exe` and `DesktopBuddy-Setup-0.1.0-win64.exe` are unsigned**.
- Windows Defender SmartScreen ("Windows protected your PC") and third-party antivirus startup shields may prompt or restrict unsigned binaries modifying `HKCU\...\Run` until the distributor signs binaries with a trusted organization or EV code-signing certificate.
- Never commit `.pfx`, `.p12`, `.snk`, private keys, or signing passwords into the repository.

---

## 5. Pre-Release Checklist

- [ ] Bump `APP_VERSION` consistently across `constants.py`, `pyproject.toml`, `packaging/version_info.txt`, and `packaging/desktop_buddy.iss`.
- [ ] Run `compileall`, `ruff`, and full `pytest` suite (`tests/` + `tests/test_packaging_and_frozen.py`).
- [ ] Run `scripts/build_windows.py --mode onedir` and confirm zero errors (all 5 built-in buddies + `cutie_gadhi/preview.png`, icons, `qwindows.dll`, `qgif/qico/qjpeg`, zero `tests/`, `.venv`, or `settings.json`).
- [ ] Smoke-test the built `Desktop Buddy.exe` from an external folder with stripped `PATH` (`VIRTUAL_ENV`/`.venv` absent) and isolated `LOCALAPPDATA`.
- [x] Compile `packaging/desktop_buddy.iss` via Inno Setup 6/7 (`ISCC.exe`) and verify install, upgrade, Start Menu shortcut (`com.desktopbuddy.desktop`), `--autostart`, and non-destructive uninstall on this host (a clean Windows VM check is still recommended before public release).
- [ ] Sign executables & installer externally using CI/organization key vault before public release.

---

## 6. Release Publication

`scripts/publish_release.py` wraps the steps above into one audited command: it
re-checks version consistency, builds the one-folder bundle and installer,
computes the SHA-256, writes `dist\release\` (installer + `SHA256SUMS.txt` +
`release.manifest.json`), and with `--site` copies the installer and manifest
into the website repository that serves the download.

```powershell
python scripts\publish_release.py --site ..\Desktop-Buddy-Website
python scripts\publish_release.py --check          # metadata only, no rebuild
python scripts\publish_release.py --check --check-tag v0.1.0   # CI tag guard
python scripts\publish_release.py --withdraw --site ..\Desktop-Buddy-Website
python scripts\publish_release.py --print-gh-command --repository owner/name
```

The command refuses non-exact `MAJOR.MINOR.PATCH` versions, a git tag that is
not `v<APP_VERSION>`, unsafe installer filenames, and any release URL outside
the explicit HTTPS allow-list (`github.com` and site-relative `/downloads/`
paths). `--withdraw` removes the downloadable installer as well as flipping the
status.

See [RELEASING.md](RELEASING.md) for flags, the version bump checklist and the
tag-driven GitHub Actions workflow (`.github/workflows/release.yml`).
