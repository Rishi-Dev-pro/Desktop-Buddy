# Phase 06 — Character Asset Catalog

## 1. Overview

Phase 06 delivers all **13** expansion character packs under `assets/expansion/<character_id>/`, authored in **Schema v2** (`logical_width: 256`, `logical_height: 256`, `anchor_ground: [128, 232]`, `render_mode: layered_2_5d`).

All packs pass automated structural, alpha-transparency, bounding-box, expression-preset, multi-frame motion strip, and seasonal overlay verification (`scripts/verify_phase06_assets.py` and `scripts/verify_phase06_1_motion.py`). Following **Phase 06.1 (Artwork Completion & Visual Polish)**, all `13 / 13` expansion characters are now **Production-ready** (`art_style: hybrid_2_5d_chibi`) with zero remaining placeholders and repaired limb/hair joint separations on `mitsuri`, `nezuko`, and `yuki`.

- **Total expansion packs:** `13` (`6` Anime/Demon Slayer, `2` Original, `5` Christmas/winter)
- **Total on-disk size (`assets/expansion/`):** `1.5 MB` (`1.41 MB` across `425` validated RGBA PNG assets + manifests: `30 + 32 + 35 + 32 + 34 + 31 + 31 + 32 + 32 + 33 + 34 + 35 + 34 = 425` PNG files, including each character's `preview.png`)
- **Built-in & prototype preservation:** `assets/characters/` (5 built-in companions) and `assets/prototypes/` remain untouched.

---

## 2. Classification Criteria

| Status | Definition |
| :--- | :--- |
| **Production-ready** | AI-assisted concept or modular multi-part sprite artwork with clean layer segmentation, zero obvious joint-rotation tearing across tested poses, full 10-eye / 5-brow / 5-mouth / 2-cheek expression suite, and aligned Christmas overlay. |
| **Partially complete** | AI-assisted illustration with working multi-part segmentation and clean idle/happy poses, but exhibiting minor boundary cuts or shared-edge motion under extreme rotation (`surprised` / `waving` / `sad`) due to overlapping hair or tail regions in the flattened concept sheet. |
| **Placeholder** | Clean, rig-ready vector/raster provisional pack (`art_style: hybrid_2_5d_chibi_placeholder`) built to full Phase 06 proportions, part counts, 10/5/5/2 facial variants, and seasonal overlay contracts while awaiting external/quota-free final illustration pass. |

---

## 3. Complete 13-Character Inventory

| Character ID | Display Name | Category | Classification | Style (`art_style`) | Rig Parts | PNGs | Disk Size | Idle BBox | Seasonal Overlay |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `snowman` | Snowball | `original` | **Production-ready** | `hybrid_2_5d_chibi` | 10 | 30 | 111.9 KB | `[54, 67, 201, 243]` | `santa_hat` (`replaces_slots: ["head_decoration"]`) |
| `shinobu` | Shinobu | `anime` | **Production-ready** | `hybrid_2_5d_chibi` | 15 | 35 | 138.2 KB | `[78, 38, 177, 242]` | `santa_hat` (butterfly-themed angled cap) |
| `tanjiro` | Tanjiro | `anime` | **Production-ready** | `hybrid_2_5d_chibi` | 11 | 31 | 107.7 KB | `[66, 49, 189, 242]` | `holly_clasp` (scarf/hair holly pin) |
| `giyu` | Giyu | `anime` | **Production-ready** | `hybrid_2_5d_chibi` | 11 | 31 | 109.4 KB | `[72, 52, 183, 242]` | `winter_pin` (frost-blue snowflake pin) |
| `mitsuri` | Mitsuri | `anime` | **Production-ready** (Phase 06.1 repaired) | `hybrid_2_5d_chibi` | 12 | 32 | 122.1 KB | `[71, 47, 185, 242]` | `festive_bow` (sakura festive bow) |
| `nezuko` | Nezuko | `anime` | **Production-ready** (Phase 06.1 repaired) | `hybrid_2_5d_chibi` | 12 | 32 | 115.1 KB | `[71, 51, 184, 242]` | `festive_ribbon` (kimono bow overlay) |
| `yuki` | Yuki | `christmas` | **Production-ready** (Phase 06.1 repaired) | `hybrid_2_5d_chibi` | 12 | 32 | 109.7 KB | `[68, 47, 166, 242]` | `mini_winter_cap` (snow fox cap) |
| `minecraft_steve` | Steve | `original` | **Production-ready** (Phase 06.1 modular) | `hybrid_2_5d_chibi` | 11 | 32 | 93.6 KB | `[75, 72, 179, 241]` | `santa_hat` + `holly_badge` |
| `obanai` | Obanai | `anime` | **Production-ready** (Phase 06.1 modular) | `hybrid_2_5d_chibi` | 14 | 34 | 113.1 KB | `[84, 64, 171, 242]` | `winter_cap` (crimson knit Santa cap) |
| `ginger` | Ginger | `christmas` | **Production-ready** (Phase 06.1 modular) | `hybrid_2_5d_chibi` | 13 | 33 | 131.8 KB | `[81, 57, 174, 242]` | `icing_beanie` (peppermint icing beanie) |
| `peppermint` | Peppermint | `christmas` | **Production-ready** (Phase 06.1 modular) | `hybrid_2_5d_chibi` | 14 | 34 | 139.5 KB | `[72, 60, 183, 242]` | `candy_fascinator` (candy-cane fascinator) |
| `lumi` | Lumi | `christmas` | **Production-ready** (Phase 06.1 modular) | `hybrid_2_5d_chibi` | 15 | 35 | 129.4 KB | `[74, 37, 181, 242]` | `starlight_wreath` (starlight halo wreath) |
| `holly` | Holly | `christmas` | **Production-ready** (Phase 06.1 modular) | `hybrid_2_5d_chibi` | 14 | 34 | 113.5 KB | `[76, 33, 179, 242]` | `holly_bells` (reindeer holly antler bells) |

> **Total PNG Count Verified:** `30 + 35 + 31 + 31 + 32 + 32 + 32 + 32 + 34 + 33 + 34 + 35 + 34 = 425` PNG files under `assets/expansion/`, including each character's `preview.png` beside its `parts/` and `seasonal/christmas/` PNGs.

---

## 4. Character Design & Visual Trait Notes

### 4.1 Anime / Demon Slayer Companions (`6`)
- **`shinobu`** (`Shinobu`, `calm_companion`, `composed_grace`): Lavender-tipped dark hair, gradient indigo-mint butterfly-wing haori (`back_accessories`), white butterfly hair ornament (`kanzashi`), pastel violet anime irises, soft warm smile / composed facial states.
- **`tanjiro`** (`Tanjiro`, `best_friend`, `default_gentle`): Burgundy-tipped spiky dark hair, forehead scar motif preserved in `head` art, checkered green-and-black haori, hanafuda-inspired accent colors, warm burgundy eyes.
- **`giyu`** (`Giyu`, `calm_companion`, `composed_grace`): Deep cobalt calm eyes, mismatched geometric/burgundy split haori (`body`/`arms`), neat side-swept blue-black hair, understated dark expression styling.
- **`mitsuri`** (`Mitsuri`, `affectionate`, `bouncy_chibi`): Sakuramochi pink-to-lime twin braids (`back_hair`), white haori over dark uniform, warm moss-green eyes, bright blush.
- **`nezuko`** (`Nezuko`, `affectionate`, `bouncy_chibi`): Long black hair with flame-orange tips, pink/asanoha kimono + checkered obi, signature green bamboo muzzle rendered via custom `mouth_style="bamboo"` expression overlays across facial states.
- **`obanai`** (`Obanai`, `tsundere`, `composed_grace`): Cel-shaded modular pack featuring striped black-and-white haori sleeves, amber + teal heterochromatic eyes (`iris_top`/`iris_top_right` split), wrapped lower-face surgical bandages (`mouth_style="bandaged"`), dark belted uniform, and a curled white ruby-eyed pet snake (`back_snake.png` in `back_accessories`).

### 4.2 Original Companions (`2`)
- **`snowman`** (`Snowball`, `best_friend`, `bouncy_chibi`): Two-sphere snow body (`body` z=72 above rounded `head` neck seam at z=66), stick-twig arms, striped red/green knit scarf, carrot nose + coal eyes (`eye_style="coal"`), cozy winter earmuffs (`head_decoration`, automatically hidden by `replaces_slots: ["head_decoration"]` when Christmas `santa_hat` is active).
- **`minecraft_steve`** (`Steve`, `best_friend`, `default_gentle`): Cel-shaded modular voxel-cube chibi pack featuring a textured square voxel head, cyan tunic torso, indigo trousers, articulated voxel arms, brown goatee accent, rectangular `eye_style="voxel"` eye expressions, and dual seasonal overlays (`voxel_santa_hat.png` + `holly_badge.png`).

### 4.3 Christmas & Winter Companions (`5`)
- **`yuki`** (`Yuki`, `calm_companion`, `default_gentle`): Ice-blue kimono coat, snow-fox ears and fluffy white fox tail (`back_accessories` z=24), pale frosted eyes; Phase 06.1 seamlessly reconstructed her behind-arm tail contour and separated wrist sleeve edges.
- **`ginger`** (`Ginger`, `playful_teaser`, `bouncy_chibi`): Living gingerbread cookie companion with warm toasted cookie skin, piped white royal icing braids & twin-bun cookies (`back_hair`), gumdrop-button apron dress, puffer sleeves, and peppermint-swirl icing beanie.
- **`peppermint`** (`Peppermint`, `chaotic_gremlin`, `bouncy_chibi`): Swirl-striped strawberry/cream candy dress, swirled peppermint twintails (`back_hair`), separate translucent mint fairy wings (`back_accessories`), and candy-cane holly fascinator.
- **`lumi`** (`Lumi`, `calm_companion`, `composed_grace`): Frost-white & sky-silver winter angel with soft rounded silver bangs (`hair_front`), glowing golden halo (`head_decoration`), feathered white angel wings (`back_accessories`), fur-trimmed capelet dress, and frosted starlight halo wreath.
- **`holly`** (`Holly`, `affectionate`, `bouncy_chibi`): Cocoa-haired reindeer companion with cleanly separated caramel ears & wooden antlers (`head_decoration`), crimson fur-trimmed tunic, fleece boots, warm amber eyes, and bright holly-and-bell clip.

---

## 5. Known Visual Limitations & Phase 06.1 Remediations

- **All Phase 06 visual issues resolved (`0` Placeholder / `0` Partially complete remaining):**
  1. Sequential single-request modular 2×3 sprite generation replaced all 6 provisional packs (`minecraft_steve`, `obanai`, `ginger`, `peppermint`, `lumi`, `holly`) with full illustrated `hybrid_2_5d_chibi` artwork.
  2. `mitsuri`, `nezuko`, and `yuki` received surgical layer-level boundary reconstruction (`scripts/phase06_repairs.py`), eliminating extreme-pose seams across `surprised`, `waving`, and `sad` motion strips without hiding or locking limbs.
  3. Because `obanai` intentionally keeps his lower-face surgical bandages covered (`mouth_style="bandaged"`), `calm` and `neutral` share close mouth silhouettes (`8 / 9` distinct sampled expression renders vs `9 / 9` on unmasked characters; well above the `>= 5` distinct render requirement).

---

## 6. Provenance, Authorship & Licensing Notes

- **Author metadata in manifests:**
  - `author: "Desktop Buddy (Phase 06 Production Art)"` for the 7 original Phase 06 AI-concept-derived packs (`snowman`, `shinobu`, `tanjiro`, `giyu`, `mitsuri`, `nezuko`, `yuki`).
  - `author: "Desktop Buddy (Phase 06.1 Production Art)"` for the 6 Phase 06.1 modular sprite-sheet packs (`minecraft_steve`, `obanai`, `ginger`, `peppermint`, `lumi`, `holly`).
- **Source material handling:**
  - Intermediate generated JPG concept/modular sheets reside strictly outside the runtime package (in the Antigravity conversation artifact directory), while `assets/expansion/<id>/` contains only self-contained, transparent RGBA PNG layers extracted, defringed, supersampled, and packed locally.
  - Original/Christmas characters (`snowman`, `yuki`, `ginger`, `peppermint`, `lumi`, `holly`) and stylistic chibi tributes (`shinobu`, `mitsuri`, `obanai`, `giyu`, `tanjiro`, `nezuko`, `minecraft_steve`) are local, offline assets created exclusively for Desktop Buddy's non-commercial personal companion experience; no third-party copyrighted game rips, web-scraped sprites, or online asset URLs are included.
- **Registry isolation:** Phase 06 character packs remain opt-in (`CharacterRegistry(..., include_expansion=True)` or `load_expansion_character(...)`), ensuring zero impact on built-in character discovery or tests until future Library/UI integration phases.
