# Phase 03 — Compatibility, Safety & Regression Report

## 1. Backward Compatibility & Isolation

- **Global Online Mode Lock (P0):** `ONLINE_INTELLIGENCE_LOCKED = true` / `ONLINE_INTELLIGENCE_ENABLED = False` remains enforced globally. No network APIs, LLMs, or external NLP libraries were added.
- **5 Built-In Characters Preserved:** `default_buddy`, `byte`, `bubbles`, `boo`, and `cutie_gadhi` (plus unconfigured custom characters) continue routing through the existing P1–P9 `VoiceArchetype` realization (`isActiveCharacterVoice: false`) so historical voice tests and P1–P9 evaluations remain unchanged, while receiving validated `CharacterResponseMetadata`.
- **Schema v2 Manifest Integration:** Python `build_trusted_character_identity()` forwards `manifest.behaviour_meta` as `behaviourMetadata` over `NodePersonalityBridge`. Unknown keys in manifest metadata are safely ignored with warnings and injection/control strings are stripped by `validateAndNormalizeCharacterBehaviour()`.
- **Python Bridge Safety:** `ConversationReply.response_metadata` defaults to `None` and is populated only when `responseMetadata` is returned by the TypeScript stdio engine; Python offline fallback and older payloads remain compatible.
- **Packaging Untouched:** No packaging, installer, `.spec`, `.iss`, or build files under `packaging/` were modified.

## 2. Verification Summary

### TypeScript & Node.js Checks
- `npm --prefix personality_engine run typecheck` (`tsc --noEmit`): passed (`0` errors).
- `npm --prefix personality_engine test`: `88 passed, 0 failed` (includes `phase03_character_behaviour.test.ts`).
- `node personality_engine\evaluation\run_phase03_character_eval.mjs`: passed (`ok: true`, `13` characters × `10` scenarios, `groundingFailures: 0`).
- Historical evaluation gates re-run in Phase 03:
  - Phase 11.1 (`run_eval.mjs`): `15/15` scenarios, `115/115` checks.
  - Phase 12 (`run_phase12_eval.mjs`): `143/143` checks.
  - P3 Planner (`run_phase3_planner_eval.mjs`): `106/106` checks.
  - P4 Grounding (`run_phase4_grounding_eval.mjs`): `12/12` checks, `0` grounding failures, `8/8` synthetic hallucinations caught.
  - P5 Repetition (`run_phase5_repetition_eval.mjs`): passed (`0` adjacent repeats, `0` ABAB alternations).
  - P6 Comprehensive (`run_phase6_comprehensive_eval.mjs`): `failures: []`.
  - P7 Stress & Safety (`run_phase7_stress_eval.mjs`): `12/12` safety, `failedTraceCount: 0`.
  - P8 Relationship (`run_phase8_eval.mjs`): `8/8` checks passed.
  - P9 Adaptive Personality (`run_phase9_eval.mjs`): `ok: true`, `0` grounding/identity violations.

### Python Checks (Run After Final Code Edit)
- `python -m compileall -q src tests`: passed (`0` errors).
- `python -m ruff check src\desktop_buddy\personality\conversation.py src\desktop_buddy\personality\profiles.py src\desktop_buddy\personality\node_bridge.py tests\test_phase03_character_behaviour.py`: `All checks passed!`.
- Targeted pytest (`tests/test_phase02_isolation_and_schema_v2.py`, `tests/test_phase03_character_behaviour.py`, `tests/test_node_personality_bridge.py`): `14 passed in 9.13s`.
- Complete pytest suite (`QT_QPA_PLATFORM=offscreen .venv\Scripts\python.exe -m pytest -q -rs`): `297 passed, 1 skipped in 93.59s`.
  - Intentional skip: `tests\test_phase13_groq_and_credentials.py:205` (*"Online Groq mode is globally locked; live provider tests are disabled."*).

## 3. Remaining Limitations & Phase 04 Boundary

1. **Python Offline Fallback Parity:** If Node.js is unavailable (e.g., an environment without Node on `PATH`), the Python `OfflineConversationEngine` fallback produces generic archetype responses rather than the 13 TypeScript `CharacterBehaviour` presets.
2. **Animation Consumers Deferred to Phase 04:** `CharacterResponseMetadata` (`emotion`, `expression`, `intensity`, `reaction`, `reactionTag`) is emitted and validated on replies, while visual sprite/2.5D UI animation drivers belong to Phase 04.
