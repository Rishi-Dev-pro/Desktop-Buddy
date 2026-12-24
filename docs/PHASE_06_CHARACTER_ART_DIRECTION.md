# Phase 06 — Character Art Direction Bible
## Demon Slayer × Christmas Collection — Desktop Buddy

This document defines the unified visual standards, anatomical proportions, color rules, layer-separation rules, facial expression architecture, and naming conventions for all 13 expansion characters under `assets/expansion/`.

---

## 1. Overall Visual Style

**Target Aesthetic:** **Premium 2.5D Chibi Anime Character Illustration**

All 13 companions must read visually as one cohesive desktop-companion collection:
- Crisp, clean, hand-illustrated cel-shaded finish with soft layered gradients and warm rim highlights.
- Tinted dark ink outlines (dark indigo-plum `#2E2344`, slate `#334155`, or warm umber `#45271E` depending on hue temperature — never harsh pure `#000000` black).
- Expressive, large anime chibi eyes with radial iris gradients and crisp dual catchlights (and expressive luminous coal/voxel eyes matched in polish for non-human companions).
- Distinct silhouettes readable even at `128×128` widget scale as well as `256×256` portrait preview scale.
- No baked drop shadows, no background slabs, no checkerboard patterns, no borders, and no text/watermarks inside sprite PNGs (`ground_shadow` is always a dedicated transparent layer at `z=10`).

---

## 2. Shared Proportions & Anatomical Exceptions

- **Logical Rig Canvas:** `256 × 256` (`logical_width: 256`, `logical_height: 256`)
- **Ground Anchor:** `[128, 232]` (`anchor_ground`), leaving ~24 px ground clearance at the bottom and ~42 px headroom above the crown (`y ≈ 42..64`) for tall ornaments, fox/reindeer ears, halos, and Christmas hats without clipping.
- **Standard Humanoid Chibi Proportions (11 humanoid/anthro chibi companions):**
  - Head occupies **42–48%** of total standing height (`~74–88 px` logical span vertically including crown/hair volume; standing height `~168–188 px` from crown to soles at `y = 232`).
  - Compact chibi torso (`~46–54 px` height) tapering subtly into clean outfit waistlines.
  - Symmetrical A-pose arms angled `30°–42°` outward with crisp silhouette clearance for clean waving/clapping/typing rotation.
  - Stable grounded legs/footwear meeting at `y ≈ 230–232` directly atop the translucent elliptical ground shadow.
- **Deliberate Anatomical Exceptions:**
  1. **`snowman` (Snowball):** Classic two-tier snow-globe chibi proportions (large expressive head orb ~46% height + plump belly orb + chunky scarf collar + floating wooden twig arms angled clearly away from body).
  2. **`minecraft_steve` (Steve):** Faithful blocky voxel-cube chibi proportions (square cube head with crisp stepped shading, cuboid torso, articulated blocky arms & boots preserving voxel silhouette while keeping soft painterly cel highlights and matching dark slate outlines).

---

## 3. Outline, Lighting & Shading Standards

- **Lighting Direction:** Top-left-front soft studio key light (`~35°` above left), creating soft specular crests on hair crowns, eyes, buttons, bells, and hat trim, plus gentle cool/warm ambient bounce shadow along lower right contours.
- **Outline Weight:** Consistent `2.2–3.0 px` logical outline density at `256×256` (`~4.5–6.0 px` at `512×512` authoring resolution before clean Lanczos/Supersampled downsampling). Interior fabric folds, hair strands, and inner cuffs use `0.55–0.75×` thinner tinted interior lines so silhouettes always dominate inner noise.
- **Shading Layers per Surface:**
  1. Rich mid-tone base fill (never overly neon or muddy).
  2. Soft cool-shifted or warm-shifted cel shadow band (`12–18%` darker, hue-shifted smoothly toward indigo/plum for cool colors or warm terracotta/russet for warm skin & browns).
  3. Subtle rim highlight / hair sheen arc at crown & shoulder crests.

---

## 4. Layer Separation & Joint Reconstruction Rules

Flattened single-image exports are strictly forbidden. Every character uses the Phase 04 `layered_2_5d` rig (`RigRenderer`) with independent articulated layers:

