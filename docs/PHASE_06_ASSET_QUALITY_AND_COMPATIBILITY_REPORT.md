# Phase 06 — Asset Quality & Compatibility Report

## 1. Executive Summary

- **Manifest & PNG Integrity:** `13 / 13` expansion character packs load without error via `load_expansion_character()`, pass Schema v2 `CharacterManifest` validation, satisfy `<= 512 × 512` and `>= 8 × 8` RGBA PNG checks, pass corner transparency and anti-clipping `idle_bbox` bounds checks (`[54..84, 33..72, 166..201, 241..243]`), render non-empty images across sampled `EXPRESSION_PRESETS` (`neutral`, `calm`, `happy`, `excited`, `sad`, `frustrated`, `surprised`, `sleepy`, `shy`, etc. — `9` distinct renders on 12 characters, `8` distinct renders on bandaged `obanai`), and toggle seasonal Christmas attachments cleanly.
- **Visual Review Evidence:** Full contact sheet (`phase06_all13_contact_sheet.png`), 13 individual 6-panel animation/mood preview strips under `screenshots/phase06_previews/`, and 9 multi-frame motion strips under `screenshots/phase06_1_motion_strips/` were generated and visually inspected.
- **Performance Benchmarks (Measured):**
  - Total expansion repository footprint: `1.5 MB` across `13` characters (`425` validated PNG files = `1.41 MB`, plus `character.json` manifests).
  - Median cold manifest + rig asset load time (`scripts/verify_phase06_assets.py`): **`77.1 ms`** per character.
  - Median frame render time at `160 × 160` px: **`5.686 ms`** (`p95: 9.788 ms`), and across `verify_phase06_1_motion.py` waving poses **`6.381 ms`** median (`max: 8.137 ms`).
  - Sequential 13-character switching RSS (`WorkingSetSize`): `56.19 MB` baseline -> `160.67 MB` with all 13 rigs loaded simultaneously (`+104.48 MB`) -> **`65.36 MB`** (`+9.17 MB` retained) after `clear_cache()`.
- **Suite & Lint Verification:**
  - Phase 06 / 06.1 Python/script Ruff lint check: **0 findings remaining** (`All checks passed!`).
  - `compileall`: exit code `0`.
  - Targeted Phase 06 / 06.1 / 04 / 05 / Characters suite: **`35 passed in 42.26s`**.
  - Complete Python regression suite (`QT_QPA_PLATFORM=offscreen`): **`320 passed, 1 skipped in 157.73s`** (only intentional skip: live Groq test disabled by P0 Online Mode Lock at `tests/test_phase13_groq_and_credentials.py:205`).
- **Phase 06.1 Art Classification:** All **`13 / 13`** expansion packs are **`Production-ready`** (`art_style: hybrid_2_5d_chibi`; `0` remaining `Placeholder` or `Partially complete` characters).

---

## 2. Manifest, Alpha & Corrupt-Layer QA (`scripts/verify_phase06_assets.py`)

Verified checks executed programmatically against every pack in `assets/expansion/`:

1. **Manifest Schema & Discovery Validation:** All 13 IDs load through `load_expansion_character(cid)` while default `CharacterRegistry()` keeps built-in discovery isolated to the 5 built-in companions unless `include_expansion=True` is passed.
2. **File & Format Safety:** Verified valid PNG headers, RGBA/alpha-ready conversion, dimensions strictly within `8×8` to `512×512`, and zero accidental full-canvas opaque white backgrounds.
3. **Framing & Non-Clipping Bounds:** `idle_bbox` for every character stays comfortably inside the `256 × 256` logical canvas (`x: [54..201]`, `y: [38..243]`).
4. **Expression Switching Distinctness:** Verified `9` tested expression presets render distinct, valid pixel hashes per character (`distinct_expression_renders == 9`).
5. **Seasonal Toggle Round-Trip:** Activating `christmas` attaches each character's seasonal overlay and particle preset (`gentle_snow`, `floating_snowflakes`, `festive_sparkle`, `festive_glimmer`), and deactivating `christmas` restores the base render hash cleanly (`snowman` also hides `earmuffs` during `christmas` via `replaces_slots`).
6. **Cache & Corrupt-Asset Resilience:** Verified cache hit reuse and bounded eviction plus safe fallback tolerance when an optional layer (`parts/kanzashi.png` in a temporary copy of `shinobu`) is corrupted.

