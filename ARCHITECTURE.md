# Architecture Overview

## Project Structure

```text
D-buddy/
├── src/
│   └── desktop_buddy/
│       ├── __init__.py                   # Package version and name exports
│       ├── __main__.py                   # `python -m desktop_buddy` entry wrapper
│       ├── main.py                       # CLI / GUI entry point (`main()`)
│       ├── activity/
│       │   ├── __init__.py
│       │   ├── config.py                 # Phase 06 ActivitySettings & coercion helpers
│       │   ├── monitor.py                # Single-QTimer privacy-safe ActivityMonitor
│       │   ├── platform_idle.py          # Win32 GetLastInputInfo idle-time wrapper
│       │   └── state_manager.py          # Activity state machine & hysteresis
│       ├── animation/
│       │   ├── __init__.py
│       │   ├── animation_controller.py   # State machine, priority, idle fallback
│       │   ├── animation_definition.py   # AnimationDefinition & AnimationClip models
│       │   ├── animation_player.py       # Single-QTimer frame playback & pause/resume
│       │   └── animation_state.py        # Canonical AnimationState enum & normalizer
│       ├── characters/
│       │   ├── __init__.py
│       │   ├── asset_loader.py           # Lazy QPixmap decoding, validation, caching
│       │   ├── manifest.py               # JSON schema & path-containment validation
│       │   ├── models.py                 # CharacterManifest & CharacterValidationError
│       │   └── registry.py               # Built-in character pack discovery
│       ├── core/
│       │   ├── __init__.py
│       │   ├── application.py            # Lifecycle orchestration & runtime controllers
│       │   └── constants.py              # App metadata, defaults, sizing, default character
│       ├── config/
│       │   ├── __init__.py
│       │   └── settings.py               # JSON SettingsManager with atomic writes
│       ├── interaction/
│       │   ├── __init__.py
│       │   ├── context.py                # Cooldowns, suppression, preference policies
│       │   ├── controller.py             # Interaction orchestration & safe timers
│       │   ├── emotions.py               # Interaction -> AnimationState mapping
│       │   ├── events.py                 # InteractionEvent & InteractionReaction models
│       │   └── history.py                # Bounded local conversation_history.json store
│       ├── logging/
│       │   ├── __init__.py
│       │   └── logger.py                 # RotatingFileHandler setup & lifecycle logs
│       ├── onboarding/
│       │   ├── __init__.py
│       │   ├── controller.py             # 6-step flow state machine & draft retention
│       │   ├── profile.py                # Profile validation & settings persistence helpers
│       │   ├── screens.py                # Modular widgets for each onboarding screen
│       │   └── window.py                 # Centered 6-step OnboardingWindow UI
│       ├── personality/
│       │   ├── __init__.py
│       │   ├── models.py                 # PersonalityProfile & ConversationChoice models
│       │   ├── profiles.py               # Built-in Mochi profile & character loader
│       │   └── selector.py               # Anti-repeat template selector
│       ├── ui/
│       │   ├── __init__.py
│       │   ├── buddy_surface.py          # Aspect-ratio-preserving character renderer
│       │   ├── buddy_window.py           # Frameless, transparent, draggable floating window
│       │   ├── interaction_menu.py       # Compact floating contextual action/talk popup
│       │   ├── main_window.py            # Preserved Phase 01 welcome QMainWindow
│       │   ├── positioning.py            # Multi-monitor bounds, clamping, anchor placement
│       │   └── speech_bubble.py          # Non-activating floating speech bubble widget
│       └── utils/
│           ├── __init__.py
│           └── paths.py                  # Platform-aware user data path resolution
├── assets/
│   ├── characters/
│   │   └── default_buddy/                # Mochi demo character (character.json + 7 states)
│   ├── icons/                            # Reserved for future application icons
│   └── sounds/                           # Reserved for future notification sounds
├── data/                                 # Placeholder for dev data fixtures
├── scripts/
│   ├── generate_mochi_assets.py          # Deterministic QPainter generator for Mochi PNGs
│   └── preview_animations.py             # Dev-only animation state preview harness
├── tests/
│   ├── conftest.py
│   ├── test_activity_monitor.py
│   ├── test_activity_state.py
│   ├── test_activity_sync.py
│   ├── test_animation_controller.py
│   ├── test_animation_player.py
│   ├── test_application.py
│   ├── test_buddy_window.py
│   ├── test_characters.py
│   ├── test_config.py
│   ├── test_interaction_engine.py
│   ├── test_interaction_ui.py
│   ├── test_logging.py
│   ├── test_onboarding_flow.py
│   ├── test_onboarding_profile.py
│   ├── test_personality.py
│   ├── test_positioning.py
│   ├── test_renderer.py
│   └── test_speech_bubble.py
├── .gitignore
├── pyproject.toml
├── requirements.txt
├── README.md
├── PROGRESS.md
├── PHASE_06_PROGRESS.md
├── ARCHITECTURE.md
└── DECISIONS.md
```

