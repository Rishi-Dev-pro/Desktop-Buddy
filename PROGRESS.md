# Project Progress

## Current Phase

**Phase 09 — Settings, Privacy & Persistence** (Complete)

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

### Phase 07 — Companion Utilities
- [x] **Timer & Alarm engine (`src/desktop_buddy/utilities/timer.py`, `models.py`):**
  - Implemented deadline-anchored `CountdownTimer` using `max(mono_elapsed, wall_elapsed)` for sleep/wake resilience, 8 quick presets `(1, 5, 10, 15, 25, 30, 45, 60)` minutes, custom duration/label, pause/resume/cancel/restart/dismiss, and single-shot completion signaling.
  - Implemented `AlarmScheduler` supporting duration and 24-hour `HH:MM` clock alarms, `pending_alarms()` / `active_alarms()` queries, cancel/dismiss, and duplicate-trigger prevention. Active transient timers continue accurately while `BuddyWindow` is hidden and shut down cleanly when the application exits.
- [x] **Focus Sessions (`src/desktop_buddy/utilities/focus_session.py`):**
  - Implemented `FocusSessionManager` composing `CountdownTimer` with presets (`classic` 25/5, `long_focus` 50/10, `short_focus` 15/3, `custom` 1–240 / 1–120), pause/resume, skip break, early end, restart, cycle continuation, midpoint encouragement signal, and daily completed count.
- [x] **Activity-aware Break Reminders & Quiet Policy (`src/desktop_buddy/utilities/break_reminder.py`):**
  - Implemented `BreakReminderManager` integrated with Phase 06 `UserActivityState`, suppressing reminders during inactivity (`short_inactive` / `extended_inactive` / `disabled`), DND, midnight-wrapping quiet hours (`22:00`–`07:00`), active focus work (unless allowed), active bubble cooldowns, or pending prompts, and resetting work streaks naturally after sustained away rest.
- [x] **Privacy-preserving Daily Tasks (`src/desktop_buddy/utilities/task_manager.py`):**
  - Implemented atomic local `%LOCALAPPDATA%/DesktopBuddy/tasks.json` persistence with CRUD (`add_task`, `edit_task`, `delete_task`, `complete_task`, `uncomplete_task`, `toggle_task`), priority (`low`/`normal`/`high`), optional `HH:MM` due time, daily completed count, `archive_past_completed()`, malformed JSON / duplicate ID recovery, and zero task title logging.
- [x] **Companion Menu, Tabbed Utility Panel & Lifecycle Integration (`ui/interaction_menu.py`, `ui/utility_panel.py`, `interaction/`, `personality/`, `core/application.py`):**
  - Added compact 4-button utility strip (`Timer`, `Focus`, `Tasks`, `Breaks`) with drawn geometric icons to `BuddyInteractionMenu`, built compact anchored 4-tab `BuddyUtilityPanel` (`360x418`), added `UTILITY_*` interaction categories/emotions/responses, gated ambient bubbles via `allows_utility_bubble()` (respecting DND & notification toggles), added `open_utility_panel()` / `update_utility_settings()`, and verified clean `QTimer` teardown on exit.
- [x] Added Phase 07 test suites (`tests/test_utilities_timer.py`, `tests/test_utilities_focus.py`, `tests/test_utilities_breaks.py`, `tests/test_utilities_tasks.py`, `tests/test_utilities_integration.py`).

### Phase 08 — Character Collection & Custom Imports
- [x] **Extended Animation States & Strict Manifest Schema (`animation/animation_state.py`, `animation/animation_definition.py`, `characters/manifest.py`, `characters/models.py`):**
  - Expanded canonical `AnimationState` to 12 states with 6 mandatory baseline states (`idle`, `happy`, `thinking`, `sleeping`, `talking`, `excited`) and deterministic `resolve_fallback_state()` hierarchy (`AnimationDefinition.fallback_state` + manifest `state_fallbacks`).
  - Added strict `character.json` / `buddy.json` validation (`schema_version <= 1`, `character_id`, `512x512` max canvas, `0.25..3.0` default scale, bounded frame durations/counts, relative `.png`/`.gif` containment, optional `inline_personality` whitelist validation) and rich `CharacterSummary` metadata.
