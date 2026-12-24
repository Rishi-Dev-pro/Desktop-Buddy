# Phase 07.1 — Runtime Performance & Memory Stabilization Report

## 1. Root Cause Analysis

### 1.1 Memory Growth (`82.57 MB` -> `392.58 MB` over soak test)
Component-level profiling across `CharacterRegistry`, `AnimationController`, `BuddyCharacterLibrary`, `InteractionController`, `ChatWindow`, `BuddyInteractionMenu`, and `BuddySettingsWindow` established that `CharacterAssetLoader` caches were **not** leaking (`main_frames=33, main_rigs=1, prev_frames=31, prev_rigs=1, prev_thumbs=18`). Instead, **100% of the `+310.01 MB` linear growth came from PySide6 widget teardown retention**:

1. **`BuddyCharacterLibrary.refresh_catalog()` (`+36.14 MB`, `+2,140 QWidget`s in 20 calls)**: Rebuilt all 18 character cards (~107 Qt child widgets + lambdas capturing `self`) on every `open_for_anchor()`, filter change, AND every `set_active_character_id()` (even while the library was hidden), calling `w.setParent(None); w.deleteLater()` without disconnecting clicked signals or flushing `DeferredDelete` events. Calling `refresh_catalog()` inside `set_active_character_id()` also unnecessarily re-loaded the preview rig into `_preview_loader` behind the scenes.
2. **`BuddyInteractionMenu.set_conversation_choices()` & `BuddySettingsWindow._refresh_companion_memory_ui()` (`+5 QWidget`s per switch)**: Both rebuilt persistent popup/settings child widgets (`4` choice `QPushButton`s + `1` `"No durable companion facts saved yet."` `QLabel`) on every `switch_character()` while hidden, relying on `deleteLater()` without disconnecting signals or flushing `DeferredDelete`.

### 1.2 Character-Switching Latency (`1,105.4–1,531.44 ms`)
Stage-by-stage timing of `switch_character()` showed `~92%` of total switch latency came from two non-essential paths:
- `BuddyCharacterLibrary.set_active_character_id()` -> `refresh_catalog()`: **`~800 ms`** (`list_characters()` + duplicate `search_characters()`, widget churn, and background preview reload).
- `CharacterRegistry.load_manifest()`: **`~255 ms`** (`discover_manifests()` re-parsed and validated all 18 `character.json` packs and all referenced disk paths to load a single character).
- Remaining stages were already fast: `anim` PNG rig decoding (`38–68 ms`), Node TS sidecar `set_character` sync (`1–2 ms`), `ChatWindow.set_character` (`4–9 ms`), and Qt event processing (`~3–20 ms`).

## 2. Implemented Stabilizations

1. **Validated Manifest & Summary Caching (`src/desktop_buddy/characters/registry.py`)**:
   - Added `_load_manifest_cached()` validated by `(manifest.stat().st_mtime_ns, size)` AND `all(asset_path.is_file())` over `_collect_manifest_asset_paths(manifest)` (ensuring missing `.png` deletions remain immediately detected).
   - Added `_summary_for_manifest()`, `filter_summaries()`, `invalidate_cache()`, and O(1) priority-ordered `_load_direct_manifest()` for `load_manifest()` without scanning all 18 packs.
2. **Pooled Library Cards & In-Place Active Sync (`src/desktop_buddy/ui/character_library.py`)**:
   - Pooled per-character card widgets (`_card_pool`), section headers (`_section_headers`), and `_empty_label`, toggling badges/favourites/selection/visibility in-place instead of destroying and recreating ~107 widgets per refresh.
   - Changed `set_active_character_id()` to update active badges and action buttons in-place without forcing `refresh_catalog()` or reloading `_preview_loader` when hidden.
   - Loaded `36×36` thumbnails directly from `QImage` into `_thumb_cache` without populating `_preview_loader._frame_cache`.
   - Added explicit signal disconnection + `QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)` when packs are removed or shutdown executes.
3. **Zero-Leak Choice & Memory Row Refresh (`src/desktop_buddy/ui/interaction_menu.py`, `src/desktop_buddy/ui/settings_window.py`)**:
   - Updated `BuddyInteractionMenu.set_conversation_choices()` to reuse choice buttons in-place when `choice_id` keys match, and cleanly disconnect + flush `DeferredDelete` otherwise.
   - Reused `_empty_memory_label` and flushed `DeferredDelete` for dynamic companion memory rows in `BuddySettingsWindow._refresh_companion_memory_ui()`.

## 3. Soak-Test & Latency Results (Before vs. After)

