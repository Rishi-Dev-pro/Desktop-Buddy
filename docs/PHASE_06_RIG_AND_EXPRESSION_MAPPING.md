# Phase 06 — Rig Hierarchy, Pivots & Expression Mapping

## 1. Coordinate Canvas & Anchor Standard

All 13 expansion character manifests conform strictly to:

- **Schema Version:** `2`
- **Render Mode:** `layered_2_5d`
- **Logical Canvas:** `256 × 256` (`logical_width: 256`, `logical_height: 256`)
- **Ground Anchor:** `[128, 232]` (feet/base aligned along `y ≈ 232..242` with translucent contact shadow at `z = 10`, leaving headroom at top `y ≈ 38..67` inside `[0, 255]`)
- **Source PNG Constraints Verified Across All Files:** Every PNG passes `<= 512 × 512` max dimensions, `>= 8 × 8` min dimensions (except tiny unused stubs disallowed; smallest real parts verified valid RGBA), and transparent corners/edges.

---

## 2. Parent-Child Layer Hierarchy & Z-Order

The Phase 04 `RigRenderer` resolves transforms down the tree anchored at `ground` / `root`:

```text
ground
 └── ground_shadow (z: 10, slot: shadow)
root
 ├── leg_left (z: 40, slot: leg_left)
 ├── leg_right (z: 40, slot: leg_right)
 └── body (z: 50 [72 on snowman], slot: body)
      ├── back_accessories (z: 24, slot: back_accessories, swing_lag supported)
      ├── arm_left (z: 46 or 58, slot: arm_left)
      ├── arm_right (z: 46 or 58, slot: arm_right)
      └── head (z: 66 or 70, slot: head)
           ├── back_hair (z: 28, slot: back_hair)
           ├── cheeks (z: 76, slot: cheeks, variants: blush, soft)
           ├── eyes (z: 80, slot: eyes, variants: 10)
           ├── eyebrows (z: 85, slot: eyebrows, variants: 5)
           ├── mouth (z: 90, slot: mouth, variants: 5)
           ├── hair_front (z: 100, slot: hair_front — where separated)
           ├── head_decoration (z: 105–108, slot: head_decoration — e.g. earmuffs, kanzashi)
           └── [Seasonal Christmas Attachment] (z: 120, parent: head)
```

### Notable Structural Variations
- **`snowman`:** `body` sits at `z: 72` with lower sphere front overlap, `head` sits at `z: 66`, `arm_left`/`arm_right` attach at `[90, 166]` and `[166, 166]` (`z: 45`), and `earmuffs` sits at `z: 105` with `slot: head_decoration`.
- **`shinobu`:** Full 15-part modular split including independent `back_accessories` (`[128, 166]`, butterfly haori), `back_hair` (`[128, 114]`), `hair_front` (`[128, 84]`), and `kanzashi` (`[152, 68]`, `slot: head_decoration`).
- **`mitsuri`:** 12-part rig adding `back_hair` (`z: 28`, `[128, 114]`) for her segmented braided twin-tails behind shoulders/arms.
- **`yuki`:** 12-part rig adding `back_accessories` (`z: 24`, `[108, 178]`) for her snow fox tail.
- **`obanai`:** 14-part modular rig with `back_hair` (`z: 28`, `[128, 108]`), Kaburamaru curled serpent `back_accessories` (`z: 64`, `[104, 140]`), striped kimono sleeves tucked cleanly behind torso (`z: 46`), and `mouth_style="bandaged"`.
- **`tanjiro`, `giyu`, `nezuko`, `minecraft_steve`:** `11–12`-part rigs (`nezuko` upgraded to `12` parts with separated wavy `back_hair` at `z: 28`, `tanjiro`/`giyu` `11` parts behind torso at `z: 46`, `minecraft_steve` `11`-part modular voxel rig with foreground arms at `z: 58` and dual Christmas attachments).
- **`ginger`, `peppermint`, `lumi`, `holly`:** Modular Phase 06.1 rigs (`13–15` parts) featuring dedicated `back_hair` (`ginger`, `peppermint`, `lumi`, `holly`), translucent/feathered wing `back_accessories` (`peppermint`, `lumi`), and cleanly separated `head_decoration` (`lumi` halo, `holly` reindeer ears + antlers).

---

## 3. Exact Character Pivot & Animation Profile Table

