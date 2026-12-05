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
│       │   ├── asset_loader.py           # Lazy QPixmap/GIF decoding, magic/size validation, eviction
│       │   ├── importer.py               # Security-hardened custom character .zip importer
│       │   ├── manifest.py               # JSON schema, fallback, and path-containment validation
│       │   ├── models.py                 # CharacterManifest, CharacterSummary & CharacterValidationError
│       │   └── registry.py               # Unified built-in + custom pack discovery & safe removal
│       ├── core/
│       │   ├── __init__.py
│       │   ├── application.py            # Lifecycle orchestration & runtime controllers
│       │   └── constants.py              # App metadata, defaults, sizing, default character
│       ├── config/
│       │   ├── __init__.py
│       │   ├── backup.py                 # AppData overview, secure ZIP backup & rollback restore
│       │   ├── data_reset.py             # Scoped confirmed partial/full AppData reset helpers
│       │   ├── preferences.py            # Schema v2 migrations, typed models & bounds validation
│       │   └── settings.py               # JSON SettingsManager with atomic writes & upgrade backups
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
│       │   ├── character_library.py      # Anchored Companion Library UI, live preview & import
│       │   ├── interaction_menu.py       # Compact floating contextual action/talk/utility/library popup
│       │   ├── main_window.py            # Preserved Phase 01 welcome QMainWindow
│       │   ├── positioning.py            # Multi-monitor bounds, clamping, anchor placement
│       │   ├── settings_window.py        # Unified 7-tab Settings, Privacy Control Center & Data UI
│       │   └── speech_bubble.py          # Non-activating floating speech bubble widget
│       └── utils/
│           ├── __init__.py
│           ├── archive_security.py       # Shared hardened ZIP entry/stream/bomb validation helpers
│           └── paths.py                  # Platform-aware user data path resolution
├── assets/
│   ├── characters/
│   │   ├── default_buddy/                # Mochi cat companion (character.json + 7 states)
│   │   ├── byte/                         # Byte robot companion (character.json + 8 states)
│   │   ├── bubbles/                      # Bubbles slime companion (character.json + 8 states)
│   │   └── boo/                          # Boo ghost companion (character.json + 8 states)
│   ├── icons/                            # Reserved for future application icons
│   └── sounds/                           # Reserved for future notification sounds
├── data/                                 # Placeholder for dev data fixtures
├── scripts/
│   ├── generate_collection_assets.py     # Deterministic QPainter generator for Byte, Bubbles, Boo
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
│   ├── test_backup_restore_and_reset.py
│   ├── test_buddy_window.py
│   ├── test_character_switching_and_ui.py
│   ├── test_characters.py
│   ├── test_characters_collection.py
│   ├── test_config.py
│   ├── test_custom_import_security.py
│   ├── test_interaction_engine.py
│   ├── test_interaction_ui.py
│   ├── test_logging.py
│   ├── test_onboarding_flow.py
│   ├── test_onboarding_profile.py
│   ├── test_personality.py
│   ├── test_positioning.py
│   ├── test_renderer.py
│   ├── test_settings_persistence_and_migration.py
│   ├── test_settings_ui_and_runtime.py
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

## Phase 08 Subsystems

### 1. Unified Registry, Extended Manifest Schema & Semantic Fallbacks (`characters/`, `animation/`)
- **`AnimationState` & `resolve_fallback_state()` (`animation/animation_state.py`):** Defines 12 canonical states (`idle`, `typing`, `watching`, `thinking`, `happy`, `sad`, `sleeping`, `excited`, `walking`, `hugging`, `talking`, `listening`) with 6 mandatory baseline states (`idle`, `happy`, `thinking`, `sleeping`, `talking`, `excited`) and an explicit fallback chain (`STATE_FALLBACK_CHAIN`) combined with optional per-pack `state_fallbacks` and `AnimationDefinition.fallback_state`.
- **`CharacterManifest` & `manifest.py`:** Validates `schema_version <= 1`, `character_id` (`^[a-z0-9][a-z0-9_-]{0,47}$`), `canvas_width`/`canvas_height` (`1..512`), `default_scale` (`0.25..3.0`), `frame_duration_ms` (`16..60000`), `MAX_FRAMES_PER_ANIMATION` (`64`), `MAX_TOTAL_FRAMES` (`512`), strict relative `.png`/`.gif` containment, and optional whitelisted `personality` metadata (`inline_personality`).
- **`CharacterRegistry` (`characters/registry.py`):** Discovers both built-in packs under `assets/characters/` (`default_buddy`, `byte`, `bubbles`, `boo` ordered first via `BUILTIN_ORDER`) and custom packs under `%LOCALAPPDATA%/DesktopBuddy/characters/`, rejecting mismatched directory/ID pairs or duplicate IDs cleanly while guarding built-in and active custom packs in `remove_custom_character()`.

