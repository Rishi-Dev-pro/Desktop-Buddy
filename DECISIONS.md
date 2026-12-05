# Architectural & Technical Decisions

This document records key technical decisions across Desktop Buddy phases.

## Phase 01 Decisions

### 1. Selection of PySide6
- **Decision:** Use PySide6 (Qt for Python) under LGPL licensing for Windows desktop UI and future PyInstaller packaging.

### 2. Using JSON Configuration Initially (and Deferring SQLite Schema)
- **Decision:** Store flat settings in `%LOCALAPPDATA%/DesktopBuddy/settings.json` while keeping Python 3.12 stdlib `sqlite3` ready for later structured data.

### 3. Storing User Data Outside the Installation Directory
- **Decision:** Keep user config and rotating logs in `%LOCALAPPDATA%/DesktopBuddy/` (with macOS/POSIX fallbacks and `app_data_dir` injection for tests).

### 4. Modular Architecture (`src/` Layout)
- **Decision:** Separate `core/`, `config/`, `logging/`, `ui/`, `utils/` (and in Phase 03 `characters/` and `animation/`).

---

## Phase 02 Decisions

### 5. Qt Window Flags, Windows Transparency, and `WA_QuitOnClose`
- **Decision:** Configure `BuddyWindow` with `FramelessWindowHint | Tool | NoDropShadowWindowHint`, conditional `WindowStaysOnTopHint`, `WA_TranslucentBackground`, `WA_ShowWithoutActivating`, and explicit `WA_QuitOnClose=True` so closing exits `QApplication.exec()` cleanly.

### 6. Position Persistence Format
- **Decision:** Persist `buddy_position` as `{"x": int, "y": int, "screen_name": str}` via `SettingsManager`.

### 7. Multi-Monitor Recovery & Seam-Safe Drag Clamping
- **Decision:** Use `ScreenBounds` snapshots of `availableGeometry`, per-screen clamping/primary fallback, and union-coverage drag clamping to prevent monitor seam jumps.

### 8. Temporary Placeholder Separation
- **Decision:** Isolate rendering inside `BuddySurface` so Phase 03 replaces only surface painting without altering window mechanics.

---

## Phase 03 Decisions

### 9. Chosen Image Format: Individual `256x256` RGBA PNG Frames
- **Decision:** Store character animations as individual `256x256` transparent RGBA PNG files organized by state directory rather than packed sprite sheets.
- **Rationale:** Enables lazy per-state loading at startup (only `idle` frames decode on launch), eliminates sub-rect UV bleed during `SmoothTransformation` scaling, and keeps future character authoring straightforward with standard PNG tools.
- **Consequences:** Slightly more files per character pack (~28 files for 7 states x 4 frames), easily cached per file path in `CharacterAssetLoader`.

### 10. Animation Metadata Format (`character.json`)
- **Decision:** Define character metadata, canvas dimensions, supported states, frame lists, durations (`frame_duration_ms`), `loop`, `priority`, `interruptible`, and `next_state` in a validated JSON manifest (`character.json`).
- **Rationale:** Reuses Python's built-in `json` parser with zero extra dependencies, allows strict upfront schema + path-containment validation before touching image files, and forbids executing any scripts from character folders.
- **Consequences:** Future character packs require only valid PNG frames and `character.json` with no engine code changes.

### 11. Frame Timing Approach (Single `QTimer`, Zero Background Threads)
- **Decision:** Drive frame progression inside `AnimationPlayer` using a single `QTimer` on the Qt GUI thread, pausing automatically when hidden and skipping timer ticks on single-frame loops.
- **Rationale:** Avoids thread synchronization complexity, race conditions on `QPixmap` (which is GUI-thread-bound in Qt), busy loops, and timer duplication; keeps tests deterministic via direct `advance_frame()` stepping alongside `QTest.qWait` checks.
- **Consequences:** Frame ticks stay lightweight (measured `0.75–2.63 ms` for warm transitions).

