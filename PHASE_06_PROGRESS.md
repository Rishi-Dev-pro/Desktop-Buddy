# Phase 06 Progress — Keyboard & Activity Synchronization

**Status:** Complete  
**Branch:** `master`  
**Baseline:** Phase 05 (`83/83` tests) -> Phase 06 (`89/89` tests passed)

---

## 1. Architecture Overview

Phase 06 integrates lightweight, privacy-preserving desktop activity awareness into Mochi without adding keylogging, hooks, external packages, or a second personality engine.

```text
user32.GetLastInputInfo() + kernel32.GetTickCount()
        │  (scalar idle seconds only)
        ▼
  ActivityMonitor (1 single lifecycle QTimer @ 2000 ms)
        │  activity_sampled(idle_s, last_ts)
        ▼
  ActivityStateManager (hysteresis + busy-interaction guard)
        ├── activity_state_changed(str) ──▶ InteractionContextManager
        ├── sleep_requested()           ──▶ InteractionController.handle_activity_sleep() ──▶ AnimationController("sleeping")
        └── wake_requested(extended)    ──▶ InteractionController.handle_activity_wake()  ──▶ AnimationController("happy"/"idle") + cooldown-gated return greeting
```

## 2. Components Implemented

- **`src/desktop_buddy/activity/platform_idle.py`** — Win32 `get_os_idle_seconds()` querying `user32.GetLastInputInfo` + `kernel32.GetTickCount` with 32-bit wraparound arithmetic; gracefully returns `None` outside Windows or on API errors.
- **`src/desktop_buddy/activity/monitor.py`** — `ActivityMonitor` owning a single repeatable `QTimer`, recording only the latest scalar monotonic timestamp and idle duration, dynamically anchoring stale startup OS idle time (`cap_stale_startup_idle`), supporting manual activity updates on direct buddy clicks/drags, and shutting down cleanly.
- **`src/desktop_buddy/activity/config.py`** — `ActivitySettings` dataclass and `parse_activity_settings()` validating, clamping, and recovering invalid/missing/corrupted JSON configuration entries.
- **`src/desktop_buddy/activity/state_manager.py`** — `ActivityStateManager` (`UserActivityState`: `disabled`, `active_working`, `short_inactive`, `extended_inactive`) preventing state flickering with an active-resume cutoff, deferring sleep while user interactions are busy, and emitting distinct wake transitions for short pauses vs extended inactivity.
- **`src/desktop_buddy/core/constants.py` & `core/application.py`** — Added validated Phase 06 defaults in `DEFAULT_SETTINGS`, `ApplicationContext.set_activity_awareness_enabled()`, `ApplicationContext.update_activity_settings()`, pause-on-hide (`hide_buddy()`), and full timer teardown on close/exit.
- **`src/desktop_buddy/interaction/` & `personality/profiles.py`** — Added `ACTIVITY_SLEEP` and `USER_RETURNED` events/emotions, quiet-mode suppression of wake bubbles, proactive bubble suppression while `extended_inactive`, return greeting cooldown tracking, `clear_active_bubble()` sync with `SpeechBubble`, and non-repeating `user_returned` response lines for Mochi.

## 3. Activity-State Lifecycle

1. **Active Working (`active_working`):** Mochi stays calm (`idle`), avoids random interruptions, and lets normal user workflows run smoothly.
2. **Short Inactivity (`short_inactive`):** Triggered after `inactivity_threshold_seconds` (default `90.0s`). Mochi remains calm (`idle`) without flashing premature speech bubbles or sleeping. Returning from a short pause switches silently back to `active_working`.
3. **Extended Inactivity (`extended_inactive`):** Triggered after `extended_inactivity_threshold_seconds` (default `300.0s`), unless deferred because the user has Mochi's menu open, is dragging Mochi, is reading an active speech bubble, or Mochi is playing an active interaction animation. Mochi quietly enters `sleeping` (zero dialogue), and unsolicited proactive check-ins stay paused.
4. **User Returns (`active_working`):** Detected cleanly on fresh OS input or direct buddy click/drag/pet:
   - In `quiet` preference or `activity_return_greeting_enabled=False`: Mochi returns calmly to `idle` with zero speech bubble.
   - In `balanced` (`happy`) / `very_interactive` (`excited`): Mochi wakes visually and optionally displays one short warm greeting (`"Oh! Welcome back..."`) subject to `activity_return_greeting_cooldown_seconds` (default `180.0s`) and dismissal backoff rules.
5. **Disabled (`disabled`):** `set_activity_awareness_enabled(False)` stops `ActivityMonitor` polling completely, persists `"activity_awareness_enabled": false`, and wakes Mochi calmly if currently sleeping.

## 4. Privacy Design & OS API Documentation

- **Exact OS APIs Used:** `user32.GetLastInputInfo` and `kernel32.GetTickCount` via Python `ctypes` (`win32` only).
- **What Is Exposed:** Only a single 32-bit unsigned millisecond tick value (`LASTINPUTINFO.dwTime`) representing when the operating system last observed any mouse/keyboard HID activity.
- **Strictly Prohibited & Absent:** Zero `SetWindowsHookEx` keyboard/mouse hooks, zero `GetAsyncKeyState` polling, zero key codes/characters, zero raw event history arrays, zero mouse coordinate logging, zero screenshots/OCR, zero foreground window title inspection, zero clipboard reads, zero browser history inspection, and zero network transmission.
- **Persistence Audit:** During live tests, persisted user files contained strictly `settings.json` (boolean/numeric config only) and rotating runtime `desktop_buddy.log` (and optional bounded companion choices in `conversation_history.json` from Phase 05). Zero keyboard text or input metadata is stored.

