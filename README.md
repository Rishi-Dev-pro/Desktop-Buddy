# Desktop Buddy

A lightweight, customizable Windows desktop companion application built with Python and PySide6.

## Product Vision

Desktop Buddy is designed to become an approachable, resource-conscious Windows desktop companion that stays responsive, stores user state cleanly in Windows user-data folders, and packages cleanly for end users through PyInstaller and Inno Setup.

## Current Development Status

**Current Phase:** Phase 07 — Companion Utilities (Completed)

Desktop Buddy now includes the Phases 01–07 stack: configuration/logging foundation, frameless always-on-top `BuddyWindow` with multi-monitor positioning, lazy 7-state **Mochi** animation engine, 6-screen first-time onboarding, contextual interaction menu + non-activating `SpeechBubble` + Mochi personality engine, privacy-preserving Win32 `GetLastInputInfo` desktop activity synchronization, and lightweight companion utilities (`Timer` & `Alarm`, `Focus` Pomodoro sessions, local `%LOCALAPPDATA%\DesktopBuddy\tasks.json` daily task manager, and `Breaks & DND` reminders with quiet hours). Character collection imports, dedicated settings UI, system tray, and packaging belong to Phase 08+.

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
