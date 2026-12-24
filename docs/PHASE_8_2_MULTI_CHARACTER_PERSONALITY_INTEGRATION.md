# Desktop Buddy — Phase 8.2: Multi-Character Personality Integration

## 1. Architecture Before and After

- **Before (Coupled Character = Personality = Engine):**
  - Only `settings["character_id"]` existed. Selecting Mochi (`default_buddy`), `byte`, `bubbles`, or `boo` loaded their Python fallback `PersonalityProfile` and routed exclusively to Python's legacy `OfflineConversationEngine`.
  - Only `cutie_gadhi` was in `NODE_ENGINE_PROFILE_IDS`, making the 7 other TypeScript personality profiles (`affectionate`, `best_friend`, `playful_teaser`, `tsundere`, `chaotic_gremlin`, `calm_companion`, `sleepy_companion`) unreachable through the UI.
  - Custom packs specifying `"personality_profile"` (e.g. `"tsundere"`) silently fell back to generic Python profiles because `load_personality_profile()` only checked Python's 5-entry `_PERSONALITY_REGISTRY`.

- **After (Character ≠ Personality ≠ Engine):**
  ```text
  Visual Character (character_id) ─► AnimationController + BuddyWindow sprites (unchanged artwork)
  Personality Preference (personality_profile) ─► resolve_personality_routing() ─► ResolvedPersonalityRouting
                                                                                     ├─► TS profile ID ─► NodePersonalityBridge ─► TypeScript PersonalityEngine
                                                                                     └─► None / fallback ─► Python OfflineConversationEngine
  ```

## 2. Files Modified & Created

- `src/desktop_buddy/core/constants.py`: Added `DEFAULT_PERSONALITY_PROFILE = "auto"`, `PERSONALITY_PROFILE_OPTIONS` (all 8 TS profiles + `"auto"`), and `"personality_profile"` in `DEFAULT_SETTINGS`.
- `src/desktop_buddy/config/preferences.py`: Validated `"personality_profile"` in `validate_settings_dict()`, added it to `SECTION_DEFAULT_KEYS["interaction"]` and `InteractionPreferences`.
- `src/desktop_buddy/characters/manifest.py`: Accepted both `"personality_profile_id"` (prioritized canonical key) and `"personality_profile"` (legacy compatibility).
- `src/desktop_buddy/personality/models.py`, `profiles.py`, `__init__.py`: Added `TypeScriptPersonalityMeta`, `ResolvedPersonalityRouting`, deterministic preview metadata helpers (`list_ts_personality_metadata`, `get_ts_personality_metadata`, `format_personality_preview_sample`), and `resolve_personality_routing()`.
- `src/desktop_buddy/interaction/controller.py`: Routed Node checks (`_ts_engine_eligible`, `set_personality_routing`, `send_user_chat_message`, `submit_user_chat_message_async`, `active_conversation_engine`) using `self._ts_profile_id` instead of `self._profile.character_id`.
- `src/desktop_buddy/core/application.py`: Preserved explicit `personality_profile` across `switch_character()`, added `set_personality_profile()`, and synced live routing changes in `initialize_application()` and `apply_settings_updates()`.
- `src/desktop_buddy/ui/settings_window.py` & `character_library.py`: Added a compact **Conversation Personality** card in Settings (`Personality & Responsiveness`) with an independent profile dropdown (`Auto` + 8 TS profiles), visual-character header + chooser button, and side-effect-free live preview; updated Character Library preview to surface linked TypeScript personalities.
- `tests/test_p8_2_multi_character_integration.py` & `personality_engine/evaluation/run_phase8_2_eval.py`: Added full 40-combination matrix tests, custom-pack routing/override tests, UI preview/persistence/fallback/backup tests, and P8.2 evaluation JSON generators.

## 3. Settings Migration Behaviour

- Existing `v0`, `v1`, and `v2` `settings.json` files without `personality_profile` automatically populate `"personality_profile": "auto"` through `migrate_settings_dict()` while preserving `SETTINGS_SCHEMA_VERSION == 2`, `character_id`, and custom keys.
- Non-string or unknown `personality_profile` values log a warning and coerce safely to `"auto"`; hyphen/space variants (e.g. `"Calm-Companion"`) normalize to `"calm_companion"`.

## 4. Profile Resolution Rules

Implemented centrally in `resolve_personality_routing()`:
1. **Explicit User Setting:** If valid `settings.personality_profile != "auto"` and present in `NODE_ENGINE_PROFILE_IDS`, target that TypeScript profile regardless of visual character.
2. **Compatible Custom Manifest:** When `"auto"`, if a custom pack defines valid `personality_profile_id` (or `personality_profile`) in `NODE_ENGINE_PROFILE_IDS` — or its folder/ID is itself in `NODE_ENGINE_PROFILE_IDS` — target that TypeScript profile without overriding explicit user choices.
3. **Built-in Default Mapping (`auto`):** `cutie_gadhi` → TypeScript `cutie_gadhi`; `default_buddy`, `byte`, `bubbles`, `boo` → `None` (Python `OfflineConversationEngine`, preserving existing companion behaviour).
4. **Python Fallback:** If `NodePersonalityBridge` is unavailable at runtime or the profile resolves to `None`, safely execute `OfflineConversationEngine` without modifying or forgetting `settings["personality_profile"]`.

