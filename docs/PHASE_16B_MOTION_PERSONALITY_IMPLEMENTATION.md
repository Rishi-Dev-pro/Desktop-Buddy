# Phase 16B — Motion Personality Implementation

## 1. Architecture & Scope Isolation

Phase 16B builds directly on Phase 16A's `DesktopMotionTracker`, `MotionReactionInterface`, and `InteractionController` motion pipeline without rewriting or destabilizing the core event/timer loop.

### Original 5 Companions Preserved Unchanged

`get_character_motion_profile(character_id)` in [`src/desktop_buddy/interaction/motion_profiles.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/interaction/motion_profiles.py) restricts Phase 16B motion personality profiles strictly to the 13 expansion IDs (`_PHASE_16B_ELIGIBLE_IDS`). For `default_buddy`, `byte`, `bubbles`, `boo`, and `cutie_gadhi` (or unknown IDs), it returns `None`, leaving their existing Phase 16A behavior, artwork, and dialogue completely untouched.

### Component Responsibilities

| Layer | File | Responsibility |
| --- | --- | --- |
| Motion Profile Schema | `src/desktop_buddy/interaction/motion_profiles.py` | Frozen validated `CharacterMotionProfile`, `EXPANSION_MOTION_PROFILES` for all 13 expansion companions, strict capability invariants |
| Screen Geometry Intelligence | `src/desktop_buddy/interaction/screen_position.py` | Monitor-normalized `ScreenPositionContext` across multi-monitor & DPI-scaled desktops + `evaluate_position_comfort` with height hysteresis |
| Motion Reaction Planner | `src/desktop_buddy/interaction/motion_planner.py` | 9-state lifecycle (`MOTION_REACTION_STATES`), capability gating, per-character cooldowns, repeated drag detection, anti-spam dialogue suppression |
| Intermediate Hook Interface | `src/desktop_buddy/interaction/motion_reaction.py` | `MotionReactionDecision` metadata (`reaction_state`, `recovery_animation`, `motion_context`) + `motion_sensitivity` scaling |
| Runtime & Settings | `src/desktop_buddy/core/constants.py`, `src/desktop_buddy/config/preferences.py`, `src/desktop_buddy/ui/settings_window.py`, `src/desktop_buddy/core/application.py` | Compact `motion_sensitivity` setting (`low`, `normal`, `high`), geometry provider binding, character switch cleanup |
| Dialogue Realization | `personality_engine/src/characterBehaviour/motionEventRealizer.ts`, `interactionEventRealizer.ts`, `engine.ts`, `bridge/stdioServer.ts`, `src/desktop_buddy/personality/conversation.py` | 12 `motion_*` dialogue events, strict `TS_CAPABILITY_DEFAULTS`, online lock (`ONLINE_INTELLIGENCE_LOCKED = true`), GroundingValidator + RepetitionTracker, Python fallback |

## 2. Capability Gating & State Lifecycle

`CharacterMotionProfile.__post_init__` enforces capability consistency at construction time:
- `fear_of_heights > 0.0` requires `supports_fear_of_heights=True` (enabled only for `yuki` and `lumi`).
- `attention_seeking > 0.0` requires `supports_attention_seeking=True` (enabled only for `mitsuri`, `obanai`, and `peppermint`).
- `to_capability_dict()` exports only sanitized non-PII trait/capability flags into `motionContext` for TypeScript dialogue planning.

`MotionReactionPlanner` tracks per-character transient state across 9 lifecycle states:
`neutral`, `being_moved`, `surprised`, `uncomfortable`, `dizzy`, `frightened`, `enjoying_movement`, `attention_seeking`, `recovering`.

Transient state is cleared cleanly on character switch and application shutdown via `clear_character_state()`.

## 3. Screen Position & Height Fear Rules

`analyze_screen_position(window_rect, screens, dpi_scale=...)` normalizes buddy coordinates onto the active monitor's `available_geometry`:
- Classifies `region` (`centre`, `top_left`, `top_right`, `bottom_left`, `bottom_right`, `top`, `bottom`, `left`, `right`).
- Identifies `is_high_altitude` (`y_ratio <= 0.24`), `is_corner`, and `is_centre`.

`evaluate_position_comfort(...)` prevents spurious false triggers:
- Small nudges near the top edge do **not** trigger fear of heights: requires both high altitude and significant upward travel (`upward_travel_px >= max(65.0, screen_height_px * 0.10) * dpi_scale` or `start_y_ratio - y_ratio >= 0.18`).
- Returning to `y_ratio >= 0.52` while `was_height_frightened=True` emits `height_relieved=True` and plays `motion_height_relief`.
- Position preferences (`centre` for Mitsuri, `quiet_corner` for Giyu/Obanai/Lumi, `bottom`/`quiet_corner` for Yuki) emit expressive reactions only after meaningful relocations without overriding or fighting user mouse drags.

## 4. Settings & Runtime Safety Gates

- Reuse existing Phase 16A toggles (`motion_detection_enabled`, `interactive_reactions_enabled`, `spontaneous_dialogue_enabled`, `attention_initiative_frequency`, `reduced_visual_effects`).
- Added a single compact dropdown (`motion_sensitivity_combo`: `"low"`, `"normal"`, `"high"`) stored under `"motion_sensitivity"` in `DEFAULT_SETTINGS`.
- Sleeping (`buddy_sleeping`) suppresses motion events, reduced visual effects throttle rapid motion cascades, and active `typing` animations are preserved without visual interruption.