| ID | Preset (`animation_profile`) | Body Pivot | Head Pivot | Arm Pivots (L / R) | Leg Pivots (L / R) | Facial Anchor Centers (Cheeks / Eyes / Brows / Mouth Y) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `snowman` | `bouncy_chibi` | `[128, 184]` | `[128, 138]` | `[90, 166]` / `[166, 166]` | — | `112` / `102` / `91` / `120` |
| `minecraft_steve` | `default_gentle` | `[128, 162]` | `[128, 136]` | `[99, 141]` / `[155, 141]` | `[118, 186]` / `[138, 186]` | `114` / `102` / `92` / `124` |
| `shinobu` | `composed_grace` | `[128, 174]` | `[128, 134]` | `[113, 146]` / `[143, 146]` | `[118, 200]` / `[138, 200]` | `114` / `105` / `92` / `122` |
| `mitsuri` | `bouncy_chibi` | `[128, 152.4]` | `[128, 122.4]` | `[108.6, 128.7]` / `[147.4, 128.7]` | `[118.0, 182.4]` / `[138.0, 182.4]` | `108.7` / `100.7` / `90.7` / `113.4` |
| `obanai` | `composed_grace` | `[128, 168]` | `[128, 134]` | `[112, 146]` / `[144, 146]` | `[118, 198]` / `[138, 198]` | `110` / `103` / `93` / `121` |
| `giyu` | `composed_grace` | `[128, 160.2]` | `[128, 128.5]` | `[113.8, 136.4]` / `[142.2, 136.4]` | `[118.0, 192.0]` / `[138.0, 192.0]` | `110.9` / `102.9` / `92.9` / `116.4` |
| `tanjiro` | `default_gentle` | `[128, 157.3]` | `[128, 123.2]` | `[112.9, 131.0]` / `[143.1, 131.0]` | `[118.0, 191.4]` / `[138.0, 191.4]` | `113.0` / `105.0` / `95.0` / `116.1` |
| `nezuko` | `bouncy_chibi` | `[128, 165.4]` | `[128, 123.4]` | `[107.5, 130.5]` / `[148.5, 130.5]` | `[118.0, 207.3]` / `[138.0, 207.3]` | `116.4` / `108.4` / `98.4` / `123.4` |
| `yuki` | `default_gentle` | `[128, 153.7]` | `[128, 123.8]` | `[108.4, 132.8]` / `[147.6, 132.8]` | `[118.0, 183.6]` / `[138.0, 183.6]` | `112.0` / `104.0` / `94.0` / `115.0` |
| `ginger` | `bouncy_chibi` | `[128, 170]` | `[128, 136]` | `[109, 144]` / `[147, 144]` | `[118, 198]` / `[138, 198]` | `114` / `106` / `95` / `121` |
| `peppermint` | `bouncy_chibi` | `[128, 170]` | `[128, 136]` | `[111, 144]` / `[145, 144]` | `[118, 198]` / `[138, 198]` | `115` / `107` / `97` / `122` |
| `lumi` | `composed_grace` | `[128, 170]` | `[128, 136]` | `[112, 146]` / `[144, 146]` | `[118, 198]` / `[138, 198]` | `115` / `107` / `97` / `121` |
| `holly` | `bouncy_chibi` | `[128, 170]` | `[128, 136]` | `[112, 146]` / `[144, 146]` | `[118, 198]` / `[138, 198]` | `118` / `111` / `100` / `125` |

---

## 4. Expression Preset & Variant Coverage (`EXPRESSION_PRESETS`)

Every single character in `assets/expansion/` provides **all 22 facial variant assets**, eliminating missing-slot fallback blankness across every Phase 04 expression preset:

- **Eyes (10 variants):** `blink`, `curious`, `excited`, `frustrated`, `happy`, `neutral`, `sad`, `shy`, `sleepy`, `surprised`
- **Eyebrows (5 variants):** `happy`, `neutral`, `sad`, `stern`, `tilted`
- **Mouth (5 variants):** `neutral`, `open`, `pout`, `smile`, `surprised`
- **Cheeks (2 variants):** `blush`, `soft`

### Resolved `EXPRESSION_PRESETS` Table (14 Runtime Presets)

The Phase 04 `EXPRESSION_PRESETS` table maps each mood/interaction state to ordered fallback lists; because all 13 characters supply every primary key, every preset selects its first-priority expression directly:

