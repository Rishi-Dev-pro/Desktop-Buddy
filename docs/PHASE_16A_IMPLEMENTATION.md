# PHASE 16A — Core Living Companion System Implementation

## Scope & Architectural Boundaries

Phase 16A implements the core Living Companion System and Desktop Motion Detection Foundation inside `D:\projects 2.0\main\D-buddy` while preserving:

- **Offline-first P0 Global Lock** (`ONLINE_INTELLIGENCE_LOCKED = true` / `ONLINE_INTELLIGENCE_ENABLED = False`).
- **Strictly separated Phase 16A / 16B boundary**: no Demon Slayer motion personality matrix, height-fear complaints, tsundere center-placement lore, or generic drag complaints are activated.
- **Standalone TypeScript Personality Engine** (`personality_engine/`) with full offline Python fallback (`src/desktop_buddy/personality/conversation.py`).

## Implemented Components

### 1. Schema v2 Settings & Validation
- **`src/desktop_buddy/core/constants.py`**:
  - Added defaults in `DEFAULT_SETTINGS`: `interactive_reactions_enabled=True`, `spontaneous_dialogue_enabled=True`, `attention_initiative_frequency="balanced"`, `motion_detection_enabled=True`.
- **`src/desktop_buddy/config/preferences.py`**:
  - Registered all four keys in `SECTION_DEFAULT_KEYS["interaction"]`, `InteractionPreferences`, `validate_settings_dict(...)` (`bool_keys` and `"low" | "balanced" | "high"` validation), and `parse_interaction_preferences(...)`.
- **`src/desktop_buddy/ui/settings_window.py`**:
  - Added live-synced Interaction controls (`interactive_reactions_cb`, `spontaneous_dialogue_cb`, `motion_detection_cb`, `attention_freq_combo`) bound to `SettingsManager` and `ApplicationContext.apply_settings_updates(...)`.

### 2. Bounded Character-Scoped Interaction Memory
- **`src/desktop_buddy/interaction/interaction_memory.py`**:
  - `InteractionMemoryTracker` & `InteractionMemorySnapshot` track bounded per-character click bursts (`click_single`, `click_repeated`, `click_annoyed`, `click_cool_off`), petting progression (`pet_gentle`, `pet_repeated`, `pet_long`, `pet_paused`, `pet_ended`), `hug`, `play`, and inactivity returns (`returned_after_inactivity`, `paused_or_stopped`).
  - Integrated into `InteractionContextManager` (`export_character_session_state` / `restore_character_session_state`) so switching characters isolates transient interaction streaks without leaking across characters or contaminating durable factual memory (`companion_memory.json`).

### 3. TypeScript & Python Event Realization
- **`personality_engine/src/core/types.ts`**, **`personality_engine/src/characterBehaviour/interactionEventRealizer.ts`**, **`personality_engine/src/core/engine.ts`**, **`personality_engine/src/bridge/stdioServer.ts`**:
  - Added `processInteractionEvent` and stdio RPC method `process_interaction_event` supporting 15 interaction event types (`click`, `repeated_click`, `click_cool_off`, `pet_gentle`, `pet_repeated`, `pet_long`, `pet_paused`, `pet_ended`, `hug`, `play`, `spontaneous_greeting`, `spontaneous_curious`, `spontaneous_attention`, `spontaneous_playful`, `spontaneous_idle_remark`).
  - Uses active `CharacterBehaviourConfig`, `PersonalityProfile`, `RelationshipState`, `MoodState`, `RepetitionTracker` (via `recordInteractionOutput` without polluting `StructuredSessionMemory` or `CompanionMemoryManager`), and `SafetyGuard`.
- **`src/desktop_buddy/personality/node_bridge.py`**, **`src/desktop_buddy/personality/conversation.py`**, **`src/desktop_buddy/interaction/chat_pipeline.py`**:
  - Added `NodePersonalityBridge.generate_interaction_reaction(...)` and Python fallback `OfflineConversationEngine.select_direct_interaction_text(...)`.
  - Updated `compute_proactive_interval_ms(...)` with bounded randomized jitter (`[0.80, 1.25]`, floored at `1.0` in quiet mode) and `attention_initiative_frequency` scaling (`low=1.35`, `balanced=1.0`, `high=0.72`).

### 4. Coordinated Runtime Lifecycle & Idle Synchronization
- **`src/desktop_buddy/interaction/controller.py`**, **`src/desktop_buddy/animation/rig_player.py`**, **`src/desktop_buddy/animation/animation_controller.py`**, **`src/desktop_buddy/core/application.py`**:
  - Added `InteractionController.click()`, `pet(phase=...)`, `pause_petting()`, `end_petting()`, and `handle_motion_event(...)`.
  - Coordinated `LivingIdleScheduler` visual micro-actions via `AnimationController.is_visual_micro_busy(...)` so spontaneous dialogue defers briefly rather than firing simultaneously with visual micro-actions.
  - Enforced suppression in quiet mode (`quiet_mode`), disabled toggles (`interactive_reactions_disabled`, `spontaneous_disabled`), DND (`dnd`), busy mode (`busy_mode`), sleep (`sleeping`), extended inactivity (`user_inactive`), hidden state (`buddy_inactive`), and shutdown.
