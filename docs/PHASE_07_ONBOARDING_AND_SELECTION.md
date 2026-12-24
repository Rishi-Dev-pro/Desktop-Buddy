# Phase 07 — Onboarding & Character Selection

## 1. Compact Starter Experience

Phase 07 integrates expansion selection into onboarding without overwhelming first-time users with an 18-character wall:

- **Starter trio (`EXPANSION_STARTER_IDS` / `EXPANSION_STARTER_ORDER`)**: When `CharacterRegistry.include_expansion` is `True`, `list_characters(onboarding_only=True)` returns **Snowball** (`snowman`), **Shinobu** (`shinobu`), and **Lumi** (`lumi`) in fixed order (`src/desktop_buddy/characters/registry.py`, `src/desktop_buddy/core/constants.py`).
- **Balanced 3-card layout**: `ChooseBuddyScreen` (`src/desktop_buddy/onboarding/screens.py`) arranges 3 starter options into a single 3-column horizontal row (`minimumHeight(124)`) with per-character thumbnails, full selection highlights, and readable multi-line taglines.
- **Built-in compatibility preserved**: When `include_expansion=False`, `OnboardingController.available_characters()` continues returning the 5 built-in companions (`BUILTIN_ORDER`) in `builtin_only=True` order.
- **All 18 companions remain discoverable anytime**: Once onboarded (or via the Tray / Menu `Characters...` / `Character Library`), users can switch across all 5 built-in companions, 13 expansion characters, and custom ZIP packs.

## 2. Skip Behaviour & Default Fallback

Implemented in `OnboardingController.skip_onboarding()` (`src/desktop_buddy/onboarding/controller.py`) and wired to `OnboardingWindow.handle_skip()` (`src/desktop_buddy/onboarding/window.py`):

- Clicking **Skip** sets `character_id = DEFAULT_CHARACTER_ID` (`default_buddy` / `Mochi`), preserves a safe default buddy display name (`DEFAULT_BUDDY_DISPLAY_NAME`) if custom naming hadn't started, keeps `seasonal_appearance_enabled = False`, marks onboarding complete (`onboarding_completed = True`), and persists settings cleanly.
- Closing the onboarding window prematurely (without clicking Finish or Skip) restores `_initial_preview_character_id` and `_initial_seasonal_enabled` on the shared `AnimationController` and emits `onboarding_canceled`.

## 3. Optional Seasonal Control (OFF by Default)

Implemented in `OnboardingProfile` (`src/desktop_buddy/onboarding/profile.py`) and `PreferencesScreen` (`src/desktop_buddy/onboarding/screens.py`):

- `OnboardingProfile.seasonal_appearance_enabled` defaults to `False`.
- `PreferencesScreen.seasonal_appearance_cb` offers an opt-in checkbox (`"Seasonal Appearance (Enable optional Christmas mode)"`) with clear subtext explaining it starts OFF by default and can be changed later in Character Library or Settings.
- `profile_to_settings_updates()` omits `seasonal_appearance_enabled` / `active_seasonal_theme` when `seasonal_appearance_enabled` is `False` so existing Phase 03/04 settings-update contracts remain unchanged unless explicitly opted in.

## 4. Onboarding 2.5D Preview Synchronization Fix

In `OnboardingWindow._bind_preview_controller()` (`src/desktop_buddy/onboarding/window.py`), binding previously copied `_animation_controller.current_pixmap()` (initially Mochi) onto `profile.character_id` (`snowman`), overwriting Snowball's card icon with Mochi's thumbnail.

Phase 07 fixes this in `_bind_preview_controller()`:
1. Synchronizes `self._animation_controller` to `self._controller.profile.character_id` when initializing onboarding preview if they differ.
2. Connects all four preview signals (`frame_ready`, `rig_bundle_changed`, `pose_ready`, `seasonal_effect_changed`) to `OnboardingWindow.preview_surface`.
3. Only injects a runtime pixmap thumbnail onto `ChooseBuddyScreen` when the active manifest matches the card AND the option did not already load its own `preview_path`.

## 5. Existing User Preservation

Verified in `test_phase07_compact_onboarding_starter_trio_skip_seasonal_and_existing_user_safe` (`tests/test_phase07_character_library_and_onboarding.py`):
- Existing users with `onboarding_completed=True` bypass onboarding (`ctx.needs_onboarding() is False`), keep their previously selected character (e.g., `giyu` or `default_buddy`), display name, and `seasonal_appearance_enabled=False`.