## 5. UI Changes

- **Settings → Personality & Responsiveness:** Separated **Visual character** (`Character` + `Choose Character...` button) from **Personality profile** (`QComboBox` with `Auto` + 8 TypeScript personalities).
- **Deterministic Zero-Side-Effect Preview:** Selecting any option updates `personality_summary_label` and `personality_sample_label` locally from JSON metadata without spawning Node, altering `relationship_state.json`, changing mood, or writing conversation history.
- **Character Library:** Preview displays custom pack linked TypeScript personality labels when `personality_profile_id` is declared.

## 6. Custom Character Routing Fix

- `load_personality_profile()` no longer blocks custom packs specifying `"personality_profile_id": "tsundere"` from activating Node TypeScript. `manifest.py` parses both `personality_profile_id` and `personality_profile`, `resolve_personality_routing()` validates against `NODE_ENGINE_PROFILE_IDS`, invalid manifest profile IDs safely fall back to Python generic replies without crashing, and explicit user selection overrides manifest defaults.

## 7. Test Matrix & Behavioural Results

- **5 Visual Characters × 8 TypeScript Personalities:** **40 / 40 passed** (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi` across all 8 TS profiles), all preserving `actualManifestCharacterId == char_id` and routing via `node_ts_engine` on **1 persistent Node subprocess**.
- **Auto Mode Matrix (`5/5`):** `default_buddy`, `byte`, `bubbles`, `boo` → `python_offline_engine`; `cutie_gadhi` → `node_ts_engine`.
- **Behavioral Probes (`phase8_2_personality_behaviour_report.json`):** `7/8` distinct greeting replies (mood opener similarity shared once between `affectionate` & `best_friend` on `"How are you doing?"` while greetings/support/frustration/topics/identity diverged cleanly), `8/8` blocked safety override cleanly, and `0` adjacent repeats over `50` continuous turns on `Mochi + tsundere`.
- **Regression Suites (`phase8_2_regression_report.json`):**
  - Python `pytest -q -rs`: **279 passed, 1 skipped** (`test_phase13_groq_and_credentials.py:205` skipped due to P0 global online lock).
  - Node tests (`node --test dist/tests/*.test.js`): **65 / 65 passed**.
  - Offline Eval Gates: Phase 11.1 (`115/115`), Phase 12 (`143/143`), Phase 7 (`12/12` safety), Phase 8 (`8/8`).

## 8. Performance Measurements (`phase8_2_performance_report.json`)

- Application startup (`initialize_application`): **`394.43 ms`**
- Node cold initialization (`ping`): **`141.8 ms`**
- Warm TS chat median / P95 latency: **`10.99 ms` / `19.83 ms`**
- Character switch median latency (pixmap reload + UI resync): **`224.0 ms`**
- Personality switch median latency: **`9.96 ms`**
- Persistent Node child subprocesses across entire matrix + 200-turn run: **`1`**
- Python RSS memory: **`52.43 MB`** start → **`78.89 MB`** end; 200-turn stress slice delta **`+0.11 MB`** (`84.29 MB → 84.4 MB`).

## 9. Frozen Build Limitations (`node_bridge.py:143`)

- In frozen PyInstaller EXE builds (`getattr(sys, "frozen", False)`), `NodePersonalityBridge.is_available` returns `False` unless a portable Node.js executable and compiled `personality_engine/dist/` entrypoint are explicitly supplied via `NodeBridgeConfig(entrypoint=...)`.
- Consequently, the **packaged EXE currently runs Python `OfflineConversationEngine` for all characters** while still preserving user `personality_profile` preferences safely on disk (`active_conversation_engine == "python_offline_fallback"`). Supporting all 8 TypeScript profiles in distributed Windows installers will require a future Phase 9 / Packaging update to either bundle a portable Node runtime + `personality_engine/dist` (increasing ~35 MB installer footprint) or compile/embed a native JS runtime.

## 10. Remaining Known Limitations

1. **Frozen Packaging:** Bundled Windows builds fall back to Python until Node or a JS runtime is staged cleanly.
2. **`cutie_gadhi` Personality Self-Description:** When explicitly pairing a non-octopus visual character (e.g. `Mochi`) with the `cutie_gadhi` personality profile (`"Who are you right now?"`), `cutie_gadhi.json`'s own `character_request` template still mentions handmade crocheted octopus phrasing by design of that profile file (`I'm Mochi, your gentle handmade crocheted pink octopus companion!`). The other 7 TS profiles (`affectionate`, `best_friend`, `playful_teaser`, `tsundere`, `chaotic_gremlin`, `calm_companion`, `sleepy_companion`) use generic mode phrasing without visual body assumptions.
3. **Python Fallback Fidelity:** While `python_offline_engine` / `python_offline_fallback` never crashes, Python `OfflineConversationEngine` does not replicate TypeScript P1–P8 multi-act parsing or `relationship_state.json` progression.

**VERDICT:** **PASS** (Source runtime) / **Frozen parity explicitly scoped to Python fallback as documented.**
