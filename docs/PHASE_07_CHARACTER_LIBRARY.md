# Phase 07 — Character Library

## 1. Overview

Phase 07 integrates all **18 companions** (5 built-in original companions + 13 Demon Slayer × Christmas expansion characters) plus user-imported custom ZIP packs into `CharacterRegistry` and `BuddyCharacterLibrary`.

Runtime initialization in `initialize_application()` (`src/desktop_buddy/core/application.py`) passes `include_expansion=True` to `CharacterRegistry`, while `CharacterRegistry.__init__` keeps `include_expansion=False` as its default so isolated Phase 02–06 unit tests remain unaffected unless expansion discovery is explicitly requested.

## 2. Discovery & Collection Grouping

Defined in `src/desktop_buddy/characters/registry.py` (`LIBRARY_COLLECTIONS`, `library_collection_for`, `CharacterRegistry.search_characters`, `manifest_to_summary`) and `src/desktop_buddy/characters/models.py` (`CharacterSummary`):

| Collection Key | Display Label | Included Characters | Count |
|---|---|---|---|
| `original_companions` | `Original Companions` | `default_buddy` (Mochi), `byte` (Byte), `bubbles` (Bubbles), `boo` (Boo), `cutie_gadhi` (cutie gadhi) | 5 |
| `demon_slayer` | `Demon Slayer Collection` | `shinobu`, `mitsuri`, `obanai`, `giyu`, `tanjiro`, `nezuko` | 6 |
| `christmas_original` | `Christmas & Original Collection` | `snowman` (Snowball), `minecraft_steve` (Steve), `yuki`, `ginger`, `peppermint`, `lumi`, `holly` | 7 |
| `custom` | `Custom Packs` | User-imported valid packs from per-user `characters/` directory | Dynamic |

## 3. Card List, Search, Filters & Favourites

Implemented in `src/desktop_buddy/ui/character_library.py` (`BuddyCharacterLibrary`, `692×564`):

- **Search bar (`search_input`)**: Real-time filtering via `CharacterRegistry.search_characters()` matching character display name, ID, tagline, description, collection label, and searchable aliases (e.g., Snowman / Snowball, Steve / Minecraft, cutie gadhi).
- **Category filter pills**: `All`, `Original Companions`, `Demon Slayer`, `Christmas && Original`.
- **Favourites (`★ Favourites`)**: Persisted as `favourite_characters` in `DEFAULT_SETTINGS` (`src/desktop_buddy/core/constants.py`) and validated in `validate_settings_dict()` (`src/desktop_buddy/config/preferences.py`). Each card carries an independent star toggle emitting `favourites_changed(list)` back to `ApplicationContext` and `SettingsManager`.
- **Thumbnail caching**: Inactive cards render static cached `36×36` `QPixmap` icons stored in `_thumb_cache` (`dict[Path, QPixmap]`), avoiding per-card background timers across all 18 entries.
- **User-facing metadata hygiene**: Cards and the detail inspector surface human-readable descriptions (`behaviour_summary` from `EXPANSION_CHARACTER_DEFINITIONS` / `_BUILTIN_BEHAVIOUR_SUMMARIES`) and seasonal badge labels (`_seasonal_details_for`) without exposing internal TypeScript archetype IDs, file paths, or engineering terminology.

## 4. Interactive 2.5D Preview & Seasonal Toggle

- **Isolated preview pipeline**: Uses a dedicated `_preview_loader` (`CharacterAssetLoader`) and `_preview_controller` (`AnimationController`) bound cleanly to `BuddySurface` (`preview_surface`, `124×124`) via `frame_ready`, `rig_bundle_changed`, `pose_ready`, and `seasonal_effect_changed` signals.
- **No overlapping controls**: Metadata text (`title_badge_row`, `meta_label`, `description_label`, `personality_label`, `seasonal_info_label`) sits inside a scrollable container below the preview surface, quick-pose chips (`Idle`, `Happy`, `Waving`, `Thinking`, `Surprised`), and `preview_state_combo`.
- **Seasonal control (`seasonal_checkbox`)**: Reflects `seasonal_appearance_enabled` (default `False`), previews festive outfits live on `preview_surface`, and synchronizes bidirectionally with `ApplicationContext.set_seasonal_appearance_enabled()` and `SettingsWindow`.
- **Clean timer & resource shutdown**: `_stop_preview_timers()` pauses `_preview_controller`, clears `preview_surface` reaction feedback, and stops timers on `hideEvent`, `closeEvent`, `dismiss()`, and `shutdown()`.

## 5. Multi-Root Rig Cache Fix

In `src/desktop_buddy/characters/asset_loader.py` (`CharacterAssetLoader`), `load_rig_bundle()` previously cached rig bundles keyed solely by `manifest.character_id`. When both `assets/prototypes/snowman` and `assets/expansion/snowman` existed in the same test/process, cache collisions could serve the wrong root's rig bundle. Tracking `self._rig_roots[manifest.character_id] = manifest.root_dir.resolve()` ensures root mismatches trigger a clean reload from the active manifest directory.

## 6. Measured Resource & Latency Metrics (Windows, Offscreen Qt + Node Sidecar)

Measured across a freshly initialized `ApplicationContext` with all 18 characters (`scripts/verify_phase07_ui.py` & isolated Python working-set benchmark):

| Measurement | Observed Value |
|---|---|
| Baseline Working Set RSS (Mochi active) | `82.56 MB` |
| First Character Library open latency | `1095.17 ms` |
| Working Set RSS after opening Character Library (18 cards + preview) | `87.15 MB` |
| Working Set RSS after 10 open/preview/close cycles | `102.59 MB` |
| Average preview/open/close cycle time (10 characters) | `1524.01 ms` |
| Working Set RSS after 14 full character switches | `126.49 MB` |
| Inactive preview timer state after `dismiss()` | `False` (stopped cleanly) |