### 2. Shared Media Validation, Lazy Loading & Secure ZIP Import (`characters/asset_loader.py`, `importer.py`)
- **`inspect_media_file()` & `CharacterAssetLoader`:** Verifies PNG (`\x89PNG\r\n\x1a\n`) / GIF (`GIF87a`, `GIF89a`) magic bytes against `QImageReader.format()`, rejects corrupt or mismatched canvas dimensions and GIFs exceeding `64` frames, lazily decodes/caches frames per active state, and frees previous character `QPixmap` entries via `evict_character()` on switch.
- **`import_character_zip()` (`characters/importer.py`):** Defeats ZIP attacks before installation (`MAX_ARCHIVE_BYTES = 15 MiB`, `MAX_UNCOMPRESSED_BYTES = 32 MiB`, `MAX_SINGLE_FILE_BYTES = 4 MiB`, `MAX_ARCHIVE_FILES = 320`, `MAX_COMPRESSION_RATIO = 100.0`), rejecting encrypted entries, symlinks/special filesystem entries, `..` traversal, absolute/drive/UNC paths, `:` colons, duplicate/case-colliding paths, unreferenced extra files, disguised executables, and ID collisions; validates staged media completely before atomic placement under `%LOCALAPPDATA%/DesktopBuddy/characters/<character_id>`.

### 3. Built-in Character Personalities & Safe Runtime Switching (`personality/`, `ui/`, `onboarding/`, `core/`)
- **5 Distinct Companions:** **Mochi** (`default_buddy`, `1.0` scale, `1.0` proactive mult), **Byte** (`byte`, retro robot, `1.0` scale, `0.85` mult, `watching`), **Bubbles** (`bubbles`, aqua slime, `0.95` scale, `1.15` mult capped `<= 1.0` under `quiet`, `hugging`), **Boo** (`boo`, moonlight ghost, `0.95` scale, `0.45` mult, `listening`, calm `emotion_overrides`), and **cutie gadhi** (`cutie_gadhi`, handmade crocheted pink octopus extracted via `scripts/generate_cutie_gadhi_assets.py` from `assets/source_art/cutie_gadhi/cutie_gadhi_sprite_sheet.jpg`, `1.0` scale, `0.85` proactive mult, covering all 12 canonical states with gentle hop `walking` motion). Custom manifests safely adapt `PersonalityProfile` templates/traits without executing custom code.
- **UI & Lifecycle Wiring (`BuddyCharacterLibrary`, `OnboardingWindow`, `ApplicationContext`):** `BuddyCharacterLibrary` (`486x476`) runs an isolated `_preview_loader` + `_preview_player` so previewing buddies causes zero active desktop flicker and clears preview resources on `Escape`/`dismiss`/`shutdown`; `Switch Buddy...` opens the library from `BuddyInteractionMenu`; Onboarding Screen 3 dynamically renders `CharacterRegistry` buddies inside a scrollable 2-column grid (`560x660` default window); `ApplicationContext.switch_character()` updates animation/personality/menu choices cleanly while preserving user nicknames, active timers, tasks, DND, and hidden window state, and auto-recovers to `default_buddy` (`Mochi`) when a saved custom pack is missing on disk.

## Phase 09 Subsystems

### 1. Settings Schema v2, Typed Preferences & Migrations (`config/preferences.py`, `settings.py`, `core/constants.py`)
- **`SETTINGS_SCHEMA_VERSION = 2`:** Adds validated runtime defaults (`buddy_size_scale`, `animation_speed`, `buddy_opacity`, `reduced_visual_effects`, `speech_bubbles_enabled`, `proactive_interactions_enabled`, `interaction_cooldown_scale`, `startup_greeting_enabled`, `affection_bubbles_enabled`, `suppress_proactive_during_focus`, `focus_auto_continue_cycles`, `conversation_history_enabled`, `conversation_history_retention_days`).
- **Safe Migrations & Non-Destructive Reads:** `migrate_settings_dict()` upgrades unversioned (`v0` + legacy key aliases) and `v1` files in memory without mutating existing valid files during pure `load()` calls, creates `settings.json.v{old}.bak` before upgrading on explicit write/migration, records `unsupported_future_version` without losing newer configs, and uses temp-file + `os.fsync` + `os.replace` atomic writes (`SettingsManager`) with `.corrupt` recovery backups.