### 12. State Transition Behaviour & Priority Rules
- **Decision:** Default to `idle`, suppress redundant restarts when the target state is already active, block lower-priority interruptions while `interruptible=False` states run (unless `force=True`), and automatically return to `next_state` (`idle`) when temporary non-looping animations finish.
- **Rationale:** Prevents clipped reaction bursts (such as `excited`) and eliminates jittery frame resets when callers repeatedly request the current state, while allowing looping states (`thinking`, `talking`, `sleeping`, `sad`) to return to `idle` cleanly.

### 13. Two-Level Asset & Scaled Frame Caching Strategy
- **Decision:** Cache decoded `QPixmap` frames by resolved path and `AnimationClip` objects by `(character_id, state)` in `CharacterAssetLoader`, and cache the DPR-aware smoothly scaled `QPixmap` in `BuddySurface`.
- **Rationale:** Prevents re-reading/re-decoding PNGs on state switches and avoids repeating `SmoothTransformation` scaling across identical repaints.
- **Consequences:** `clear_cache()` and `animation_controller.shutdown()` release cached pixmaps cleanly on exit.

### 14. Error Fallback Strategy
- **Decision:** Handle missing manifests, invalid JSON, unsafe paths, missing/corrupt PNGs, dimension mismatches, and unsupported states by logging actionable diagnostics via `desktop_buddy.characters` / `desktop_buddy.animation` and degrading gracefully (`state -> default idle -> BuddySurface static fallback silhouette`).
- **Rationale:** Ensures corrupt or partial custom character packs never crash the desktop companion or modify user files during recovery.

### 15. Separation of Character Pack ID and Buddy Display Name
- **Decision:** Keep `character_id` (`"default_buddy"`) distinct from `character_display_name` (default `"Mochi"`), and apply custom display names via `BuddyWindow.set_display_name()` (`toolTip` and `accessibleName`) rather than changing `BuddyWindow.windowTitle()` (`APP_NAME` / `"Desktop Buddy"`).
- **Rationale:** Decouples asset-pack resolution from user nicknames so renaming Mochi never breaks character loading, and preserves Win32 / test identification of the `"Desktop Buddy"` floating window.
- **Consequences:** Future character packs can keep stable directory IDs while supporting free-form user nicknames.

### 16. Finish-Only Onboarding Completion Persistence
- **Decision:** Store draft onboarding inputs inside `OnboardingController` during Back/Continue navigation and invoke `SettingsManager.update()` with `onboarding_completed = True` only inside `complete_onboarding()` when **Finish** is clicked.
- **Rationale:** Prevents premature completion if a user closes onboarding mid-flow (`X` button) and ensures subsequent restarts resume onboarding cleanly without half-written profile states.
- **Consequences:** Requires calling `context.show_buddy()` before closing `OnboardingWindow` on Finish so `QApplication` keeps running during the handoff.

### 17. Shared Animation Engine Inside Onboarding Preview
- **Decision:** Connect `OnboardingWindow.preview_surface` (`BuddySurface`) to the single `AnimationController` created in `initialize_application()` rather than creating a second character loader, controller, or animation timer.
- **Rationale:** Avoids duplicate PNG decoding, duplicate timers, and memory overhead, while exercising the real Phase 03 Mochi idle and happy states smoothly inside onboarding.
- **Consequences:** Explicitly tracks `_preview_connected` in `OnboardingWindow` so PySide6 does not emit duplicate-disconnect warnings between Finish cleanup and `closeEvent`.

### 18. Preference-Only Persistence for `start_with_windows`
- **Decision:** Save `start_with_windows` (`False` by default) to `settings.json` during onboarding without writing Windows Registry `Run` keys or scheduled tasks in Phase 04.
- **Rationale:** Keeps Phase 04 strictly in scope, avoids side effects on user Registry hives during development and testing, and prepares the schema for later OS startup integration.
- **Consequences:** Screen 5 displays clear copy explaining that the preference is saved cleanly now and OS startup wiring belongs to a later phase.

