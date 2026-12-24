# Phase 04 — Test, Visual Verification & Backward Compatibility Report

## 1. Test Coverage Summary (`tests/test_phase04_2_5d_rig_and_animation.py`)

Dedicated Phase 04 unit, integration, asset-security, QPainter rendering, and performance tests (`8 passed`):
- **Rig System:** Parent-child transforms (`head` rotation/scale moves face & accessories, `arm_left` rotation leaves `head` untouched, `root` jumps leave `ground_shadow` anchored), configurable pivots, cycle protection, `z`-order, zero drift over 500 transitions, Christmas hat slot replacement (`replaces_slots`).
- **Animation System:** State transitions across idle/movement/interaction/emotion categories, smooth cross-fade blending (`_blend_from`), uninterruptible priority guards, automatic idle return, facial expression variant resolution (`EXPRESSION_PRESETS`), blink overlay restoration, mid-animation character switching.
- **Response Metadata:** Valid Phase 03 `CharacterResponseMetadata` routing, strict cross-character rejection (`characterId != active_character_id`), invalid emotion/`NaN`/bool/control-char rejection, duplicate-cue suppression, absent-metadata fallback, and `InteractionController._finalize_user_chat_reply()` end-to-end integration.
- **Asset & ZIP Pipeline:** Rig caching and `evict_character()` cleanup, missing/corrupt optional part graceful recovery, traversal blocking, and Schema v2 layered ZIP import (`import_character_zip`).
- **Compatibility & Runtime Integration:** Full `ApplicationContext` boot (`Mochi` flat PNG) → switch across all 5 `BUILTIN_ORDER` companions (all stay flat PNG) → switch to `snowman` & `shinobu` (`2.5D` active) → aspect-ratio resizing (`128×128` to `320×200`) → seasonal theme toggle (`OFF` by default) → clean return to `default_buddy`.
- **Idle Timer & Visual Demo:** Zero active tick timer (`0 Hz`) when settled idle or `reduced_visual_effects=True`, plus full `run_demo_verification()` offscreen `QPainter` verification across both prototypes.

## 2. Verification & Suite Results

Executed sequentially after final Phase 04 code edits:

| Check | Command / Target | Result |
|---|---|---|
| Python bytecode check | `python -m compileall -q src tests scripts\generate_phase04_prototypes.py scripts\verify_phase04_2_5d_demo.py` | Exit `0` (clean) |
| Ruff lint check | `ruff check` on Phase 04 new modules, prototype/demo scripts, manifest/registry/window/tests | `All checks passed!` |
| Targeted Phase 04 pytest | `pytest -q tests\test_phase04_2_5d_rig_and_animation.py` | `8 passed in 7.68s` |
| Offscreen 2.5D visual demo | `QT_QPA_PLATFORM=offscreen python scripts\verify_phase04_2_5d_demo.py --save-strip` | `ok: true`; `6/6` distinct rendered poses each for `snowman` & `shinobu` |
| Complete Python regression suite | `QT_QPA_PLATFORM=offscreen pytest -q -rs` | **`305 passed, 1 skipped in 115.75s`** (`test_phase13_groq_and_credentials.py:205` intentional P0 Groq lock skip) |

Visual verification strips inspected from `screenshots/phase04_demo/` (`snowman_phase04_strip.png`, `shinobu_phase04_strip.png`) confirm grounded shadows, waving arm kinematics, facial expression swaps, blinking, and character-specific Christmas Santa hat mounting without detachment or clipping.

## 3. Observed Performance Metrics

Measured offscreen in Python (`Win32`, `QImage` software rasterizer, `160 × 160` target with active Christmas hat):
- Process RSS baseline: `53.05 MB`
- RSS after 40 rapid character switches (`snowman` ↔ `shinobu`): `63.35 MB`
- RSS after 300 continuous active rendered frames (`talking`): `63.85 MB` (`1437.9 KB` traced Python heap; `1533.4 KB` peak)
- Character switch latency (full disk reload after eviction): `56.743 ms` median (`62.200 ms` P95)
- Per-frame 2.5D render + pose evaluation latency (`160 × 160`): **`6.095 ms` median** (`7.258 ms` P95); `8.775 ms` median at full `256 × 256`

## 4. Known Limitations & Phase 05 Scope Boundary

1. **Prototype Artwork Only:** `assets/prototypes/{snowman,shinobu}/` contains placeholder vector layers rather than final production art packs (all 13 production packs and Character Library UI belong to later phases).
2. **Legacy Particle Presets:** `SeasonalThemeSpec.particle_preset` (e.g. `"gentle_snow"`) is parsed cleanly in the rig model and pose, while dedicated seasonal snowfall particle rendering + user-facing seasonal UI toggles belong to **Phase 05**.
3. **Full-Canvas Prototype PNGs:** Prototype layers use `256 × 256` RGBA PNGs for authoring simplicity; optimizing production layers with tight bounding crops can further reduce switch decode latency (~57 ms) and CPU rasterization cost.
