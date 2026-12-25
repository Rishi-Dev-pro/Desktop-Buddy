# Phase 16B.1 — Performance Results

All post-fix metrics below were measured under `QT_QPA_PLATFORM=offscreen` on Windows after the final code edit (`measure_phase16b_1_metrics.py` and 10x isolated `pytest` loop).

## 1. Before vs. After Rig Rendering & Advancement Comparison (300 frames each)

| Rig & Seasonal State | Metric | Pre-Fix (ms) | Post-Fix (ms) | Speedup / Delta |
| --- | --- | --- | --- | --- |
| `prototype_shinobu` (`256x256`, `15` drawn layers, `seasonal=none`) | `advance_ms` median / P95 | `0.3243` / `0.5101` | **`0.2887`** / **`0.4690`** | Parity (`-11%`) |
| `prototype_shinobu` (`seasonal=none`) | `resolve_sort` median / P95 | `2.9893` / `5.3839` | **`0.1135`** / **`0.1656`** | **26.3× faster** |
| `prototype_shinobu` (`seasonal=none`) | `render` median / P95 | `10.4039` / `14.8722` | **`5.5053`** / **`8.8800`** | **1.89× faster** |
| `prototype_shinobu` (`16` drawn w/ `christmas`) | `render` median / P95 | `9.8513` / `12.5893` | **`5.9453`** / **`8.7003`** | **1.66× faster** |
| `redesign_shinobu` (`512x512`->`256x256`, `6` drawn layers, `seasonal=none`) | `advance_ms` median / P95 | `0.2265` / `0.4142` | **`0.2718`** / **`0.4815`** | Sub-0.5ms (`< 0.3 ms`) |
| `redesign_shinobu` (`seasonal=none`) | `render` median / P95 | `1.6424` / `3.0462` | **`0.4914`** / **`1.1699`** | **3.34× faster** |
| `redesign_shinobu` (`7` drawn w/ `christmas`) | `render` median / P95 | `1.9053` / `3.7166` | **`0.3299`** / **`0.7267`** | **5.78× faster** |

### Repeated Reproducibility of Phase 04 Benchmark (`test_idle_timer_discipline_performance_and_visual_demo`)

- **Pre-fix (10 isolated runs):** `8` passed, **`2` failed** (`8.352 ms`, `8.395 ms` vs `< 8.0 ms`).
- **Post-fix (10 isolated runs):** **`10 / 10` passed** (`3.75–4.70 s` per test process, exit code `0` on every run).

## 2. Motion, TS Bridge, Lifecycle & Memory Metrics (Post-Fix)

| Metric | Sample Scope | Observed Result |
| --- | --- | --- |
| `MotionReactionPlanner.evaluate` | `52` events across all `13` expansion chars | median **`0.0249 ms`**, P95 **`0.0329 ms`**, max `0.0954 ms` |
| TypeScript Bridge `generate_interaction_reaction` | `64` calls across all `13` expansion chars | median **`1.2912 ms`**, P95 **`2.8918 ms`** |
| Cold character load (`AnimationController.start`) | `prototype_shinobu` / `redesign_shinobu` | **`92.55 ms`** (`proto`) / **`38.39 ms`** (`redesign`) |
| Cold character switches (all 13 expansion chars) | `ApplicationContext.switch_character` | median **`51.4391 ms`**, P95 **`63.1295 ms`** |
| Warm character switches (6 expansion chars) | `ApplicationContext.switch_character` | median **`52.1243 ms`**, P95 **`56.1259 ms`** |
| Settled idle render timer | `RigAnimationPlayer.timer_active` | **`False`** (**0 Hz** continuous polling) |
| Windows Working Set RSS (`K32GetProcessMemoryInfo`) | Baseline -> +40 motion events -> +19 switches | **`84.92 MB`** -> **`85.15 MB`** -> **`88.04 MB`** (`< 100 MB`) |