### 19. Legacy `buddy_visible=False` Normalization Before Onboarding Branch
- **Decision:** Normalize saved `buddy_visible=False` to `True` with the recovery log message at the start of `run_application()`, before branching on `context.needs_onboarding()`.
- **Rationale:** Preserves pre-existing Phase 02 crash/visibility recovery behavior (`test_run_application_restores_visibility_if_saved_false_and_handles_invalid_always_on_top`) without breaking normal first-launch onboarding or altering existing valid config files on `initialize_application()`.

### 20. Event-Driven Interaction Controller Over Scattered Button Callbacks
- **Decision:** Route all user actions (`Pet`, `Hug`, `Hello`, `Play`, `Talk` topics, `Dismiss`) and buddy-initiated check-ins as structured `InteractionEvent` objects through `InteractionController` and `InteractionContextManager`.
- **Rationale:** Centralizes cooldowns, dismissal backoff suppression, anti-repeat tracking, emotion mapping, and history filtering in UI-independent Python classes so future tray menus, hotkeys, or characters trigger identical companion behavior cleanly.

### 21. Separate Personality Data From Interaction Engine and Use Template Variation
- **Decision:** Store Mochi's personality traits, response pools, and companion conversation choices in immutable `PersonalityProfile` data inside `desktop_buddy.personality`, selected cleanly without repeats via `ResponseSelector`.
- **Rationale:** Satisfies local/offline zero-API operation while keeping future Phase 08 character personalities declarative without modifying interaction logic or embedding AI/cloud dependencies.

### 22. Reuse Verified Animation States for Pet/Hug While Preparing for Future `hug` State
- **Decision:** Audit all 7 existing PNG states (`idle`, `happy`, `sad`, `thinking`, `sleeping`, `excited`, `talking`) confirming visually distinct silhouettes and effects, and map `Pet` -> `happy` and `Hug` -> `excited` via `resolve_emotion_and_state()` with profile `emotion_overrides` checked first against `AnimationController.available_states`.
- **Rationale:** Avoids fabricating nonexistent states while visually differentiating affectionate hugs (`excited` star eyes and sparkles) from gentle pats (`happy`), and enables future character packs defining a native `hug` clip to work automatically without changing controller code.

### 23. Bounded Atomic JSON Conversation History Without Raw Keystroke Capture
- **Decision:** Persist meaningful companion turns (`conversation_reply`, `positive_share`, `negative_share`, `encouragement`, `hug`) in `%LOCALAPPDATA%/DesktopBuddy/conversation_history.json` capped at 30 entries / 14 days, excluding mundane click/pet/dismiss events and capturing zero typed keystrokes or desktop activity.
- **Rationale:** Matches existing JSON `SettingsManager` atomic persistence, avoids introducing heavyweight SQLite schema overhead prematurely before Phase 09, and honors strict local privacy boundaries.

### 24. Non-Activating `SpeechBubble` and `Qt.Popup` Contextual Menu Near `BuddyWindow`
- **Decision:** Implement `SpeechBubble` as a `Tool | WA_ShowWithoutActivating` window anchored cleanly outside `BuddyWindow` geometry (tethered on `BuddyWindow.moved`), and `BuddyInteractionMenu` as a `Qt.Popup` toggled on `BuddyWindow.clicked`.
- **Rationale:** Prevents active desktop focus stealing during casual speech bubbles, ensures temporary messages never obstruct clicking or dragging Mochi, flips placement cleanly near screen borders, and leverages Qt's native outside-click + `Escape` dismissal for the contextual menu.

