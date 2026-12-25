# PHASE 16B — Pre-Implementation Audit

**Repository:** `D:\projects 2.0\main\D-buddy`  
**Phase:** Phase 16B — Demon Slayer Motion Personalities, Character-Specific Reactions & Animation Integration  
**Scope Lock:** Applies strictly to the 13 expansion characters. The 5 original companions (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`) retain their existing behaviour, dialogue, and flat sprite assets untouched.

---

## 1. Phase 16A Motion Architecture Audit

- **Motion Capture (`src/desktop_buddy/ui/buddy_window.py`):**
  - Event-driven `DesktopMotionTracker` activates strictly during left-button dragging (`BUDDY_DRAG_THRESHOLD` crossed) and emits `motion_event_detected(MotionEvent)` during `mouseMoveEvent` and `mouseReleaseEvent`.
  - Background cursor polling does **not** exist; `_reset_drag_state()`, `hide_buddy()`, `closeEvent()`, and `ApplicationContext.switch_character()` invoke `.cancel()` cleanly.
  - Exposes `_screens_provider` returning active monitor `ScreenBounds(name, geometry, available_geometry, is_primary)` tuples (`get_qt_screen_bounds()`), plus `pos()`, `size()`, and `devicePixelRatioF()`.
- **Classification Engine (`src/desktop_buddy/interaction/motion_tracker.py`):**
  - Emits 11 validated `MotionEventType` events (`DRAG_STARTED`, `GENTLE_MOVEMENT`, `NORMAL_MOVEMENT`, `FAST_MOVEMENT`, `SUDDEN_ACCELERATION`, `UPWARD_MOVEMENT`, `DOWNWARD_MOVEMENT`, `HORIZONTAL_MOVEMENT`, `MOVEMENT_STOPPED`, `DRAG_ENDED`, `STATIONARY_AFTER_DRAG`) with rolling smoothing (`window_size=5`), jitter deadzone (`4.0 px`), outlier step clamp (`450.0 px`), sub-`8 ms` spike protection, and strict finite validation.
  - `end_drag()` emits `(DRAG_ENDED, STATIONARY_AFTER_DRAG)` synchronously and clears buffered samples.
- **Reaction Gate & Hook Seam (`src/desktop_buddy/interaction/motion_reaction.py`):**
  - `MotionReactionInterface` enforces `shutting_down`, `motion_enabled`, `interactive_reactions_enabled`, `buddy_visible`, `sleeping`, `stale_character` (`event.character_id != _active_character_id`), `reduced_visual_effects`, per-character cooldowns, and direction/signature duplicate suppression.
  - Exposes `register_behavior_hook(character_id, hook: MotionBehaviorHook)` cleanly, invoked in `InteractionController.handle_motion_event(event)`.
  - Notice that in `MotionReactionInterface.process_motion_event(...)`, lifecycle boundary events (`DRAG_STARTED`, `DRAG_ENDED`, `STATIONARY_AFTER_DRAG`) currently bypass cooldown checks so hooks can perform cleanup/placement/pickup logic safely, while movement/speed events pass through per-character cooldowns.
- **Coordination & Memory (`src/desktop_buddy/interaction/controller.py`, `context.py`, `interaction_memory.py`):**
  - `InteractionController` owns `_proactive_timer`, `_followup_timer`, `_animation_controller`, `_node_bridge`, `_context` (with `InteractionMemoryTracker`), and `_motion_reaction`.
  - Phase 14 visual idle micro-actions coordinate via `AnimationController.is_visual_micro_busy(...)`.

---

## 2. TypeScript Intelligence Engine Audit

- **`personality_engine/src/core/engine.ts` (`processInteractionEvent`)** and **`personality_engine/src/bridge/stdioServer.ts` (`process_interaction_event`)**:
  - `processInteractionEvent` already routes direct clicks/pets/hugs/plays and spontaneous initiatives through `CharacterBehaviourResolver`, `MoodEngine`, `RelationshipManager`, `RepetitionTracker` (`recordInteractionOutput`), and `SafetyGuard`, without mutating durable user factual memory (`CompanionMemoryManager` / `StructuredSessionMemory`).
  - Phase 16B can cleanly extend `InteractionEventInput` and `realizeInteractionEvent(...)` with motion event types (`motion_pickup`, `motion_gentle`, `motion_fast`, `motion_sudden_stop`, `motion_repeated_drag`, `motion_height_nervous`, `motion_height_relief`, `motion_position_preferred`, `motion_position_uncomfortable`, `motion_dizzy`, `motion_recovery`, `motion_attention_seek`) plus structured optional motion metadata (`motionContext`) containing traits/capabilities, screen region (`centre`, `left_corner`, `top_high`, etc.), normalized vertical height ratio, and intensity, alongside capability-guarded fallback lines in Python `OfflineConversationEngine`.
- **Identity & Safety Guarantees:**
  - `CharacterBehaviourConfig` (`ORIGINAL_AND_ANIME_PRESETS` & `CHRISTMAS_PRESETS`), `SafetyGuard`, `GroundingValidator`, `RepetitionTracker`, and `ONLINE_INTELLIGENCE_LOCKED = true` remain intact.

---

## 3. Existing 2.5D Rig Asset Availability Matrix (All 13 Expansion Characters)

Inspected directly from `load_redesigned_character(<cid>)` and `CharacterAssetLoader.load_rig_bundle(...)` in `assets/redesign_rigs/<cid>/`:

| Character | Base Profile | Anim Preset | Base Body Parts (`ground_shadow`, `body`, `arm_rest_left/right`, `head`) | Secondary Animated Parts (`slot`) | Face Variants (`12/12`) | Seasonal Attachments (`christmas`) | Typing Prop Layers (`visible=false` idle) | Reusable Anim Clips |
|---|---|---|---|---|---|---|---|---|
| `shinobu` | `calm_companion` | `composed_grace` | Yes (`body`, `head`, `arm_left`, `arm_right`, `shadow`) | None | `neutral`, `happy`, `sad`, `shy`, `surprised`, `sleepy`, `blink`, `laughing`, `curious`, `petting`, `playful`, `typing` | `christmas_hat` | `keyboard`, arms, hands | 25 standard clips |
| `mitsuri` | `affectionate` | `bouncy_chibi` | Yes | None | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `nezuko` | `affectionate` | `default_gentle` | Yes | `hair_back` (`hair_back`) | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `giyu` | `calm_companion` | `default_gentle` | Yes | None | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `tanjiro` | `best_friend` | `default_gentle` | Yes | None | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `obanai` | `tsundere` | `composed_grace` | Yes | None (Kaburamaru integrated in rig layers) | All 12 | `christmas_hat`, `christmas_collar` | Keyboard + arms/hands | 25 standard clips |
| `yuki` | `shy_companion` | `default_gentle` | Yes | `back_accessory` (`tail` fox tail) | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `ginger` | `chaotic_gremlin` | `default_gentle` | Yes | None | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `peppermint` | `playful_teaser` | `bouncy_chibi` | Yes | `back_accessory` (`wings` fairy wings) | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `lumi` | `calm_companion` | `composed_grace` | Yes | `back_accessory` (`wings`), `halo` (`halo`) | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `holly` | `best_friend` | `default_gentle` | Yes | None | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |
| `snowman` | `best_friend` | `bouncy_chibi` | Yes | None | All 12 | `christmas_hat`, `christmas_collar` | Keyboard + arms/hands | 25 standard clips |
| `minecraft_steve` | `best_friend` | `default_gentle` | Yes | None | All 12 | `christmas_hat` | Keyboard + arms/hands | 25 standard clips |

### Audit Conclusions on Animation & Assets
1. **No raster artwork replacement required:** Every one of the 13 production 2.5D rigs already has complete, transparent-background separated layers (`body`, `head`, `arm_rest_left`, `arm_rest_right`, `ground_shadow`), all 12 dedicated facial expression sprites (with Nezuko's bamboo muzzle baked properly), and optional character-specific articulated layers (`wings`, `tail`, `halo`, `hair_back`).
2. **Missing dedicated physical motion clips in `rig_animations.py`:** While 25 clips exist (`idle`, `happy`, `excited`, `surprised`, `curious`, `head_tilt`, `shy`, `hopping`, `waving`, `frustrated`, etc.), dedicated articulated motion-reaction clips for **pickup anticipation**, **dizzy spin/wobble**, **height-fear trembling** (for height-sensitive characters with fox-tail droop / wing flutter), **sudden stop balance catch**, **graceful/composed recovery**, **uncomfortable/crossed-arm fluster**, and **attention wave bounce** are missing.
3. **Architecture-safe solution:** Extending `rig_animations.py` (`EXPRESSION_PRESETS` + `build_default_clips(...)` + character-specific motion clip style modulation + semantic fallback resolution in `RigAnimationProfile.get_clip(...)`) gives all 13 characters genuinely animated multi-part reactions (`root`, `shadow`, `body`, `head`, `arm_left`, `arm_right`, `wings`, `tail`, `halo`, `hair_back`) with clean easing returning to neutral (`0`/`1.0`), zero transform drift, full compatibility with `christmas_hat`/`christmas_collar`, zero impact on `manifest.supported_states`, and zero changes to the 5 original flat-sprite companions.
