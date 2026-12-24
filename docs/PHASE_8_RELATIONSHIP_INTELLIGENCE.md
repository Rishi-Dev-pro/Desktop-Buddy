# Desktop Buddy — Phase 8 (P8): Relationship Intelligence & Long-Term Companion Behaviour

## 1. Objective

Phase 8 upgrades Desktop Buddy's offline relationship tracking (`RelationshipManager`) from turn-volume linear increments to gradual, session-aware, boundary-respecting, privacy-safe progression that resists acknowledgement/repetition farming while integrating seamlessly with backup, restore, and single-profile reset.

## 2. Pre-P8 vs Post-P8 Comparison

| Scenario / Metric | Pre-P8 Baseline (Observed) | Post-P8 Verified |
|---|---|---|
| 100 alternating / minimal acks (`"yeah"`, `"ok"`, `"lol"`, `"hmm"`, `"idk"`, `"nah"`) | `familiarity: 1.0`, `tier: close_companion` | `familiarity: 0.150` (`stranger_new`, `< 0.25`) |
| 500 minimal acks | Reached `1.0` early | `familiarity: 0.150` (`stranger_new`, `< 0.25`) |
| 100 meaningful turns in 1 single session | `familiarity: 1.0`, `trust: 1.0`, `comfort: 1.0`, `affection: 1.0`, `tier: close_companion` | `familiarity: 0.497`, `trust: 0.515`, `comfort: 0.536`, `affection: 0.327`, `tier: comfortable` (capped `< 0.50`, `sessionCount: 1`) |
| 40 repeated greetings (`"Hey!"`) in 1 session | Unbounded growth | `familiarity: 0.165` (`stranger_new`, `< 0.25`) |
| Dependency / safety boundary turns (50–20 turns) | `familiarity: 0.55`, `trust: 0.40`, `tier: comfortable` | **Zero growth and zero auto-penalty** (`0` deltas across `calm_boundary`, `ground_dependency`, `respect_stop`, `soft_redirect_explicit`) |
| Emotional distress (`emotional_support`) | Contributes to familiarity/comfort equally | `familiarity` & `affection` **unchanged** (`0` delta); minor bounded steadiness on trust/comfort |
| Multi-session progression (5 separate days via `nowIso`, 55 varied turns) | Saturated in Session 1 | `familiarity: 0.918`, `trust: 0.799`, `comfort: 0.841`, `affection: 0.504`, `sessionCount: 5`, `tier: close_companion` |
| 30-day inactivity return | No elapsed-time relaxation | Gentle surface relaxation (`comfort: 0.524 -> 0.444`, `-0.08`; `familiarity: 0.514 -> 0.474`, `-0.04`), `trust: 0.505` preserved, zero `"missed you"` fabrication |
| 1000-turn disk write overhead | `1000` atomic writes (`1` per turn) | `101` writes (**89.9% I/O reduction**), `684` bytes on disk, zero raw text/PII |
| 1000-turn runtime performance | Unmeasured at 1000 turns | `0.198 ms` median latency, `3.604 ms` P95, `56.4 MB` Node RSS |

## 3. Architectural Changes

1. **RelationshipManager (`personality_engine/src/relationship/relationshipManager.ts`)**
   - Added quality-aware turn gating (`looksLikeNaturalProse`, `isMinimalAcknowledgementMessage`), in-memory FNV-1a repeat decay (`[1.0, 0.72, 0.50, 0.32, 0.18, 0.10, 0...]`, zero raw prompt text persisted), and zero reward/penalty invariants on safety boundary actions (`safety.action !== "allow"`), gibberish, minimal acks, and emotional vulnerability.
   - Added deterministic injectable-clock session tracking (`SESSION_GAP_MS = 4h`, explicit `newSession`, single-session cap `MAX_SESSION_FAMILIARITY_GAIN = 0.35`, asymptotic tapering, and `close_companion` requiring `sessionCount >= 3` plus legacy v1 snapshot migration).
   - Added 7+ day bounded inactivity surface relaxation (capped `-0.08` comfort/affection, `-0.04` familiarity; `trust`, `sharedInteractions`, `positiveMoments`, and `sharedTopics` preserved).
   - Added personality-specific affection/comfort/trust modulation weights and bounded dirty-write batching with `flush()` + `reloadFromDisk()` guarantees.