### 25. Win32 `GetLastInputInfo` Over Low-Level Keyboard Hooks
- **Decision:** Detect coarse desktop activity/inactivity via `user32.GetLastInputInfo` + `kernel32.GetTickCount` polled on a `2000ms` `QTimer` rather than installing `SetWindowsHookEx` global keyboard or mouse hooks.
- **Rationale:** `GetLastInputInfo` provides a single millisecond tick timestamp of the latest HID event while making it structurally impossible to observe key codes, characters, typed passwords, mouse coordinates, or window contents, while keeping overhead at ~20.6 us per poll (~0.001% CPU) with zero elevated hooks or security risk.

### 26. Session Startup Idle Offset Anchoring
- **Decision:** When using real OS `get_os_idle_seconds()`, anchor any pre-existing idle duration `>= active_cutoff_seconds` at session start (`_startup_idle_offset`) and drop the offset once fresh user input resets OS idle time.
- **Rationale:** Prevents Mochi from immediately falling asleep at `t=0` if Desktop Buddy starts when the OS session already had several minutes of prior idle time (or in unattended verification environments), while still entering `sleeping` reliably once `extended_inactivity_threshold_seconds` of new idleness elapses.

### 27. Separating Visual Wake Transition From Return Greeting Cooldown
- **Decision:** Always wake Mochi visually from `sleeping` on `USER_RETURNED`, while gating the optional return speech bubble separately on `return_greeting_enabled`, `interaction_preference != "quiet"`, dismissal suppression, and `return_greeting_cooldown_seconds`.
- **Rationale:** Ensures cooldowns or quiet mode prevent repetitive wake-up bubbles without trapping Mochi permanently in `sleeping`.

---

## ADR-013: Deadline-Anchored Utility Timers & Separate Focus Engine Instance (Phase 07)
- **Decision:** Compute `CountdownTimer` remaining time from monotonic + wall-clock deadlines (`max(mono_elapsed, wall_elapsed)`) rather than decrementing UI tick counters, and give `FocusSessionManager` its own composed `CountdownTimer` instance alongside the standalone user `utility_timer`.
- **Rationale:** Prevents timer drift across Qt event-loop jitter or Windows sleep/wake transitions while ensuring running a standalone tea/kitchen timer never clobbers or cross-fires Focus Session completion events.

## ADR-014: Dedicated Atomic `tasks.json` Store with Privacy-Preserving Logging (Phase 07)
- **Decision:** Persist daily tasks cleanly in `%LOCALAPPDATA%/DesktopBuddy/tasks.json` via temporary file write + atomic replace rather than overloading `settings.json` or adding SQLite migrations in Phase 07, and never log `TaskItem.title`.
- **Rationale:** Preserves backward compatibility with Phase 01–06 `settings.json` tests (avoiding spurious rewrites on load), recovers safely from malformed JSON, and keeps personal user task content out of rotating logs.

## ADR-015: Transient In-Session Timer Lifetime Across Hide/Restore vs Exit (Phase 07)
- **Decision:** Active timers, focus sessions, and alarms continue advancing while `BuddyWindow` is hidden (`hide_buddy()` pauses `BreakReminderManager` and `ActivityMonitor` polling only) and stop cleanly on application exit without synthesizing missed alarms on next launch.
- **Rationale:** Matches user expectations (hiding the character to clear screen space must not silently kill an active timer, whereas closing the application completely should not trigger stale fake alarms on restart).

---

## ADR-016: Unified Character Architecture Over Per-Buddy Subclasses (Phase 08)
- **Decision:** Drive all built-in buddies (`default_buddy`, `byte`, `bubbles`, `boo`) and custom user-imported buddies through the single shared `CharacterManifest -> CharacterRegistry -> CharacterAssetLoader -> AnimationController -> BuddySurface -> BuddyWindow` and `PersonalityProfile` pipeline rather than creating character-specific widget classes or renderer branches.
- **Rationale:** Guarantees that every buddy automatically inherits multi-monitor clamping, onboarding live preview, activity sleeping/waking, DND/quiet policies, utility reactions, and bounded memory cleanup while keeping pack authoring purely declarative JSON + raster assets.