## Phase 03 Subsystems

### 1. Character Manifest Architecture (`desktop_buddy.characters.manifest`, `models`, `registry`)
- Characters live in self-contained folders under `assets/characters/<character_id>/` with a `character.json` manifest and per-state PNG frame directories.
- `load_character_manifest()` validates JSON syntax, metadata fields (`schema_version`, `character_id`, `display_name`, `asset_version`, positive `canvas_width`/`canvas_height`/`default_scale`), `default_animation`, `supported_states`, positive `frame_duration_ms`, boolean `loop`/`interruptible`, valid `next_state` references, and strict path safety (only relative `.png` paths contained inside `character_root`, rejecting `..` traversal, absolute paths, and scripts).
- `registry.py` discovers valid character packs and loads `default_buddy` (`Mochi`) safely without crashing startup if files are missing or malformed.

### 2. Asset Loading & Caching (`desktop_buddy.characters.asset_loader`)
- `CharacterAssetLoader` loads animations **lazily per state** on demand so unused states incur zero startup decode cost.
- Individual decoded `QPixmap` instances are cached by resolved file path, and assembled `AnimationClip` sequences are cached by `(character_id, state)`.
- Missing files, unreadable/corrupt images (`image.isNull()`), and dimension mismatches (`!= canvas_width x canvas_height`) log warnings/errors and reject the invalid frame safely rather than crashing.

### 3. Animation Player (`desktop_buddy.animation.animation_player`)
- `AnimationPlayer` uses a single Qt `QTimer` (no background threads, no timer duplication) to step through `AnimationClip` frames.
- Emits `frame_changed(int)`, `pixmap_changed(QPixmap | None)`, `animation_finished(str)`, and `state_restarted(str)`.
- Supports looping and non-looping playback, `pause()`, `resume()`, `restart()`, `set_speed(multiplier)`, and deterministic `advance_frame()` testing. Single-frame looping clips skip spinning a timer to prevent redundant repaints.

### 4. Animation Controller (`desktop_buddy.animation.animation_controller`)
- UI-independent state machine coordinating `CharacterManifest`, `CharacterAssetLoader`, and `AnimationPlayer`.
- Starts in `manifest.default_animation` (`"idle"`), ignores redundant requests when the requested state is already playing, enforces `interruptible` + `priority` rules, automatically transitions back to `next_state` (`"idle"`) when temporary non-looping states complete, and falls back to `idle` or `None` (static surface fallback) if states are unsupported or fail to load.

### 5. Renderer Integration & Resource Lifecycle (`BuddySurface`, `BuddyWindow`, `ApplicationContext`)
- `AnimationController.frame_ready` connects to `BuddyWindow.set_character_frame()`, which forwards the `QPixmap` to `BuddySurface.set_frame()`.
- `BuddySurface` ignores duplicate frame updates (no unnecessary `update()` calls), preserves aspect ratio (`KeepAspectRatio`) centered within widget bounds, caches DPR-aware `SmoothTransformation` scaled pixmaps by `(cacheKey, width, height, dpr)`, maintains alpha-0 transparent margins, and paints a static fallback silhouette if no character frame is available.
- `ApplicationContext.hide_buddy()` pauses `AnimationController` timers while hidden, `show_buddy()` resumes them, and `BuddyWindow.closeEvent` / `ApplicationContext.close_buddy()` / `run_application()` `finally:` call `animation_controller.shutdown()` to stop timers and clear cached pixmaps.

## Phase 04 Subsystems

### 1. Onboarding Profile & Validation (`desktop_buddy.onboarding.profile`)
- Defines `OnboardingProfile`, `OnboardingValidationError`, and pure helpers (`validate_user_name`, `validate_buddy_display_name`, `normalize_interaction_preference`, `is_onboarding_completed`, `load_onboarding_profile`, `profile_to_settings_updates`).
- Keeps internal character pack ID (`character_id = "default_buddy"`) distinct from the customizable companion display name (`character_display_name = "Mochi"`).