| Layer Role / Part ID | Parent | Default `z` | Slot | Separation & Overlap Reconstruction Rule |
|---|---|---|---|---|
| `ground_shadow` | `ground` | `10` | `shadow` | Smooth radial translucent alpha ellipse centered at `[128, 232]`; stays anchored on jumps. |
| `back_accessories` | `body` | `20–24` | `back_accessories` | Scarf tails, haori cape tails, fox tail, butterfly/angel wings — drawn behind torso with `swing_lag`. |
| `back_hair` | `head` | `28–30` | `back_hair` | Lower/rear locks extending cleanly past neck (`y ≈ 88..155`) behind torso collar so head tilt leaves zero neck gap. |
| `leg_left` / `leg_right` | `root` | `38–40` | `leg_left` / `leg_right` | Complete rounded upper thigh/hip caps tucked under hem/skirt/tunic so walk bounce never reveals empty gaps. |
| `body` | `root` | `50` | `body` | Complete torso + outfit with reconstructed clean shoulder sockets and neck collar (zero arm/hair ghosting baked onto chest). |
| `arm_left` / `arm_right` | `body` | `60` | `arm_left` / `arm_right` | Full shoulder-cap overlap radius (`≥ 8 px` rounded shoulder extension under sleeve/shoulder seam) so `±38°` waving/excited rotation never shows seams. |
| `head` | `body` | `70` | `head` | Cleanly illustrated blank skin/surface faceplate + ears + jaw shading (plus fixed non-emotive nose/muzzle/scar base where anatomical, **zero** baked eyes/brows/mouth!). |
| `cheeks` | `head` | `76` | `cheeks` | Transparent soft rosy airbrush tint (`soft`, `blush`) registered cleanly below eye centers. |
| `eyes` | `head` | `80` | `eyes` | Character-matched palette variants (`neutral`, `curious`, `shy`, `frustrated`, `surprised`, `blink`, `sleepy`, `sad`, `happy`, `excited`). |
| `eyebrows` | `head` | `85` | `eyebrows` | Clean expressive brow arcs matched to hair/ink tint (`neutral`, `happy`, `sad`, `tilted`, `stern`). |
| `mouth` | `head` | `90` | `mouth` | Clean emotive mouth variants (`neutral`, `smile`, `open`, `pout`, `surprised`, plus special handling for Obanai bandaged lower face / Nezuko muzzle!). |
| `hair_front` | `head` | `100` | `hair_front` | Front bangs & side locks framing eyes clearly without covering eye pupils/irises during neutral/happy/surprised poses. |
| `<head_decoration>` | `head` | `108` | `head_decoration` | Earmuffs, butterfly kanzashi, hair ribbons, antlers, halo — kept in `head_decoration` slot so seasonal accessories can optionally `replaces_slots` without mutating permanent art. |
| `seasonal/christmas/*` | `head`/`body` | `118–125` | `seasonal` | Pure overlay transparent PNGs stored under `seasonal/christmas/` (never replacing permanent part files). |

---

## 5. Facial Expression Coverage (`EXPRESSION_PRESETS` Compatibility)

Every character's face rig must resolve all required emotional states cleanly through `EXPRESSION_PRESETS` in `src/desktop_buddy/animation/rig_animations.py`:
- **States:** `neutral`, `calm`, `happy`, `excited`, `sad`, `surprised`, `frustrated`/`angry`, `curious`, `sleepy`, `shy`/`embarrassed`, `comforting`, `playful`, plus transient `blink`.
- **Mouth & Lower-Face Anatomical Rules:**
  - **Obanai (`obanai`):** Lower-face bandages belong cleanly on `head`/`mouth` base so bandages remain recognizable, while expressive eyes, eyebrows, brow creases, and subtle muffled bandaged-mouth/cheek reactions convey emotion cleanly.
  - **Nezuko (`nezuko`):** Includes her iconic green bamboo ornament / signature ribbon styling while keeping her eyes, eyebrows, cheeks, and adorable readable expression variants (`happy`, `sad`, `surprised`, `curious`, `sleepy`, `shy`) crystal clear.

---

## 6. Canvas, Transparency & File Standards

- **Runtime PNG Constraints:** `100%` valid 8-bit RGBA `.png` (`ColorType=6` / `Format_ARGB32_Premultiplied`), dimensions within `8..512 px` (`256×256` default logical alignment for seamless `RigRenderer` canvas mapping; master illustration renders generated at `512×512`–`1024×1024` and anti-alias downsampled).
- **Alpha Purity:** Exterior background corners must verify `(R, G, B, A) == (0, 0, 0, 0)` with zero white fringe (`defringe`/smooth border alpha matte) and zero opaque white boxes.
- **Asset Directory & Naming Conventions:**
  ```text
  assets/expansion/<character_id>/
    character.json
    preview.png
    parts/
      shadow.png
      body.png
      head.png
      arm_left.png
      arm_right.png
      leg_left.png        (where applicable)
      leg_right.png       (where applicable)
      hair_front.png      (where applicable)
      back_hair.png       (where applicable)
      back_accessories.png (optional scarf tail / cloak / wings / tail)
      head_decoration.png (optional earmuffs / kanzashi / antlers / halo / ribbons)
      eyes_<variant>.png
      brows_<variant>.png
      mouth_<variant>.png
      cheeks_<variant>.png
    seasonal/
      christmas/
        <accessory_id>.png
  ```

---

## 7. Complete 13-Character Silhouette & Palette Reference