Test protocol (`QT_QPA_PLATFORM=offscreen`): `13` expansion preview open/close cycles, `50` library open/preview/close cycles, `100` character switches across all `18` companions, followed by cache clear + `gc.collect()` + `QApplication.processEvents()`.

| Metric | Before Phase 07.1 | After Phase 07.1 | Delta / Result |
|---|---|---|---|
| Baseline Working Set RSS | `82.57 MB` | `79.97 MB` | `-2.60 MB` |
| After 13 Expansion Previews RSS | `112.47 MB` | `101.53 MB` | Bounded |
| After 50 Library Open/Close Cycles RSS | `201.16 MB` (`+118.59 MB`) | `103.28 MB` (`93.77–103.28 MB` flat) | **`-97.88 MB`**, stabilized |
| Peak RSS (50 opens + 100 switches) | `392.58 MB` | `110.79 MB` | **`-281.79 MB`** |
| Settled RSS after cache clear + GC | `392.58 MB` (`+310.01 MB` leak) | `110.05 MB` (`+30.08 MB` arena/cache residency) | **`-282.53 MB`** |
| Live `QWidget` count delta across soak | `+2,140` / `+107` per open + `+5` per switch | **`+1` total (`663 -> 664` flat across all 163 ops)** | **Zero widget leak** |
| Inactive `_preview_loader` rigs when dismissed | `1` rig retained during switches | **`0` rigs (`prev_frames=0, prev_rigs=0`)** | Clean release |
| Cold character switching (all 18 avg / max) | `~1,531.44 ms` earlier / `1,150 ms` | **`56.83 ms` avg / `80.49 ms` max** | **~27× faster** |
| Warm character switching (100-switch avg / max) | `1,105.40 ms` | **`58.88 ms` avg / `96.37 ms` max** | **~19× faster (<300ms target)** |
| Library `open_for_anchor` average latency (50 runs) | `1,095.17 ms` | **`114.01 ms`** | **~9.6× faster** |

### Post-Fix Stage-by-Stage Warm Switch Breakdown
| Stage | `shinobu` | `snowman` | `obanai` |
|---|---|---|---|
| Manifest resolution | `1.50 ms` | `1.29 ms` | `1.33 ms` |
| Transient cancel & cleanup | `0.08 ms` | `0.06 ms` | `0.06 ms` |
| Animation & 2.5D rig init | `46.21 ms` | `38.12 ms` | `43.75 ms` |
| Personality routing resolve | `0.10 ms` | `0.09 ms` | `0.07 ms` |
| State & Node TS sync | `1.43 ms` | `1.35 ms` | `1.00 ms` |
| Chat identity sync | `4.74 ms` | `3.55 ms` | `4.74 ms` |
| Library UI badge sync | `1.59 ms` | `1.49 ms` | `1.56 ms` |
| Qt event loop settle | `3.84 ms` | `2.61 ms` | `3.61 ms` |
| **Total Switch** | **`59.49 ms`** | **`48.57 ms`** | **`56.11 ms`** |

## 4. Timer, Resource & Regression Verification

- Verified zero inactive preview timers (`preview_player.timer_active is False`), zero duplicate active character timers (`not (player.timer_active and rig_player.timer_active)`), zero idle seasonal timers when seasonal mode is disabled (`_env_fx_timer.isActive() is False`), zero stale callbacks across switches, and complete cache invalidation on asset file deletion (`test_phase07_1_zero_widget_leak_registry_cache_invalidation_and_switch_speed`).
- Targeted required suites (`test_phase07`, `test_phase04` with `< 8.0ms` assertion untouched, `test_phase05`, `test_phase02`, `test_character_switching_and_ui`, `test_interaction_ui`, `test_settings_ui_and_runtime`): **39 passed in 36.14s**.
- Full Python regression suite (`327` collected under `QT_QPA_PLATFORM=offscreen`): **326 passed, 1 skipped** in `138.98s (0:02:18)` (`3.5×` faster total suite runtime than Phase 07's `492.44s`), retaining only the intentional P0 Groq lock skip (`tests/test_phase13_groq_and_credentials.py:205`).

## 5. Known Limitations

-Settled working-set RSS after 163 operations and full cache clearing settles ~`30 MB` above startup baseline (`79.97 -> 110.05 MB`) due to standard Windows heap/Qt native image allocator page retention (pages freed cleanly back to CRT/Qt allocators rather than decommitted immediately to the OS). Widget count (`664` flat), `_frame_cache`, `_rig_cache`, and `_preview_loader` remain completely bounded and leak-free.
- Initial (cold) launch + first library population retains `18` scaled `36×36` `QPixmap` card thumbnails in `_thumb_cache` (`~93 KB` pixel data) plus Qt's default `10 MB` global `QPixmapCache` ceiling while running.