- [x] **4 Distinct Built-in Companions (`assets/characters/`, `scripts/generate_collection_assets.py`):**
  - Preserved **Mochi** (`default_buddy`) cleanly while adding `state_fallbacks` and rich metadata.
  - Created distinct animated 256x256 RGBA sprite packs for **Byte** (`byte`, retro 2D robot, `1.0` scale, includes `watching`), **Bubbles** (`bubbles`, glossy aqua slime, `0.95` scale, includes `hugging`), and **Boo** (`boo`, gentle moonlight ghost, `0.95` scale, includes `listening`), each visually verified across states.
- [x] **Unified Built-in + Custom Registry & Hardened Media/ZIP Importer (`characters/registry.py`, `characters/asset_loader.py`, `characters/importer.py`):**
  - Unified built-in (`assets/characters/`) and per-user custom (`%LOCALAPPDATA%/DesktopBuddy/characters/`) discovery under `CharacterRegistry`, rejecting duplicate IDs and protecting built-in or currently active characters from deletion.
  - Implemented `inspect_media_file()` (`PNG` / `GIF87a` / `GIF89a` magic header + `QImageReader` format verification, dimension consistency, `64`-frame cap) and `evict_character()` cache eviction.
  - Implemented `import_character_zip()` enforcing compressed (`15 MiB`), extracted (`32 MiB`), single-file (`4 MiB`), entry count (`320`), compression ratio (`100x`) limits; blocking path traversal (`..`), absolute/drive/UNC paths, NUL/colon characters, symlinks, special files, encrypted entries, case collisions, disguised executables, and unreferenced files; staging outside final target cleanly with atomic install.
- [x] **Distinct Character Personalities (`personality/profiles.py`, `interaction/emotions.py`, `interaction/controller.py`):**
  - Added `BYTE_PERSONALITY_PROFILE` (`0.85` proactive mult), `BUBBLES_PERSONALITY_PROFILE` (`1.15`, capped `<= 1.0` under `quiet`), `BOO_PERSONALITY_PROFILE` (`0.45`, gentle `emotion_overrides`), custom inline safe personality loading (`load_personality_profile()`), character-specific conversation menu choices (`set_conversation_choices()`), and semantic animation fallback routing.
- [x] **Character Library UI, Dynamic Onboarding & Safe Runtime Switching (`ui/character_library.py`, `ui/interaction_menu.py`, `onboarding/`, `core/application.py`):**
  - Built compact anchored `BuddyCharacterLibrary` (`486x476`) with isolated preview player (`_preview_loader` / `_preview_player` — zero active `BuddyWindow` flicker on preview), `Switch Buddy...` menu entry, custom ZIP import with plain-language errors, and safe custom character removal.
  - Connected Onboarding Screen 3 (`ChooseBuddyScreen`) dynamically to `CharacterRegistry` (2x2 grid of built-in + custom buddies replacing the placeholder) synced with live preview animations.
  - Wired `ApplicationContext.switch_character()` preserving custom user nicknames, active timers/tasks, DND, hidden visibility, and clean pixmap eviction, plus automatic recovery fallback to `default_buddy` (`Mochi`) if a saved custom character folder is missing on startup.
- [x] Added Phase 08 test suites (`tests/test_characters_collection.py`, `tests/test_custom_import_security.py`, `tests/test_character_switching_and_ui.py`).

