# Demon Slayer × Christmas — Implementation Plan

**Phase:** 01 — Architecture Audit & Multi-Character Foundation  
**Repository:** `D:\projects 2.0\main\D-buddy`  
**Constraint Reminder:** Do **not** begin Phase 02+ implementation without explicit user approval. Online mode stays permanently locked; packaging/installers remain untouched until distribution QA is explicitly approved.

---

## 1. Staged Roadmap & Dependencies

```text
Phase 01 (COMPLETE HERE): Audit + Schema + Plan + Baseline
   │
   ├──> Phase 02: Per-Character State Isolation + Manifest Schema v2 Parser + Settings Migration
   │        │
   │        └──> Phase 03: CharacterBehaviour Overlay inside TypeScript PersonalityEngine
   │
   └──> Phase 04: Hybrid 2.5D Layered Compositor & Animation Rig Engine (BuddySurface + Controller)
            │
            └──> Phase 05: Seasonal Appearance Toggle & Attachment System (Christmas Layer)
                     │
                     └──> Phase 06: 13 Character Art Packs (2 Pilot Packs -> Remaining 11 Packs)
                              │
                              └──> Phase 07: UI Expansion (CharacterLibrary Filters, Settings & Chat Sync)
                                       │
                                       └──> Phase 08: Full Integration, Perf Profiling & Regression Sign-Off
```

---

## 2. Phase-by-Phase File Strategy, Scope & Verification Gates

### Phase 02 — Schema v2 Foundation & Independent Character State Isolation
- **Python files affected:**
  - `src/desktop_buddy/characters/models.py` & `manifest.py`: bump `MAX_SCHEMA_VERSION = 2` (additive support for `rig`, `animation_profile`, `seasonal_appearance`, `personality.behaviour`, `character_category`); continue reading all v1 packs unchanged.
  - `src/desktop_buddy/characters/registry.py`: expand built-in registry ordering/categories while preserving `default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi` first-tier compatibility.
  - `src/desktop_buddy/personality/profiles.py`: update `resolve_personality_routing()` so built-ins declaring `personality.base_profile_id` or `personality_profile_id` route to Node TypeScript under `"auto"` instead of hardcoding `cutie_gadhi` alone.
  - `src/desktop_buddy/config/preferences.py` & `core/constants.py`: add optional `character_personality_overrides: dict[str, str]`, `active_seasonal_theme: str | None` (default `None` / `"christmas"` policy TBD by approval), migrating older `settings.json` cleanly.
  - `src/desktop_buddy/interaction/companion_memory.py` & `history.py` & `controller.py` & `lifecycle_sync.py`: partition conversation history (`character_id` field, default `"legacy"` / migrated cleanly) and durable companion memory (`memories_by_character[characterId]`) + sync active `characterId` across `switch_character()`.
  - `src/desktop_buddy/config/backup.py` & `data_reset.py`: bump/extend backup validators so scoped per-character relationship + memory snapshots validate cleanly while keeping v1/v2 backup backwards compatibility and staying well below `MAX_BACKUP_FILES = 400`.
- **TypeScript files affected:**
  - `personality_engine/src/core/types.ts`, `engine.ts`, `bridge/stdioServer.ts`: accept explicit `characterId` in session/state methods (`set_character`), key `RelationshipManager` (`states` key: `char:${characterId}` with v1 migration fallback), key `MoodEngine` buckets per `characterId`, keep per-character `ConversationContextManager` + `StyleTracker` + `CompanionMemoryManager` partitions so switching characters immediately swaps to that character's private history, relationship, mood, and style without leakage.
