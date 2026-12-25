# Phase 16A — Architecture Audit & Implementation Blueprint

## 1. Existing Architecture Inventory (Reused Assets & Modules)

1. **Application Lifecycle & Runtime Wiring (`src/desktop_buddy/core/application.py`, `core/constants.py`)**:
   - `ApplicationContext` owns `buddy_window`, `animation_controller`, `interaction_controller`, `activity_monitor`, `activity_state_manager`, `speech_bubble`, `interaction_menu`, `utility_panel`, `chat_window`, `character_library`, `settings_window`, and `_shutdown_runtime_components()`.
   - `buddy_window.clicked` connects at startup (`application.py`) to open the menu, and `buddy_window.drag_state_changed` notifies `_on_drag_state_changed(dragging)` to dismiss open menus and update `context.set_runtime_flags(is_dragging=dragging)`.
   - `switch_character()` cancels transient controller state (`cancel_character_transient_state()`), switches `AnimationController` & `CharacterRegistry` manifest, applies character scale + screen clamping, recomputes `resolve_personality_routing(...)`, and calls `interaction_controller.set_personality_routing(...)`.

2. **Pointer Drag & Window Layer (`src/desktop_buddy/ui/buddy_window.py`, `ui/buddy_surface.py`)**:
   - `BuddyWindow` handles `mousePressEvent`, `mouseMoveEvent` (threshold `BUDDY_DRAG_THRESHOLD`), `mouseReleaseEvent`, `moveEvent`, `hide_buddy`, and `closeEvent` with `_reset_drag_state()` and multi-monitor `clamp_drag_position(...)`.
   - Zero pointer/motion velocity/acceleration telemetry or motion classification currently exists.

3. **Interaction State Machine (`src/desktop_buddy/interaction/`)**:
   - `InteractionCategory` (`events.py`) already defines `CLICK`, `PET`, `HUG`, `PLAY`, `GREETING`, `BUDDY_INITIATED`, `USER_RETURNED`, `ACTIVITY_SLEEP`, `DISMISS`, etc.
   - `InteractionContextManager` (`context.py`) enforces cooldowns (`PreferencePolicy` for `quiet`, `balanced`, `very_interactive`), hour rate limits, quiet hours, Busy mode, Focus suppression, DND suppression, and exports/restores per-character transient state via `export_character_session_state()` / `restore_character_session_state()`.
   - `InteractionController` (`controller.py`) owns `_proactive_timer`, `_lifecycle_timer`, `_followup_timer`, `_welcome_timer`, and dispatches chat via `NodePersonalityBridge` (`chat_pipeline.py`), **but** direct interactions (`click`, `pet`, `hug`, `play`, `buddy_initiated`) currently bypass the TypeScript engine and select only static Python `ResponseSelector` pools.

4. **Animation & Living Idle (`src/desktop_buddy/animation/`)**:
   - `AnimationController`, `RigAnimationPlayer`, `RigRenderer`, and `LivingIdleScheduler` (`living_idle.py`) power the 5 original companions + all 13 integrated 2.5D character rigs (`idle`, `happy`, `excited`, `hugging`, `sad`, `curious`, `surprised`, `sleeping`, `thinking`, `listening`, `talking`, plus typing states).
   - `LivingIdleScheduler` already yields zero-frequency background overhead during settled idle while scheduling single-shot blinks and micro-actions.

5. **TypeScript Personality Engine & Bridge (`personality_engine/`, `src/desktop_buddy/personality/node_bridge.py`)**:
   - `PersonalityEngine`, `CharacterBehaviour` presets, `MoodEngine`, `RelationshipManager`, `RepetitionTracker`, `SafetyGuard`, `GroundingValidator`, and persistent NDJSON `stdioServer.ts` already enforce per-character isolation and `ONLINE_INTELLIGENCE_LOCKED = true`.
   - Missing: a dedicated `processInteractionEvent` RPC / engine method that turns structured desktop interaction events (`click`, `repeated_click`, `pet_gentle`, `pet_repeated`, `pet_long`, `pet_paused`, `pet_ended`, `hug`, `play`, `spontaneous_initiative`, `idle_remark`, `attention_invitation`) into character-authentic dialogue without polluting factual user memory.

6. **Settings & Persistence (`src/desktop_buddy/config/preferences.py`, `core/constants.py`, `ui/settings_window.py`)**:
   - Schema v2 `DEFAULT_SETTINGS`, `InteractionPreferences`, `validate_settings_dict`, `section_default_updates`, and `SettingsWindow` handle validation, atomic saves, backup/restore, and reset cleanly.

## 2. Identified Architectural Gaps & Lifecycle Risks