### 2. Centralized Runtime Application & Privacy Control (`core/application.py`, `interaction/`, `ui/`)
- **`ApplicationContext.apply_settings_updates()`:** Single entry point validating, persisting once atomically, and live-syncing General (`user_name`, `character_display_name`, `always_on_top`, preference-only `start_with_windows`), Appearance (aspect-preserving size multiplier `0.75–1.50` combined with character scale, `AnimationController.set_speed()` `0.50–1.50`, `BuddyWindow.set_buddy_opacity()` `0.60–1.00`, fade disablement, bubble visibility), Interaction (`interaction_preference`, proactive enable, cooldown multiplier, affection bubble toggle, Focus-active proactive suppression), Activity/Focus (starts/stops single `ActivityMonitor` cleanly; preserves active `FocusSessionManager` countdowns), and Notifications/DND (immediately clears active bubble on DND toggle and keeps `BuddyUtilityPanel` & `BuddySettingsWindow` bidirectionally synced via `_syncing` re-entrancy guards).
- **`BuddySettingsWindow` (`ui/settings_window.py`) & `BuddyInteractionMenu`:** Clickable `Settings...` entry opens a scrollable 7-section desktop companion settings & privacy console (`General`, `Appearance`, `Interaction`, `Activity & Focus`, `Notifications`, `Privacy & Data`, `About`) with inline validation, section-level reset, code-audited Privacy Promises, `%LOCALAPPDATA%/DesktopBuddy` inspector, and confirmed Backup/Restore/Reset actions.

### 3. Hardened Local Backup, Rollback Restore & Scoped Reset (`utils/archive_security.py`, `config/backup.py`, `data_reset.py`)
- **`utils/archive_security.py`:** Shared pure ZIP validation primitives (`validate_archive_file_bounds`, `validate_archive_entry_name`, `check_archive_entry_security`, `collect_validated_archive_entries`, `stream_archive_entry`) used identically by custom pack imports (`importer.py`) and backup inspection (`backup.py`).
- **`backup.py` (`BACKUP_FORMAT_VERSION = 1`):** Packages validated `data/{settings.json,tasks.json,conversation_history.json,characters/...}` and `backup_manifest.json` (SHA-256 checksums + byte sizes), excluding logs, `.tmp`/`.corrupt`/`.bak`, existing backups, executables, and escaping symlinks. `inspect_backup_archive()` + `restore_backup_archive()` validate integrity hashes, schema compatibility, and full custom character pack frames prior to snapshotting existing AppData and performing atomic replacement with automatic rollback on mid-restore failure.
- **`data_reset.py`:** Implements confirmation-guarded partial (`history`, `tasks`, settings sections, custom characters) and full resets strictly inside verified resolved `app_data_dir`, switching custom buddies safely back to `default_buddy` (`Mochi`) first, preserving built-in assets, external files, and open rotating log files, with rollback protection on filesystem failure.

## Phase 10.0 Subsystems — Living Companion Experience

### 1. Living Mood Lifecycle, Escalation & Busy Mode (`interaction/mood.py`, `tracker.py`, `context.py`)
- **`MoodEngine` & `CompanionMood` (`interaction/mood.py`):** Models 10 persistent mood states (`happy`, `excited`, `curious`, `calm`, `shy`, `sleepy`, `bored`, `sad`, `playful`, `frustrated`) decoupled from short-lived `AnimationState`, driven by `CHARACTER_MOOD_TENDENCIES`, interaction feedback, emotional sensitivity (`normalize_mood_sensitivity`), gradual ~5 minute idle progression (~2.2m `curious`/`calm` -> ~5m `sleepy`/`bored`), typing/focus protection, and recovery on renewed engagement.
- **`UnansweredTracker` & `BusyModeManager` (`interaction/tracker.py`):** Tracks gentle 3-stage unanswered-prompt escalation (`MAX_STAGE = 3`) with response windows, cooldowns, strict protection checks (`is_protected_for_unanswered()` under Busy, DND, Quiet hours, Focus, Sleep, or `quiet` preference), and immediate reset upon user engagement. `BusyModeManager` enforces `SUPPORTED_BUSY_DURATIONS_MINUTES = (5, 10, 15, 30, 60, None)` anchored on UTC deadlines (`busy_until_utc`) with backlog-free automatic expiry.

