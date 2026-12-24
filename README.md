# Desktop Buddy

A lightweight, customizable Windows desktop companion application built with Python and PySide6.

## Product Vision

Desktop Buddy is designed to become an approachable, resource-conscious Windows desktop companion that stays responsive, stores user state cleanly in Windows user-data folders, and packages cleanly for end users through PyInstaller and Inno Setup.

## Current Development Status

**Current Phase:** Phase 11 — Standalone Windows Packaging & Installer (Executable Built & Verified; Per-User Installer Compiled & Validated with Inno Setup 7.1.1)

Desktop Buddy now includes Phases 01–10 and **Phase 11 Windows Packaging**: configuration/logging foundation, frameless always-on-top `BuddyWindow`, lazy 12-state character animation engine, 6-screen onboarding, contextual interaction menu + `SpeechBubble`, two-way offline `BuddyChatWindow` with **I'm busy**, 10-mood lifecycle, header-only Raw Input typing sync, companion utilities (`Timer` & `Alarm`, `Focus`, `Tasks`, `Breaks & DND`), 5 full-parity built-in companions (**Mochi**, **Byte**, **Bubbles**, **Boo**, **cutie gadhi**) + `.zip` custom importer, 7-section **Settings, Privacy & Local Backup/Restore** (`SETTINGS_SCHEMA_VERSION = 2`), per-user Windows HKCU Run startup, System Tray lifecycle, `QLocalServer` single-instance guard, tray notifications & non-blocking chimes, **multi-resolution Windows app icon (`assets/icons/desktop_buddy.ico`), frozen `sys._MEIPASS` resource resolution, reproducible PyInstaller `.spec` (`onedir` & `onefile`), per-user Inno Setup 6/7 `.iss` installer script (compiled & validated `DesktopBuddy-Setup-0.1.4-win64.exe`), and release guide (`docs/PACKAGING_AND_RELEASE.md`)**.

## Technology Stack

- **Language:** Python 3.12
- **GUI Framework:** PySide6 (`>=6.7,<7.0`)
- **Configuration:** JSON stored in user application data (`%LOCALAPPDATA%/DesktopBuddy/settings.json`)
- **Logging:** Python standard library `logging` with `RotatingFileHandler`
- **Database Readiness:** Python 3.12 built-in `sqlite3` (no schema or database features added in Phase 01)
- **Testing:** `pytest` (`>=8.0,<10.0`)
- **Packaging:** PyInstaller (`>=6.0,<7.0`, `packaging/desktop_buddy.spec` + `scripts/build_windows.py`) & Inno Setup 6 (`packaging/desktop_buddy.iss`; see `docs/PACKAGING_AND_RELEASE.md`)

## Development Setup