- **Verification Gate:** Dedicated isolation tests (character A shares `calm_companion` with character B; verify A's facts, relationship tier, mood, and recent turns never leak into B), v1 manifest compatibility tests, backup/restore/reset roundtrip tests, all P1–P9 historical evals green.

### Phase 03 — `CharacterBehaviour` Overlay inside TypeScript Personality Engine
- **Files affected:**
  - `personality_engine/src/core/types.ts`, `personality_engine/src/response/{responsePlanner.ts,personalityRealizer.ts,voiceRealizer.ts,identityRealizer.ts}`, `personality_engine/src/safety/groundingValidator.ts`, and `src/desktop_buddy/personality/node_bridge.py` + `profiles.py` (sanitize and forward trusted `characterBehaviour` from manifest on `process_message` or `register_character_behaviour`).
  - Support `avoid_phrases`, `speech_quirks`, `catchphrases`, bounded `trait_deltas` (`+-0.20`), and character-specific response pools per intent, while keeping `GroundingValidator` + `SafetyGuard` authoritative.
- **Verification Gate:** Cross-matrix evaluation showing all 13 new identities + 5 existing characters maintain distinct voices without biological fabrication or anatomy leakage (`identityViolations = 0`).

### Phase 04 — Hybrid 2.5D Layered Compositor & Animation Rig Engine
- **Files affected:**
  - `src/desktop_buddy/animation/`: add rig curve / blink / expression state evaluator (`rig_animator.py`) + extend `AnimationState` cleanly with additive optional states (`waving`, `yawning`, `celebrating`, `curious` — all mapped via `STATE_FALLBACK_CHAIN` so v1 packs fall back gracefully to `happy`/`idle`/`sleeping`).
  - `src/desktop_buddy/characters/asset_loader.py`: add lazy part `QPixmap` loading + pre-resolved rig bundle cache (strictly evicted on `switch_character`).
  - `src/desktop_buddy/ui/buddy_surface.py`: add lightweight `QPainter` layered part draw path (`worldTransform` from parent pivot hierarchy + expression layer swap + subtle 30 FPS max active cap when moving/blinking, returning timer idle when static/sleeping/minimized). Keep flat PNG path intact for v1 characters.
- **Verification Gate:** Visual unit/pixel-diff offscreen tests verifying part pivot rotation accuracy, blink toggles, fallback to v1 PNGs, zero orphaned timers on shutdown, and Ryzen 5 5500U CPU/RAM budget check.

### Phase 05 — Seasonal Appearance & Attachment System
- **Files affected:**
  - `src/desktop_buddy/animation/rig_animator.py` & `ui/buddy_surface.py` & `characters/manifest.py`: mount/unmount `seasonal_appearance[active_theme]` layers (`santa_hat` inheriting `head` transform + optional `swing_lag`, festive scarf on `body`, optional snowfall particle preset respecting `reduced_visual_effects`), strictly non-destructive to permanent layers.
  - `src/desktop_buddy/core/application.py` & `config/preferences.py`: add `active_seasonal_theme` runtime toggle (`""`/`None` vs `"christmas"`), live-refreshing `BuddySurface` without resetting character mood/conversation.
- **Verification Gate:** Toggle seasonal theme on/off mid-session verifying zero permanent asset mutation, exact hat-to-head follow on hops/tilts, and clean disable when `reduced_visual_effects = True`.

### Phase 06 — 13 Character Art Packs & Behaviour Profiles
- **Pilot First (Gate 6A):** Implement 2 representative characters (`snowman` original + `shinobu` layered Demon Slayer) with full 2.5D part PNGs, Christmas overlays, and `character.json`. Profile memory/startup time/FPS.
- **Full Rollout (Gate 6B):** Roll out the remaining 11 characters (`minecraft_steve`, `mitsuri`, `obanai`, `giyu`, `tanjiro`, `nezuko`, `yuki`, `ginger`, `peppermint`, `lumi`, `holly`) using shared reusable animation templates and optimized part dimensions.
- **Asset Size Guard:** Keep each pack crisp (<= 300–600 KiB compressed per character where practical) so 18 total built-in companions stay lightweight and respect Windows installer targets.

### Phase 07 — UI Integration (`CharacterLibrary`, `Settings`, `ChatWindow`, `Onboarding`)
- **Files affected:** `ui/character_library.py`, `ui/settings_window.py`, `ui/chat_window.py`, `onboarding/screens.py`.
- Add clean category tabs (`All`, `Classic`, `Demon Slayer`, `Christmas`), seasonal toggle control, per-character memory/relationship clear controls, and preserve existing compact card ergonomics and accessibility labels.

### Phase 08 — Integration, Hardware Stress Verification & Release Readiness
- Run full Node + Python + multi-character matrix tests across all **18** built-in characters + custom ZIP packs + v1 backup restore + Node crash fallback + Windows interactive QA checklist.

---

## 3. Risk Assessment & Mitigations

| Risk | Severity | Mitigation Strategy |
|---|---|---|
| Memory/VRAM bloat from 18 loaded packs | High | Strict single-active-character asset residency in `CharacterAssetLoader` (`evict_character()` on swap); keep parts tightly cropped around bounds rather than full `256×256` transparent PNGs where helpful (or quantized RGBA PNGs). |
| CPU wakeups draining battery on Ryzen 5 5500U | Medium | Adaptive compositor timer: 30 FPS (`33 ms`) during active expressions/waves/particles, low-rate slow breathing/blink schedule (~`100 ms` or stopped timer between blinks) when idle/sleeping/hidden; obey `reduced_visual_effects`. |
| Breaking Mochi/Byte/Bubbles/Boo/cutie_gadhi or v1 user packs | High | Dual rendering path inside `BuddySurface` (v1 flat `QPixmap` untouched; v2 layered rig opt-in by manifest); regression tests lock all 5 existing characters. |
| Cross-character relationship/memory leakage | High | Explicit `characterId` key partitioning in TS + Python with strict schema validation and migration tests before enabling multi-character shared base profiles. |
| Overwriting Demon Slayer tone or falling back into generic cute-speak | Medium | Mandatory `avoid_phrases` & `CharacterBehaviour` tests + P8.2.1 `GroundingValidator` rules ensuring `obanai`/`giyu` remain restrained while `mitsuri`/`peppermint` remain vibrant. |
| Backup file count (`MAX_BACKUP_FILES = 400`) overflow | Medium | Store per-character state as partitioned entries inside consolidated JSON stores (`relationship_state.json`, `companion_memory.json`) rather than spawning dozens of files per character in AppData. |
