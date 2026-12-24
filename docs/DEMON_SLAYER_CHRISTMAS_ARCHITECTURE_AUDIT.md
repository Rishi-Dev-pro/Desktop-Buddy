# Demon Slayer × Christmas — Phase 01 Architecture Audit

**Phase:** 01 — Architecture Audit & Multi-Character Foundation  
**Repository:** `D:\projects 2.0\main\D-buddy` (`APP_VERSION = "0.1.4"`)  
**Scope:** Strictly read-only architectural inspection and foundation design (no visual assets, animations, or engine rewrites implemented).  

---

## 1. Inspected Repository Components & Symbol Map

Every file, class, and data flow below was directly verified in the repository:

| Audit Area | Verified File(s) | Key Symbols & Data Structures | Current Responsibility |
|---|---|---|---|
| **A. Manifest & Schema** | [`src/desktop_buddy/characters/models.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/characters/models.py)<br>[`src/desktop_buddy/characters/manifest.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/characters/manifest.py) | `CharacterManifest`, `CharacterSummary`, `CharacterValidationError`, `parse_character_manifest()`, `load_character_manifest()`, `MAX_SCHEMA_VERSION = 1` | Enforces Schema v1 (`character.json` / `buddy.json`), path-traversal safety, `.png`/`.gif` frame lists, `MAX_CANVAS_SIZE = 512`, `MAX_TOTAL_FRAMES = 512`, optional `personality_profile_id`, inline safe JSON `personality`. |
| **B. Built-in Registration** | [`src/desktop_buddy/characters/registry.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/characters/registry.py#L22)<br>[`assets/characters/`](file:///d:/projects%202.0/main/D-buddy/assets/characters) | `BUILTIN_ORDER`, `CharacterRegistry`, `discover_manifests()`, `list_characters()`, `load_manifest()` | Hardcodes 5 built-ins (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`) before alphabetical custom packs; ensures directory name matches `character_id` and rejects duplicate IDs. |
| **C. Custom Pack Import** | [`src/desktop_buddy/characters/importer.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/characters/importer.py)<br>[`src/desktop_buddy/utils/archive_security.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/utils/archive_security.py) | `import_character_zip()`, `collect_validated_archive_entries()`, `validate_archive_entry_name()` | Stages ZIPs safely, blocks traversal/UNC/symlinks/zip-bombs/DOS reserved device names/alias collisions, rejects built-in ID collisions, validates frames with `inspect_media_file()`. |
| **D. Identity Metadata** | [`src/desktop_buddy/personality/profiles.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/personality/profiles.py#L1419-L1456)<br>[`personality_engine/src/response/identityRealizer.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/response/identityRealizer.ts) | `build_trusted_character_identity()`, `realizeCharacterIdentity()`, `FOREIGN_CUTIE_BODY_RE` | Extracts sanitized `characterId`, `displayName`, `description`, `tagline`, `artStyle`, `isBuiltin` from verified manifest and prevents Cutie Gadhi anatomy (`octopus`/`yarn`/`tentacles`) from leaking onto other characters. |
| **E. Selection & Switching** | [`src/desktop_buddy/core/application.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/core/application.py#L455-L555)<br>[`src/desktop_buddy/ui/character_library.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/ui/character_library.py) | `ApplicationContext.switch_character()`, `CharacterLibraryWindow` | Validates manifest, clears active bubble/FX/transient timers, swaps `AnimationController`, updates scale/display name, updates `InteractionController` routing, syncs UI windows, persists `character_id`. |
| **F. Personality Routing** | [`src/desktop_buddy/core/constants.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/core/constants.py#L38-L50)<br>[`src/desktop_buddy/personality/profiles.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/personality/profiles.py#L1459-L1560) | `PERSONALITY_PROFILE_OPTIONS`, `resolve_personality_routing()`, `ResolvedPersonalityRouting`, `_PERSONALITY_REGISTRY` | Resolves `(1) explicit setting` -> `(2) custom manifest` -> `(3) builtin auto (cutie_gadhi -> TS, others -> Python)` -> `(4) Python generic fallback`. |
| **G. Python <-> TS Bridge** | [`src/desktop_buddy/personality/node_bridge.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/personality/node_bridge.py)<br>[`personality_engine/src/bridge/stdioServer.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/bridge/stdioServer.ts) | `NodePersonalityBridge`, `NODE_ENGINE_PROFILE_IDS`, `dispatchBridgeRequest()` | Persistent single Node child process over NDJSON stdin/stdout; enforces `ONLINE_INTELLIGENCE_LOCKED`, supports async Futures + bounded timeouts, falls back cleanly to Python `OfflineConversationEngine`. |
| **H. Context & Memory** | [`personality_engine/src/context/contextManager.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/context/contextManager.ts)<br>[`personality_engine/src/context/companionMemoryManager.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/context/companionMemoryManager.ts)<br>[`src/desktop_buddy/interaction/companion_memory.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/interaction/companion_memory.py)<br>[`src/desktop_buddy/interaction/history.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/interaction/history.py) | `ConversationContextManager`, `CompanionMemoryManager`, `CompanionMemoryStore`, `ConversationHistoryStore` | TS holds 5-layer bounded context (`recentTurns <= 12`, `facts <= 16`, rolling summary) and durable PII-scrubbed `companion_memory.json`; Python holds `conversation_history.json` (`<= 30` records). |
| **I. Relationship Persistence** | [`personality_engine/src/relationship/relationshipManager.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/relationship/relationshipManager.ts) | `RelationshipManager`, `RelationshipStoreSnapshot`, `RELATIONSHIP_STATE_FILENAME = "relationship_state.json"` | Evolves `familiarity`, `trust`, `comfort`, `affection`, `tier` across sessions; debounces atomic disk writes; currently keyed by **`profileId`**, not `characterId`. |
| **J. State Isolation Sync** | [`src/desktop_buddy/interaction/controller.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/interaction/controller.py#L286-L324)<br>[`src/desktop_buddy/interaction/lifecycle_sync.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/interaction/lifecycle_sync.py#L72-L97) | `InteractionController.set_personality_routing()`, `apply_personality_routing_sync()` | Clears Python `recent_user_messages` & Python `context` when `preserve_context=False`; switches active TS `MoodEngine` profile; **does not clear or swap TS `ConversationContextManager` per character**. |
| **K. Visual Renderer** | [`src/desktop_buddy/ui/buddy_window.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/ui/buddy_window.py)<br>[`src/desktop_buddy/ui/buddy_surface.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/ui/buddy_surface.py) | `BuddyWindow`, `BuddySurface`, `compute_centered_aspect_rect()`, `_get_scaled_pixmap()`, `_paint_fx_particles()` | Frameless `WA_TranslucentBackground` tool window rendering a single scaled `QPixmap` + math bounce offset (`_compute_fx_offset`) + vector heart/star accents on a 33ms `QTimer` when active (`0 Hz` when idle). |
| **L. Animation Engine** | [`src/desktop_buddy/animation/animation_state.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/animation_state.py)<br>[`animation_definition.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/animation_definition.py)<br>[`animation_player.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/animation_player.py)<br>[`animation_controller.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/animation_controller.py) | `AnimationState` (12 states), `AnimationDefinition`, `AnimationClip`, `AnimationPlayer`, `AnimationController` | Frame-sequence `QTimer` player (`>= 16ms`), priority + `interruptible` checks, semantic fallback chain (`resolve_fallback_state()`), and `next_state` auto-return for one-shot clips. |
| **M. Asset Loading & Caching** | [`src/desktop_buddy/characters/asset_loader.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/characters/asset_loader.py) | `CharacterAssetLoader`, `inspect_media_file()` | Lazily loads & caches per-path PNG/GIF `QPixmap`s (`_frame_cache`, `_gif_cache`, `_clip_cache`) keyed by `(character_id, state)` and calls `evict_character(old_id)` upon switch. |
| **N. Expression & Mood** | [`src/desktop_buddy/interaction/emotions.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/interaction/emotions.py)<br>[`personality_engine/src/mood/moodEngine.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/mood/moodEngine.ts) | `EMOTION_MAPPINGS`, `EmotionSpec`, `MoodEngine` | Maps `InteractionCategory` / TS reply `preferredAnimation` onto the 12 `AnimationState`s + `visual_feedback` kind; TS `MoodEngine` stores isolated `StoredMoodBucket` per **`profileId`**. |
| **O. Settings & Preferences** | [`src/desktop_buddy/config/preferences.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/config/preferences.py)<br>[`src/desktop_buddy/ui/settings_window.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/ui/settings_window.py) | `validate_settings_dict()`, `migrate_settings_dict()`, `SettingsWindow`, `ONLINE_INTELLIGENCE_ENABLED = False` | Stores one global `character_id`, `character_display_name`, `personality_profile`; forces `conversation_mode = "offline"`, `online_consent_granted = False`. No per-character override map or `seasonal_theme`. |
| **P. Backup, Restore & Reset** | [`src/desktop_buddy/config/backup.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/config/backup.py)<br>[`src/desktop_buddy/config/data_reset.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/config/data_reset.py) | `BACKUP_FORMAT_VERSION = 2`, `create_backup_archive()`, `restore_backup_archive()`, `reset_all_application_data()` | Validates & atomically swaps `settings.json`, `tasks.json`, `conversation_history.json`, `relationship_state.json`, `companion_memory.json`, and `AppData/characters/`. Enforces `MAX_BACKUP_FILES = 400`, `MAX_BACKUP_ARCHIVE_BYTES = 20 MiB`. |
| **Q. Perf & Resource Mgmt** | `BuddySurface._scaled_cache_key`, `CharacterAssetLoader.evict_character`, `RelationshipManager.flush`, `stdioServer` | Single persistent Node PID, debounced disk writes (`-89.9%` in P8), DPR-cached scaling, lazy frame decode | Strong low-RAM discipline today; switching evicts previous sprite frames. Multiplying full spritesheets across 13 layered characters requires lazy part loading & shared reusable components. |

---

## 2. End-to-End Character Lifecycle Map

```text
[Startup / Library Open]
  └─> CharacterRegistry.discover_manifests()
        ├─ reads builtin assets/characters/<id>/character.json
        └─ reads AppData/characters/<id>/character.json
              └─ parse_character_manifest() -> CharacterManifest (Schema v1 only)

[User Selects Character]
  └─> ApplicationContext.switch_character(character_id)
        ├─ Clears active bubble, BuddySurface FX, controller transient timers
        ├─ AnimationController.switch_character(new_manifest)
        │     ├─ CharacterAssetLoader.load_animation(new_manifest, default_animation)
        │     ├─ AnimationPlayer.play(idle_clip) -> frame_ready -> BuddyWindow -> BuddySurface
        │     └─ CharacterAssetLoader.evict_character(old_id)
        ├─ resolve_personality_routing(character_id, configured_pp, manifest)
        │     └─ builds trusted CharacterIdentity dict + picks ts_profile_id | None
        ├─ InteractionController.set_personality_routing(routing, preserve_context=False)
        │     ├─ clears Python recent_user_messages + context (NOT TS context!)
        │     └─ calls NodePersonalityBridge.set_profile(ts_profile_id)
        └─ Updates InteractionMenu, ChatWindow, Tray, SettingsWindow, settings.json

[User Sends Chat Message]
  └─> InteractionController.send_user_chat_message(text)
        ├─ Eligible for Node? (ts_profile_id in NODE_ENGINE_PROFILE_IDS)
        │     ├─ Yes -> NodePersonalityBridge.request("process_message", {profileId, characterIdentity, ...})
        │     │         └─ TypeScript PersonalityEngine pipeline:
        │     │               SafetyGuard -> ReferenceResolver -> IntentAnalyzer
        │     │               -> RelationshipManager(profileId) -> MoodEngine(profileId)
        │     │               -> ResponsePlanner -> PersonalityRealizer + IdentityRealizer
        │     │               -> GroundingValidator -> RepetitionTracker
        │     │         └─ maps preferredAnimation -> AnimationController.request_state()
        │     └─ Unavailable / Error / Legacy non-TS auto -> Python OfflineConversationEngine
        └─ Records ConversationHistoryStore (global conversation_history.json)
```

---

## 3. Confirmed Architectural Limitations Blocking 13-Character 2.5D Expansion

1. **Relationship, Mood, Context, Memory, and History Are Not Partitioned by `character_id`:**
   - `RelationshipManager` (`relationship_state.json`) and TS `MoodEngine` partition by **`profileId`** (8 archetypes). Two distinct characters sharing a base archetype (e.g. `giyu` + `shinobu` using `calm_companion`, or `mitsuri` + `peppermint` using `affectionate`) collide in the same state bucket.
   - `PersonalityEngine` holds one shared `ConversationContextManager` (`recentTurns`, `rollingSummary`, `openQuestions`), one `CompanionMemoryManager` (`companion_memory.json`), and one `CommunicationStyleTracker`. Calling `set_profile` deliberately preserves TS context; switching characters in `ApplicationContext.switch_character()` never swaps or isolates per-character TS conversation state or Python `conversation_history.json` (`speaker` uses editable `display_name`, not immutable `character_id`).
2. **8 Archetypes Lack Character-Specific Dialogue/Mannerisms:**
   - The 8 existing TS profiles cannot express 13 distinct voices (Demon Slayer lore/mannerisms + Snowman / Steve / 5 original Christmas girls) cleanly by themselves, yet cloning the TS engine 13 times would cause unmaintainable duplication and break grounding/safety uniformity.
3. **Manifest Schema v1 & Built-in Routing Hardcode Flat PNGs and 5 Characters:**
   - `registry.py:22` (`BUILTIN_ORDER`) and `profiles.py:1538` (`cleaned_char.lower() == "cutie_gadhi"`) assume only 1 built-in uses the TS engine when `personality_profile == "auto"`.
   - `manifest.py` (`MAX_SCHEMA_VERSION = 1`) only supports flat PNG/GIF frames (`MAX_TOTAL_FRAMES = 512`), with no layered rig, pivot hierarchy, seasonal layer overrides, or `characterBehaviour` metadata.
4. **Renderer (`BuddySurface`) Lacks Layered Transform Compositing & Attachment Slots:**
   - `BuddySurface` scales a single `QPixmap` per animation frame plus global `(dx, dy)` bounce. It cannot move head/eyes/mouth/arms/accessories independently or attach a Christmas hat to a character's moving head transform hierarchy.
5. **Backup File Count Limit (`MAX_BACKUP_FILES = 400`):**
   - Naive per-character separate folders/files inside `AppData` could hit backup limits over time unless per-character persistence uses consolidated keyed stores cleanly bounded under AppData.
6. **UI Scalability:**
   - Neither `CharacterLibraryWindow` nor `Onboarding` has category filtering (`Classic`, `Christmas`, `Demon Slayer`), per-character conversation reset controls, or seasonal toggle controls.