### Phase 09 — Settings, Privacy & Persistence
- [x] **Extended Settings Schema (`v2`), Validation & Safe Migrations (`core/constants.py`, `config/preferences.py`, `config/settings.py`):**
  - Bumped `SETTINGS_SCHEMA_VERSION = 2` with typed immutable preference dataclasses (`GeneralPreferences`, `AppearancePreferences`, `InteractionPreferences`, `PrivacyPreferences`) and strict clamping/coercion across size (`0.75–1.50`), animation speed (`0.50–1.50`), opacity (`0.60–1.00`), cooldown pace (`0.50–2.00`), history retention (`1–90` days), names, and Phase 06/07 settings.
  - Added lossless in-memory schema migration (`v0`/`v1 -> v2`, preserving custom unknown keys without spurious disk rewrites), explicit `migrate_on_disk()` creating `.v{old}.bak` backups, unsupported future-version protection (no overwrite on load + `.v{ver}.future.bak`), and `.tmp`/`.corrupt` atomic write resilience.
- [x] **Runtime Privacy, Interaction & Visual Controls (`interaction/`, `utilities/`, `ui/`, `core/application.py`):**
  - Wired `ApplicationContext.apply_settings_updates()` to live-apply General, Appearance (aspect-preserving scaling combined cleanly with character scale, `AnimationController.set_speed()`, `BuddyWindow.set_buddy_opacity()`, `SpeechBubble` animation suppression / visibility), Interaction (`proactive_interactions_enabled`, `interaction_cooldown_scale`, `affection_bubbles_enabled`, `suppress_proactive_during_focus` backed by `FocusSessionManager`), Privacy (`conversation_history_enabled`, `retention_days`), Activity (`ActivityMonitor` stop/resume without duplicate timers), and DND/Quiet Hours (immediately hiding active bubbles on DND toggle and syncing `BuddyUtilityPanel` cleanly without resetting running focus sessions).
  - Added `Settings...` entry beside `Buddies...` inside `BuddyInteractionMenu`.
- [x] **Unified Companion Settings UI & Privacy Control Center (`ui/settings_window.py`):**
  - Built scrollable 7-section `BuddySettingsWindow` (`General`, `Appearance`, `Interaction`, `Activity & Focus`, `Notifications`, `Privacy & Data`, `About`) with plain-language controls, instant local persistence indicator, inline validation, per-section reset, honest Phase 10 distinction for `start_with_windows` / System Tray, verified offline/zero-keylogging Privacy Promises, and `%LOCALAPPDATA%/DesktopBuddy` overview + shell folder action.
- [x] **Shared Archive Security, Local Backups & Rollback Restore (`utils/archive_security.py`, `config/backup.py`, `characters/importer.py`):**
  - Extracted shared `utils/archive_security.py` ZIP traversal/symlink/encryption/bomb/case-collision guards shared by both custom pack import and full backups.
  - Implemented `create_backup_archive()` (`BACKUP_FORMAT_VERSION = 1`, `backup_manifest.json` with SHA-256 integrity hashes covering settings, tasks, custom characters, and enabled conversation history while excluding logs/temps) and `inspect_backup_archive()` / `restore_backup_archive()` enforcing strict manifest checksum/version/character-media verification, user preview confirmation, and automatic atomic rollback on mid-restore failure.
- [x] **Safe Partial & Full Data Reset (`config/data_reset.py`, `core/application.py`):**
  - Implemented confirmation-guarded `clear_conversation_history_data`, `clear_tasks_data`, `remove_all_custom_characters` (switching active custom buddy safely back to **Mochi** first), `reset_settings_to_defaults`, and `reset_all_application_data` with rollback snapshot recovery, zero deletion outside `app_data_dir`, and built-in character/log protection.
- [x] Added Phase 09 test suites (`tests/test_settings_persistence_and_migration.py`, `tests/test_backup_restore_and_reset.py`, `tests/test_settings_ui_and_runtime.py`).