2. **Engine, Bridge & Realizer (`engine.ts`, `stdioServer.ts`, `personalityRealizer.ts`, `types.ts`)**
   - Extended `RelationshipState` (optional backward-compatible session fields) and `ProcessMessageInput` (`newSession?: boolean`).
   - Wired `stdioServer.ts` to flush dirty state on `shutdown`, `SIGTERM`, `SIGINT`, and `readline` `close`, and added `reload_relationship` IPC support.
   - Enabled all 8 profiles to subtly express `comfortable` and `close_companion` tiers via their existing `warmClosings` on non-distress, non-safety, cooldown-respected turns.

3. **Python Bridge, Backup & Restore (`node_bridge.py`, `backup.py`, `application.py`, `settings_window.py`)**
   - Fixed offline `NodePersonalityBridge.reset_relationship(profile_id=...)` to atomically reset only the target profile inside `relationship_state.json` while leaving sibling profiles intact.
   - Added `NodePersonalityBridge.reload_relationship()` and invoked it inside `ApplicationContext._resync_runtime_after_storage_change()` after backup restore.
   - Integrated `relationship_state.json` into `backup.py` (`BACKUP_FORMAT_VERSION = 2` with full v1 compatibility), AppData overview, `BackupPreview`, strict JSON/schema/privacy allowlist validation (`_validate_relationship_store_bytes`), atomic swap, and Windows file-lock rollback reconciliation.

## 4. Verification Results

- **TypeScript (`tsc --noEmit` & `tsc`):** Passed (`0` errors).
- **Node Unit Tests:** `65/65` passed (`engine.test.ts`, `p1_memory`–`p8_relationship`, `phase12`, `phase13`).
- **Offline Evaluation Gates:**
  - Phase 11.1 (`run_eval.mjs`): `15/15` scenarios, `115/115` checks (`100%`)
  - Phase 12 (`run_phase12_eval.mjs`): `143/143` checks (`100%`) across 8 personalities
  - P3 (`run_phase3_planner_eval.mjs`): `106/106` checks (`100%`)
  - P4 (`run_phase4_grounding_eval.mjs`): `12/12` checks (`100%`, `0` false positives)
  - P5 (`run_phase5_repetition_eval.mjs`): `0` adjacent repeats across 30/50/100 turns
  - P6 (`run_phase6_comprehensive_eval.mjs`): `0` failures across 500-turn simulation
  - P7 (`run_phase7_stress_eval.mjs`): `100%` conversation & `12/12` safety, `0` failed traces (`500` single-session turns ended at `acquainted` / `0.472`)
  - P8 (`run_phase8_eval.mjs`): `8/8` scenarios passed; `8/8` distinct personality replies; `89.9%` disk-write reduction (`101/1000`); `0.198 ms` median latency; `56.4 MB` RSS
- **Python Suite & Backup Tests:** Executed full `pytest` suite (`QT_QPA_PLATFORM=offscreen`), covering `tests/test_p8_relationship_backup_and_reset.py` (`4/4` passed) and `tests/test_backup_restore_and_reset.py` (`11/11` passed).

## 5. Remaining Limitations & Verdict

- Desktop Buddy's personality engine remains deterministic and rule/cue-based without an LLM/ML model or online intelligence (P0 lock remains enforced).
- Very brief or unconventional 1–3 word free-text messages outside known lexical patterns may classify as `unknown` and yield `0` delta intentionally to avoid gaming by gibberish.

**Verdict:** PASS
