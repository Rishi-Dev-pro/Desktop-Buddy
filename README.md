# Desktop Buddy

A lightweight, independent fan-made Windows desktop companion application built with Python and PySide6.

## Product Vision

Desktop Buddy is designed to become an approachable, resource-conscious Windows desktop companion that stays responsive, stores user state cleanly in Windows user-data folders, and packages cleanly for end users through PyInstaller and Inno Setup.

## Current Development Status

**Current Version:** `v2.0.0` — **Desktop Buddy — Christmas × Demon Slayer Edition** (Windows 10/11 Standalone Offline Release)

Desktop Buddy includes:
- **18 Built-in Companions:** 5 original companions (**Mochi**, **Byte**, **Bubbles**, **Boo**, **cutie gadhi**) + 13 redesigned 2.5D animated chibi companions (**Snowball**, **Steve**, **Shinobu**, **Mitsuri**, **Obanai**, **Giyu**, **Tanjiro**, **Nezuko**, **Yuki**, **Ginger**, **Peppermint**, **Lumi**, **Holly**), Character Library preview/switching, custom `.zip` pack import, and opt-in seasonal Christmas outfits (**OFF by default**).
- **Offline Conversational Intelligence:** Bundled TypeScript Personality Engine (`personality_engine`) + standalone Node runtime (`runtime/node/node.exe`) with automatic Python offline fallback (`ONLINE_INTELLIGENCE_ENABLED = False`, zero cloud calls or API keys).
- **Offline Windows Character Voices:** Native Windows OneCore/SAPI5 speech via `PySide6.QtTextToSpeech` with character-tuned voice profiles, manual Speak / Stop controls, and selectable automatic speech modes (`Off`, `Replies Only`, `All`).
- **Companion Workspace Utilities & Packaging:** Framing-free floating window, Winter Wonderland UI, non-overlapping popups, Timer & Alarm, Focus sessions, Tasks, Break Reminders / DND, System Tray lifecycle, PyInstaller `onedir` bundle (`Desktop Buddy.exe`), portable ZIP (`DesktopBuddy-Portable-2.0.0-win64.zip`), and per-user Inno Setup installer (`DesktopBuddy-Setup-2.0.0-win64.exe`). See [CHANGELOG.md](CHANGELOG.md), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), [docs/PACKAGING_AND_RELEASE.md](docs/PACKAGING_AND_RELEASE.md), and [docs/RELEASING.md](docs/RELEASING.md).

## Showcase Screenshots

- **13 Expansion Chibi Companions (Idle):** [screenshots/final_qa/all_13_character_idle.png](screenshots/final_qa/all_13_character_idle.png)
- **Opt-in Christmas Mode Active:** [screenshots/final_qa/all_13_christmas.png](screenshots/final_qa/all_13_christmas.png)
- **Non-Overlapping Interaction Menu & Speech Bubble:** [screenshots/phase18_1_review/01_menu_and_bubble_no_overlap.png](screenshots/phase18_1_review/01_menu_and_bubble_no_overlap.png)
- **Chat Window & Offline Voice Mode:** [screenshots/phase18_1_review/02_chat_voice_mode_and_dialogue.png](screenshots/phase18_1_review/02_chat_voice_mode_and_dialogue.png)

## Technology Stack

- **Language:** Python 3.12
- **GUI Framework:** PySide6 (`>=6.7,<7.0`)
- **Configuration:** JSON stored in user application data (`%LOCALAPPDATA%/DesktopBuddy/settings.json`)
- **Logging:** Python standard library `logging` with `RotatingFileHandler`
- **Database Readiness:** Python 3.12 built-in `sqlite3` (no schema or database features added in Phase 01)
- **Testing:** `pytest` (`>=8.0,<10.0`)
- **Packaging:** PyInstaller (`>=6.0,<7.0`, `packaging/desktop_buddy.spec` + `scripts/build_windows.py`) & Inno Setup 6 or 7 (`packaging/desktop_buddy.iss`; see [docs/PACKAGING_AND_RELEASE.md](docs/PACKAGING_AND_RELEASE.md))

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

Desktop Buddy v2.0.0 includes **18 built-in companions** sharing one offline animation & personality engine:

- **Original Five:** **Mochi** (`default_buddy`), **Byte** (`byte`), **Bubbles** (`bubbles`), **Boo** (`boo`), and **cutie gadhi** (`cutie_gadhi`).
- **Demon Slayer Tribute Chibi Collection:** **Shinobu Kocho** (`shinobu`), **Mitsuri Kanroji** (`mitsuri`), **Obanai Iguro** (`obanai`), **Giyu Tomioka** (`giyu`), **Tanjiro Kamado** (`tanjiro`), and **Nezuko Kamado** (`nezuko`).
- **Christmas & Original Collection:** **Snowball** (`snowman`), **Steve** (`minecraft_steve`), **Yuki** (`yuki`), **Ginger** (`ginger`), **Peppermint** (`peppermint`), **Lumi** (`lumi`), and **Holly** (`holly`).

