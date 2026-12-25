# Phase 16B.1 — Benchmark & Profiling Methodology

## 1. Existing Phase 04 Benchmark (Before vs. After)

The existing Phase 04 test in [`tests/test_phase04_2_5d_rig_and_animation.py`](file:///d:/projects%202.0/main/D-buddy/tests/test_phase04_2_5d_rig_and_animation.py) (`test_idle_timer_discipline_performance_and_visual_demo`, lines 631–643) measures 300 combined iterations of `RigAnimationPlayer.advance_ms(33.0)` + `RigRenderer.render(...)` onto a `256x256` `ARGB32_Premultiplied` `QImage` using `load_prototype_character("shinobu")` (15 visible parts) and asserts `statistics.median(latencies_ms) < 8.0`.

- **Preservation Decision:** Because eliminating the per-frame `Path.resolve()` and z-sorting bottleneck reduced `prototype_shinobu` combined median latency from `8.3–10.75 ms` down to `~5.8–5.9 ms`, the original `< 8.0 ms` threshold in `test_phase04_2_5d_rig_and_animation.py` was **preserved unchanged** without weakening assertions.

## 2. Controlled Phase 16B.1 Methodology

In addition to retaining the Phase 04 check unchanged, controlled diagnostics (`measure_phase16b_1_metrics.py` and [`tests/test_phase16b_1_rendering_performance.py`](file:///d:/projects%202.0/main/D-buddy/tests/test_phase16b_1_rendering_performance.py)) enforce clean benchmark separation:
1. **Separate Setup from Hot Loop:** Character loading, rig parsing, QPixmap decoding, canvas allocation, `QPainter` initialization, and one warmup pose/render execute **before** timing starts; `gc.collect()` runs once prior to sampling.
2. **High-Resolution Monotonic Timer:** Every sample uses `time.perf_counter_ns()` and isolates:
   - `RigAnimationPlayer.advance_ms(33.0)` alone
   - `RigRenderer.render(...)` alone (`target_rect=256x256`, `QT_QPA_PLATFORM=offscreen`)
3. **Zero-Syscall Invariant:** `unittest.mock.patch.object(Path, "resolve", side_effect=AssertionError(...))` verifies zero `Path.resolve()` filesystem syscalls occur across 60 hot frames (30 base + 30 `christmas` overlay) once the rig bundle cache is warmed.
4. **Full Distribution Reporting:** Report `min`, `median`, `P95`, and `max` milliseconds alongside drawn layer count, seasonal accessory state, `MotionReactionPlanner` latency, TypeScript bridge RPC latency, cold/warm switch timing, and Windows `WorkingSetSize` (`K32GetProcessMemoryInfo`).