### Special Character Integration — cutie gadhi
- [x] **Original Reference Preservation & Extraction Pipeline (`assets/source_art/cutie_gadhi/`, `scripts/generate_cutie_gadhi_assets.py`):**
  - Stored untouched copy of uploaded 4×4 source sprite sheet (`cutie_gadhi_sprite_sheet.jpg`, `1024x1012` JPEG) outside runtime character discovery (`assets/source_art/cutie_gadhi/`).
  - Built deterministic PySide6 extraction pipeline performing black-gutter grid slicing, exterior floodfill background removal (keeping interior shiny black bead eyes and recessed yarn stitches 100% opaque), 1–2px black-matte color decontamination, premultiplied ARGB32 scaling (`0.84x`) onto aligned `256x256` RGBA PNGs (`preview.png` + 50 frames across all 12 canonical states: 6 in `idle`, 4 each in `happy`, `excited`, `sad`, `thinking`, `sleeping`, `talking`, `typing`, `watching`, `listening`, `hugging`, and subtle hop `walking` motion).
- [x] **Character Registry, Personality & Onboarding Fit (`assets/characters/cutie_gadhi/`, `characters/registry.py`, `personality/`, `onboarding/`):**
  - Registered `cutie_gadhi` (`display_name`: `cutie gadhi`) as the 5th built-in companion in `BUILTIN_ORDER`.
  - Authored distinct `CUTIE_GADHI_PERSONALITY_PROFILE` (`proactive_frequency_multiplier=0.85`, gentle/affectionate/shy/curious/ comfort-oriented lines across all 22 categories and 4 `CUTIE_GADHI_CONVERSATION_CHOICES`).
  - Updated `ChooseBuddyScreen` (`QScrollArea` + `84px` compact card height) and `OnboardingWindow` (`560x660`) so all 5 built-in buddy cards render without clipping or scrolling.
- [x] Added regression & alpha-integrity tests (`tests/test_cutie_gadhi_character.py`, `tests/test_cutie_gadhi_animations.py`, `tests/test_cutie_gadhi_integration.py`) and updated 5-companion expectations in `tests/test_characters_collection.py` and `tests/test_character_switching_and_ui.py`.

### Phase 10.0 — Living Companion Experience
- [x] **Distinct Interaction Reactions & Visual Effects (`interaction/events.py`, `emotions.py`, `ui/buddy_surface.py`, `personality/profiles.py`):**
  - Differentiated `Hello` (`talking` + warm wave), `Pet` (character-tailored `happy` / `cutie_gadhi` blush `listening` + floating hearts), `Play` (hop/bounce + stars, `excited` / `happy`), and `Hug` (`hugging` + warm glow + hearts), plus smooth follow-up return from looping states via `InteractionController._followup_timer`.
  - Added single-timer lightweight visual particle effects (`BuddySurface.play_feedback()` at 33ms stopped cleanly on idle/hide/close and gated by `reduced_visual_effects`).
- [x] **Privacy-Safe Typing Reaction Pipeline (`activity/monitor.py`, `state_manager.py`, `interaction/controller.py`):**
  - Added privacy-preserving rapid HID cadence burst detection (`keyboard_activity_detected` / `notify_keyboard_activity()`) with zero keystroke capture, key codes, clipboard, screenshots, mouse coordinates, or window titles.
  - Added `ActivityStateManager.is_typing`, `typing_started` / `typing_stopped` signals, and `typing_timeout_seconds = 4.0`, routing cleanly through `InteractionController` to `typing` (`cutie_gadhi`) or lively `talking` fallback across all 5 built-in buddies and gracefully protecting higher-priority `SLEEPING` and `HUGGING` states.
- [x] **Dynamic 10-Mood Lifecycle & Gentle Unanswered Escalation (`interaction/mood.py`, `tracker.py`, `context.py`):**
  - Implemented `CompanionMood` (`happy`, `excited`, `curious`, `calm`, `shy`, `sleepy`, `bored`, `sad`, `playful`, `frustrated`) and `MoodEngine` decoupled from short-lived `AnimationState`, with gradual idle progression (~2.2m `curious`/`calm` -> ~5m `sleepy`/`bored`), typing/focus/DND protection, emotional sensitivity scaling, and natural recovery.
  - Built 3-stage `UnansweredTracker` (`MAX_STAGE = 3`, response window + cooldown + immediate reset on user reply/interaction + strict suppression under Busy/DND/Quiet hours/Focus/Sleep/Quiet preference) and midnight-safe local completion dates in `utilities/task_manager.py`.
