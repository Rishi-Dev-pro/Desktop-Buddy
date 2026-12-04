# Project Progress

## Current Phase

**Phase 06 — Keyboard & Activity Synchronization** (Complete)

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

### Phase 05 — Interaction & Personality Engine
- [x] **Data-driven personality engine (`src/desktop_buddy/personality/`):**
  - Implemented `PersonalityProfile`, `ConversationChoice`, `MOCHI_PERSONALITY_PROFILE` (sweet, playful, affectionate, curious, encouraging), `build_generic_personality_profile()`, `load_personality_profile()`, and non-repeating `ResponseSelector`.
- [x] **Structured interaction events, emotion mapping, context & history (`src/desktop_buddy/interaction/`):**
  - Implemented `InteractionCategory`, `InteractionSource`, `InteractionEvent`, and `InteractionReaction` (`events.py`).
  - Audited Mochi's 7 animation PNG state sets (`idle`, `happy`, `sad`, `thinking`, `sleeping`, `excited`, `talking`) confirming visually distinct pixel expressions across all 7 states, and created explicit emotion mapping (`emotions.py`) with extensible fallback/override support for future dedicated states such as `hug`.
  - Implemented `InteractionContextManager` (`context.py`) enforcing cooldowns, speaking overlap protection, drag/menu/hidden guards, dismissal suppression backoff, and Phase 04 preference scaling (`quiet`, `balanced`, `very_interactive`) without keyboard/screen/activity monitoring.
  - Implemented bounded atomic JSON `ConversationHistoryStore` (`history.py`, max 30 records, 14-day retention) avoiding click/pet noise and recording no raw keystrokes.
  - Implemented lifecycle-safe `InteractionController` (`controller.py`) coordinating `AnimationController`, temporary looping state restoration (`talking`/`thinking`/`sad -> idle`), and controlled buddy-initiated check-ins cleanly stopped on pause/shutdown.
- [x] **Floating menu, speech bubbles & BuddyWindow integration (`src/desktop_buddy/ui/` & `core/application.py`):**
  - Added pure monitor-safe `calculate_anchored_popup_position()` (`ui/positioning.py`).
  - Implemented `SpeechBubble` (`ui/speech_bubble.py`) with rounded cream card + directional tail, non-activating `WA_ShowWithoutActivating` flags, word wrapping, single active bubble replacement, auto-hide timeout + fade, and discreet dismiss button (`×`).
  - Implemented compact contextual `BuddyInteractionMenu` (`ui/interaction_menu.py`) with crisp drawn vector icons (`Pet`, `Hug`, `Hello`, `Play`, `Talk with me...`), compact companion conversation topic choices, Escape/click-outside auto-dismissal, and monitor boundary clamping.
  - Wired `BuddyWindow` (`clicked`, `drag_state_changed`, `moved`) and `ApplicationContext` lifecycle hooks (repositioning bubbles during drag, dismissing menus cleanly on drag/hide, honoring `always_on_top` across popups, updating profile after onboarding Finish).
- [x] Added Phase 05 test suites (`tests/test_personality.py`, `tests/test_interaction_engine.py`, `tests/test_speech_bubble.py`, and `tests/test_interaction_ui.py`).

### Phase 06 — Keyboard & Activity Synchronization
- [x] **Privacy-preserving OS activity detection (`src/desktop_buddy/activity/`):**
  - Implemented Win32 `get_os_idle_seconds()` (`platform_idle.py`) using `user32.GetLastInputInfo` + `kernel32.GetTickCount` with 32-bit wraparound safety and zero keylogging, hooks, key codes, coordinates, window titles, or clipboard inspection.
  - Implemented single-timer `ActivityMonitor` (`monitor.py`) with startup stale-idle offset anchoring, configurable polling (`2000ms` default), dynamic enable/disable switch, and clean shutdown.
  - Implemented `ActivitySettings` + `parse_activity_settings()` (`config.py`) and `ActivityStateManager` (`state_manager.py`) managing `disabled`, `active_working`, `short_inactive`, and `extended_inactive` transitions with hysteresis and busy-interaction deferral.
- [x] **Workflow-synchronized sleep, wake & settings (`src/desktop_buddy/interaction/`, `personality/`, `core/`):**
  - Added `ACTIVITY_SLEEP` (`sleeping`, silent) and `USER_RETURNED` (`happy`/`excited`, cooldown-gated greeting) in `events.py`, `emotions.py`, `context.py`, `controller.py`, and Mochi's personality templates (`profiles.py`), while suppressing proactive check-ins during extended inactivity and keeping quiet mode calm (`idle`, no unsolicited bubble).
  - Synced `SpeechBubble.cleared` with `InteractionContextManager` and integrated `ActivityMonitor`/`ActivityStateManager` into `core/constants.py` and `core/application.py` (`set_activity_awareness_enabled()`, `update_activity_settings()`, pause on hide, clean exit shutdown).
- [x] Added Phase 06 automated test suites (`tests/test_activity_monitor.py`, `tests/test_activity_state.py`, `tests/test_activity_sync.py`) and documented results in `PHASE_06_PROGRESS.md`.

## Pending Tasks

- [ ] Phase 07+: Companion utilities/timers, character collection & custom imports, dedicated Settings UI, system tray integration, Windows OS startup registration, and PyInstaller/Inno Setup packaging (explicitly deferred beyond Phase 06).

## Automated Test Results

- `python -m compileall -q src tests scripts`: **passed**.
- `python -m pytest`: **89 passed** (`test_activity_monitor.py`: 1, `test_activity_state.py`: 2, `test_activity_sync.py`: 3, `test_animation_controller.py`: 5, `test_animation_player.py`: 5, `test_application.py`: 16, `test_buddy_window.py`: 6, `test_characters.py`: 6, `test_config.py`: 7, `test_interaction_engine.py`: 5, `test_interaction_ui.py`: 5, `test_logging.py`: 4, `test_onboarding_flow.py`: 3, `test_onboarding_profile.py`: 5, `test_personality.py`: 2, `test_positioning.py`: 9, `test_renderer.py`: 2, `test_speech_bubble.py`: 3) in Qt `offscreen` mode using isolated `tmp_path` directories.
- `%LOCALAPPDATA%/DesktopBuddy` remained untouched during automated tests.

## Live Windows Verification Results & Limitations

- Verified Phase 03–06 runtime under live Windows QPA (`windows`) on `\\.\DISPLAY1` (`1536x816` available work area, `1.25` DPR):
  - Phase 06 live `get_os_idle_seconds()` benchmark: 1,000 `poll_once()` queries measured `20.568 ms` total (`20.57 us` per poll = ~0.001% CPU at 0.5 Hz, `1,646 bytes` peak traced allocation).
  - Live QPA extended inactivity transitioned Mochi cleanly to `sleeping` (`mochi_sleeping.png`), return resumed cleanly to `happy` + wake bubble (`11.77 ms` transition, `"Nap complete! Nice to see you back, Jordan!"`), disabling stopped timers immediately, and standalone `python -m desktop_buddy.main` exited cleanly (`0`) on `WM_CLOSE`.
- **Remaining Limitations:**
  - Single physical monitor (`\\.\DISPLAY1`) and non-interactive session (`GetForegroundWindow() == 0`); real-time physical keyboard/mouse timing on an unlocked desktop should be spot-checked manually when running `python -m desktop_buddy.main`.

## Next Phase

**Phase 07** (Not Started): Companion Utilities / Tray & Settings UI (explicitly out of scope for Phase 06).
