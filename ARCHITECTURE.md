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
│       │   ├── application.py   # Lifecycle orchestration & buddy controller methods
│       │   └── constants.py     # App metadata, defaults, buddy sizing, platform constants
│       ├── config/
│       │   ├── __init__.py
│       │   └── settings.py      # JSON SettingsManager with atomic writes
│       ├── logging/
│       │   ├── __init__.py
│       │   └── logger.py        # RotatingFileHandler setup & lifecycle logs
│       ├── ui/
│       │   ├── __init__.py
│       │   ├── buddy_surface.py # Centered static Phase 02 placeholder surface
│       │   ├── buddy_window.py  # Frameless, transparent, draggable floating window
│       │   ├── main_window.py   # Preserved Phase 01 welcome QMainWindow
│       │   └── positioning.py   # Multi-monitor bounds, clamping, and recovery logic
│       └── utils/
│           ├── __init__.py
│           └── paths.py         # Platform-aware user data path resolution
├── assets/
│   ├── characters/              # Reserved for Phase 03+ character assets
│   ├── icons/                   # Reserved for future application icons
│   └── sounds/                  # Reserved for future notification sounds
├── data/                        # Placeholder for dev data fixtures (ignored except .gitkeep)
├── scripts/                     # Reserved for build/packaging helper scripts
├── tests/
│   ├── __init__.py
│   ├── conftest.py              # Offscreen Qt config and handler cleanup fixture
│   ├── test_application.py      # Metadata, lifecycle, persistence, Phase 01 compatibility
│   ├── test_buddy_window.py     # Window flags, transparency, placeholder, dragging
│   ├── test_config.py           # Path resolution, defaults, updates, corrupt JSON
│   ├── test_logging.py          # Log creation, rotation, invalid levels, cleanup
│   └── test_positioning.py      # Multi-monitor defaults, clamping, negative coords, recovery
├── .gitignore
├── pyproject.toml
├── requirements.txt
├── README.md
├── PROGRESS.md
├── ARCHITECTURE.md
└── DECISIONS.md
```

## Module Responsibilities

- **`desktop_buddy.core.constants`**: Single source of truth for `APP_NAME`, `APP_VERSION`, `APP_IDENTIFIER`, platform support metadata, log rotation limits, buddy window dimensions (`160x160`, `24px` margin, `4px` drag threshold), and `DEFAULT_SETTINGS`.
- **`desktop_buddy.utils.paths`**: Resolves user-data paths (`%LOCALAPPDATA%/DesktopBuddy` on Windows, `~/Library/Application Support/DesktopBuddy` on macOS, `$XDG_DATA_HOME/DesktopBuddy` or `~/.local/share/DesktopBuddy` on Linux/POSIX) and supports explicit `app_data_dir` injection for testing.
- **`desktop_buddy.config.settings`**: Provides `SettingsManager` to create missing config files, read valid config without unnecessary rewrites, safely merge updates using atomic file replacement, and recover cleanly from malformed JSON.
- **`desktop_buddy.logging.logger`**: Configures rotating file logging (`desktop_buddy.log` under `<app_data_dir>/logs/`) using `RotatingFileHandler`, logs startup/shutdown/window events without personal/sensitive data, and provides `shutdown_logging()` to cleanly release file handles.
- **`desktop_buddy.ui.positioning`**: Pure, Qt-geometry-backed positioning layer (`ScreenBounds`, `get_qt_screen_bounds`, `calculate_default_position`, `clamp_position_to_rect`, `clamp_drag_position`, `resolve_window_position`, `parse_saved_position`, `serialize_position`) independent of widget instances.
- **`desktop_buddy.ui.buddy_surface`**: Minimal `QWidget` painting a static centered placeholder silhouette with transparent margins so Phase 03 can replace only the surface renderer.
- **`desktop_buddy.ui.buddy_window`**: Top-level floating `BuddyWindow` configuring frameless, transparent, tool-window, and optional always-on-top flags (`WA_TranslucentBackground`, `WA_ShowWithoutActivating`, `WA_QuitOnClose`), handling thresholded cursor-offset dragging, clamping within desktop screens, and emitting `position_changed`, `visibility_changed`, and `closed`.
- **`desktop_buddy.ui.main_window`**: Preserved Phase 01 welcome `QMainWindow` retained for foundation compatibility.
- **`desktop_buddy.core.application`**: Coordinates initialization order, builds `ApplicationContext` with both `main_window` and `buddy_window`, resolves startup placement, connects position persistence signals, exposes `show_buddy()`, `hide_buddy()`, `toggle_buddy_visibility()`, `set_always_on_top()`, and `close_buddy()`, starts `qt_app.exec()`, and ensures clean shutdown logging and handler cleanup.
- **`desktop_buddy.main`**: Exposes `main()` used by `python -m desktop_buddy.main` and the `desktop-buddy` GUI entry point.

## Floating Window, Positioning & Persistence Flow

1. `initialize_application()` configures logging and loads settings via `SettingsManager.load()` (merging defaults cleanly with existing Phase 01 config files).
2. `BuddyWindow` initializes with `always_on_top` (default `True`), `FramelessWindowHint | Tool | NoDropShadowWindowHint`, `WA_TranslucentBackground`, `WA_ShowWithoutActivating`, and `WA_QuitOnClose=True`.
3. `buddy_window.apply_position(settings.get("buddy_position"))` resolves startup placement via `resolve_window_position()`:
   - **First launch / invalid data:** places the buddy at the bottom-right of the primary screen's `available_geometry` inset by `BUDDY_EDGE_MARGIN` (`24px`), clearing the Windows taskbar.
   - **Saved position on connected monitor:** matches `screen_name` and clamps `(x, y)` inside that monitor's `available_geometry` (handling resolution changes and negative coordinates).
   - **Disconnected monitor:** detects absent `screen_name` and recovers onto the primary available screen clamped inside its work area.
4. During left-button dragging, `BuddyWindow` ignores movement below `BUDDY_DRAG_THRESHOLD` (`4px`), preserves the exact pointer offset inside the window, and validates proposed coordinates with `clamp_drag_position()` across the union of active screens' `available_geometry`.
5. When a drag finishes (`position_changed`) or the buddy closes (`closed`), `ApplicationContext.persist_buddy_position()` saves `{"x": int, "y": int, "screen_name": str}` through `SettingsManager`.
6. In `run_application()`, `context.show_buddy()` displays the floating companion (recovering automatically if `buddy_visible` was saved `False` because no system tray restore control exists yet in Phase 02). During runtime, `hide_buddy()` hides the window without quitting the Qt event loop, and `show_buddy()` restores it in place without restarting.
