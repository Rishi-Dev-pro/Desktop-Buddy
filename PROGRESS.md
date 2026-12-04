# Project Progress

## Current Phase

**Phase 04 — First-Time Onboarding** (Complete)

## Completed Tasks

### Phase 01 — Project Foundation
- [x] `src/`-layout Python 3.12 project structure, `pyproject.toml`, `requirements.txt`, and local Git setup.
- [x] Centralized constants, platform-aware user data paths, JSON `SettingsManager`, rotating logging, temporary welcome `MainWindow`, and lifecycle orchestration.

### Phase 02 — Floating Desktop Buddy Engine
- [x] Frameless, transparent, always-on-top, non-activating `BuddyWindow` with smooth dragging, multi-monitor positioning, position persistence, and show/hide lifecycle.

### Phase 03 — Character & Animation Engine
- [x] **Character asset format & loader (`src/desktop_buddy/characters/`):**
  - Implemented `CharacterManifest` and strict `character.json` validation (`manifest.py`) enforcing safe relative `.png` paths (no traversal, no scripts), positive dimensions/durations, and supported state consistency.
  - Implemented lazy, cached `CharacterAssetLoader` (`asset_loader.py`) validating image readability and canvas dimensions while sharing decoded `QPixmap` frames across states.
  - Implemented `registry.py` for discovering built-in character packs (`assets/characters/`).
- [x] **Reusable animation engine (`src/desktop_buddy/animation/`):**
  - Implemented `AnimationState`, `AnimationDefinition`, and `AnimationClip`.
  - Implemented single-`QTimer` `AnimationPlayer` supporting looping/non-looping playback, pause/resume, restart, speed multiplier, completion signals, and clean timer teardown.
  - Implemented UI-independent `AnimationController` with `idle` default, redundant-restart prevention, priority/interruption handling, automatic return to `idle` after temporary animations, and safe fallback on unsupported/broken states.
- [x] **Initial demonstration character — Mochi (`assets/characters/default_buddy/`):**
  - Created `character.json` and 28 original `256x256` transparent RGBA PNG frames across all 7 required states (4 distinct frames per state): `idle`, `happy`, `sad`, `thinking`, `sleeping`, `excited`, `talking`.
- [x] **Renderer & application integration:**
  - Updated `BuddySurface` (`ui/buddy_surface.py`) to render character frames centered with `KeepAspectRatio`, `SmoothTransformation`, DPR-aware scaled frame caching, transparent margins, and static vector fallback on missing frames.
  - Connected `BuddyWindow` (`ui/buddy_window.py`) and `ApplicationContext` (`core/application.py`) to load Mochi lazily at startup, pause/resume timers on hide/show, expose `set_animation_state()`, and clean up timers/caches on exit.
  - Added dev-only animation preview tool `scripts/preview_animations.py`.
- [x] Added Phase 03 test suites (`tests/test_characters.py`, `tests/test_animation_player.py`, `tests/test_animation_controller.py`, `tests/test_renderer.py`, and integration tests in `tests/test_application.py`).

### Phase 04 — First-Time Onboarding
- [x] **Onboarding profile & settings persistence (`src/desktop_buddy/onboarding/profile.py`, `core/constants.py`):**
  - Extended `DEFAULT_SETTINGS` with `onboarding_completed`, `user_name`, `character_id`, `character_display_name`, `start_with_windows`, and `interaction_preference` while keeping legacy Phase 01–03 config files compatible without unintended rewrites.
  - Implemented whitespace trimming, empty/overlong validation, interaction preference normalization, and Finish-only completion persistence while keeping `character_id` (`"default_buddy"`) distinct from `character_display_name` (`"Mochi"`).
- [x] **6-screen onboarding flow & UI (`src/desktop_buddy/onboarding/controller.py`, `screens.py`, `window.py`):**
  - Implemented `OnboardingController` managing the 6 onboarding steps (`Welcome`, `Your Name`, `Choose Your Buddy`, `Name Your Buddy`, `Basic Preferences`, `Meet Your Buddy`), Back navigation draft preservation, and inline validation feedback.
  - Built centered, warm-styled `OnboardingWindow` (`520x580`) with step indicator dots, keyboard Enter submission, subtle fade transitions, and live Mochi animated preview reusing `AnimationController` and `BuddySurface` with zero duplicate animation timers.
  - Added Screen 3 selection card (`Mochi (Selected)` plus disabled `More Buddies Soon` placeholder) and Screen 5 preferences (`start_with_windows` preference-only toggle without Registry edits, `always_on_top` toggle, and `quiet`/`balanced`/`very_interactive` options).
