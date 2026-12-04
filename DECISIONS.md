# Architectural & Technical Decisions

This document records key technical decisions across Desktop Buddy phases.

## Phase 01 Decisions

### 1. Selection of PySide6

- **Decision:** Use PySide6 (Qt for Python) as the desktop GUI framework.
- **Rationale:** Official Qt bindings with LGPL licensing, native support on Windows for frameless/transparent layered windows and future system tray integration, and reliable PyInstaller bundling.
- **Consequences:** GUI dependencies remain isolated in `ui/` and `core/application.py`.

### 2. Using JSON Configuration Initially (and Deferring SQLite Schema)

- **Decision:** Use a simple JSON file (`settings.json`) managed by `SettingsManager` for early configuration while keeping Python 3.12's built-in `sqlite3` ready for future structured persistence.
- **Rationale:** Small key-value settings stay human-readable and zero-dependency; avoids premature schema migrations before companion data models exist.
- **Consequences:** Atomic writes and `.corrupt` backup recovery keep configuration safe.

### 3. Storing User Data Outside the Installation Directory

- **Decision:** Store configuration (`settings.json`) and logs (`logs/desktop_buddy.log`) in `%LOCALAPPDATA%/DesktopBuddy/` on Windows (with macOS/POSIX fallbacks).
- **Rationale:** Windows installer directories under `Program Files` are read-only for standard users, and separating user state protects settings across upgrades and keeps local data out of Git.
- **Consequences:** All path resolution flows through `desktop_buddy.utils.paths` with `app_data_dir` injection for isolated tests.

### 4. Modular Architecture (`src/` Layout)

- **Decision:** Organize the package under `src/desktop_buddy/` (`core/`, `config/`, `logging/`, `ui/`, `utils/`).
- **Rationale:** Prevents accidental root-directory imports and maintains clear unit-testable module boundaries.

---

## Phase 02 Decisions

### 5. Qt Window Flags, Windows Transparency, and `WA_QuitOnClose`

- **Decision:** Configure `BuddyWindow` with `FramelessWindowHint | Tool | NoDropShadowWindowHint` plus conditional `WindowStaysOnTopHint`, combined with `WA_TranslucentBackground`, `WA_ShowWithoutActivating`, `setAutoFillBackground(False)`, and explicit `WA_QuitOnClose=True`.
- **Rationale:**
  - `WA_TranslucentBackground` with `FramelessWindowHint` and `NoDropShadowWindowHint` enables true per-pixel alpha transparency (`WS_EX_LAYERED` on Windows) without DWM drop shadows or opaque stylesheets.
  - `Tool` avoids cluttering the Windows taskbar with a floating companion button.
  - Testing PySide6 empirically showed that Qt defaults `Qt.WindowType.Tool` windows to `WA_QuitOnClose=False`, which would leave `QApplication.exec()` hanging after closing the buddy window; explicitly setting `WA_QuitOnClose=True` ensures `close()` / `WM_CLOSE` exits cleanly while `hide()` keeps the session alive.
  - `WA_ShowWithoutActivating` and `NoFocus` ensure appearing or restoring the buddy does not steal keyboard focus from active user applications.
- **Consequences:** Clean, Qt-native Windows 10/11 behaviour with zero Win32 window-hack overrides needed.

### 6. Position Persistence Format

- **Decision:** Store `buddy_position` in `settings.json` as `{"x": int, "y": int, "screen_name": str}` via the existing `SettingsManager`.
- **Rationale:** Including `screen_name` alongside global virtual-desktop coordinates allows startup positioning to identify the previously selected monitor even across multi-monitor coordinate shifts or disconnections, while reusing `SettingsManager` avoids introducing a second persistence mechanism.
- **Consequences:** Existing Phase 01 `settings.json` files without `buddy_position` remain compatible because `SettingsManager.load()` merges defaults in memory without rewriting valid files unnecessarily.

### 7. Multi-Monitor Recovery & Seam-Safe Drag Clamping

- **Decision:** Isolate positioning math in `desktop_buddy.ui.positioning` using `ScreenBounds` snapshots of `availableGeometry`, clamping startup placement per matched monitor (or falling back to the primary monitor if disconnected), and allowing cross-monitor dragging whenever the candidate window rectangle lies inside the union of available screen rectangles.
- **Rationale:** Clamping to a single screen during active dragging causes an abrupt jump when the buddy's center crosses a monitor seam. Checking exact rectangle coverage across the union of `availableGeometry` rectangles permits smooth pixel-by-pixel crossing between adjacent monitors (including negative coordinates) while preventing the window from dangling into dead space in uneven L-shaped monitor layouts.
- **Consequences:** Multi-monitor edge cases are deterministically testable without multi-monitor hardware attached.

### 8. Temporary Placeholder Implementation (`BuddySurface`)

- **Decision:** Separate surface drawing into `BuddySurface`, painting a centered static `QPainter` circle badge with minimal eyes/smile and zero animation.
- **Rationale:** Keeps Phase 02 free of sprite loading, GIF decoding, or Phase 03 character-state logic while providing a visually clear, centered, mouse-interactive target on transparent margins that can be swapped cleanly in Phase 03.
- **Consequences:** Phase 03 can replace or extend `BuddySurface` without rewriting window flags, positioning, or drag handling in `BuddyWindow`.