## ADR-017: Semantic Animation Fallbacks & 6-State Mandatory Contract (Phase 08)
- **Decision:** Require every character pack to implement 6 core states (`idle`, `happy`, `thinking`, `sleeping`, `talking`, `excited`) while making specialized states (`typing`, `watching`, `sad`, `walking`, `hugging`, `listening`) optional via `STATE_FALLBACK_CHAIN` and per-pack `state_fallbacks`.
- **Rationale:** Prevents pack creators (and built-in variations like Byte's `watching` or Bubbles' `hugging`) from failing validation or falling flat to static `idle` during semantic interactions (`listening -> thinking -> idle`, `hugging -> excited -> happy -> idle`), preserving expressiveness without bloating minimum asset counts.

## ADR-018: Isolated Preview Pipeline in `BuddyCharacterLibrary` (Phase 08)
- **Decision:** Give `BuddyCharacterLibrary` its own `_preview_loader` and `_preview_player` inside the dialog rather than mutating `ApplicationContext.animation_controller` on card selection.
- **Rationale:** Clicking through characters or preview states in the library never flickers or interrupts the user's live desktop buddy, allows instant `Escape`/close cancellation without leaving stale states on desktop, and immediately frees preview pixmap memory when the dialog closes.

## ADR-019: Strict Staged Security Sandbox for Custom `.zip` Imports (Phase 08)
- **Decision:** Extract untrusted `.zip` character packs only into an isolated sibling staging directory after checking size/ratio/entry-count limits, path safety, symlink/encryption flags, magic headers + `QImageReader` decoding of all referenced `.png`/`.gif` frames, and exact file membership (zero unreferenced/unexpected files) before atomic placement under `%LOCALAPPDATA%/DesktopBuddy/characters/<id>`.
- **Rationale:** Eliminates zip-slip traversal, UNC/drive leaks, zip-bombs, disguised executables, corrupt image crashes, and leftover temporary files on Windows without executing any Python or script payloads inside custom packs.

## ADR-020: Missing Custom Pack Fallback While Keeping Explicit Load Diagnostics (Phase 08)
- **Decision:** Automatically recover to `default_buddy` (`Mochi`) at startup when `settings["character_id"]` references a missing or deleted custom character pack, while keeping explicit `initialize_application(..., character_id="...")` overrides (`allow_fallback_to_default=False`) strict for diagnostic/test contracts.
- **Rationale:** Ensures deleting a custom pack externally never crashes startup for real users, while preserving deterministic failure detection when callers explicitly request a nonexistent character ID.

---

## ADR-021: Settings Schema v2 Migration With Read-Only Compatibility & Future-Schema Preservation (Phase 09)
- **Decision:** Advance `SETTINGS_SCHEMA_VERSION` to `2` cleanly, run `v0`/`v1 -> v2` migrations in memory during `SettingsManager.load()` without modifying valid existing files on pure read, write `.v{old}.bak` pre-upgrade backups when persisting migrated configs or calling `migrate_on_disk()`, and preserve untouched files when encountering unknown future versions (`schema_version > 2`) while recording `unsupported_future_version`.
- **Rationale:** Maintains full backward compatibility with pre-existing Phase 01–08 configurations and non-destructive reads while protecting users cleanly against partial upgrades or downgraded installs.

## ADR-022: Centralized Settings Application & Re-Entrancy Guards Over Direct File Writes (Phase 09)
- **Decision:** Route every setting update from `BuddySettingsWindow` through `ApplicationContext.apply_settings_updates()`, performing one atomic `SettingsManager.update()`, applying changes live across existing singleton timers/controllers without spawning duplicates, and guarding bi-directional UI sync with `_syncing` checks across both `BuddySettingsWindow` and `BuddyUtilityPanel`.
- **Rationale:** Prevents duplicate `QTimer` / signal leaks across repeated slider/checkbox changes, guarantees Focus sessions never reset on default updates, and prevents Qt `valueChanged` spinbox ordering side effects during initial UI population.

