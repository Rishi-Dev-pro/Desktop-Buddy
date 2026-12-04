# Architecture Overview

## Project Structure

```text
D-buddy/
├── src/
│   └── desktop_buddy/
│       ├── __init__.py          # Package version and name exports
│       ├── __main__.py          # `python -m desktop_buddy` entry wrapper
│       ├── main.py              # CLI / GUI entry point (`main()`)
│       ├── core/
│       │   ├── __init__.py
│       │   ├── application.py   # Lifecycle orchestration & error boundary
│       │   └── constants.py     # App metadata, defaults, platform constants
│       ├── config/
│       │   ├── __init__.py
│       │   └── settings.py      # JSON SettingsManager with atomic writes
│       ├── logging/
│       │   ├── __init__.py
│       │   └── logger.py        # RotatingFileHandler setup & lifecycle logs
│       ├── ui/
│       │   ├── __init__.py
│       │   └── main_window.py   # Temporary Phase 01 welcome QMainWindow
│       └── utils/
│           ├── __init__.py
│           └── paths.py         # Platform-aware user data path resolution
├── assets/
│   ├── characters/              # Reserved for future character assets
│   ├── icons/                   # Reserved for future application icons
│   └── sounds/                  # Reserved for future notification sounds
├── data/                        # Placeholder for dev data fixtures (ignored except .gitkeep)
├── scripts/                     # Reserved for build/packaging helper scripts
├── tests/
│   ├── __init__.py
│   ├── conftest.py              # Offscreen Qt config and handler cleanup fixture
│   ├── test_application.py      # Metadata, Qt init, welcome UI, error handling
│   ├── test_config.py           # Path resolution, defaults, updates, corrupt JSON
│   └── test_logging.py          # Log creation, rotation, invalid levels, cleanup
├── .gitignore
├── pyproject.toml
├── requirements.txt
├── README.md
├── PROGRESS.md
├── ARCHITECTURE.md
└── DECISIONS.md
```

## Module Responsibilities

- **`desktop_buddy.core.constants`**: Single source of truth for `APP_NAME`, `APP_VERSION`, `APP_IDENTIFIER`, platform support metadata, log rotation limits, and `DEFAULT_SETTINGS`.
- **`desktop_buddy.utils.paths`**: Resolves user-data paths (`%LOCALAPPDATA%/DesktopBuddy` on Windows, `~/Library/Application Support/DesktopBuddy` on macOS, `$XDG_DATA_HOME/DesktopBuddy` or `~/.local/share/DesktopBuddy` on Linux/POSIX) and supports explicit `app_data_dir` injection for testing.
- **`desktop_buddy.config.settings`**: Provides `SettingsManager` to create missing config files, read valid config without unnecessary rewrites, safely merge updates using atomic file replacement, and recover cleanly from malformed JSON.
- **`desktop_buddy.logging.logger`**: Configures rotating file logging (`desktop_buddy.log` under `<app_data_dir>/logs/`) using `RotatingFileHandler`, logs startup/shutdown metadata without personal/sensitive data, and provides `shutdown_logging()` to cleanly release file handles.
- **`desktop_buddy.ui.main_window`**: Implements the temporary Phase 01 `MainWindow` displaying the application name, version, and welcome message.
- **`desktop_buddy.core.application`**: Coordinates startup order, sets `QApplication` metadata, initializes `MainWindow`, executes the Qt event loop, catches startup/runtime errors cleanly, and flushes/closes logging on exit.
- **`desktop_buddy.main`**: Exposes the `main()` function used by `python -m desktop_buddy.main` and the `desktop-buddy` GUI entry point.

## Application Initialization Flow

1. `main()` calls `run_application()`.
2. `initialize_application()` resolves the application-data directory (`get_app_data_dir`).
3. Logging is initialized first with `INFO` level so any configuration warnings during load are recorded in `desktop_buddy.log`.
4. `SettingsManager.load()` reads `settings.json` (creating defaults if missing, or falling back safely if malformed).
5. If `settings["log_level"]` differs from `"INFO"`, `configure_logging()` reapplies the configured log level cleanly without duplicating handlers.
6. `log_startup()` records non-sensitive application version, platform, and Python version metadata.
7. `_get_or_create_qt_application()` creates or reuses `QApplication` and sets application name, version, organization name, and domain.
8. `MainWindow(settings=settings)` builds the temporary welcome UI.
9. `run_application()` shows `main_window`, starts `qt_app.exec()`, logs shutdown (`log_shutdown()`), and closes handlers (`shutdown_logging()`) in a `finally` block.

## Configuration Flow

- On first run, `SettingsManager.load()` creates `<app_data_dir>/settings.json` atomically (`tempfile.mkstemp` + `os.fsync` + `os.replace`) using `DEFAULT_SETTINGS`.
- On subsequent runs with valid JSON, `load()` merges missing default keys in memory and returns the result without rewriting the existing file on disk.
- `set()` and `update()` write only when values change, the file is missing, or the prior file was recovered from corruption.
- If `settings.json` contains malformed JSON or a non-object root, `load()` logs a warning, preserves the unreadable file intact, and returns defaults. If a later write occurs, the corrupt file is backed up to `settings.json.corrupt` before writing the new valid JSON.

## Logging Flow

- Logs are written to `<app_data_dir>/logs/desktop_buddy.log`.
- `RotatingFileHandler` caps each log file at 1 MiB (`LOG_MAX_BYTES = 1_048_576`) and retains up to 5 backups (`LOG_BACKUP_COUNT = 5`) using UTF-8 encoding.
- Log entries never record passwords, typed user text, or environment secrets.
- `shutdown_logging()` flushes and closes all handlers attached to the `desktop_buddy` logger before reconfiguration and on application exit.

## Important Architectural Decisions

Architectural rationale is documented in [DECISIONS.md](DECISIONS.md), covering the selection of PySide6, initial JSON configuration, external user-data storage, and modular package boundaries.
