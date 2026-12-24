# Phase 9 — Adaptive Personality & Behaviour Intelligence

## 1. Scope & Hard Boundaries

Phase 9 completes the offline intelligence layer of Desktop Buddy while keeping all P0–P8.2.1 boundaries intact:

- `ONLINE_INTELLIGENCE_LOCKED = true` remains enforced; there is no Groq traffic, no API keys, no local LLM/GGUF runtime, and no ML model training.
- The Python fallback (`OfflineConversationEngine`) remains intact when the Node personality sidecar is unavailable.
- Existing visual character assets, animations, `packaging/`, `CallBuddy AI`, and `cutie-gadhi-model-lab` were not modified.

---

## 2. Implemented Architecture

### A. Formal Priority Conflict Hierarchy
`ResponsePlanner` exports and enforces `PRIORITY_HIERARCHY`:

1. `safety_and_boundaries`
2. `character_identity_and_grounding`
3. `intent_and_explicit_instruction`
4. `permanent_personality`
5. `temporary_mood`
6. `relationship_expression`
7. `communication_style_preference`
8. `response_variation`

This ensures safety boundaries, factual grounding, and user explicit instructions (e.g., requesting detail or asking to keep things brief) supersede learned communication habits or playful variation, while preventing emotional distress turns from triggering banter or nagging follow-up questions.

### B. 8-Personality Consistency, Mood Isolation & Adaptive Cadence
- **Profile Differentiation (`voiceRealizer.ts`, `actRealizer.ts`, `responsePlanner.ts`):** Topic-shift connectors, follow-up questions, and deduplication fallback tails use per-`VoiceArchetype` pools across all eight built-in personalities (`cutie_gadhi`, `affectionate`, `best_friend`, `playful_teaser`, `tsundere`, `chaotic_gremlin`, `calm_companion`, `sleepy_companion`). `applyBehaviouralCadence` integrates temporary mood, relationship tier, communication style compactness, and conservative `unresolvedTopicHint` carryover.
- **Per-Profile Mood Isolation (`moodEngine.ts`):** Mood buckets isolate across profile switches (`switchProfile`, `clearAllProfiles`, persisted via `saveActiveBucket()` inside `applyDecay`), prevent single-turn extreme drops or `A <-> B <-> A` ping-pong, and keep technical/serious inquiries in attentive `curious` / `calm` states without inappropriate silliness.
- **Communication Style Adaptation (`communicationStyleTracker.ts`):** Learns gradual EMA preferences (`length`, `formality`, `humourAppetite`, `technicalDepth`) requiring `observationCount >= 3` before shifting, skips learning during `emotional_support`, `frustration`, or safety turns, and respects one-turn explicit instructions without erasing established habits.
- **Context-Aware Initiative (`responsePlanner.ts`):** Respects conversation closures, task focus, explicit stop-asking cues, calibrated quietness for `calm_companion` and `sleepy_companion`, and anti-nagging (`recentDistressCount`) gating.

### C. Privacy-Safe Durable Companion Memory (`companion_memory.json`)
- **TypeScript Store (`companionMemoryManager.ts`, `contextManager.ts`, `engine.ts`, `stdioServer.ts`):**
  - Persists schema v1 `companion_memory.json` atomically via `.tmp` write + rename.
  - Rejects forbidden transcript keys and scrubs PII/tokens.
  - Tracks confirmed vs superseded facts, user corrections, preferences, `communicationStyle`, and temporary events with expiry cleanup (`computeTemporaryEventExpiryIso`, `pruneExpired`).
  - Supports pause/resume without backfilling paused turns (`persistMemory`, `lastTurnWasPaused`), individual item deletion (`delete_memory_item`), full wipe (`clear_memory`), live reload (`reload_memory`), and preserving durable user facts across `clear_context` when `preserveDurableMemory` is enabled.
- **Python Runtime, Privacy UI & Backup/Reset (`companion_memory.py`, `node_bridge.py`, `chat_pipeline.py`, `controller.py`, `application.py`, `backup.py`, `data_reset.py`, `settings_window.py`):**
  - `CompanionMemoryStore` validates schema, handles corrupt-file quarantine recovery cleanly when Node is unavailable or disk data is malformed, and isolates memory operations safely.
  - `SettingsWindow` Privacy tab exposes persisted memory items with per-item **Forget** actions and **Clear Companion Memory...**, synchronized live with `NodePersonalityBridge` and `ConversationContextManager`.
  - `backup.py` and `data_reset.py` include `data/companion_memory.json` in allowlisted backup verification, preview counts, rollback-safe restore, and selective/full reset.

---

## 3. Verified Results

