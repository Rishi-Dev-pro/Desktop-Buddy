# Phase 05 — Seasonal Asset Configuration (13 Expansion Characters)

## 1. Schema & Separation From Permanent Assets

Character seasonal metadata is registered both cleanly in Python defaults (`src/desktop_buddy/seasonal/catalog.py`) and via additive Schema v2 manifest declarations (`character.json -> seasonal_appearance`):

- Permanent character layers reside under `parts/` and legacy frame folders.
- Seasonal accessory layers reside under `seasonal/<theme>/` (e.g. `seasonal/christmas/santa_hat.png`).
- `RigAccessorySlot` / `AccessoryAttachmentSpec.replaces_slots` allows clean non-destructive slot replacement (for example, `snowman` hides `head_decoration` / blue earmuffs whenever its Christmas Santa hat is attached and restores them immediately when Christmas mode turns OFF).
- Missing or corrupt accessory files in custom/incomplete packs log a clear warning (`SeasonalThemeManager.resolve_for_character`) and render the companion's permanent look cleanly without fallback-borrowing another character's assets.

## 2. All 13 Expansion Character Christmas Profiles

All 13 expansion companions defined in `EXPANSION_CHARACTER_DEFINITIONS` have distinct head-accessory styles, attachment coordinates (`pivot`, `offset`, `rotation`, `scale`, `swing_lag`), palette accents, animation bias, and effect presets in `_CHR_PROFILES`:

| Character ID | Attachment (`slot_kind="head"`) | Placement (`offset`, `rot`, `scale`, `lag`) | Accent Palette | Effect Preset (`intensity`) | Asset Status |
|---|---|---|---|---|---|
| `snowman` | `santa_hat` (`replaces_slots=("head_decoration",)`) | `(2.0, -4.0)`, `-6.0°`, `(1.0, 1.0)`, lag `0.35` | `#EF4444` / `#F8FAFC` | `gentle_snow` (`1.05`) | Prototype Ready (`assets/prototypes/snowman/`) |
| `minecraft_steve` | `santa_hat` (voxel profile) | `(0.0, -10.0)`, `0.0°`, `(1.04, 0.92)`, lag `0.10` | `#DC2626` / `#38BDF8` | `gentle_snow` (`0.95`) | Phase 06 Production Queue |
| `shinobu` | `santa_hat` (angled beside butterfly kanzashi) | `(-6.0, 5.0)`, `-10.0°`, `(0.94, 0.94)`, lag `0.22` | `#8B5CF6` / `#E2E8F0` | `floating_snowflakes` (`0.80`) | Prototype Ready (`assets/prototypes/shinobu/`) |
| `mitsuri` | `festive_bow` | `(8.0, -8.0)`, `12.0°`, `(0.92, 0.92)`, lag `0.30` | `#F472B6` / `#EF4444` | `festive_sparkle` (`1.10`) | Phase 06 Production Queue |
| `obanai` | `winter_cap` | `(-2.0, -7.0)`, `-4.0°`, `(0.90, 0.90)`, lag `0.14` | `#991B1B` / `#CBD5E1` | `festive_glimmer` (`0.65`) | Phase 06 Production Queue |
| `giyu` | `winter_pin` | `(4.0, -6.0)`, `4.0°`, `(0.88, 0.88)`, lag `0.12` | `#3B82F6` / `#F1F5F9` | `floating_snowflakes` (`0.70`) | Phase 06 Production Queue |
| `tanjiro` | `holly_clasp` | `(-10.0, 2.0)`, `-5.0°`, `(0.88, 0.88)`, lag `0.20` | `#16A34A` / `#DC2626` | `gentle_snow` (`0.95`) | Phase 06 Production Queue |
| `nezuko` | `festive_ribbon` | `(12.0, -10.0)`, `14.0°`, `(0.92, 0.92)`, lag `0.28` | `#FB7185` / `#16A34A` | `festive_sparkle` (`1.00`) | Phase 06 Production Queue |
| `yuki` | `mini_winter_cap` | `(0.0, -4.0)`, `-8.0°`, `(0.86, 0.86)`, lag `0.32` | `#BAE6FD` / `#F8FAFC` | `gentle_snow` (`1.00`) | Phase 06 Production Queue |
| `ginger` | `icing_beanie` | `(2.0, -9.0)`, `7.0°`, `(0.96, 0.96)`, lag `0.36` | `#D97706` / `#DC2626` | `festive_sparkle` (`1.12`) | Phase 06 Production Queue |
| `peppermint` | `candy_fascinator` | `(10.0, -8.0)`, `15.0°`, `(0.94, 0.94)`, lag `0.34` | `#F43F5E` / `#A7F3D0` | `festive_sparkle` (`1.08`) | Phase 06 Production Queue |
| `lumi` | `starlight_wreath` | `(0.0, -14.0)`, `0.0°`, `(1.02, 1.02)`, lag `0.18` | `#E0F2FE` / `#FDE68A` | `festive_glimmer` (`0.85`) | Phase 06 Production Queue |
| `holly` | `holly_bells` | `(0.0, -6.0)`, `5.0°`, `(0.98, 0.98)`, lag `0.38` | `#B91C1C` / `#15803D` | `gentle_snow` (`1.08`) | Phase 06 Production Queue |

## 3. Custom Pack Security & Backup Compatibility

- `CharacterManifest.iter_extra_image_paths()` centralizes extraction of all Schema v2 `rig.parts`, `rig.variants`, and `rig.seasonal_themes` relative paths.
- `characters/importer.py` and `config/backup.py` both validate all relative seasonal image paths inside custom ZIP packs and backup archives, blocking traversal attempts, unreferenced extra files, reserved filenames, and missing declared layers cleanly.
- Shipping `assets/characters/` packs (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`) continue running on the legacy flat renderer and safely render environmental snowfall over their sprite when Christmas + Snowfall are enabled.