---

## 3. Visual Inspection Summary (`screenshots/phase06_previews/`)

All 13 6-panel strips (`screenshots/phase06_previews/<id>_strip.png`), the master sheet (`screenshots/phase06_previews/phase06_all13_contact_sheet.png`), and the 9 Phase 06.1 motion strips (`screenshots/phase06_1_motion_strips/<id>_motion.png`) were visually inspected:

- **`snowman_strip.png`, `shinobu_strip.png`, `tanjiro_strip.png`, `giyu_strip.png`:** Protected untouched baseline packs with crisp layered separation, readable silhouettes, and aligned seasonal overlays.
- **`mitsuri_strip.png`, `nezuko_strip.png`, `yuki_strip.png` (+ `*_motion.png`):** Repaired joint/hair boundaries (`scripts/phase06_repairs.py`) hold cleanly across `surprised`, `waving`, and `sad` motion sequences without neck gaps, sleeve-edge orange curls, or fox-tail wrist seams.
- **`minecraft_steve_strip.png`, `obanai_strip.png`, `ginger_strip.png`, `peppermint_strip.png`, `lumi_strip.png`, `holly_strip.png` (+ `*_motion.png`):** All 6 Phase 06 placeholder packs replaced with coherent cel-shaded 2×3 modular artwork (`scripts/phase06_modular_packs.py`), dedicated articulated arms/wings/ears/antlers, full expression presets, and tailored Christmas overlays.

---

## 4. Compatibility & Untouched Boundaries

- **Existing Built-in Characters (`assets/characters/`):** Unchanged (`Mochi`, `Byte`, `Bubbles`, `Boo`, `cutie_gadhi` load and pass all tests in `tests/test_characters.py`, `tests/test_characters_collection.py`, `tests/test_all_character_parity.py`, and `tests/test_cutie_gadhi_*`).
- **Phase 04 Prototypes (`assets/prototypes/`):** Unchanged; all 8 tests in `tests/test_phase04_2_5d_rig_and_animation.py` pass.
- **Phase 05 Seasonal System:** Unchanged; all 6 tests in `tests/test_phase05_seasonal_appearance_and_effects.py` pass.
- **Packaging, Onboarding, Library UI & P0–P9 Engine:** Unchanged; P0 Global Online Mode Lock and existing `personality_engine/` behavior remain intact.

---

## 5. Verification Log Summary

| Check | Scope | Result | Timing |
| :--- | :--- | :--- | :---: |
| `scripts/build_phase06_assets.py` | Selective Phase 06.1 rebuilds (`--only` / `--sheet-only`) preserving baseline 4 packs | Exit `0` (`9` repaired/upgraded + `13`-char contact sheet) | Verified before QA |
| `scripts/verify_phase06_assets.py` | Structural, alpha, bbox, expression, seasonal, cache & fault tolerance QA | Exit `0` (`"ok": true`, `77.1 ms` load median, `5.686 ms` render median, `9.788 ms` p95) | Verified (`1.5 MB`, `425` PNGs) |
| `scripts/verify_phase06_1_motion.py` | 9 multi-frame motion strips + Working Set RSS switching telemetry | Exit `0` (`"ok": true`, `6.381 ms` render median, `8.137 ms` max, `65.36 MB` post-clear RSS) | Verified (`+9.17 MB` retained) |
| `python -m ruff check` (Phase 06 / 06.1 files) | `registry.py`, `__init__.py`, `test_phase06*.py`, `scripts/build_phase06*`, `scripts/phase06*`, `scripts/verify_phase06*` | Exit `0` (`All checks passed!`) | Verified after final edit |
| `python -m compileall -q` | `src`, `tests`, Phase 06 / 06.1 `scripts/` | Exit `0` | Verified after final edit |
| Targeted Pytest (7 files) | Phase 06 / 06.1 / 04 / 05 + character tests | **`35 passed`** | `42.26s` |
| Full Python Regression Pytest (`-rs`) | Complete `tests/` suite (`QT_QPA_PLATFORM=offscreen`) | **`320 passed, 1 skipped`** | `157.73s` |