1. Ensure **Python 3.12** is installed.
2. Create and activate a virtual environment from the repository root:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install the application and development dependencies (`pytest`):

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -e ".[dev]"
   ```

   Alternatively, install runtime dependencies only via `requirements.txt` and `pytest` separately:

   ```powershell
   python -m pip install -r requirements.txt
   python -m pip install pytest
   ```

## Launching the Application

From an activated virtual environment:

```powershell
python -m desktop_buddy.main
```

Or via the installed GUI script entry point:

```powershell
desktop-buddy
```

On first launch on Windows, Desktop Buddy automatically creates `%LOCALAPPDATA%\DesktopBuddy\settings.json` and `%LOCALAPPDATA%\DesktopBuddy\logs\desktop_buddy.log`, and launches the animated **Mochi** floating companion near the bottom-right corner of the primary monitor.

To preview all Phase 03 animation states during development:

```powershell
python scripts/preview_animations.py
```

## Running Tests

Execute the full test suite from the repository root:

```powershell
python -m pytest
```

Tests run Qt in `offscreen` mode and use isolated `tmp_path` directories so the current user's personal configuration and logs are never modified.

## Character Collection & Custom Packs

Desktop Buddy ships with five built-in companions sharing one lightweight animation & personality engine:

- **Mochi** (`default_buddy`): Warm, playful little desktop cat (default buddy, balanced `1.0` scale).
- **Byte** (`byte`): Clever retro robot with crisp focus-sprint replies (`1.0` scale, includes `watching`).
- **Bubbles** (`bubbles`): Cheerful glossy aqua slime (`0.95` scale, includes `hugging`).
- **Boo** (`boo`): Gentle, quiet moonlight ghost for calm company (`0.95` scale, includes `listening`).
- **cutie gadhi** (`cutie_gadhi`): Gentle handmade crocheted pink octopus companion (`1.0` scale, all 12 canonical animation states extracted cleanly from `assets/source_art/cutie_gadhi/cutie_gadhi_sprite_sheet.jpg`).

Click your buddy and select **Switch Buddy...** (or pick directly during onboarding) to preview animations, switch buddies at runtime without losing your saved nickname or active utilities, or import custom `.zip` character packs into `%LOCALAPPDATA%\DesktopBuddy\characters\<character_id>\`.

### Custom Character Pack Structure

Package a `.zip` containing either files at the archive root or a single `<character_id>/` folder with `character.json` (or `buddy.json`) and relative `.png`/`.gif` frames (`16x16` to `512x512` matching `canvas_width` x `canvas_height`):

```json
{
  "schema_version": 1,
  "character_id": "sprout",
  "display_name": "Sprout",
  "tagline": "Gentle garden buddy.",
  "description": "Custom little green sprout companion.",
  "author": "Creator",
  "asset_version": "1.0.0",
  "canvas_width": 128,
  "canvas_height": 128,
  "default_scale": 1.0,
  "default_animation": "idle",
  "supported_states": ["idle", "happy", "thinking", "sleeping", "talking", "excited"],
  "animations": {
    "idle": { "frames": ["idle/frame_001.png"], "frame_duration_ms": 240, "loop": true }
  },
  "personality": {
    "traits": ["leafy", "gentle"],
    "tone_summary": "Calm garden encouragement.",
    "responses": { "pet": ["Leaf wiggle! Thanks, {user_or_friend}!"] }
  }
}
```

Mandatory states: `idle`, `happy`, `thinking`, `sleeping`, `talking`, `excited` (each listed state needs a corresponding entry in `animations`). Optional states (`typing`, `watching`, `sad`, `walking`, `hugging`, `listening`) fall back cleanly via `state_fallbacks` or semantic chains. Imports reject path traversal (`..`, drive/UNC paths), symlinks, encrypted archives, disguised non-image binaries, archives over `15 MiB` compressed / `32 MiB` extracted, unreferenced files, and duplicate IDs. Built-in or currently active buddies cannot be removed while active.

## Settings, Privacy, Backups & Safe Reset

Click your buddy and select **Settings...** to open the 7-section settings window (`General`, `Appearance`, `Interaction`, `Activity & Focus`, `Notifications`, `Privacy & Data`, `About`):

- **Schema v2 & Migrations:** Stored in `%LOCALAPPDATA%\DesktopBuddy\settings.json` (`SETTINGS_SCHEMA_VERSION = 2`) with atomic writes, automatic in-memory `v0`/`v1 -> v2` migration, pre-upgrade `.bak` backups, and safe handling of newer future files.
- **Windows Integration (`Start with Windows`, Tray, Single Instance, Notifications & Chime):** Registers/removes per-user `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`Desktop Buddy`) with zero admin rights (honoring path changes and honest error status), provides System Tray hide/restore/pause/exit controls while keeping active countdown timers, alarms, and focus sessions alive when hidden, wakes existing instances via `QLocalServer`/`QLocalSocket`, and delivers Windows tray alerts plus non-blocking PCM chimes respecting DND, Quiet Hours, and Busy Mode.
- **Privacy Promises & Controls:** Away-sleep awareness queries Win32 `GetLastInputInfo` idle duration only, and real-time typing detection reads strictly header-only (`RID_HEADER`, `dwType == RIM_TYPEKEYBOARD`) Raw Input timestamps — zero key codes, scan codes, keystrokes, screenshots, clipboard data, browser history, window titles, mouse coordinates, or cloud telemetry. Users can disable activity polling, typing mirror, proactive check-ins, or local conversation memory (`1–90` days retention) or clear conversation history at any time.
- **Verified Backup & Rollback Restore:** Exports a SHA-256 verified `.zip` (`BACKUP_FORMAT_VERSION = 1`, `backup_manifest.json` + `data/{settings.json,tasks.json,conversation_history.json,characters/...}` excluding logs and temp files). Restores validate paths, checksums, compatibility, and custom character frames before staging and automatically roll back prior data if replacement fails.
- **Scoped Confirmation-Guarded Reset:** Allows clearing tasks, conversation history, custom characters (safely switching back to **Mochi** if custom buddy is active), resetting settings sections/defaults, or resetting all personal AppData stores while protecting built-in assets and open logs.

