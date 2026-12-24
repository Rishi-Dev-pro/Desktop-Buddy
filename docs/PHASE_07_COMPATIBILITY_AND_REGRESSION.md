# Phase 07 — Compatibility & Regression Report

## 1. Backward Compatibility Preservation

Phase 07 preserves all existing user setups, legacy Schema v1 manifests, built-in character workflows, P0–P9 engine behaviour, and Phases 02–06 visual/seasonal systems:

- **Built-in character parity**: All 5 original characters (`default_buddy` Mochi, `byte` Byte, `bubbles` Bubbles, `boo` Boo, `cutie_gadhi` cutie gadhi) remain present in `Original Companions` and keep their existing artwork, animations, scales, and personality routing.
- **Registry default isolation**: `CharacterRegistry(include_expansion=False)` stays the default constructor setting so unit tests checking built-in or custom-only packs remain isolated; `initialize_application()` explicitly passes `include_expansion=True`.
- **Seasonal opt-in**: `seasonal_appearance_enabled` defaults to `False` across `DEFAULT_SETTINGS`, `OnboardingProfile`, `PreferencesScreen`, and `BuddyCharacterLibrary` — including when previewing or activating Christmas-themed characters (`snowman`, `ginger`, `peppermint`, `lumi`, `holly`, `yuki`).
- **Offline intelligence lock preserved**: `ONLINE_INTELLIGENCE_ENABLED` stays `False`; no online providers or API keys were introduced or exposed.
- **Existing users unaffected**: Onboarded profiles (`onboarding_completed=True`) bypass onboarding cleanly and preserve their configured companion, display name, and seasonal preference.

## 2. Existing Test Compatibility Updates

Three pre-existing test expectations were intentionally updated alongside honest Phase 07 behaviour changes:

1. **`tests/test_character_switching_and_ui.py` (`test_onboarding_uses_dynamic_registry_collection_and_selects_new_character`)**: Updated from the legacy Phase 02–06 expectation of all 5 built-ins to expect the Phase 07 compact starter trio `["snowman", "shinobu", "lumi"]` when `include_expansion=True` and select `"shinobu"`.
2. **`tests/test_cutie_gadhi_integration.py` (`test_onboarding_selects_cutie_gadhi_with_exact_display_name`)**: Scoped its onboarding registry fixture explicitly to `CharacterRegistry(..., include_expansion=False)` so `cutie_gadhi` onboarding integration coverage continues testing built-in starter selection cleanly.
3. **`tests/test_application.py` (`test_first_launch_onboarding_transitions_into_configured_floating_buddy`)**: Updated to reflect that `initialize_application()` now starts first-launch onboarding with starter `"snowman"` (driven by `rig_player.timer_active` under `is_layered_rig_active()`).

## 3. Verification Coverage & Checks

### 3.1 Targeted Phases 02–07 + Onboarding / UI Suites (`61 passed`)
Executed under `QT_QPA_PLATFORM=offscreen`:
- `tests/test_phase02_isolation_and_schema_v2.py` (5 passed)
- `tests/test_phase03_character_behaviour.py` (2 passed)
- `tests/test_phase04_2_5d_rig_and_animation.py` (8 passed)
- `tests/test_phase05_seasonal_appearance_and_effects.py` (6 passed)
- `tests/test_phase06_production_assets.py` (4 passed)
- `tests/test_phase06_1_artwork_polish.py` (5 passed)
- `tests/test_phase07_character_library_and_onboarding.py` (5 passed)
- `tests/test_onboarding_flow.py` (3 passed)
- `tests/test_onboarding_profile.py` (5 passed)
- `tests/test_characters_collection.py` (4 passed)
- `tests/test_character_switching_and_ui.py` (4 passed)
- `tests/test_cutie_gadhi_integration.py` (3 passed)
- `tests/test_config.py` (7 passed)

### 3.2 Re-verified `tests/test_application.py` (`16 passed`)
After aligning `test_first_launch_onboarding_transitions_into_configured_floating_buddy` with the Phase 07 `"snowman"` rig starter, all 16 tests in `tests/test_application.py` passed (`All checks passed!` under Ruff).

### 3.3 Visual UI Inspection (`scripts/verify_phase07_ui.py`)
Rendered and visually inspected four live PySide6 UI captures in `screenshots/phase07_ui/`:
- `character_library_all18.png` — Confirms `"18 companions"` badge, search bar, `"★ Favourites"`, collection sections, clean `"Christmas & Original"` pill label, and un-overlapped Shinobu 2.5D rig preview + quick-pose chips.
- `character_library_demon_slayer_xmas.png` — Confirms `"6 of 18"` Demon Slayer filter, `"Holiday"` badges, Obanai 2.5D rig wearing his winter cap with `Seasonal Appearance (Christmas mode)` checked.
- `onboarding_starter_screen.png` — Confirms balanced 3-card starter row (`Snowball`, `Shinobu`, `Lumi`) with accurate individual thumbnails, non-clipped 4-line taglines, and Shinobu 2.5D preview.
- `onboarding_preferences_seasonal.png` — Confirms OFF-by-default `"Seasonal Appearance (Enable optional Christmas mode)"` checkbox and explanatory caption.

### 3.4 Static Checks & Full Suite
- `compileall -q src tests scripts/verify_phase07_ui.py`: Passed cleanly (`exit 0`).
- `ruff check` on all Phase 07 modified/created source and test files: `0` Phase 07 findings; only `3` pre-existing `SIM102` findings remain (`src/desktop_buddy/characters/asset_loader.py` lines 68 and 137; `src/desktop_buddy/core/application.py` line 1321).
- Full Python regression suite (`QT_QPA_PLATFORM=offscreen` across all `326` tests in `tests/`): `324 passed, 1 skipped, 1 failed` (`test_phase04_2_5d_rig_and_animation.py::test_idle_timer_discipline_performance_and_visual_demo` tripped its `median_ms < 8.0` microbenchmark at `8.002ms` / `8.00185ms` under sustained full-suite CPU load; all `16/16` in `test_application.py` and `5/5` in `test_phase07_character_library_and_onboarding.py` passed). Re-running `tests/test_phase04_2_5d_rig_and_animation.py` immediately afterwards passed `8/8` in `20.38s`. Intentional skip retained: `tests/test_phase13_groq_and_credentials.py:205` (`Online Groq mode is globally locked; live provider tests are disabled.`).