### 2. Onboarding State Flow & Modular Screens (`desktop_buddy.onboarding.controller`, `screens`, `window`)
- `OnboardingController` manages transitions across the 6 onboarding steps (`WELCOME`, `USER_NAME`, `CHOOSE_BUDDY`, `NAME_BUDDY`, `PREFERENCES`, `MEET_BUDDY`), preserves in-memory draft edits across Back/Continue clicks, and persists `onboarding_completed = True` only inside `complete_onboarding()` when **Finish** is clicked.
- `OnboardingWindow` hosts a single shared `BuddySurface` preview connected to the application's single `AnimationController` (`frame_ready` signal), switches Mochi into `happy` on Screen 6 (`MeetBuddyScreen`), tracks connection state cleanly on teardown, and fades gently between steps using `QPropertyAnimation`.

### 3. Startup Branching & Finish Handoff (`desktop_buddy.core.application`)
- `initialize_application()` builds the `ApplicationContext` (loading saved `character_id` and applying `character_display_name` to `BuddyWindow` tooltip/accessible name without changing `APP_NAME` window title or rewriting pre-existing legacy config files).
- `run_application()` normalizes `buddy_visible=False` recovery, then launches `OnboardingWindow` when `needs_onboarding()` is `True`, or calls `show_buddy()` directly for returning users.
- Clicking **Finish** invokes `ApplicationContext.complete_onboarding_transition()`, updating `BuddyWindow` display name and `always_on_top` preference and showing `BuddyWindow` **before** `OnboardingWindow` closes so Qt never hits a zero-window shutdown race. Closing onboarding early exits cleanly with `onboarding_completed = False`.

## Phase 05 Subsystems

### 1. Personality Engine (`desktop_buddy.personality`)
- `PersonalityProfile` separates tone traits, conversation choices, emotion overrides, and categorized templates from Qt UI and interaction timing logic.
- `load_personality_profile()` serves `MOCHI_PERSONALITY_PROFILE` for `"default_buddy"` and provides character-independent custom profile support or safe fallback profiles for future packs.
- `ResponseSelector` rotates away from recent messages stored in `InteractionContextManager` and interpolates user/buddy display names cleanly.

### 2. Interaction Events, Context & Emotion Integration (`desktop_buddy.interaction`)
- `InteractionController` processes typed `InteractionEvent` objects (`greeting`, `pet`, `hug`, `play`, `conversation_start`, `conversation_reply`, `positive_share`, `negative_share`, `encouragement`, `buddy_initiated`, `dismiss`).
- `emotions.py` maps each interaction explicitly to `AnimationState` (`happy` for pet/play/greeting, `excited` for hug/positive wins, `thinking` while Talk options are open, `talking` for encouragement/chat/check-ins, `sad` for empathy, returning cleanly to `idle`).
- `InteractionContextManager` tracks per-category cooldowns, dismissal backoff suppression, speaking/drag/menu/hidden guards, and Phase 04 `interaction_preference` scaling (`quiet`, `balanced`, `very_interactive`).
- `ConversationHistoryStore` keeps at most 30 recent non-trivial companion turns (`conversation_history.json`, 14-day retention, atomic writes) without recording raw keystrokes or mundane click/pet noise.

### 3. Contextual Menu & Speech Bubble UI (`desktop_buddy.ui.interaction_menu`, `speech_bubble`, `positioning`)
- `calculate_anchored_popup_position()` places popups near `BuddyWindow` inside active monitor bounds, flipping below when near the top edge.
- `SpeechBubble` is a single-instance translucent non-activating card with word wrapping, directional anchor tail, auto-hide fade, dismiss button, and drag tethering via `BuddyWindow.moved`.
- `BuddyInteractionMenu` opens on `BuddyWindow.clicked` (`Popup` window type auto-dismissing on outside clicks or `Escape` key), offering quick actions (`Pet`, `Hug`, `Hello`, `Play`, `Talk with me...`) and a compact conversation topic page. All interaction timers stop cleanly on `hide_buddy()`, `close_buddy()`, and app shutdown.

## Phase 06 Subsystems

