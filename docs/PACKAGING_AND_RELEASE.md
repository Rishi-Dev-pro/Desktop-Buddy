# Desktop Buddy — Windows Packaging & Release Guide

## 1. Packaging Strategy

- **Application Bundler:** PyInstaller (`>=6.0,<7.0`, reproducible via [desktop_buddy.spec](../packaging/desktop_buddy.spec)).
  - **Primary layout (`onedir`):** Fast startup without extracting binaries into `%TEMP%\_MEI*`, deterministic layout alongside `_internal\`, and clean per-user Inno Setup installation under `%LOCALAPPDATA%\Programs\Desktop Buddy\`.
  - **Runtime Payloads Bundled:**
    - All **18 companions**: `assets\characters\` (5 classic packs), `assets\expansion\` (13 expansion fallback packs), `assets\redesign_rigs\` (13 layered 2.5D redesigned chibi rigs), and `assets\icons\` (`desktop_buddy.ico`, `desktop_buddy.png`).
    - **TypeScript Personality Engine + Node.js runtime:** Compiled JS output (`personality_engine\dist\src\`), `personality_engine\package.json`, `personality_engine\personalities\*.json`, and standalone `runtime\node\node.exe` so users never need manual Node.js or Python installations (with automatic Python `OfflineConversationEngine` fallback if `node.exe` is unavailable).
    - **Offline Windows TTS:** `PySide6.QtTextToSpeech` + `Qt6TextToSpeech.dll` + Windows `winrt` and `sapi` text-to-speech plugins (`qtexttospeech_winrt.dll`, `qtexttospeech_sapi.dll`). Graceful fallback keeps text chat working if Windows has zero installed voices.
  - Heavy unused Qt/dev payloads (`QtWebEngine*`, `QtPdf*`, `QtQml`, `QtQuick*`, `Qt3D*`, `QtMultimedia*`, `QtSql`, `QtTest`, `pytest`, `hypothesis`, `tkinter`, `source_art/`, `redesign_prototypes/`, `tests/`) remain excluded cleanly.
- **Portable Distribution (`portable` ZIP):** `dist\portable\DesktopBuddy-Portable-2.0.0-win64.zip` packages the verified `onedir` bundle cleanly for extract-and-run portable Windows usage.
- **Windows Installer:** Inno Setup 6 or 7 (`ISCC.exe` using [desktop_buddy.iss](../packaging/desktop_buddy.iss); `scripts/build_windows.py` auto-detects the compiler on `PATH` or in standard Inno Setup 6/7 install directories).
  - Installs per-user (`PrivilegesRequired=lowest`, zero administrator elevation required) to `%LOCALAPPDATA%\Programs\Desktop Buddy\`.
  - Separates read-only application binaries completely from writable user data under `%LOCALAPPDATA%\DesktopBuddy\` (`settings.json`, `relationship_state.json`, `companion_memory.json`, `tasks.json`, `conversation_history.json`, custom characters, backups, `logs\`, and cached completion chime WAV).
  - Upgrades and silent uninstalls preserve `%LOCALAPPDATA%\DesktopBuddy\` automatically; interactive uninstall explicitly asks (default **No** / Keep) whether the user wants to remove saved user data.
  - Optional `Start Desktop Buddy automatically` task writes HKCU `Run` with `noerror` so endpoint AV/policy blocks never abort installation.

---

## 2. Artifact Naming Convention & Version Metadata

- **Version Source:** [constants.py](../src/desktop_buddy/core/constants.py) (`APP_VERSION = "2.0.0"`), [pyproject.toml](../pyproject.toml), [version_info.txt](../packaging/version_info.txt), and [desktop_buddy.iss](../packaging/desktop_buddy.iss).
- **Executable:** `dist\onedir\Desktop Buddy\Desktop Buddy.exe`
- **Portable Archive:** `dist\portable\DesktopBuddy-Portable-2.0.0-win64.zip`
- **Installer:** `dist\installer\DesktopBuddy-Setup-2.0.0-win64.exe`
- **Release Bundle (`dist\release\`):** Installer `.exe`, portable `.zip`, `SHA256SUMS.txt`, and `release.manifest.json`.

---

## 3. Reproducible Build & Smoke Test Commands

From an activated `.venv` with `[build]` installed (`python -m pip install -e ".[dev,build]"`):

1. **Build TypeScript personality engine & generate app icons:**
   ```powershell
   Push-Location personality_engine; npm run build; Pop-Location
   .\.venv\Scripts\python.exe scripts\generate_app_icon.py
   ```
2. **Build one-folder bundle, portable ZIP, and Inno Setup installer:**
   ```powershell
   .\.venv\Scripts\python.exe scripts\build_windows.py --mode onedir --build-portable --build-installer
   ```
3. **Run frozen standalone smoke test (stripped PATH without Node/.venv, isolated LOCALAPPDATA):**
   ```powershell
   .\.venv\Scripts\python.exe scripts\smoke_test_frozen.py
   ```
4. **Assemble release bundle + SHA-256 checksums (never auto-publishes):**
   ```powershell
   .\.venv\Scripts\python.exe scripts\publish_release.py --skip-build --host github --repository Rishi-Dev-pro/Desktop-Buddy --print-gh-command
   ```

---

## 4. Code Signing & Windows SmartScreen Notice

- No Authenticode code-signing certificate is configured in this repository; **all executables, installer, and portable ZIP binaries are unsigned**.
- Windows Defender SmartScreen ("Windows protected your PC") and endpoint security shields may prompt or restrict unsigned binaries writing `HKCU\...\Run` until signed with a trusted organization or EV code-signing certificate.
- Never commit `.pfx`, `.p12`, `.snk`, private keys, or signing passwords into the repository.

---

## 5. GitHub Release Workflow

Tag-driven CI lives in [release.yml](../.github/workflows/release.yml) and runs on `windows-latest`:
1. Sets up Python 3.12 and Node.js 24, builds & tests `personality_engine`.
2. Runs packaging, frozen, voice, and release tooling tests.
3. Validates `v<APP_VERSION>` consistency (`publish_release.py --check --check-tag`).
4. Installs Inno Setup, compiles PyInstaller `onedir` bundle + portable ZIP + installer `.exe`.
5. Executes `scripts/smoke_test_frozen.py` against the compiled frozen `Desktop Buddy.exe`.
6. Uploads workflow artifacts and attaches the `.exe` installer, `.zip` portable package, and `SHA256SUMS.txt` to the GitHub Release (manually triggered via pushed `v<APP_VERSION>` tag or `workflow_dispatch`).

See [CHANGELOG.md](../CHANGELOG.md) and [RELEASING.md](RELEASING.md) for version bump checklists.
