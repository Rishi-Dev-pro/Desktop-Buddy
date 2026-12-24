# Demon Slayer × Christmas — Compatibility, Isolation & Performance Report

**Phase:** 01 — Architecture Audit & Multi-Character Foundation  
**Repository:** `D:\projects 2.0\main\D-buddy` (`APP_VERSION = "0.1.4"`)  

---

## 1. Existing Feature Compatibility Matrix

| Existing System | Compatibility Impact of Phase 02–08 Design | Guarantee / Preservation Mechanism |
|---|---|---|
| **5 Built-in Characters** (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`) | **Zero breaking change** | Schema v1 parser and flat `QPixmap` renderer stay default for `schema_version: 1`. Existing assets, scales, animations, and Cutie Gadhi lore stay intact. |
| **Custom ZIP Character Packs** (`importer.py`) | **Zero breaking change** | Continues validating Schema v1 (`.png`/`.gif`) and opt-in Schema v2 with identical security guards (`archive_security.py`). |
| **8 Personality Profiles & PersonalityMixer** | **Extended non-destructively** | Existing 8 JSON profiles remain intact as base archetypes; per-character expression rides on additive `CharacterBehaviour` overlays. |
| **P0 Global Online Mode Lock** | **Unchanged (`False` / `true`)** | `ONLINE_INTELLIGENCE_ENABLED = False` (`constants.py`) and `ONLINE_INTELLIGENCE_LOCKED` (`providerInterface.ts`) remain permanently locked. Zero LLM/ML dependencies introduced. |
| **P1–P9 Offline Intelligence Pipeline** | **Preserved; partitioned per character** | SafetyGuard, ReferenceResolver, ClauseParser, ResponsePlanner, GroundingValidator, and RepetitionTracker remain single shared pipeline with `characterId`-scoped state stores. |
| **Python Fallback Engine (`OfflineConversationEngine`)** | **Preserved + extended** | Continues operating seamlessly if Node.js is absent (e.g., frozen PyInstaller builds); new characters declare `fallback_python_profile_id` + optional inline v1 templates. |
| **Backup / Restore / Reset** | **Backward-compatible v1 -> v2** | Consolidated per-character keyed structures inside `relationship_state.json` & `companion_memory.json` preserve legacy v1 imports and avoid hitting `MAX_BACKUP_FILES = 400`. |

---

## 2. Independent Character Conversations & State Isolation Strategy

**Current Gap Confirmed by Audit:**
- `RelationshipManager` (`relationship_state.json`) and TS `MoodEngine` currently key buckets by `profileId` (8 archetypes).
- TS `ConversationContextManager`, `CompanionMemoryManager` (`companion_memory.json`), `CommunicationStyleTracker`, and Python `ConversationHistoryStore` (`conversation_history.json`) are **global singletons**, and `ApplicationContext.switch_character()` preserves live TS context when `NodePersonalityBridge.set_profile()` is invoked.

**Proposed Isolation Design (Target for Phase 02):**

1. **Canonical Isolation Key:** Use immutable `character_id` (validated `[a-z0-9_-]{1,48}`, never mutable `display_name`) as the primary partition key:
   - `RelationshipManager` (`relationship_state.json`): Store `characters: Record<characterId, RelationshipState>` alongside legacy `profiles` fallback. Legacy saves migrate non-destructively by attributing prior `cutie_gadhi` state cleanly or falling back only on explicit legacy lookup without cross-polluting new characters.
   - `MoodEngine`: Change bucket map key in `moodEngine.ts` from `activeProfileId` to `${characterId}` (so Giyu can remain `"calm"` while Shinobu is `"happy"` or Mitsuri is `"excited"` even if switched in the same session).
   - `ConversationContextManager` + `StyleTracker` + `RepetitionTracker`: Maintain a lightweight LRU/Map of `CharacterSessionState` keyed by `characterId` (bounded in-memory to max `recentTurns = 12` per visited character, or serialized cleanly on switch so only active context sits hot in RAM while inactive characters serialize compact snapshots cleanly). Switching characters commits the outgoing character's context and activates the incoming character's context cleanly.
   - `CompanionMemoryManager` (`companion_memory.json`): Version schema cleanly (`schemaVersion: 2`) to hold `characters: Record<characterId, CharacterMemoryBucket>` (facts, preferences, correctionHistory, communicationStyle per character). Keeps the strict requirement: **shared memories across characters are disabled**. User deletion/pause controls act on the selected character (plus "Clear All" option across all characters).
   - `ConversationHistoryStore` (`conversation_history.json`): Add `character_id` field to `InteractionRecord` and filter UI (`ChatWindow.load_history_records`) by `active_character_id` (bounded per character rather than 30 global slots starving characters when switching across 18 companions).
   - `settings.json` (`preferences.py`): Keep `personality_profile` (active selection) backed by an optional `character_personality_overrides: dict[str, str]` map so customizing Mitsuri's or Steve's personality doesn't unexpectedly overwrite Giyu's default personality when switching.

---

## 3. Performance & Hardware Budget (Windows 11, Ryzen 5 5500U, ~7.3 GiB RAM, AMD iGPU)

1. **Rendering Efficiency (`QPainter`, Zero Heavy Engines):**
   - Uses existing `QtWidgets` `QPainter` software/raster pipeline with smooth pixmap transforms — **zero OpenGL context overhead, zero QtQuick/QML engine bloat, zero Spine/C++ runtime binaries**.
   - Target visual budget: `256 × 256` logical canvas (`<= 12` active layer PNGs per character ≈ `1.5–3 MB` uncompressed ARGB32 in RAM for the single active character).
   - Strict `evict_character(old_id)` guarantees at most **one** character's decoded part `QPixmap` set stays resident in `CharacterAssetLoader`.
2. **Timer & CPU Budget:**
   - Pre-baked transform curves evaluated cleanly only on state/frame changes; `33 ms` timer runs strictly during active motion/reactions/blinks/snowfall and halts cleanly when hidden, paused, or static (`reduced_visual_effects = True`).
3. **Sidecar Memory:**
   - Single persistent Node sidecar (`~49–58 MB` measured RSS across 500–1000 turns). Bounded per-character state buckets (`MAX_DURABLE_FACTS = 32` per character) ensure switching among 18 characters keeps Node heap negligible (`< +5 MB` even if all 18 characters accumulate history).

---

## 4. Verified Phase 01 Regression Baseline

Executed sequentially immediately prior to Phase 01 documentation (`2026-12-21`, clean against current codebase, `QT_QPA_PLATFORM=offscreen`):

| Suite | Command | Result | Exact Counts |
|---|---|---|---|
| **TypeScript Compiler** | `npm --prefix personality_engine run typecheck` | **PASS** | `0` errors |
| **Node.js Unit & Integration Suite** | `npm --prefix personality_engine test` | **PASS** | **`81 passed, 0 failed, 0 skipped`** (`1755.92 ms`) |
| **Complete Python Test Suite** | `.\.venv\Scripts\python.exe -m pytest -q -rs` | **PASS** | **`290 passed, 1 skipped` in `85.68s`** |

**Single Intentional Skip Verified:**
- [`tests/test_phase13_groq_and_credentials.py:205`](file:///d:/projects%202.0/main/D-buddy/tests/test_phase13_groq_and_credentials.py#L205): *Online Groq mode is globally locked; live provider tests are disabled.*

---

## 5. Open Decisions / Items Requiring User Approval Before Phase 02

1. **Default Seasonal Theme Behaviour:** When Phase 05 introduces `seasonal_appearance`, should `"christmas"` default to **Opt-In toggle in Settings** (permanent appearance by default) or **Active when enabled / seasonal default** for the 5 original Christmas characters + Demon Slayer Christmas edition?
2. **Character Selection Display in `Onboarding` vs `CharacterLibrary`:** Should Onboarding keep presenting a curated starter subset (e.g. Mochi + cutie gadhi + top favorites) or all 18 characters grouped by category?
3. **Base Profile Defaults for Ambiguous Characters:** Confirm base TS profile mappings for `snowman` (`best_friend` vs `playful_teaser`), `nezuko` (`cutie_gadhi` vs `affectionate`), and `lumi` (`sleepy_companion` vs `calm_companion`), noting all characters will have custom `CharacterBehaviour` overlays regardless of base archetype.