## Living Companion Interactions & Two-Way Offline Chat

- **Distinct Reactions & Effects:** Selecting **Hello**, **Pet**, **Play**, **Hug**, or **Quick topics...** triggers character-tailored animation states and lightweight floating particles (`warm_wave`, `blush_pet`, `playful_hop`, `warm_hug`) while keeping core animations responsive.
- **Privacy-Safe Typing Mirror:** Windows Raw Input header-only inspection (`RID_HEADER`, `dwType == RIM_TYPEKEYBOARD`, zero key codes/characters/mouse triggers) paired with real-time cadence filtering transitions all 5 buddies synchronously during sustained typing (`cutie gadhi -> typing` native; `Mochi -> thinking`; `Byte -> watching`; `Bubbles -> thinking`; `Boo -> listening` + keystroke sparkle pulse) without reacting to mouse clicks or single taps, and stops within ~0.8 s when typing ends (Chat input uses Qt `textEdited`).
- **Mood Lifecycle & Two-Way Chat:** Companions express 10 dynamic moods (`happy`, `excited`, `curious`, `calm`, `shy`, `sleepy`, `bored`, `sad`, `playful`, `frustrated`). Click **Chat with `<name>`** for an offline two-way conversation window with mood badge, starter chips, gentle 3-stage unanswered progression (quietly suppressed during Sleep/Focus/DND/Quiet hours), and an **"I'm busy right now"** drawer (`5`, `10`, `15`, `30`, `60` min, or `Until I turn it off`) that pauses interruptions and clears smoothly without message backlogs.

## Releasing a Windows Build

Packaging is scripted end to end. With `.venv` active and Inno Setup 6 or 7 installed:

```powershell
python scripts\publish_release.py --site ..\Desktop-Buddy-Website
```

That builds `dist\onedir\Desktop Buddy\`, compiles
`dist\installer\DesktopBuddy-Setup-<version>-win64.exe`, writes its SHA-256 and a
`release.manifest.json`, and copies the installer plus manifest into the website
repository, where the deploy serves them. See
[docs/RELEASING.md](docs/RELEASING.md) for the full workflow (version bump, tag
releases) and [docs/PACKAGING_AND_RELEASE.md](docs/PACKAGING_AND_RELEASE.md) for
packaging internals.

## Standalone Personality Engine (Phase 11 Foundation)

Desktop Buddy includes an experimental, PySide6-independent TypeScript/Node.js personality engine under [`personality_engine/`](personality_engine/README.md) with multi-label intent analysis, trait mixing, dynamic mood state, non-explicit safety boundaries, and 8 JSON personality profiles (preserving `cutie_gadhi`). When Node.js is available locally, Python communicates with it via a persistent NDJSON stdio sidecar ([`node_bridge.py`](src/desktop_buddy/personality/node_bridge.py)), falling back automatically to the built-in Python `OfflineConversationEngine` if Node.js is unavailable or disabled. Optional online mode is currently **globally locked/paused** (`ONLINE_INTELLIGENCE_ENABLED = False`; see [`docs/GROQ_ONLINE_MODE.md`](docs/GROQ_ONLINE_MODE.md)), so Desktop Buddy operates 100% locally offline. Note: `packaging/desktop_buddy.spec` does not bundle Node.js into standalone Windows installers; see [`personality_engine/README.md`](personality_engine/README.md) for architecture, build/test commands (`npm run typecheck`, `npm test`), and packaging status.

