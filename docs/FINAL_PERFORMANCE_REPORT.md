# Desktop Buddy — Final Performance Report

**Audit Stage:** Final Quality Gate & Remaining Risk Verification  
**Repository:** `D:\projects 2.0\main\D-buddy` (`APP_VERSION = "0.1.4"`)  
**Verification Date:** 2026-12-21  

---

## 1. Node.js Stdio Sidecar IPC Performance (Python -> Node -> Python)

Measured after final edits using live subprocess stdio NDJSON transport:

| Benchmark | Turns / Matrix | Cold Start / 1st Turn | Warm Median | Warm P95 | Warm Max | Fallbacks | Measured RSS |
|---|---|---:|---:|---:|---:|---:|---:|
| [`run_phase6_integration_audit.py`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase6_integration_audit.py) | 30 turns | `206.882 ms` | `2.188 ms` | `9.955 ms` | `12.938 ms` | `0 / 30` | — |
| [`run_phase7_bridge_perf.py`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase7_bridge_perf.py) | 50 turns | `172.572 ms` | `1.994 ms` | `10.431 ms` | `13.750 ms` | `0 / 50` | `49.03 MB` (sidecar) |
| [`run_phase8_2_eval.py`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase8_2_eval.py) | 40-turn matrix (8 profiles × 5 chars) | — | `15.60 ms` | — | — | `0` | — (`1` Node PID) |

*Note: All warm IPC turns operate well below typical UI frame budgets; single persistent Node sidecar prevents per-turn process spawning overhead.*

---

## 2. In-Process TypeScript Engine Latency & Long-Turn Memory Bounds

Measured after final edits directly inside the compiled Node.js personality engine (`personality_engine/dist`):

| Benchmark | Horizon | Total Wall / CPU | Median Latency | P95 Latency | Max Latency | Process RSS | JS Heap Used | Disk I/O / Bounds |
|---|---|---:|---:|---:|---:|---:|---:|---|
| [`run_phase5_repetition_eval.mjs`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase5_repetition_eval.mjs) | 100 turns | `54.03 ms` wall / `46 ms` CPU | `0.475 ms` | `0.934 ms` | — | `50.68 MB` | `11.12 MB` | `0` adjacent repeats |
| [`run_phase6_comprehensive_eval.mjs`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase6_comprehensive_eval.mjs) | 500 turns | `220.01 ms` wall / `125 ms` CPU | `0.384 ms` | `0.861 ms` | `1.619 ms` | `55.80 -> 57.53 MB` | `15.06 -> 13.98 MB` | Capped `recentTurns=12`, `factsCount=1` |
| [`run_phase7_stress_eval.mjs`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase7_stress_eval.mjs) | 500 turns | — (`coldInitMs: 1.105`) | `0.463 ms` | `0.930 ms` | `2.007 ms` | `57.14 -> 58.25 MB` | `16.52 MB` | Capped `recentTurns=12`, `factsCount=1` |
| [`run_phase8_eval.mjs`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase8_eval.mjs) | 1000 turns | — | `0.226 ms` | — | — | `57.40 MB` | — | `101 / 1000` disk writes (`-89.9%` debounced) |
| [`run_phase9_eval.mjs`](file:///d:/projects%202.0/main/D-buddy/personality_engine/evaluation/run_phase9_eval.mjs) | 500 turns | — | `0.362 ms` | `0.699 ms` | — | `57.70 MB` | `14.96 MB` | `0` grounding failures, `0` adjacent repeats |

---

## 3. Unbounded Growth & Resource Findings

1. **Memory Stability Across 100 -> 500 Turns:** Node RSS increases by under `~1.8 MB` (`55.8 MB` at turn 100 to `57.53 MB` at turn 500 in P6; `57.14 MB` to `58.25 MB` in P7), with JS heap oscillating cleanly around `~14–16.5 MB` via bounded rolling turn windows (`recentTurns = 12`) and rolling compression archives.
2. **Disk Write Amortization:** Relationship persistence debounces writes (`101 / 1000` disk writes over 1000 turns in P8, `-89.9%`), avoiding synchronous disk churn on every casual message.
3. **Full Test Suite Timing:** Complete 291-item Python suite under `coverage` completed in `99.97s`; Node 81-test unit suite completed in `1.78s`.

---

## 4. Explicitly Unmeasured Performance Dimensions (Quality Gate Scope)

The following runtime dimensions were **not** re-measured in this quality gate (left out rather than extrapolated):
- **Live GUI PySide6 Process Footprint:** Full desktop PySide6 memory/GPU idle usage in a non-offscreen Win32 graphical session was not sampled here (tests used `QT_QPA_PLATFORM=offscreen`).
- **Installer Size Rebuild:** Packaging (`packaging/`) was frozen/untouched by scope constraints; no new `.exe` / installer build was produced during this gate.