### 1. Privacy-First OS Idle Polling (`desktop_buddy.activity.platform_idle`, `monitor`)
- `get_os_idle_seconds()` calls Win32 `user32.GetLastInputInfo` + `kernel32.GetTickCount` using 32-bit wraparound arithmetic, returning only elapsed idle seconds since global OS HID input with zero keylogging, key codes, coordinates, window titles, or screen capture.
- `ActivityMonitor` uses one lifecycle-managed `QTimer` (`2000ms` default), re-anchors pre-existing OS idle time at session start (`cap_stale_startup_idle`), exposes `mark_manual_activity()`, and shuts down cleanly on `hide_buddy()` and app close.

### 2. Activity State Machine & Validation (`desktop_buddy.activity.state_manager`, `config`)
- `ActivityStateManager` maps scalar idle readings into `disabled`, `active_working`, `short_inactive`, and `extended_inactive`, protecting active interactions (`is_busy_with_user()`) from sleep interruptions and distinguishing silent short pauses from extended sleep/wake transitions.
- `parse_activity_settings()` validates and clamps booleans, poll intervals, thresholds (`extended >= short`), and wake-greeting cooldowns safely on invalid/corrupted settings.

### 3. Sleep/Wake Companion Sync (`InteractionController`, `ApplicationContext`)
- Extended inactivity transitions Mochi calmly into `sleeping` (`ACTIVITY_SLEEP`, zero bubble) and suppresses proactive check-ins; returning activity triggers `USER_RETURNED` (`happy` / `excited` + cooldown-gated return greeting, or silent `idle` in `quiet` mode).
- `ApplicationContext` wires activity polling, `SpeechBubble.cleared`, `set_activity_awareness_enabled()`, and `update_activity_settings()`.

## Phase 07 Subsystems

### 1. Core Companion Utilities (`desktop_buddy.utilities`)
- **`CountdownTimer` & `AlarmScheduler` (`timer.py`, `models.py`):** Deadline-anchored timekeeping computing `max(monotonic_elapsed, wall_elapsed)` so hibernation/sleep does not drift countdowns. Supports 8 presets `(1, 5, 10, 15, 25, 30, 45, 60)` minutes, custom durations/labels, pause/resume/cancel/restart/dismiss, duration/clock alarms (`active_alarms()`, `pending_alarms()`), single completion emission, and shutdown timer stop on app exit (continuing accurately when `BuddyWindow` is hidden).
- **`FocusSessionManager` (`focus_session.py`):** Composes a dedicated `CountdownTimer` engine across `IDLE -> FOCUS -> BREAK -> PAUSED -> COMPLETED`, supporting presets (`classic`, `long_focus`, `short_focus`, `custom`), skip break, early end, restart, cycle continuation, and midpoint encouragement signal.
- **`BreakReminderManager` (`break_reminder.py`):** Consumes Phase 06 `UserActivityState` transitions, accumulating continuous work intervals (`50m` default), resetting streaks naturally after extended away rests >= break duration, and gating delivery on DND, overnight-capable quiet hours (`is_in_quiet_hours`), active focus sessions, inactivity, and companion cooldowns.
- **`TaskManager` (`task_manager.py`):** Atomic write-and-replace local persistence in `%LOCALAPPDATA%/DesktopBuddy/tasks.json` (`TaskItem`, `TaskPriority`, optional `HH:MM` due time, daily completed counter, `archive_past_completed()`, corrupt/duplicate recovery), strictly logging counts/IDs with zero task title logging.

### 2. Companion Utility UI & Personality Wiring (`ui/`, `interaction/`, `core/`)
- `BuddyInteractionMenu` adds a compact 2x2 utility strip (`Timer`, `Focus`, `Tasks`, `Breaks`) below `Talk with me...`, emitting `utility_requested(tab_key)` cleanly to `ApplicationContext.open_utility_panel()`.
- `BuddyUtilityPanel` (`ui/utility_panel.py`, `360x418`) anchors beside `BuddyWindow` via `calculate_anchored_popup_position()` with `Escape` dismissal, header dragging, live 1s readout refresh while visible, inline task editor & validation, and DND / quiet-hours / notification controls synced via `ApplicationContext.update_utility_settings()`.
- `InteractionCategory` / `EMOTION_MAPPINGS` / `MOCHI_PERSONALITY_PROFILE` handle all `UTILITY_*` lifecycle events, gated by `InteractionContextManager.allows_utility_bubble()` so DND and per-feature notification toggles suppress ambient speech cleanly while panel state updates accurately.