- [x] **Two-Way Offline Chat UI, Weighted Proactive Variety & Busy Mode (`ui/chat_window.py`, `interaction_menu.py`, `personality/conversation.py`, `config/preferences.py`, `core/application.py`):**
  - Built `BuddyChatWindow` (`352x462` floating rounded conversation panel anchored cleanly via `calculate_anchored_popup_position`) with avatar, name, dynamic mood pill, `"I'm busy"` quick toggle + 6 duration chips (`5`, `10`, `15`, `30`, `60` min, `"Until I turn it off"`), active `"Quietly waiting"` banner + `"I'm back"`, Clear button, per-character pastel bubble styling, typing indicator, starter chips, keyboard `Enter`/`Escape` flow, and auto-scroll settle handling.
  - Built `OfflineConversationEngine` combining context/mood/time-of-day weighted proactive sub-categories (with anti-repeat downweighting) and rich intent-classified offline replies (including bespoke warm lines across all 5 buddies, especially `cutie gadhi`).
  - Added additive `SETTINGS_SCHEMA_VERSION = 2` controls (`dynamic_moods_enabled`, `mood_sensitivity`, `unanswered_reactions_enabled`, `idle_sleep_enabled`, `typing_reaction_enabled`, `default_busy_minutes`, `busy_mode_active`, `busy_until_utc`) wired into `BuddySettingsWindow` (`Interaction` & `Activity & Focus` tabs) and `BusyModeManager` UTC deadline persistence with backlog-free expiry.
- [x] Added Phase 10.0 tests (`tests/test_living_interactions_and_typing.py`, `tests/test_mood_unanswered_and_busy.py`, `tests/test_chat_proactive_and_gui.py`).

### Phase 10.1 — All-Character Parity & Real-Time Typing Synchronization
- [x] **Real-Time Keyboard-Only Input Pipeline (`activity/keyboard_input.py`, `typing_cadence.py`, `monitor.py`, `state_manager.py`, `ui/chat_window.py`, `core/application.py`):**
  - Replaced `GetLastInputInfo()` mouse-sensitive typing bursts with Windows Raw Input (`RegisterRawInputDevices(RIDEV_INPUTSINK)` on hidden tool HWND + `QAbstractNativeEventFilter` decoding strictly `GetRawInputData(..., RID_HEADER, ...)` `dwType == RIM_TYPEKEYBOARD` timestamps — zero `VKey`, `MakeCode`, text, or mouse `RIM_TYPEMOUSE` triggers, and no fallback treating mouse movement/clicks as typing).
  - Implemented configurable `TypingCadenceEvaluator` (`min_burst_events=3`, `burst_window_seconds=0.65`, `activation_delay_seconds=0.14`, `short_pause_tolerance_seconds=0.60`, `stop_cutoff_seconds=0.80`) driven by one single on-demand `QTimer` inside `ActivityStateManager`, ignoring single keypresses and stopping within `~800 ms` of final keyboard activity.
  - Separated in-app Chat typing (`BuddyChatWindow.input_edit.textEdited` -> `user_typing_in_chat` / `user_typing_in_chat_stopped`, stopping cleanly on Send/Dismiss and keeping programmatic `setText()` silent).
- [x] **All-Five-Character Reaction, Typing & Personality Parity (`assets/characters/*/character.json`, `animation/animation_state.py`, `personality/profiles.py`, `interaction/controller.py`, `mood.py`, `ui/buddy_surface.py`):**
  - Replaced `"typing": "talking"` fallbacks with character-authentic non-talking focus poses (`default_buddy -> thinking`, `byte -> watching`, `bubbles -> thinking`, `boo -> listening`, `cutie_gadhi -> typing` native) plus synchronized `"typing_tap"` surface effects (`BuddySurface.play_feedback()`).
  - Updated `emotion_overrides`, `_paint_fx_particles` (adding hug aura and pet blush accents), `_followup_timer` idle auto-clear, `_is_playing_typing_state` protection, `MoodEngine.set_character()` idle timestamp reset, and expanded Mochi/Byte/Bubbles/Boo response pools to >= 2 variants across every proactive/unanswered/busy/chat category.
