# Phase 16B.1 — Root Cause Analysis

## 1. Incident Summary

Following Phase 16B, full-suite Python execution reported `351 passed, 1 skipped, 1 failed` due to `tests/test_phase04_2_5d_rig_and_animation.py::test_idle_timer_discipline_performance_and_visual_demo` failing its compositor timing threshold (`median_ms < 8.0`):
- Full-suite measurement before fix: `8.279 ms`
- Isolated run before fix: `8.622 ms` (`2 / 10` isolated failures at `8.352 ms` and `8.395 ms`)

## 2. Hypotheses Investigated

| Hypothesis | Investigation Result | Classification |
| --- | --- | --- |
| **A. Phase 16B clip additions slowed animation advancement** | `git diff --stat HEAD -- src/desktop_buddy/animation/` showed Phase 16B only added 14 static clip entries in `rig_animations.py` (`build_default_clips`) and 12 lines in `animation_controller.py`. Stage profiling measured `RigAnimationPlayer.advance_ms(33.0)` at `0.2904 ms` median on `prototype_shinobu` and `0.2265 ms` median on `redesign_shinobu`. | **Ruled out** (no Phase 16B regression) |
| **B. Per-frame filesystem syscalls & sorting in `RigAssetBundle` / `RigRenderer` (Pre-existing Phase 04 bottleneck)** | Stage profiling isolated `resolve_sort` inside `RigRenderer.render(...)` at `2.9893 ms` median (`p95: 5.3839 ms`, `max: 23.9089 ms`) on `prototype_shinobu` (15 drawn parts) and `1.255 ms` median out of `1.6424 ms` on `redesign_shinobu` (6 drawn parts). Inspecting [`src/desktop_buddy/animation/rig_renderer.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/rig_renderer.py) and [`src/desktop_buddy/animation/rig_models.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/rig_models.py) revealed `resolve_part_pixmap()` and `resolve_accessory_pixmap()` executed `Path.resolve()` (Win32 filesystem syscalls) for every layer on every frame, while `CharacterRigDefinition.parts_by_z()` re-sorted `self.parts.values()` on every frame. Actual `QPainter.drawPixmap` (`SmoothPixmapTransform=True`) took only `1.958 ms` median on `prototype_shinobu`. | **Confirmed primary root cause** |
| **C. Windows CPU scheduling / Defender I/O jitter** | Because 15 parts × 300 frames triggered ~4,500+ Windows `Path.resolve()` calls in a tight loop, normal Windows NTFS/antivirus/CPU variance pushed `render_ms` from ~`5–6 ms` up to `8.3–10.75 ms`, causing intermittent failures on the razor-thin `< 8.0 ms` threshold. | **Confirmed contributing factor** amplifying Hypothesis B |

## 3. Confirmed Root Cause

The failure was a **pre-existing Phase 04 rendering hot-loop defect interacting with Windows filesystem/CPU variance** (`Path.resolve()` invoked per layer per frame inside `RigAssetBundle`, plus per-frame tuple re-sorting in `CharacterRigDefinition.parts_by_z()` and per-frame tuple/list sorting overhead when no seasonal accessories are active). It was **not** caused by Phase 16B animation or motion features.

## 4. Actual Code Changes Applied

1. [`src/desktop_buddy/animation/rig_models.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/rig_models.py):
   - Precomputed `_sorted_parts` once inside `CharacterRigDefinition.__post_init__` so `parts_by_z()` returns the immutable cached tuple in O(1) without sorting every frame (falling back safely if dict length differs).
2. [`src/desktop_buddy/animation/rig_renderer.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/rig_renderer.py):
   - Added per-bundle path memoization (`_resolved_paths`) and per-bundle pixmap caches (`_part_pixmap_cache`, `_accessory_pixmap_cache`) inside `RigAssetBundle` so `Path.resolve()` executes at most once per unique asset path rather than per frame.
   - Precomputed `viewport_base_tf = viewport_tf * base_tf` outside the draw loop, deduplicated redundant `painter.setOpacity()` calls, and added a zero-sort fast path in `RigRenderer.render(...)` when `pose.active_accessories` is empty (since `parts_by_z()` is already canonically z-sorted).
3. [`tests/test_phase16b_1_rendering_performance.py`](file:///d:/projects%202.0/main/D-buddy/tests/test_phase16b_1_rendering_performance.py):
   - Added regression verification asserting zero `Path.resolve()` syscalls during hot rendering after warmup, exact draw counts with and without `christmas` overlay, and multi-rig controlled advance/render latency budgets.