## ADR-023: Shared Hardened ZIP Security Primitive Layer for Both Custom Imports and Backups (Phase 09)
- **Decision:** Extract path-traversal, UNC/drive, symlink, encryption, case-collision, entry-count, single-file, uncompressed-cap, compression-ratio, and streaming extraction validation into `desktop_buddy.utils.archive_security` shared by `characters/importer.py` and `config/backup.py`.
- **Rationale:** Eliminates duplicate security logic between two adversarial archive boundaries, ensuring backup inspection enforces the exact same ZIP-slip and zip-bomb defenses as custom character imports alongside SHA-256 manifest verification.

## ADR-024: Snapshot-Based Atomic Rollback on Backup Restore & Data Reset Failures (Phase 09)
- **Decision:** Before mutating `%LOCALAPPDATA%/DesktopBuddy` during `restore_backup_archive()` or `reset_all_application_data()`, snapshot existing user stores and custom character packs into an adjacent temporary rollback directory, verify restored/backup artifacts up front, and automatically restore the snapshot if any filesystem failure occurs mid-operation.
- **Rationale:** Prevents partial restores or locked-file errors on Windows from stranding desktop users with half-replaced tasks, missing characters, or corrupt settings.

## ADR-025: Keeping Open Diagnostic Logs Out of Personal Backups and Live Windows Resets (Phase 09)
- **Decision:** Exclude `logs/`, `.tmp`, `.bak`, and `.corrupt` files from backup archives and preserve `logs/` during live `reset_all_application_data()` resets unless explicitly targeted outside an open session, while keeping private task titles and chat text out of logs.
- **Rationale:** Prevents Windows sharing-violation lock errors against `RotatingFileHandler` while the application runs, keeps personal backups small and private, and preserves crash diagnostics across user troubleshooting resets.

## ADR-026: Floodfill & Premultiplied Alpha Extraction for Black-Backdrop Raster Sprite Sheets (`cutie gadhi`)
- **Decision:** Extract `cutie_gadhi` sprites from `assets/source_art/cutie_gadhi/cutie_gadhi_sprite_sheet.jpg` (`1024x1012` JPEG on solid black) using border-seeded floodfill, 1–2px black-matte decontamination, and `Format_ARGB32_Premultiplied` downscaling (`scripts/generate_cutie_gadhi_assets.py`), keeping the raw sheet outside runtime `assets/characters/` discovery.
- **Rationale:** Naive global color keying punches holes in shiny black bead eyes and dark crochet crevices, while scaling un-premultiplied RGBA leaves gray/dark halos on bright desktop wallpapers; exterior floodfill plus premultiplied downscaling preserves handmade yarn textures cleanly across light and dark backgrounds with zero added runtime dependencies.

## ADR-027: Decoupled Companion Mood State Machine & Priority-Guarded Typing Synchronization (Phase 10.0)
- **Decision:** Model persistent emotional mood (`CompanionMood` across 10 moods inside `MoodEngine`) independently from short-lived `AnimationState`, while detecting rapid input cadence in `ActivityMonitor` strictly via idle-delta cadence patterns (zero key hooks, key codes, clipboard, or window metadata) gated behind `SLEEPING`/`HUGGING` priority rules.
- **Rationale:** Mixing mood into `AnimationState` would cause moods to reset every time a 2.5-second reaction ends or typing starts; decoupling lets `cutie gadhi` stay `shy` or `sleepy` across animations while privacy-safe cadence detection brings all 5 companions' typing animations to life without violating privacy guarantees.