- [x] Added Phase 10.1 tests (`tests/test_keyboard_raw_input_and_cadence.py`, `tests/test_all_character_parity.py`, and updated `tests/test_living_interactions_and_typing.py`).

### Phase 10 — Windows Integration
- [x] **Per-User Windows Startup (`windows/startup.py`, `core/application.py`, `ui/settings_window.py`):**
  - Implemented `WindowsStartupManager` with injectable `RegistryBackend` (`Win32HkcuRunBackend` using `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` with zero admin rights), preferring `pythonw.exe -m desktop_buddy --autostart` (or `<exe> --autostart` when frozen), ephemeral temp/pytest path refusal (`is_ephemeral_runtime_path`), legacy alias duplicate cleanup (`DesktopBuddy`, `com.desktopbuddy.desktop`), install-path mismatch verification & launch repair, and honest Settings error reporting without false success claims.
- [x] **System Tray Lifecycle & Single-Instance Protection (`ui/tray_icon.py`, `windows/single_instance.py`, `ui/buddy_window.py`, `core/application.py`):**
  - Implemented `BuddyTrayController` (`QSystemTrayIcon` + `Show Buddy`, `Hide Buddy`, `Open Utilities`, `Open Settings`, `Pause/Resume Companion Activity`, `Exit Desktop Buddy`, companion-rendered tray icon, availability fallback), optional close-to-tray (`close_to_tray_on_close`), hidden background continuity for `CountdownTimer`/`AlarmScheduler`/`FocusSessionManager`, and full shutdown via `ApplicationContext.exit_application()` cleaning tray, Raw Input, timers, `MainWindow`, and `SingleInstanceGuard` (`QLocalServer`/`QLocalSocket`).
- [x] **Windows Tray Notifications & Non-Blocking Utility Chimes (`windows/notifications.py`, `ui/utility_panel.py`, `ui/settings_window.py`):**
  - Implemented `DesktopNotificationManager` and `SoundEffectPlayer` (`build_soft_chime_wav()` + `winsound.PlaySound` via cached `SND_FILENAME | SND_ASYNC | SND_NODEFAULT`), delivering utility alerts even when hidden while honoring `windows_notifications_enabled`, `utility_sound_enabled`, DND, overnight Quiet Hours, Busy Mode, and duplicate suppression.
- [x] Added Phase 10 tests (`tests/test_windows_integration.py`).

### Phase 11 — Standalone Windows Packaging & Installer Configuration
- [x] **Frozen-Mode Resource, Icon, & Runtime Compatibility (`utils/paths.py`, `characters/registry.py`, `core/constants.py`, `logging/logger.py`, `windows/startup.py`, `core/application.py`, `ui/settings_window.py`):**
  - Implemented `is_frozen()`, `get_bundle_root()`, `get_resource_path()`, `get_app_icon_path()`, updated `get_characters_dir()` for `sys._MEIPASS`, added `runtime=frozen`/`source` logging, guarded `sys.stderr is None` in windowed GUI builds, excluded `_MEI*` temp folders from startup registration, set `SetCurrentProcessExplicitAppUserModelID("com.desktopbuddy.desktop")` and app `windowIcon`, and surfaced packaged runtime state cleanly in About.
- [x] **App Icon, PyInstaller Spec, Build Script, & Inno Setup Configuration (`assets/icons/`, `packaging/`, `scripts/`, `docs/PACKAGING_AND_RELEASE.md`):**
  - Created `scripts/generate_app_icon.py` producing `assets/icons/desktop_buddy.{ico,png}`, checked-in `packaging/desktop_buddy.spec` (`onedir` & `onefile` modes with QtWebEngine/QML/test exclusions), `packaging/version_info.txt`, `scripts/build_windows.py` with distribution integrity checker, per-user non-destructive `packaging/desktop_buddy.iss` (with `PrivilegesRequired=lowest`, `AppUserModelID`, clean HKCU Run uninstall removal, zero `%LOCALAPPDATA%\DesktopBuddy` deletion), and `docs/PACKAGING_AND_RELEASE.md`.
