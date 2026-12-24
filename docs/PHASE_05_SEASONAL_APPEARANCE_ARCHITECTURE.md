# Phase 05 — Seasonal Appearance Architecture

## 1. Overview & Design Principles

Phase 05 implements a reusable, non-destructive seasonal appearance architecture inside `src/desktop_buddy/seasonal/` built directly on top of the Phase 04 `QPainter` 2.5D rig compositor. Seasonal customization is treated strictly as an **additive, removable runtime overlay** layered over permanent character identities, rigs, and animation profiles:

- **Default State:** Christmas appearance and snowfall default **OFF** (`seasonal_appearance_enabled=False`, `active_seasonal_theme="none"`, `seasonal_snowfall_enabled=False`, `reduced_seasonal_effects=False`) for fresh installs and legacy v1/v2 upgraded settings.
- **No Asset Mutation:** Permanent character manifests, Phase 04 prototype files, and legacy flat PNG/GIF packs are never modified or overwritten when enabling or disabling seasonal themes.
- **Single Shared Renderer:** `RigRenderer` and `BuddySurface` composite permanent layers, head/body seasonal accessories, and vector snowfall particles in one unified `QPainter` pipeline without creating character-specific renderers.
- **Clean Cross-Character Switching:** Switching characters resolves the incoming character's own seasonal attachments/assets (or cleanly preserves permanent art if none exist) without borrowing another companion's seasonal accessories.

## 2. Core Components & Data Flow

```mermaid
flowchart TD
    SET[Settings / Preferences<br/>seasonal_appearance_enabled<br/>active_seasonal_theme<br/>seasonal_snowfall_enabled<br/>reduced_seasonal_effects] --> APP[ApplicationContext<br/>configure_seasonal]
    APP --> AC[AnimationController]
    AC --> STM[SeasonalThemeManager]
    STM --> CAT[catalog.py<br/>CHARACTER_SEASONAL_PROFILES]
    STM -->|SeasonalThemeState| AC
    AC -->|Merged RigAnimationProfile| RP[RigAnimationPlayer<br/>set_seasonal_theme]
    AC -->|EnvironmentalEffectConfig| BS[BuddySurface<br/>set_seasonal_effect_config]
    RP -->|RigFramePose + accessories + blend| BS
    BS --> SEE[SeasonalEffectsEngine]
    BS --> PAINT[BuddySurface.paintEvent -> RigRenderer + vector snowfall]
```

### Key Modules
1. **`src/desktop_buddy/seasonal/catalog.py`**
   - Defines `SeasonalThemeDefinition`, `SEASONAL_THEME_REGISTRY`, `SUPPORTED_SEASONAL_THEMES` (`("christmas",)`), `SeasonalAttachmentDefault`, `SeasonalAnimationVariation`, and `CharacterSeasonalProfile`.
   - Declares `CHARACTER_SEASONAL_PROFILES` across all 13 expansion characters.
2. **`src/desktop_buddy/seasonal/manager.py`**
   - `SeasonalThemeManager` computes immutable `SeasonalThemeState` snapshots via `configure(...)` and `resolve_for_character(...)`.
   - Validates unsupported theme names safely back to `"none"` (`enabled=False`), supports per-character overrides (`set_character_override(...)` accepting `"none"`, `"christmas"`, or `"inherit"`), and logs missing/corrupt accessory pixmaps without failing or substituting another character's art.
   - `apply_animation_variation(base_profile, character_id, theme_id)` returns a fresh `RigAnimationProfile` while keeping `RigAnimationPlayer.base_profile` completely immutable.
3. **`src/desktop_buddy/animation/rig_player.py` & `animation_controller.py`**
   - `RigAnimationPlayer` keeps `self._base_profile` separate from `self._profile`, supports `set_seasonal_theme(theme_id, effective_profile=..., smooth=...)`, and runs a gentle opacity fade (`self._seasonal_fade_alpha` from `0.20` to `1.0`) when `smooth=True` and effects are unreduced.
   - `AnimationController.switch_character(...)` activates the new character cleanly and calls `_sync_seasonal_runtime(smooth=False)` after starting the default state so character transitions preserve active settings with zero blend artifacts or leftover accessories.
4. **`src/desktop_buddy/config/preferences.py` & `ui/settings_window.py`**
   - Stores seasonal settings inside the `"appearance"` settings section (`SECTION_DEFAULT_KEYS["appearance"]`), coerces mismatched `"seasonal_appearance_enabled"` / `"active_seasonal_theme"` pairs deterministically, and exposes the optional `"Seasonal Appearance (Optional)"` card in `BuddySettingsWindow` Appearance settings (`christmas_mode_cb`, `seasonal_snowfall_cb`, `reduced_seasonal_cb`).

## 3. Lifecycle, Persistence & Isolation Guarantees

- **Settings Reset & Backup/Restore:** `reset_settings(section_key="appearance")` and `reset_settings_to_defaults()` cleanly restore Christmas OFF. `backup.py` persists seasonal settings inside `settings.json`, preserves Schema v2 `seasonal_appearance` folders (`CharacterManifest.iter_extra_image_paths()`), and rejects malformed packs.
- **Pause / Hide / Quit Coordination:** `ApplicationContext` pauses environmental effects when the buddy is hidden (`hide_buddy()`) or companion activity is paused (`pause_companion_activity()`), resumes when shown/unpaused, and stops timers cleanly during `_shutdown_runtime_components()`.
- **Non-Leakage Into Intelligence:** Seasonal flags are excluded from `personality_engine/`, P0–P9 memory/grounding, per-character relationship state, and chat history.