## ADR-028: Offline Intent Conversation Engine, Floating Chat Panel & Backlog-Free Busy Mode (Phase 10.0)
- **Decision:** Deliver two-way conversations strictly offline via `BuddyChatWindow` and `OfflineConversationEngine` using local personality templates, weighted context/mood/time-of-day sub-categories, and 3-stage capped `UnansweredTracker`, paired with `BusyModeManager` UTC deadlines that clear silently on expiry without flushing queued interruptions.
- **Rationale:** Zero network dependencies preserve responsiveness and user privacy, range-tracked Qt scrolling (`rangeChanged` + settle check) avoids cut-off multiline bubbles, and backlog-free Busy expiry ensures users return from deep focus cleanly rather than facing a wall of stale popups.

## ADR-029: Header-Only Win32 Raw Input (`RID_HEADER`) & Cadence Filtering Over `GetLastInputInfo` Typing Heuristics (Phase 10.1)
- **Decision:** Replace `GetLastInputInfo()` typing heuristics with Win32 `RegisterRawInputDevices(RIDEV_INPUTSINK)` reading strictly `GetRawInputData(..., RID_HEADER, ...)` `dwType == RIM_TYPEKEYBOARD` timestamps inside `_RawInputNativeFilter`, routed into `TypingCadenceEvaluator` (`min_burst=3`, `activation=140 ms`, `pause_tol=600 ms`, `cutoff=800 ms`), while routing Chat typing via `QLineEdit.textEdited` without mouse-as-typing fallback.
- **Rationale:** `GetLastInputInfo()` resets on every mouse click or pointer motion; `RID_HEADER` never transfers `VKey`, `MakeCode`, or typed characters from user32, cleanly excludes `RIM_TYPEMOUSE`, ignores single isolated keypresses (`Down+Up == 2 < 3`), and stops within ~0.8 s instead of 3–4 s.

## ADR-030: Deliberate Non-Speaking Typing Fallbacks & Cross-Character Parity Overrides (Phase 10.1)
- **Decision:** Re-map typing fallbacks for characters without native typing artwork to non-speaking focus states (`default_buddy -> thinking`, `byte -> watching`, `bubbles -> thinking`, `boo -> listening`, keeping `cutie_gadhi` native `typing`) paired with synchronized `"typing_tap"` surface feedback, and complete `emotion_overrides`, interaction particle differentiation, and multi-variant response pools across all 5 buddies without altering original sprite artwork.
- **Rationale:** Falling back typing to `talking` made Mochi, Byte, Bubbles, and Boo look like they were chatting during keyboard work; reusing genuine focus/attentive animations and pairing them with distinct visual effects and isolated per-character state cleanup preserves each companion's visual identity authentically.

---

## ADR-031: Per-User HKCU Run Startup Integration With Test-Sandbox Isolation & Honest Error Propagation (Phase 10)
- **Decision:** Manage `start_with_windows` exclusively under `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` via an injectable `RegistryBackend` (`Win32HkcuRunBackend` at runtime, `UnsupportedRegistryBackend` when `PYTEST_CURRENT_TEST` is set unless mocked), rejecting ephemeral temp/pytest executables and directories, cleaning duplicate legacy alias entries, preferring `pythonw.exe` in script mode, and reverting stored state + surfacing genuine OS errors in Settings if `OSError`/`PermissionError` occurs.
- **Rationale:** Ordinary Windows users need zero UAC elevation, automated pytest runs must never pollute the developer's Windows registry, stale Run entries after moving installs cause subtle startup breaks, and claiming startup succeeded after a denied write misleads users.