- [x] Added Phase 11 packaging & frozen-compatibility tests (`tests/test_packaging_and_frozen.py`).

## Pending / External Environment Prerequisites

- **Signed Release & Clean-Machine Validation:** Authenticode code-signing certificates are not configured on this development host; the installer is compiled locally with Inno Setup 7.1.1 and still needs external code signing plus clean-VM testing before public distribution.

## Automated Test Results

- `python -m compileall -q src tests scripts`: **passed**.
- `python -m pytest -q`: **187 passed** (Phases 01–11 including `tests/test_packaging_and_frozen.py`) in Qt `offscreen` mode using isolated `tmp_path` directories and mocked OS backends where applicable.
- `%LOCALAPPDATA%/DesktopBuddy` and host HKCU Startup registry keys remained untouched during all automated tests.

## Live Windows Verification Results & Limitations

- Verified Phases 03–10.1 and **cutie gadhi** under live Windows QPA (`windows`) using isolated temp `LOCALAPPDATA` directories:
  - Phase 06 live `get_os_idle_seconds()` benchmark: 1,000 `poll_once()` queries measured `20.568 ms` total (`20.57 us` per poll = ~0.001% CPU at 0.5 Hz, `1,646 bytes` peak traced allocation).
  - Phase 07 live QPA verification (`QT_QPA_PLATFORM=windows`, isolated temp `LOCALAPPDATA`): `initialize_application` completed in `227.63 ms`, process working set `70.92 MB -> 85.24 MB` after all 4 utility tabs rendered, 500 checks in `1.917 ms`.
  - Phase 08 live QPA verification: `initialize_application` `202.46 ms`, avg preview `53.53 ms`, avg switch `168.46 ms`, custom ZIP import `256.20 ms`, working set `88.04 MB -> 98.44 MB`.
  - Phase 09 live QPA verification (`QT_QPA_PLATFORM=windows`, isolated temp `LOCALAPPDATA`): `initialize_application` `427.42 ms`, `BuddySettingsWindow` open & sync `99.06 ms`, backup archive creation `40.86 ms`, verified restore with custom buddy & tasks `515.57 ms`, process working set `81.6 MB -> 98.46 MB` across all 7 tabs, live scaling (`1.25x`), speed (`1.30x`), opacity (`0.80`), DND instant bubble suppression, activity monitor toggle, backup rejection/restore, and full reset; standalone `python -m desktop_buddy.main` restarted into restored state and exited cleanly (`rc == 0`, empty stderr, zero leaked task titles in logs) on `WM_CLOSE`; screenshots of all 7 tabs, menu, and scaled buddy passed visual inspection.
  - Special character (`cutie gadhi`) live QPA verification (`QT_QPA_PLATFORM=windows`, isolated temp `LOCALAPPDATA`): `load_manifest("cutie_gadhi")` `86.77 ms`, decode all 12 animation clips (50 frames) `139.27 ms`, runtime `CharacterLibrary` switch `332.34 ms`; visual inspection confirmed clean light (`#FFFDF9`) and dark (`#1E1B2E`) edges, intact bead eyes/sparks/keyboard, unclipped 5-buddy Onboarding Screen 3 (`560x660`), Character Library card/preview (`"cutie gadhi"`), and speech bubble anchoring.
  - Phase 10.0 & Phase 10.1 live QPA verification (`QT_QPA_PLATFORM=windows`, isolated temp `LOCALAPPDATA`): production `initialize_application()` confirmed active Win32 Raw Input hook (`raw_input_active == True`, `nativeEventFilter` fast-path overhead `0.992 us`/msg, `startup_ms == 696.4 ms`, `idle_cpu_pct == 0.0%`, `sustained_typing_cpu_pct == 0.0%`, working set `130.93 MB -> 153.71 MB` across all 5 spritesheets + Chat UI); all 5 characters (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`) rejected mouse clicks/motion and single keypresses (`0 ms` typing), activated cleanly in `170.2–173.7 ms` (`thinking`/`watching`/`thinking`/`listening`/`typing` + `typing_tap`), preserved active state across `450 ms` pause, stopped cleanly at `807.6–822.3 ms`, and rendered distinct `Hello`/`Pet`/`Play`/`Hug`/`Compliment` animations + Chat/Mood/Busy palettes (`parity_typing_all5.png`, `parity_interactions_all5.png`, `parity_chat_all5.png` verified via image inspection).
  - Phase 10 live Windows Desktop QA (`windows` QPA outside pytest, isolated temp `app_data_dir`, restoring clean host HKCU state afterward): verified live `QSystemTrayIcon` host (`tray_available == True`, `supportsMessages == True`), real `HKCU\...\Run` enable/disable via Settings UI (`"...\pythonw.exe" -m desktop_buddy --autostart`), Win32 `RawInputKeyboardDetector` active (`raw_input_registered == True`, `hwnd = 264060`, `screen_dpr = 1.25`), tray hide keeping active timer running while pausing activity monitor, background timer completion delivering live tray notification and `winsound` asynchronous chime (`sound_played_count == 1`), second OS `python -m desktop_buddy` process exiting in `0.485 s` while restoring hidden buddy via `QLocalServer`, tray pause/resume companion toggle, and clean explicit `Exit Desktop Buddy` shutdown (`primary_exit_code == 0`, shutdown logged, clean HKCU).
  - Phase 11 Standalone Frozen Verification (`onedir` `98.55 MiB` & `onefile` `41.34 MiB`, copied outside repo, sterile `PATH` without `.venv`/Python, `cwd=C:\Windows\System32`, isolated `LOCALAPPDATA`): verified cold onboarding + custom titlebar icon + zero install-dir writes (`install_dir_untouched_by_runtime == True`), pre-configured `cutie_gadhi` launch + visual rendering (`frozen_cutie_gadhi.png`) + speech bubble & menu, single-instance duplicate `.exe` wakeup (`0.578 s`, `rc == 0`), `--autostart --hidden` minimization + restore, simulated install/upgrade/uninstall preserving `tasks.json` and `conversation_history.json`, and `onefile` clean `%TEMP%\_MEI*` cleanup on exit (`onefile_exit_rc == 0`). Note: host security policy denied writing unsigned `.exe` paths into live `HKCU\...\Run` (`PermissionError: [WinError 5] Access is denied`), which `WindowsStartupManager` caught and reported cleanly without misreporting success; frozen `HKCU` Run registry behavior was additionally verified via unit-mocked `RegistryBackend`.
- **Remaining Limitations:**
  - `DesktopBuddy-Setup-0.1.4-win64.exe` is compiled with Inno Setup 7.1.1 (`32,761,314` bytes) and validated on this host (fresh per-user install, launch + tray, Start Menu/desktop shortcuts, single-instance second launch, reinstall-over-existing upgrade, non-destructive uninstall preserving `%LOCALAPPDATA%\DesktopBuddy`), but it has not yet been run on a separate clean Windows PC/VM without Python installed. The optional installer `autostart` task cannot complete on this host because its unsigned `setup.exe` is denied `HKCU\...\Run` writes (same documented host policy as the frozen runtime).
  - Binaries are unsigned (`Get-AuthenticodeSignature` reports `NotSigned`), which can trigger SmartScreen or endpoint AV `HKCU\...\Run` restrictions until signed cleanly prior to public distribution.

## Phase Status

**Phase 11 Complete (Packaging & Installer Delivered; Stop Before Phase 12)** — Reproducible PyInstaller builds (`onedir` and `onefile`) tested independently; per-user installer compiled with Inno Setup 7.1.1 and validated end-to-end; installer/`dist` artifacts remain uncommitted.