- **No contextual interaction memory**: `InteractionContextManager` stores only a 12-item deque of categories/messages, so repeated clicking vs single click, petting duration/pauses, inactivity return, and attention streaks are indistinguishable across turns.
- **Fixed deterministic proactive interval**: `compute_proactive_interval_ms()` does not randomize intervals within bounded character ranges, does not separate visual idle actions (`LivingIdleScheduler`) from spontaneous dialogue, and does not expose user controls for spontaneous dialogue or attention frequency independently of Busy/Quiet mode.
- **Direct interactions bypass TypeScript engine**: `pet()`, `hug()`, `play()`, `click()`, and `buddy_initiated` do not route structured interaction context through `PersonalityEngine` when Node is available.
- **No desktop motion detection foundation**: `BuddyWindow` drag events emit only `drag_state_changed(bool)` and `moved(x, y)`. There is no immutable sample/event model, no velocity/acceleration smoothing or jitter rejection, and no intermediate motion reaction gate ready for Phase 16B.
- **Lifecycle hazards to prevent**:
  - Motion tracking must **only** run during active left-button drags (zero polling timers when stationary), reset immediately on drag end / `hide_buddy()` / `closeEvent()` / `switch_character()`.
  - Opening `InteractionMenu` on click (`BuddyWindow.clicked`) must coexist cleanly with click reaction tracking (no clobbering menu visibility or active drag detection, no infinite bubble spam on rapid clicking).
  - Phase 16A must **NOT** implement Phase 16B Demon Slayer motion personality rules (no fear of heights, center preference, or character-specific fast-drag complaints).

## 3. Phase 16A Integration Plan

1. **Bounded Per-Character Interaction Memory (`interaction/interaction_memory.py` + `context.py`)**:
   - Track per-character streaks (`click_streak`, `pet_streak`, `last_interaction_category`, `last_interaction_at`, `pet_session_active`, `pet_session_start_at`, `pet_session_count`, `pet_paused`, `stopped_recently`, `returned_from_inactivity`) inside bounded per-character snapshots cleanly exported/restored on `switch_character()`.
2. **Spontaneous Initiative & Randomized Scheduling (`chat_pipeline.py`, `controller.py`, `animation_controller.py`)**:
   - Bounded randomized intervals `[0.80x, 1.25x]` around character-scaled intervals (`attention_initiative_frequency`: `low` / `normal` / `high` + `proactive_frequency_multiplier`), minimum intervals enforced, deduplicated dialogue, strict suppression on busy / quiet / sleeping / hidden / dragging / shutting down, and coordination with `LivingIdleScheduler` so visual micro-actions and dialogue bubbles do not collide simultaneously.
3. **Desktop Motion Detection Foundation (`interaction/motion_tracker.py` & `interaction/motion_reaction.py` + `BuddyWindow` / `ApplicationContext`)**:
   - `DesktopMotionTracker`: event-driven sample ingestion (`start_drag`, `record_sample`, `end_drag`, `cancel`), monotonic clock, finite-coordinate/timestamp validation, rolling smoothing window (size 5), spike suppression, jitter threshold, and immutable `MotionEvent` emission covering all 11 Phase 16A classifications (`DRAG_STARTED`, `GENTLE_MOVEMENT`, `NORMAL_MOVEMENT`, `FAST_MOVEMENT`, `SUDDEN_ACCELERATION`, `UPWARD_MOVEMENT`, `DOWNWARD_MOVEMENT`, `HORIZONTAL_MOVEMENT`, `MOVEMENT_STOPPED`, `DRAG_ENDED`, `STATIONARY_AFTER_DRAG`).
   - `MotionReactionInterface`: receives `MotionEvent`, enforces character scoping, cooldowns, duplicate suppression, settings (`motion_detection_enabled`, `reduced_visual_effects`), and extensibility hooks for Phase 16B without generating generic fast-drag complaints or height-fear dialogue in Phase 16A.
4. **TypeScript Interaction Event Dialogue (`personality_engine/src/core/engine.ts`, `characterBehaviour/characterVoiceRealizer.ts`, `stdioServer.ts`, `node_bridge.py`)**:
   - Add `processInteractionEvent` across TS engine & stdio bridge (`NodePersonalityBridge.generate_interaction_reaction`) with automatic Python fallback (`OfflineConversationEngine` / `ResponseSelector`) using `MoodEngine`, `RelationshipManager`, `RepetitionTracker`, `SafetyGuard`, and `GroundingValidator`, without mutating user factual memory.
5. **Settings & Controls (`core/constants.py`, `config/preferences.py`, `ui/settings_window.py`, `core/application.py`)**:
   - Add validated Schema v2 keys: `interactive_reactions_enabled`, `spontaneous_dialogue_enabled`, `attention_initiative_frequency`, and `motion_detection_enabled`, synced with Busy, Quiet, Reduced Effects, Backup/Restore, and Reset.
