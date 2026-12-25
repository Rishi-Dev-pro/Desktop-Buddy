# PHASE 16A — Desktop Motion Detection Foundation

## Design Principles

Desktop Buddy detects desktop drag gestures strictly as an event-driven signal on `BuddyWindow` during an active left-button drag gesture:

- **Zero background cursor polling timers**: no `QTimer` polls global cursor coordinates when the buddy is idle or untouched.
- **Rolling noise-resilient filtering**: maintains a bounded sample window (`window_size=5`), rejects jitter below `jitter_deadzone_px=4.0`, guards sub-`8 ms` `min_dt_s` timestamp deltas, and clamps single-sample OS jumps above `spike_clamp_step_px=450.0`.
- **Strict input & runtime validation**: `MotionEvent` rejects empty `character_id`, non-numeric/boolean values (`TypeError`), `NaN`/`Inf` (`ValueError`), negative timestamps, negative velocities, and negative durations.

## Classified Motion Event Model (`src/desktop_buddy/interaction/motion_tracker.py`)

`MotionEventType` classifies 11 distinct event types:
1. `DRAG_STARTED`
2. `GENTLE_MOVEMENT` (`smoothed_velocity <= 160.0 px/s`)
3. `NORMAL_MOVEMENT` (`160.0 < smoothed_velocity < 650.0 px/s`)
4. `FAST_MOVEMENT` (`smoothed_velocity >= 650.0 px/s`)
5. `SUDDEN_ACCELERATION` (`acceleration >= 1800.0 px/s^2`)
6. `UPWARD_MOVEMENT`
7. `DOWNWARD_MOVEMENT`
8. `HORIZONTAL_MOVEMENT`
9. `MOVEMENT_STOPPED`
10. `DRAG_ENDED`
11. `STATIONARY_AFTER_DRAG`

Direction vectors resolve onto `MotionDirection` (`UP`, `DOWN`, `LEFT`, `RIGHT`, `UP_LEFT`, `UP_RIGHT`, `DOWN_LEFT`, `DOWN_RIGHT`, `NONE`).

## Window & Controller Integration (`ui/buddy_window.py`, `interaction/motion_reaction.py`, `interaction/controller.py`)

- `BuddyWindow` hooks `DesktopMotionTracker` directly inside `mouseMoveEvent` (on crossing `BUDDY_DRAG_THRESHOLD` and during move updates) and `mouseReleaseEvent` (`end_drag` before `_reset_drag_state`), emitting `motion_event_detected(MotionEvent)`.
- `hide_buddy()`, `_reset_drag_state()`, `closeEvent()`, `ApplicationContext.switch_character()`, and `set_motion_detection_enabled(False)` cancel active drag buffers cleanly so stale samples never carry over.
- `MotionReactionInterface` enforces runtime gates (`shutting_down`, `disabled_by_setting`, `buddy_hidden`, `buddy_sleeping`, `stale_character`, `reduced_visual_effects`), per-character cooldowns, and duplicate direction/event suppression before dispatching any registered `MotionBehaviorHook`.
- By design in Phase 16A, when no Phase 16B character hook is registered, `MotionReactionInterface` emits non-intrusive `eligible=True, handled=False, routed_to_dialogue=False` decisions with zero generic drag complaints.