## 5. Configuration Options

| Setting Key | Default | Valid Range / Rules | Behavior |
|---|---|---|---|
| `activity_awareness_enabled` | `true` | `bool` | Master switch; `false` stops `ActivityMonitor` completely |
| `activity_poll_interval_ms` | `2000` | `int` (`250–60000`) | Polling cadence (`0.5 Hz` default) |
| `inactivity_threshold_seconds` | `90.0` | `float` (`5.0–3600.0`) | Short inactivity notice without sleep/messages |
| `extended_inactivity_threshold_seconds` | `300.0` | `float` (`10.0–14400.0`, `>= short`) | Extended pause before silent `sleeping` transition |
| `activity_return_greeting_enabled` | `true` | `bool` | Controls wake-up speech bubble after extended sleep |
| `activity_return_greeting_cooldown_seconds` | `180.0` | `float` (`10.0–3600.0`) | Minimum gap between repeated wake-up speech bubbles |
| `interaction_preference` (Phase 04) | `"balanced"` | `"quiet"`, `"balanced"`, `"very_interactive"` | `"quiet"` wakes calmly with no unsolicited bubble |

## 6. Automated Tests & Results

- `.\.venv\Scripts\python.exe -m compileall -q src tests scripts`: **passed (exit code 0)**.
- `.\.venv\Scripts\python.exe -m pytest -v --tb=short`: **89 passed, 0 failed, 0 warnings** (`83` existing Phase 01–05 regression tests + `6` new Phase 06 tests across [test_activity_monitor.py](tests/test_activity_monitor.py), [test_activity_state.py](tests/test_activity_state.py), and [test_activity_sync.py](tests/test_activity_sync.py)).
- Verified scenarios cover initialization, active/short/extended/return detection, cooldowns, hysteresis anti-flicker, quiet mode, disable toggle & persistence, busy interaction protection (`thinking`/`talking`/`pet`), single-timer enforcement, shutdown/hide cleanup, stale startup idle anchoring, and zero raw input persistence.

## 7. Performance & Overhead Measurements

Measured live on Windows (`win32`, Python `3.12.8`) using real `user32.GetLastInputInfo`:
- **Polling Frequency:** Default `2000 ms` (`0.5 Hz`).
- **Per-Poll Execution Time:** 1,000 consecutive `ActivityMonitor.poll_once()` OS queries completed in `20.568 ms` (**`20.57 microseconds` / poll** -> **~0.001% CPU overhead** at 0.5 Hz).
- **Memory Footprint (`tracemalloc`):** Peak traced allocation across 1,000 live polls was **`1,646 bytes`** (`~1.6 KiB`).
- **Wake State Sync Latency:** Idle-sample poll through `ActivityStateManager -> InteractionController -> AnimationController -> SpeechBubble` completed in **`11.77 ms`**.
- **Teardown:** `ActivityMonitor.is_running`, `InteractionController.proactive_timer_active`, and `AnimationPlayer.timer_active` all verified `False` on `hide_buddy()` and `close_buddy()`.

## 8. Live Windows Verification & Limitations

- Verified programmatically under live Windows QPA (`QT_QPA_PLATFORM=windows`) using an isolated temporary `LOCALAPPDATA` folder (`%LOCALAPPDATA%\DesktopBuddy\settings.json` remained untouched):
  - Real `get_os_idle_seconds()` returned valid non-negative Windows idle seconds (`74.468s`).
  - Live QPA sleep transition switched Mochi cleanly to `sleeping` (`mochi_sleeping.png` captured and visually inspected).
  - Live QPA return-from-inactivity transition woke Mochi to `happy` (`11.77 ms` sync) and displayed wrapped wake greeting `SpeechBubble` (`"Nap complete! Nice to see you back, Jordan!"`, `mochi_wake.png` and `bubble_wake.png` captured and visually inspected).
  - Standalone `python -m desktop_buddy.main` child process initialized with real OS monitoring and exited cleanly with code `0` upon Win32 `WM_CLOSE`.
- **Known Limitations / Non-Interactive Manual Verification Note:**
  - Verification ran in a single-monitor (`\\.\DISPLAY1`) environment without an unlocked interactive desktop foreground (`GetForegroundWindow() == 0`), so real-time 90s/300s waiting by a human user typing on an unlocked desktop should be spot-checked manually when launching `python -m desktop_buddy.main`.
  - Non-Windows platforms fall back gracefully (`get_os_idle_seconds()` returns `None`, degrading to manual-interaction timing rather than polling unsupported OS APIs).

## 9. Remaining Work (Deferred Beyond Phase 06)

- **Phase 07+:** Companion utilities (timers/reminders), multi-character collection & custom imports, settings UI exposing Phase 06 threshold sliders, system tray controls, Windows startup registration, and PyInstaller / Inno Setup packaging.
