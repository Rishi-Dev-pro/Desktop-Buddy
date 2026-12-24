# Phase 15.1 — Full Regression, Tooling & Performance Report

All checks below ran after the final Phase 15.1 source edit (`personality_engine/` and `src/desktop_buddy/interaction/companion_memory.py`).

## 1. TypeScript & Node Verification

- `npm run --silent typecheck`: **0 errors** (exit code `0`)
- `npm test --silent`: **100 / 100 passed, 0 failed, 0 skipped** in `4486.182 ms` (covers P0 Global Online Lock, P1 memory, P2 negation/clauses, P3 planner, P4 grounding, P5 repetition, P6/P7 safety & remediation, P8 relationship, P9/P9-B adaptive memory, Phase 02 isolation, Phase 03/12/13/15 integration, and new `phase15_1_intelligence.test.ts`).

## 2. Historical & Phase 15.1 Evaluation Gates

- `node evaluation/run_phase15_1_eval.mjs`: **5,200 / 5,200 (`100%`)**, `0` grounding failures, `13/13` differentiation across all 7 shared probes, median `0.499 ms`, P95 `0.806 ms`, RSS `131.08 MB`, plus **13 × 1,000-turn** stress clean.
- `node evaluation/run_phase15_eval.mjs`: **260 / 260** checks passed, `0` grounding failures, `13/13` across all 20 categories, median `0.664 ms`, P95 `1.6 ms`, RSS `67.56 MB`.
- `node evaluation/run_phase03_character_eval.mjs`: **130 / 130**, `13/13` across all 10 scenarios, `calmCompanionAllDistinctScenarios: 10/10`, `bestFriendAllDistinctScenarios: 10/10`, median `0.486 ms`, P95 `0.86 ms`, RSS `59.24 MB`, heapUsed `15.96 MB`, `0` grounding failures.
- `node evaluation/run_phase9_eval.mjs`: `ok: true`, `distinctGreetings: 8`, `turn500.uniqueCount: 141`, `adjExact: 0`, `abab: 0`, `groundingFailures: 0`, `identityViolations: 0`, RSS `60.62 MB`, heapUsed `17.65 MB`, median `0.498 ms`, P95 `0.855 ms`.

## 3. Python Application, Bridge & Regression Verification

- `.\.venv\Scripts\python.exe -m compileall -q src scripts tests`: **exit code 0**
- `.\.venv\Scripts\python.exe -m ruff check src/desktop_buddy/interaction/companion_memory.py`: **All checks passed!** (exit code `0`)
- `.\.venv\Scripts\python.exe -m pytest -q`: **`338 passed, 1 skipped in 178.09s (0:02:58)`** (`339` collected; the single skipped test is the intentional offline-locked Groq live test in `tests/test_phase13_groq_and_credentials.py`). Covers all 5 built-in characters, all 13 expansion characters, custom pack import security, Python offline fallback, Node stdio bridge, backup/restore/reset, CompanionMemoryStore Schema v2 validation, 2.5D rig/animation, Living Idle, seasonal effects, and Windows integration.

## 4. Boundary & Packaging Compliance

- Online / Groq intelligence lock (`ONLINE_INTELLIGENCE_LOCKED = true`) remains intact.
- Approved character artwork, rigs, animations, Living Idle (Phase 14), Christmas OFF default, CallBuddy AI, `cutie-gadhi-model-lab`, installers/packaging, and Git history/remotes were left untouched.