> **Independent Fan-Made Application & IP Notice:** Desktop Buddy (`v2.0.0 — Christmas × Demon Slayer Edition`) is an independent, fan-made application distributed with all **18 companions**. The *Demon Slayer* and *Minecraft* companions are unofficial fan tributes inspired by their respective franchises and are **not** licensed by, sponsored by, affiliated with, or endorsed by Koyoharu Gotoge / Shueisha / Aniplex / ufotable or Mojang AB / Microsoft. No official studio assets or anime voicebanks are included. Open-source software licenses apply strictly to the software components and do **not** grant copyright or trademark rights to third-party fictional characters or artwork; rightsholders may request removal or replacement at any time. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for software licenses and IP notices.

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
- **Typing Mirror:** Windows Raw Input header-only inspection (`RID_HEADER`, `dwType == RIM_TYPEKEYBOARD`, zero key codes/characters/mouse triggers) paired with real-time cadence filtering animates companion typing reactions cleanly without reading keystrokes, and stops within ~0.8 s when typing ends.
- **Mood Lifecycle & Two-Way Chat:** Companions express 10 dynamic moods (`happy`, `excited`, `curious`, `calm`, `shy`, `sleepy`, `bored`, `sad`, `playful`, `frustrated`). Click **Chat with `<name>`** for an offline two-way conversation window with mood badge, starter chips, gentle 3-stage unanswered progression (quietly suppressed during Sleep/Focus/DND/Quiet hours), and an **"I'm busy right now"** drawer (`5`, `10`, `15`, `30`, `60` min, or `Until I turn it off`) that pauses interruptions and clears smoothly without message backlogs.

## Windows Installation, Portable Usage & Known Limitations

- **Windows Installer (`DesktopBuddy-Setup-2.0.0-win64.exe`):** Per-user Inno Setup installer requiring **no administrator privileges**. Installs application files to `%LOCALAPPDATA%\Programs\Desktop Buddy\` with optional Start Menu / Desktop shortcuts and optional `HKCU` logon auto-start. No system Python or Node.js installation is required.
- **Portable Archive (`DesktopBuddy-Portable-2.0.0-win64.zip`):** Extract the archive to any folder and launch `Desktop Buddy.exe` directly with no installer.
- **Data Storage & Uninstall Behaviour:** Settings, companion memory, relationship state, tasks, custom packs, backups, and logs are stored strictly in `%LOCALAPPDATA%\DesktopBuddy\` (never inside the install folder). Upgrades and silent uninstalls preserve `%LOCALAPPDATA%\DesktopBuddy\` automatically; interactive uninstall keeps your data by default and removes it only if you explicitly choose removal.
- **Offline Intelligence & Voices:** Conversation intelligence runs 100% offline via the bundled TypeScript Personality Engine (`personality_engine`) and bundled `node.exe` runtime (with automatic Python `OfflineConversationEngine` fallback). Character voices use installed Windows OneCore (`WinRT`) or `SAPI5` voices shaped by per-character pitch, rate, and cadence profiles — **not** official anime voice actors. If Windows has no installed speech voices, voice features degrade gracefully while text chat remains fully functional.
- **Known Limitations (Unsigned Binaries & Platform Scope):** Windows installer and portable executables are currently **unsigned** (`codeSigned: false`), so Windows Defender SmartScreen may display an "Unknown publisher" prompt ("More info" -> "Run anyway") on first run. Clean-VM interactive installer verification and zero-voice Windows environment hardware behavior have not been independently verified in a separate VM.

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

## Standalone Personality Engine

Desktop Buddy includes a PySide6-independent TypeScript/Node.js personality engine under [`personality_engine/`](personality_engine/README.md) with multi-label intent analysis, trait mixing, dynamic mood state, non-explicit safety boundaries, and 8 JSON personality profiles (preserving `cutie_gadhi`). `packaging/desktop_buddy.spec` bundles compiled engine output (`personality_engine/dist/src/`), personality JSON profiles, and the standalone `runtime/node/node.exe` binary into standalone Windows builds so Python communicates over a persistent NDJSON stdio sidecar ([`node_bridge.py`](src/desktop_buddy/personality/node_bridge.py)) without requiring a system Node.js install, falling back automatically to Python's offline `OfflineConversationEngine` if bundled Node.js is absent or disabled. Optional online mode remains **globally locked** (`ONLINE_INTELLIGENCE_ENABLED = False`; see [`docs/GROQ_ONLINE_MODE.md`](docs/GROQ_ONLINE_MODE.md)), so Desktop Buddy operates 100% locally offline; see [`personality_engine/README.md`](personality_engine/README.md) for TypeScript build/test commands (`npm run typecheck`, `npm test`).

