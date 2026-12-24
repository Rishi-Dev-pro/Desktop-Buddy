# Phase 07 — Runtime Switching & State Safety

## 1. Full Character Switch Execution Sequence

`ApplicationContext.switch_character()` (`src/desktop_buddy/core/application.py`) orchestrates full runtime isolation on every companion change:

1. Validate target character via `character_registry.load_manifest(character_id, allow_fallback_to_default=False)`.
2. Hide any visible `SpeechBubble`, clear active micro-reaction overlays on `buddy_window.surface`, call `interaction_controller.cancel_character_transient_state()`, end active conversation turn, and clear active bubble state.
3. Switch 2.5D rig / sprite assets in `AnimationController.switch_character(new_manifest)` and preserve paused animation state when the buddy window is hidden.
4. Recompute scaled window geometry (`default_scale × buddy_size_scale`) and clamp inside current monitor bounds (`ensure_within_screens()`).
5. Resolve display name cleanly (`custom_display_name` if supplied, else new character's `display_name` when switching away from another default display name), then propagate to `BuddyWindow`, `InteractionMenu`, `UtilityPanel`, tray tooltip, and `SettingsWindow`.
6. Resolve personality routing via `resolve_personality_routing()` and apply `interaction_controller.set_personality_routing(routing, preserve_context=False)`, reloading per-character context, mood, durable memory, relationship state, and conversation history.
7. Sync `BuddyCharacterLibrary` active highlight (`set_active_character_id`) and `ChatWindow` (`set_character`), reloading only the target character's saved conversation history into chat bubbles when `conversation_history_enabled` is `True`.
8. Optionally persist `character_id`, `character_display_name`, and updated settings to `settings.json`.

## 2. Delayed Chat Reply & Async Stale-Callback Guards

### 2.1 Chat UI Delayed Reply Timer Guard
In `src/desktop_buddy/ui/chat_window.py`:
- Added `cancel_pending_reply()` to stop `_reply_timer`, clear `_pending_reply_text` / `_pending_reply_character_id`, and hide the typing indicator.
- `ChatWindow.set_character()` invokes `cancel_pending_reply()` whenever `character_id` changes before clearing and reloading bubbles.
- `_flush_pending_reply()` checks `self._pending_reply_character_id == self._character_id` before appending a bubble, discarding any mismatch.

### 2.2 InteractionController Async Sequence & User-Turn Preservation
In `src/desktop_buddy/interaction/controller.py`:
- Tracks `_async_req_seq`, `_async_req_character_id`, and `_pending_async_user_turn`.
- `cancel_pending_online_chat()` and `cancel_character_transient_state()` increment `_async_req_seq`, clear the typing animation flag, reset `_async_req_character_id`, and persist any un-replied `_pending_async_user_turn` cleanly into the **previous** character's `ConversationHistoryStore` record so the user's message is not lost during fast switches.
- `_on_async_online_reply_received()` rejects late replies whose `req_seq != self._async_req_seq` or character mismatches `_active_character_id`, preventing delayed bubbles, animations, or history writes from bleeding into the newly active character.

## 3. Per-Character & Seasonal Persistence Safety

- Switching across all 13 expansion characters plus built-ins (`AVG_SWITCH_MS = 1531.44 ms`, `MAX_SWITCH_MS = 1599.27 ms` with full Node TS bridge re-initialization) preserves per-character mood, conversation history, durable companion memory (`companion_memory.json`), and relationship files independently.
- Changing characters while `seasonal_appearance_enabled` is `True` applies the target character's own holiday profile (or zero holiday attachments if none apply) cleanly and never mutates permanent character manifests or assets.
- `SettingsManager`, `create_backup_archive()`, `restore_backup_archive()`, and `ApplicationContext._resync_runtime_after_storage_change()` preserve and resynchronize `character_id`, `seasonal_appearance_enabled`, `active_seasonal_theme`, and `favourite_characters` cleanly.