- [x] **First-launch application integration (`src/desktop_buddy/core/application.py`, `ui/buddy_window.py`):**
  - Updated `run_application()` and `ApplicationContext` to launch onboarding cleanly on first run (`onboarding_completed` not `True`), transition directly into floating `BuddyWindow` with applied preferences on Finish, skip onboarding cleanly for returning users, and leave `onboarding_completed = False` if dismissed early.
  - Added `BuddyWindow.set_display_name()` updating tooltip/accessible name while keeping `APP_NAME` (`"Desktop Buddy"`) intact as the window title.
- [x] Added Phase 04 automated test suites (`tests/test_onboarding_profile.py`, `tests/test_onboarding_flow.py`, and Phase 04 integration tests in `tests/test_application.py`).

## Pending Tasks

- [ ] Phase 05+: Custom character selection/imports, Windows OS startup registration honoring saved `start_with_windows`, proactive personality behavior honoring `interaction_preference`, keyboard activity hooks, timers, system tray integration, SQLite persistence, and PyInstaller/Inno Setup packaging (explicitly deferred beyond Phase 04).

## Automated Test Results

- `python -m compileall -q src tests`: **passed**.
- `python -m pytest`: **68 passed** (`test_animation_controller.py`: 5, `test_animation_player.py`: 5, `test_application.py`: 16, `test_buddy_window.py`: 6, `test_characters.py`: 6, `test_config.py`: 7, `test_logging.py`: 4, `test_onboarding_flow.py`: 3, `test_onboarding_profile.py`: 5, `test_positioning.py`: 9, `test_renderer.py`: 2) in Qt `offscreen` mode using isolated `tmp_path` directories.
- `%LOCALAPPDATA%/DesktopBuddy` remained untouched during automated tests.

## Live Windows Verification Results & Limitations

- Verified Phase 03 runtime under live Windows QPA (`windows`) and re-verified Phase 04 onboarding end-to-end under live `windows` QPA on `\\.\DISPLAY1` (`1536x816` available work area, `1.25` DPR):
  - Onboarding window opened centered inside primary work area (`520x610` frame / `650x725` DPR capture) with live Mochi `idle` animation preview and clean visual inspection across all 6 screens plus empty-name validation feedback and Back navigation state retention.
  - Fixed two live visual issues spotted during screenshot inspection: added dark contrast styling (`#312E81` / `#1E1B2E`) for child card labels in `ChooseBuddyScreen` and escaped `&` (`&&`) in `PreferencesScreen` radio options so Qt does not treat them as mnemonic accelerators.
  - Clicking Finish closed `OnboardingWindow`, applied `always_on_top`, `character_display_name` (`"Mochi Buddy"`), and saved settings atomically, and transitioned directly into floating `BuddyWindow` (`WS_EX_TOPMOST`, `WS_EX_TOOLWINDOW`, `WS_EX_LAYERED`) with smooth mouse dragging (`pos=(1242, 562)`).
  - Standalone `python -m desktop_buddy.main` returning-user subprocess skipped onboarding cleanly (`BuddyWindow` appeared directly, no `Welcome` window) and exited with code `0` on Win32 `WM_CLOSE`.
- **Remaining Limitations:**
  - Single physical monitor (`\\.\DISPLAY1`) attached during verification.
  - Because this environment runs without an interactive foreground desktop (`GetForegroundWindow() == 0`), DWM desktop-wide screen capture (`grabWindow(0)`) returns black and `user32.mouse_event` cannot drive the interactive user desktop; manual visual walkthrough on an interactive desktop can be spot-checked by launching `python -m desktop_buddy.main` with a clean `settings.json`.

## Next Phase

**Phase 05** (Not Started): Companion interaction, tray/system integration, or additional characters (as defined by project roadmap).
