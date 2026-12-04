# Project Progress

## Current Phase

**Phase 02 — Floating Desktop Buddy Engine** (Complete)

## Completed Tasks

### Phase 01 — Project Foundation
- [x] `src/`-layout Python 3.12 project structure, `pyproject.toml`, `requirements.txt`, and local Git setup.
- [x] Centralized constants (`constants.py`), platform-aware user data paths (`paths.py`), JSON `SettingsManager`, rotating logging (`logger.py`), temporary welcome `MainWindow`, and lifecycle orchestration.
- [x] Phase 01 unit tests and initial documentation.

### Phase 02 — Floating Desktop Buddy Engine
- [x] Added Phase 02 defaults (`always_on_top`, `buddy_visible`, `buddy_position`) and window sizing/margin constants in `src/desktop_buddy/core/constants.py`.
- [x] Created centered, zero-animation static placeholder widget `BuddySurface` in `src/desktop_buddy/ui/buddy_surface.py`.
- [x] Implemented frameless, transparent, always-on-top, non-activating `BuddyWindow` in `src/desktop_buddy/ui/buddy_window.py` (with explicit `WA_QuitOnClose=True`).
- [x] Implemented isolated multi-monitor positioning, taskbar-aware bottom-right startup placement, off-screen/disconnected-monitor recovery, and seam-safe drag clamping in `src/desktop_buddy/ui/positioning.py`.
- [x] Implemented smooth left-click cursor-offset dragging with drag threshold guard and release persistence in `BuddyWindow`.
- [x] Wired position persistence, `show_buddy()`, `hide_buddy()`, `toggle_buddy_visibility()`, `set_always_on_top()`, `close_buddy()`, and accidental-hide startup recovery into `ApplicationContext` and `run_application()`.
- [x] Added Phase 02 unit and regression tests in `tests/test_buddy_window.py`, `tests/test_positioning.py`, and `tests/test_application.py`.
- [x] Verified live Windows Qt (`windows` QPA) window flags/styles, transparent rendering, `QTest` dragging, hide/restore, standalone restart position persistence, and clean `WM_CLOSE` exit.
- [x] Updated `PROGRESS.md`, `ARCHITECTURE.md`, `DECISIONS.md`, and `README.md`.

## Pending Tasks

- [ ] Phase 03+: Character artwork/animations, character selection/import, onboarding, system tray integration, timers/activity hooks, SQLite persistence, and PyInstaller/Inno Setup packaging (explicitly deferred beyond Phase 02).

## Test Results

- `python -m py_compile` across 24 `.py` files (`src/` and `tests/`): **passed**.
- `python -m pytest`: **36 passed** (`test_application.py`: 10, `test_buddy_window.py`: 6, `test_config.py`: 7, `test_logging.py`: 4, `test_positioning.py`: 9) in Qt `offscreen` mode with isolated `tmp_path` directories.
- `%LOCALAPPDATA%/DesktopBuddy` remained untouched during automated tests.

## Live Windows Verification Results & Limitations

- Verified under the live Windows Qt platform plugin (`windows` QPA) on `\\.\DISPLAY1` (`1536x864`, `1536x816` available work area, `1.25` DPR):
  - `BuddyWindow` rendered at `(1352, 632)` (bottom-right with 24px margin) with `WS_CAPTION` absent, `WS_EX_TOPMOST` set, `WS_EX_TOOLWINDOW` set, and `WS_EX_LAYERED` set.
  - `BuddyWindow.grab()` confirmed transparent margins (`RGBA(0, 0, 0, 0)`) and centered visible static placeholder (`RGBA(37, 99, 235, 235)` at center).
  - `QTest` left-button drag moved the window smoothly to `(1232, 532)`; `hide_buddy()` / `show_buddy()` toggled Win32 `IsWindowVisible` cleanly; standalone `python -m desktop_buddy.main` restart restored `(1232, 532)` and exited cleanly with code `0` on `WM_CLOSE`.
- **Recorded Limitations:**
  - Only one physical monitor (`\\.\DISPLAY1`) was connected; multi-monitor layouts, negative coordinates, and monitor disconnection recovery were verified via unit tests simulating `ScreenBounds`, not multi-monitor hardware.
  - In the non-foreground agent execution context (`GetForegroundWindow() == 0`), DWM desktop-wide screen capture (`grabWindow(0)`) returns black and `user32.mouse_event` cannot drive the interactive user desktop, so interactive human mouse-dragging above live user windows and Alt+Tab app switching should be spot-checked on an unlocked desktop session.

## Next Phase

**Phase 03** (Not Started): Companion character rendering and animation system.