| # | Character ID | Name | Anatomy / Form | Core Palette (Primary / Secondary / Accent) | Signature Silhouette & Distinguishing Traits | Christmas Accessory |
|---|---|---|---|---|---|---|
| 1 | `snowman` | Snowball | 2-orb snowman + twig arms | `#F8FAFC` Snow White / `#EF4444` Crimson / `#38BDF8` Ice Blue | Plump two-sphere snow silhouette, carrot nose, blue earmuffs, red-cream knit scarf | Plush red-cream Santa hat (`replaces_slots: head_decoration`) + festive scarf bell/holly accent |
| 2 | `minecraft_steve` | Steve | Blocky voxel chibi | `#0EA5E9` Cyan Tunic / `#4F46E5` Indigo Trousers / `#92400E` Umber | Crisp square voxel chibi head, stepped blocky tunic & boots, goatee pixel accent | Voxel Santa cap (`voxel_santa_hat.png`) + chest holly badge (`holly_badge.png`) |
| 3 | `shinobu` | Shinobu | Chibi butterfly swordswoman | `#1E1B3A` Night Indigo / `#8B5CF6` Violet / `#D1FAE5` Pale Mint | Wavy chin-length indigo-purple hair, butterfly wing haori gradient, butterfly kanzashi | Angled mini Christmas hat/ribbon beside kanzashi (kanzashi stays visible!) |
| 4 | `mitsuri` | Mitsuri | Energetic braided chibi | `#F9A8D4` Sakura Pink / `#4ADE80` Lime Mint / `#1E293B` Uniform | Twin-crown three thick braids shifting pink→lime, heart motifs, white haori | Twin sakura-crimson velvet holiday ribbons & pearl bells framing braids |
| 5 | `obanai` | Obanai | Quiet serpent chibi | `#18181B` Jet Black / `#F8FAFC` Bandages & Stripes / `#FACC15` & `#22D3EE` | Uneven black locks, crisp white-striped haori, lower-face bandage, heterochromatic gold/turquoise eyes, curled ruby-eyed white snake friend on left shoulder | Dark crimson knit Santa winter cap with cream cuff (`winter_cap.png`) |
| 6 | `giyu` | Giyu | Calm water-cloak chibi | `#0F172A` Midnight / `#991B1B` Crimson / `#F59E0B` & `#16A34A` Geom | Spiky tied-back dark hair, unmistakable half-crimson / half-geometric green-gold split haori, calm azure-blue eyes | Clean ice-blue snowflake silver clasp + frost cape pin |
| 7 | `tanjiro` | Tanjiro | Warm checkered chibi | `#450A0A` Burgundy / `#10B981` & `#0F172A` Check / `#F97316` Warm Ember | Tousled dark burgundy hair, forehead flame-scar, black-green checkered haori, hanafuda-inspired rectangle earrings, warm burgundy eyes | Sprig of glossy green holly + crimson berries beside forehead hair + winter scarf accent |
| 8 | `nezuko` | Nezuko | Sweet kimono chibi | `#1F172A` Ink Hair / `#FB7185` Sakura Kimono / `#22C55E` Bamboo | Long flowing wavy ink-black hair with orange-flame tips, pink asanoha-patterned kimono, red sash, pale pink bow, signature green bamboo muzzle | Holly-trimmed crimson festive hair bow & cozy pom trim |
| 9 | `yuki` | Yuki | Snow fox girl | `#F1F5F9` Snow Silver / `#7DD3FC` Pale Ice Blue / `#312E81` Indigo Bow | Fluffy white fox ears with soft pink interiors, wavy silver-blue hair, huge plush snow-fox tail, fur-trimmed winter kimono-dress | Cozy fur-trimmed mini winter Santa cap nestled cleanly between fox ears |
| 10 | `ginger` | Ginger | Living gingerbread girl | `#B45309` Spiced Caramel / `#FFFBEB` Royal Icing / `#EF4444` & `#22C55E` | Warm toasted gingerbread-cookie skin & hair-buns piped with wavy white royal icing trim, gumdrop dress buttons, icing collar & cuffs | Frosted peppermint-swirl gingerbread icing beanie with gumdrop pom |
| 11 | `peppermint` | Peppermint | Candy fairy | `#F43F5E` Cherry Candy / `#FFFFFF` Swirl / `#6EE7B7` Mint Wings | Candy-cane swirled ribbon twintails, translucent peppermint-tinted fairy wings, striped candy tunic & striped stockings, ruby-pink eyes | Tilted candy-cane swirl holly fascinator clip |
| 12 | `lumi` | Lumi | Gentle winter angel | `#F8FAFC` Pearl White / `#BAE6FD` Sky Silver / `#FDE68A` Soft Gold | Flowing pearl-blonde/white hair, delicate translucent feathered angel wings, subtle golden starlight halo, layered ivory winter coat | Floating frosted gold-star & mistletoe winter wreath below halo |
| 13 | `holly` | Holly | Reindeer girl | `#92400E` Cocoa / `#FEF3C7` Cream Trim / `#15803D` Holly & `#DC2626` | Cute caramel reindeer ears + articulated antlers with gold jingle bells, fluffy cream sweater-dress, crimson-gold scarf, amber eyes | Glossy holly leaves, red berries & ribbon bow clipped cleanly onto antlers |
