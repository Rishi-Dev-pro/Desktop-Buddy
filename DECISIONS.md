# Architectural & Technical Decisions

This document records key technical decisions made in Phase 01 of Desktop Buddy.

## 1. Selection of PySide6

- **Decision:** Use PySide6 (Qt for Python) as the desktop GUI framework.
- **Rationale:**
  - Official Qt bindings with LGPL licensing, avoiding GPL licensing constraints for future commercial or closed-source distribution.
  - Mature support on Windows for frameless/transparent windows, system tray integration, animations, and custom rendering required in later phases.
  - Strong compatibility with PyInstaller bundling on Windows.
- **Consequences:** Adds a moderately sized GUI runtime dependency (`PySide6`), isolated to the UI and application entry layers (`ui/`, `core/application.py`) so core config and logging remain testable without needing full visual rendering.

## 2. Using JSON Configuration Initially (and Deferring SQLite Schema)

- **Decision:** Use a simple JSON file (`settings.json`) managed by `SettingsManager` for Phase 01 configuration, while relying on Python 3.12's built-in `sqlite3` readiness for future structured data.
- **Rationale:**
  - User preferences in Phase 01 are small, flat key-value settings that benefit from human readability and easy inspection/debugging.
  - JSON requires zero third-party dependencies and avoids premature database migrations or ORM overhead before companion state models are designed.
  - `sqlite3` is already included in the Python 3.12 standard library and remains ready for Phase 02+ history/task persistence without bloating Phase 01.
- **Consequences:** Configuration reads/writes remain atomic and simple; if malformed JSON is encountered, the application recovers with defaults and preserves a `.corrupt` backup when repaired.

## 3. Storing User Data Outside the Installation Directory

- **Decision:** Store configuration (`settings.json`) and logs (`logs/desktop_buddy.log`) in `%LOCALAPPDATA%/DesktopBuddy/` on Windows (with macOS and Linux XDG fallbacks), never inside the repository or installed application folder.
- **Rationale:**
  - Windows installer packages (e.g., Inno Setup targeting `Program Files`) install into read-only directories for standard non-administrator user accounts; writing settings or logs there causes `PermissionError`.
  - Keeping user data outside the install directory ensures application upgrades, reinstalls, and uninstalls do not accidentally overwrite user settings or pollute installation cleanup.
  - Separating user data also keeps local runtime files out of Git version control.
- **Consequences:** All path lookups route through `desktop_buddy.utils.paths`, which also accepts an injected `app_data_dir` so automated tests run strictly in temporary directories.

## 4. Modular Architecture (`src/` Layout)

- **Decision:** Organize the codebase under `src/desktop_buddy/` into focused packages: `core/`, `config/`, `logging/`, `ui/`, and `utils/`.
- **Rationale:**
  - `src/` layout prevents accidental imports from the repository root during packaging and testing, ensuring tests exercise the same package boundary distributed via `pyproject.toml`.
  - Separating configuration, logging, path resolution, UI, and application orchestration avoids circular imports and keeps modules small, single-purpose, and independently testable.
  - Keeps Phase 01 minimal while giving Phase 02+ clear places to grow without refactoring the foundation.
- **Consequences:** Slightly more files upfront than a single-script prototype, offset by clean dependency boundaries and fast, isolated unit testing.