### 2. Privacy-Safe Typing Pipeline & Visual Expressiveness (`activity/`, `ui/buddy_surface.py`, `interaction/`)
- **`RawInputKeyboardDetector` -> `TypingCadenceEvaluator` -> `ActivityStateManager` -> `InteractionController`:** Decouples Win32 away-idle polling (`GetLastInputInfo()`, away sleep/wake only) from real keyboard cadence detection (`RegisterRawInputDevices(RIDEV_INPUTSINK)` + `QAbstractNativeEventFilter` decoding strictly `GetRawInputData(..., RID_HEADER, ...)` `dwType == RIM_TYPEKEYBOARD` timestamps — zero `VKey`, `MakeCode`, key attributes, clipboard, or mouse `RIM_TYPEMOUSE` triggers). `TypingCadenceEvaluator` filters isolated keypresses (`min_burst_events=3`), activates cleanly at `~140 ms`, bridges short thinking pauses (`~600 ms`), and stops via one on-demand single-shot timer at `~800 ms`. Chat typing uses Qt `QLineEdit.textEdited` (`notify_chat_text_edited` / `notify_chat_typing_stopped`) independently of OS hooks.
- **All-Character Typing & Reaction Parity (`assets/characters/*/character.json`, `ui/buddy_surface.py`, `personality/profiles.py`):** Maps typing to character-appropriate non-speaking poses (`default_buddy -> thinking`, `byte -> watching`, `bubbles -> thinking`, `boo -> listening`, `cutie_gadhi -> typing` native) plus synchronized `"typing_tap"` sparks, while routing `Hello`, `Pet`, `Play`, `Hug`, and `Compliment` through character `emotion_overrides` and `BuddySurface.play_feedback()` (`warm_wave`, `blush_pet`, `playful_hop`, `warm_hug` halo + hearts, `happy_blush`) with automatic followup cleanup when clips finish to `idle`.

### 3. Two-Way Offline Chat UI & Weighted Proactive Variety (`ui/chat_window.py`, `personality/conversation.py`)
- **`BuddyChatWindow` (`ui/chat_window.py`):** Anchored rounded conversation window (`352x462`) launched via `"Chat with <name>"` inside `BuddyInteractionMenu` or direct trigger. Renders companion avatar, mood pill, `"I'm busy"` quick-duration drawer (`5/10/15/30/60 min`, `"Until I turn it off"`), `"Quietly waiting"` status banner + `"I'm back"` cancel, per-character bubble styling, typing indicator, starter chips, `Clear`, range-aware auto-scroll, and full `ConversationHistoryStore` privacy compliance (`conversation_history_enabled` + `retention_days`).
- **`OfflineConversationEngine` (`personality/conversation.py`):** Generates intent-classified offline replies (`mood_status`, `sleepy_chat`, `comfort`, `affection_hug`, `affection_pet`, `compliment`, `celebrate`, `encouragement`, `thanks`, `reconnected`) and context/mood/time-of-day weighted proactive check-ins across 9 sub-categories with recency downweighting and humanized `{time_of_day}` / `{mood}` tokens (`selector.py`).


## Phase 10 Subsystems — Windows Integration