| Preset | `eyes` (Resolved) | `eyebrows` (Resolved) | `mouth` (Resolved) | `cheeks` (Resolved) |
| :--- | :--- | :--- | :--- | :--- |
| `calm` | `neutral` | `neutral` | `neutral` | `soft` |
| `neutral` | `neutral` | `neutral` | `neutral` | `soft` |
| `happy` | `happy` | `happy` | `smile` | `blush` |
| `excited` | `excited` | `happy` | `open` | `blush` |
| `sad` | `sad` | `sad` | `pout` | `soft` |
| `frustrated` | `frustrated` | `stern` | `pout` | `soft` |
| `angry` | `frustrated` | `stern` | `pout` | `soft` |
| `curious` | `curious` | `tilted` | `neutral` | `soft` |
| `surprised` | `surprised` | `happy` | `surprised` | `soft` |
| `sleepy` | `sleepy` | `sad` | `neutral` | `soft` |
| `embarrassed` | `shy` | `sad` | `pout` | `blush` |
| `shy` | `shy` | `sad` | `smile` | `blush` |
| `comforting` | `happy` | `happy` | `smile` | `blush` |
| `playful` | `happy` | `tilted` | `smile` | `blush` |

### Character-Specific Expression Painting Styles
`scripts/phase06_core.py::draw_expression_suite` customizes facial geometry per character archetype:
- **`eye_style="anime"`** (Anime + Christmas girls + Yuki): Multi-stop vertical iris gradient with top/bottom/corner specular highlights and curved upper lashes. (`obanai` uses distinct left amber & right teal iris stops via `iris_top_right` / `iris_bottom_right`.)
- **`eye_style="coal"`** (`snowman`): Textured rounded charcoal-button eyes with crisp white catchlights and curved coal smile/frown lines.
- **`eye_style="voxel"`** (`minecraft_steve`): Crisp square pixel-block eyes and voxel mouth shapes.
- **`mouth_style="bamboo"`** (`nezuko`): Preserves Nezuko's iconic green bamboo muzzle and pink/red tie wrap cleanly over the inpainted face across facial emotions.
- **`mouth_style="bandaged"`** (`obanai`): Keeps Obanai's lower-face surgical bandages intact with subtle expressive cloth/eye-wrinkle shading for emotion changes.

---

## 5. Seasonal Appearance (`christmas`) Attachment Mapping

Every character includes a dedicated transparent asset under `assets/expansion/<id>/seasonal/christmas/*.png`, attached at runtime only when seasonal mode is toggled ON (`z: 120`, `parent: head`):

| Character | Attachment ID | Label (`display_label`) | Particle Preset | Pivot | Slot Behavior |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `snowman` | `santa_hat` | Red Santa Hat And Scarf | `gentle_snow` | `[128, 74]` | `replaces_slots: ["head_decoration"]` (hides earmuffs when active) |
| `minecraft_steve` | `santa_hat`, `holly_badge` | Voxel Santa Hat & Chest Holly Badge | `gentle_snow` | `[128, 76]`, `[129, 145]` | Additive (`head` & `body`) |
| `shinobu` | `santa_hat` | Angled Butterfly Santa Hat | `floating_snowflakes` | `[121, 66]` | Additive (`kanzashi` remains visible beside hat) |
| `mitsuri` | `festive_bow` | Sakura Festive Hair Bows | `festive_sparkle` | `[100.0, 72.0]` | Additive |
| `obanai` | `winter_cap` | Crimson Knit Winter Cap | `festive_glimmer` | `[126, 70]` | Additive |
| `giyu` | `winter_pin` | Frost Blue Winter Pin | `floating_snowflakes` | `[152.0, 74.0]` | Additive |
| `tanjiro` | `holly_clasp` | Warm Festive Scarf Band | `gentle_snow` | `[108.0, 72.0]` | Additive |
| `nezuko` | `festive_ribbon` | Festive Kimono Ribbon | `festive_sparkle` | `[152.0, 68.0]` | Additive |
| `yuki` | `mini_winter_cap` | Snow Fox Earmuff Cap | `gentle_snow` | `[128.0, 72.0]` | Additive |
| `ginger` | `icing_beanie` | Gingerbread Icing Beanie | `festive_sparkle` | `[128, 72]` | Additive |
| `peppermint` | `candy_fascinator` | Candy Cane Fascinator | `festive_sparkle` | `[152, 72]` | Additive |
| `lumi` | `starlight_wreath` | Halostar Snow Veil | `festive_glimmer` | `[128, 62]` | Additive |
| `holly` | `holly_bells` | Reindeer Holly Antler Bells | `gentle_snow` | `[150, 62]` | Additive |
