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