## ADR-032: QLocalServer Single-Instance Pipe Per AppData Directory & Tray Lifecycle Separation (Phase 10)
- **Decision:** Run `SingleInstanceGuard` (`QLocalServer`/`QLocalSocket` over a deterministic hashed `app_data_dir` pipe name) inside `run_application()`, keep `quitOnLastWindowClosed(False)` while `BuddyTrayController` is active so closing Settings/popups while hidden in tray never kills active timers or tray icons, and separate `hide_buddy()` (pauses animations & polling while keeping `CountdownTimer`/`AlarmScheduler`/`FocusSessionManager` alive) from explicit `exit_application()` (full shutdown and pipe/tray cleanup).
- **Rationale:** Scoping single-instance locks by resolved `app_data_dir` enforces one instance for normal desktop launches (`%LOCALAPPDATA%\DesktopBuddy`) while letting isolated test/QA profiles execute safely, and explicit `exit_application()` guarantees zero orphaned PIDs, Windows Raw Input hooks, or lingering tray icons.

## ADR-033: File-Backed Non-Blocking Win32 Async Chimes (`SND_FILENAME | SND_ASYNC`) Over `SND_MEMORY | SND_ASYNC` (Phase 10)
- **Decision:** Generate the soft two-tone PCM WAV chime in memory (`build_soft_chime_wav()`), cache it cleanly inside `<app_data_dir>/cache/desktop_buddy_chime.wav`, and invoke `winsound.PlaySound(..., SND_FILENAME | SND_ASYNC | SND_NODEFAULT)` (falling back to a daemon-thread `SND_MEMORY` call if storage is read-only), delivering tray notifications cleanly via `QSystemTrayIcon.showMessage()` until Phase 11 installer packaging provides a Start-Menu shortcut AppUserModelID for branded WinRT Toast XML.
- **Rationale:** Empirically testing Python 3.12's `winsound` on Windows confirmed `SND_MEMORY | SND_ASYNC` raises `RuntimeError: Cannot play asynchronously from memory`; file-backed `SND_ASYNC` executes non-blockingly in ~3 ms on the caller thread with zero external audio dependencies and clean audio teardown on exit.


## ADR-034: PyInstaller `onedir` Primary Layout With Explicit Unused Qt Module Exclusion (Phase 11)
- **Decision:** Package Desktop Buddy primarily via PyInstaller 6 (`packaging/desktop_buddy.spec`) in `onedir` layout alongside `_internal/`, while supporting `onefile` validation builds via `DESKTOP_BUDDY_BUILD_MODE=onefile`, explicitly excluding `QtWebEngine*`, `QtPdf*`, `QtQml`, `QtQuick*`, `Qt3D*`, `QtMultimedia*`, and dev/test libraries while preserving `qwindows.dll` and image format plugins (`qgif`, `qico`, `qjpeg`).
- **Rationale:** `onedir` starts immediately at Windows sign-in (`--autostart`) without decompressing ~40 MiB into `%TEMP%\_MEI*` on every boot, pairs cleanly with Inno Setup per-user installation (`%LOCALAPPDATA%\Programs\Desktop Buddy`), and avoids ~500 MiB of Chromium/WebEngine binaries when full `PySide6` is installed in the dev venv.

## ADR-035: Non-Destructive Per-User Inno Setup Installer Isolation & Unsigned Release Disclosure (Phase 11)
- **Decision:** Configure `packaging/desktop_buddy.iss` with `PrivilegesRequired=lowest`, `DefaultDirName={localappdata}\Programs\Desktop Buddy`, `AppUserModelID="com.desktopbuddy.desktop"`, clean HKCU Run key cleanup in `CurUninstallStepChanged(usUninstall)`, and zero `[UninstallDelete]` rules targeting `%LOCALAPPDATA%\DesktopBuddy`, while documenting unsigned binary status honestly in `docs/PACKAGING_AND_RELEASE.md` (and leaving external Inno Setup 6 installation as an explicit build prerequisite when absent on the host).
- **Rationale:** Separating binaries (`Programs\Desktop Buddy`) from user data (`DesktopBuddy`) guarantees upgrades and uninstalls never wipe user settings, tasks, conversation history, custom characters, or backups; honest disclosure avoids misrepresenting SmartScreen reputation or bypassing missing third-party installer prerequisites silently.
