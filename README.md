# Desktop Buddy

A lightweight, customizable Windows desktop companion application built with Python and PySide6.

## Product Vision

Desktop Buddy is designed to become an approachable, resource-conscious Windows desktop companion that stays responsive, stores user state cleanly in Windows user-data folders, and packages cleanly for end users through PyInstaller and Inno Setup.

## Current Development Status

**Current Phase:** Phase 08 — Character Collection & Custom Imports (Completed)

Desktop Buddy now includes the Phases 01–08 stack: configuration/logging foundation, frameless always-on-top `BuddyWindow` with multi-monitor positioning, lazy 12-state character animation engine with semantic fallbacks, dynamic 6-screen onboarding, contextual interaction menu + non-activating `SpeechBubble` + per-character personality engine, privacy-preserving Win32 `GetLastInputInfo` desktop activity synchronization, lightweight companion utilities (`Timer` & `Alarm`, `Focus` Pomodoro sessions, local `%LOCALAPPDATA%\DesktopBuddy\tasks.json` daily task manager, and `Breaks & DND` reminders with quiet hours), and a 4-character built-in collection (**Mochi**, **Byte**, **Bubbles**, **Boo**) with an interactive **Companion Library** and security-hardened custom `.zip` character pack importer. Dedicated settings UI, system tray integration, OS startup registration, and installer packaging belong to Phase 09+.

## Technology Stack

- **Language:** Python 3.12
- **GUI Framework:** PySide6 (`>=6.7,<7.0`)
- **Configuration:** JSON stored in user application data (`%LOCALAPPDATA%/DesktopBuddy/settings.json`)
- **Logging:** Python standard library `logging` with `RotatingFileHandler`
- **Database Readiness:** Python 3.12 built-in `sqlite3` (no schema or database features added in Phase 01)
- **Testing:** `pytest` (`>=8.0,<10.0`)
- **Distribution Target:** Windows (planned future packaging via PyInstaller and Inno Setup)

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

Desktop Buddy ships with four built-in companions sharing one lightweight animation & personality engine:

- **Mochi** (`default_buddy`): Warm, playful little desktop cat (default buddy, balanced `1.0` scale).
- **Byte** (`byte`): Clever retro robot with crisp focus-sprint replies (`1.0` scale, includes `watching`).
- **Bubbles** (`bubbles`): Cheerful glossy aqua slime (`0.95` scale, includes `hugging`).
- **Boo** (`boo`): Gentle, quiet moonlight ghost for calm company (`0.95` scale, includes `listening`).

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