### 1. Per-User Startup Integration (`windows/startup.py`)
- **`WindowsStartupManager`:** Reads/writes exclusively per-user `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`RUN_VALUE_NAME = "Desktop Buddy"`) via injectable `RegistryBackend` (`Win32HkcuRunBackend` in live runtime, `UnsupportedRegistryBackend` automatic guard under `PYTEST_CURRENT_TEST` unless test mocks are injected), zero admin elevation required.
- Builds canonical startup commands (`"<exe>" --autostart` when frozen or `"<pythonw.exe>" -m desktop_buddy --autostart`), refuses ephemeral temp/pytest directories (`is_ephemeral_runtime_path()`), cleans legacy alias duplicates (`DesktopBuddy`, `com.desktopbuddy.desktop`), verifies installation path alignment, repairs path drift at launch when enabled, and surfaces genuine `OSError`/`PermissionError` status without false success claims.

### 2. System Tray Lifecycle & Single-Instance Protection (`ui/tray_icon.py`, `windows/single_instance.py`, `ui/buddy_window.py`)
- **`BuddyTrayController`:** Manages Qt `QSystemTrayIcon` (guarded by `isSystemTrayAvailable()`) with companion-rendered tray icon artwork, live status/tooltip, menu controls (`Show Buddy`, `Hide Buddy`, `Open Utilities`, `Open Settings`, `Pause/Resume Companion Activity`, `Exit Desktop Buddy`), optional minimize-on-close (`close_to_tray_on_close` via `BuddyWindow.close_to_tray_requested`), and notification click restoration. Keeps `CountdownTimer`, `AlarmScheduler`, and `FocusSessionManager` running when hidden while halting animations and `ActivityMonitor` polling, and performs deterministic full shutdown (`ApplicationContext.exit_application()`) on explicit Exit.
- **`SingleInstanceGuard` (`QLocalServer` / `QLocalSocket`):** Enforces single running instance per resolved `app_data_dir` pipe name, safely recovers dead stale sockets after probe failure, wakes and raises hidden/existing buddies on second launch (`SHOW`), and closes/removes the local pipe cleanly on exit.

### 3. Windows Notifications & Non-Blocking Sound Alerts (`windows/notifications.py`)
- **`DesktopNotificationManager` & `SoundEffectPlayer`:** Routes utility completions (`UTILITY_TIMER_DONE`, `UTILITY_ALARM_DONE`, `UTILITY_FOCUS_DONE`, `UTILITY_BREAK_START`, `UTILITY_BREAK_DONE`, `UTILITY_BREAK_REMINDER`) to native Qt tray notifications (`QSystemTrayIcon.showMessage`) even when `BuddyWindow` is hidden, gating delivery on `windows_notifications_enabled`, per-feature notification toggles, DND, overnight `is_in_quiet_hours`, Busy Mode, and short duplicate suppression.
- **`Win32AsyncSoundBackend`:** Synthesizes an in-memory 16-bit mono PCM two-tone chime (`build_soft_chime_wav()`) cached under `%LOCALAPPDATA%\DesktopBuddy\cache\desktop_buddy_chime.wav` and played non-blockingly via `winsound.PlaySound(..., SND_FILENAME | SND_ASYNC | SND_NODEFAULT)` (daemon-thread memory fallback if read-only), avoiding Python's `SND_MEMORY | SND_ASYNC` restriction and guarding audio device failures cleanly. Start-Menu shortcut & AppUserModelID WinRT Toast branding are explicitly scoped to Phase 11 packaging.


## Phase 11 Subsystems — Standalone Windows Packaging & Installer

### 1. Frozen-Mode Resource Resolution & Identity (`utils/paths.py`, `characters/registry.py`, `core/application.py`, `logging/logger.py`)
- **`get_bundle_root()`, `get_resource_path()`, `get_app_icon_path()`, `is_frozen()` (`utils/paths.py`):** Explicitly resolve read-only bundled assets (`assets/characters/`, `assets/icons/`) from `sys._MEIPASS` (supporting both PyInstaller `onedir` `_internal\` and `onefile` `_MEI*`) with source checkout fallback, while keeping all writable user data (`settings.json`, `tasks.json`, `conversation_history.json`, custom packs, backups, `logs/`, cached `desktop_buddy_chime.wav`) isolated strictly under `%LOCALAPPDATA%\DesktopBuddy\`.
- **`SetCurrentProcessExplicitAppUserModelID(APP_IDENTIFIER)` & `qt_app.setWindowIcon()`:** Aligns Windows taskbar grouping and window titlebar icons cleanly with Start Menu shortcut metadata; guards `sys.stderr is None` for frozen `--windowed` GUI execution; extends `is_ephemeral_runtime_path()` to block temporary `_MEI*` directories from Windows Startup registration.

### 2. Reproducible PyInstaller & Inno Setup Configuration (`packaging/`, `scripts/`, `assets/icons/`)
- **`scripts/generate_app_icon.py`:** Renders `assets/icons/desktop_buddy.ico` (`16..256px` BMP-DIB + PNG-in-ICO hybrid) and `desktop_buddy.png` (`256x256`) from Mochi's idle artwork.
- **`packaging/desktop_buddy.spec` & `packaging/version_info.txt`:** Checked-in PyInstaller spec supporting `onedir` (primary) and `onefile` builds, bundling the 5 built-in character packs + icons and excluding unused heavy Qt/test modules (`QtWebEngine*`, `QtPdf*`, `QtQml`, `QtQuick*`, `Qt3D*`, `pytest`, `hypothesis`, `tkinter`), embedding PE `VSVersionInfo`.
- **`scripts/build_windows.py` & `packaging/desktop_buddy.iss`:** Automates icon generation, PyInstaller compilation, distribution verification (`verify_onedir_contents`), and optional Inno Setup 6 (`ISCC.exe`) compilation. `desktop_buddy.iss` targets per-user `{localappdata}\Programs\Desktop Buddy` (`PrivilegesRequired=lowest`), sets Start Menu `AppUserModelID`, preserves `%LOCALAPPDATA%\DesktopBuddy\` unconditionally on upgrade/uninstall, and removes Desktop Buddy's own `HKCU\...\Run` entry cleanly on uninstall. See `docs/PACKAGING_AND_RELEASE.md`.