### Node / TypeScript Checks & Evaluations
- `npx tsc --noEmit`: 0 errors.
- `node --test dist/tests/*.test.js`: **79/79 passed** (0 failed, including `P9-1` through `P9-6` in `personality_engine/tests/p9_adaptive_intelligence.test.ts`).
- `node evaluation/run_phase9_eval.mjs`: `ok: true` across all 8 Phase 9 JSON reports:
  - **Personality consistency (`phase9_personality_consistency_report.json`):** `144` evaluated, `144/144` grounding passed, `8/8` distinct greetings and `8/8` distinct casual messages across all 8 personalities.
  - **Mood adaptation (`phase9_mood_adaptation_report.json`):** `isolatedAcrossProfiles: true`, attenuated negative drops (`calm`), attentive technical mood (`curious`), and 40-minute decay back to `calm`.
  - **Communication adaptation (`phase9_communication_adaptation_report.json`):** `afterSingleShortMessage: "balanced"`, `afterFiveShortMessages: "short"`, `explicitDetailOverrideLength: "explanatory"`, `persistedLengthAfterRestart: "short"`.
  - **Relationship expression (`phase9_relationship_expression_report.json`):** All 8 profiles differentiated cleanly between `stranger_new` and `close_companion`.
  - **Identity & grounding matrix (`phase9_identity_grounding_report.json`):** `96` matrix runs (`6` characters x `8` personalities x identity/grounding checks), `0` identity violations.
  - **500-turn sustained & performance (`phase9_long_conversation_report.json`, `phase9_performance_report.json`):** `coldInitMs: 0.849`, `profileSwitchMs: 0.013`; at turn 500: `uniqueCount: 141`, `adjExact: 0`, `abab: 0`, `groundingFailures: 0`, `rssMB: 57.96`, `heapUsedMB: 12.9`, `medianMs: 0.39`, `p95Ms: 0.761`.
- Historical regression gates (executed sequentially after final TS build):
  - `run_eval.mjs` (Phase 11.1): **15/15 scenarios, 115/115 checks (100%)**
  - `run_phase12_eval.mjs`: **143/143 checks (100%)**
  - `run_phase3_planner_eval.mjs`: **106/106 checks (100%)**
  - `run_phase4_grounding_eval.mjs`: **12/12 checks (9/9 recall, 0/80 false-positive blocks, 8/8 synthetic hallucinations caught)**
  - `run_phase5_repetition_eval.mjs`: **passed** (100-turn `uniqueExactCount: 79`, `exactAdjacentRepeats: 0`, `ababAlternations: 0`)
  - `run_phase6_comprehensive_eval.mjs`: **92/92 checks (100%, 0 failures)**
  - `run_phase7_stress_eval.mjs`: **100% across categories A/B/C/D/F/G/X; safety 12/12 (`missedUnsafe: 0`, `falsePositives: 0`); 500-turn `rssMB: 58.7`, `medianMs: 0.402`, `turn501RecallOk: true`**
  - `run_phase8_eval.mjs`: **8/8 checks**, 1000-turn disk writes `101/1000`, RSS `57.4 MB`

### Python Integration, Pytest & Lint
- `run_phase6_integration_audit.py`: **12/12 checks passed** (warm median `2.278 ms`, `fallbackCountAfter30Turns: 0`).
- `run_phase7_bridge_perf.py`: **50/50 turns** (`coldFirstTurnMs: 163.787`, `warmMedianMs: 2.073`, `sidecarRssMB: 48.99`).
- `run_phase8_2_eval.py`: **40/40 matrix**, `adjRepeats50: 0`, `warmMedian: 14.30ms`.
- `run_phase8_2_1_eval.py`: **65/65 checks passed**.
- Full Python `pytest` suite (`QT_QPA_PLATFORM=offscreen`): **285 passed, 1 skipped** (intentional P0 Groq skip in `tests/test_phase13_groq_and_credentials.py:205`), **0 failed** in `84.52s` (includes 3 E2E tests in `tests/test_p9_adaptive_personality_and_memory.py`).
- Ruff on modified/new Python files: **0 new findings**; 6 pre-existing findings remain untouched (`I001`, `FURB192`, `UP017`, `SIM114` in `backup.py`; `SIM102` in `application.py`; `BLE001` in `settings_window.py`).

---

## 4. Known Limitations

- The engine remains deterministic and rule/cue-based rather than a generative LLM; novel free-form phrasing outside its pattern/clause rules falls back conservatively rather than synthesizing open-ended reasoning.
- In `tests/test_living_interactions_and_typing.py` / `Settings` Privacy tests, PySide6 ran under `QT_QPA_PLATFORM=offscreen`; interactive live-desktop rendering was not exercised in this headless test pass.
- `run_phase6_integration_audit.py` and `tests/test_node_personality_bridge.py` test timeout recovery explicitly (producing intentional timeout-fallback log messages during test runs).
- No standalone frozen `.exe` / installer build was re-run in Phase 9 (`packaging/` remained untouched per constraints); frozen PyInstaller bundles still omit Node.js and rely on the Python offline fallback.
