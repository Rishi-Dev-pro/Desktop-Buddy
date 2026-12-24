# NEW CHIBI ART DIRECTION — ANIME SD STYLE GUIDE (STAGE 1)

**Project:** Desktop Buddy (`D-buddy`)  
**Scope:** Expansion Character Visual Redesign Standard (non-destructive foundation)  
**Target Renderer:** `src/desktop_buddy/animation/rig_renderer.py` (`RigRenderer`)  

---

## 1. Visual North Star & Cohesive Universe

Every companion in the expansion collection shares a single **Nendoroid / Anime Super-Deformed (SD) Chibi** illustration language so anime companions (`shinobu`, `nezuko`, `mitsuri`, `tanjiro`, `giyu`, `obanai`), blocky/stylized (`minecraft_steve`), and Christmas/original mascots (`snowman`, `yuki`, `ginger`, `peppermint`, `lumi`, `holly`) look like collectibles from the same studio line.

| Visual Rule | Specification |
| --- | --- |
| **Target Head-to-Body Ratio** | `1:1.65` to `1:1.80` (large chibi head, compact limbs and torso) |
| **Reference Logical Canvas** | `512 × 512` transparent RGBA (`Format_ARGB32_Premultiplied` / clean RGBA PNG) |
| **Outer Contour Lineart** | Warm dark plum-brown (`#3B2836`), crisp `2.5–3.5 px` at `512 px` scale (never pure black `#000000` jagged lines) |
| **Interior Lineart** | Softer tinted brown/plum (`#5C4355` or hue-matched shadow tint) for hair strands, kimono weaves, and folds |
| **Shading Style** | Clean 2-tone anime cel shading with soft airbrushed cheek/hair gradients; no muddy dark gray noise |
| **Silhouette & Pose** | Relaxed standing chibi rest pose: gently tucked arms (`~12°–18°` preferred in final sliced rigs), flat zori/boot stance, clean outer silhouette readable at `160 px` widget height |

---

## 2. Facial Architecture & Expression Standards

- **Face Placement:** Soft rounded anime chin; large jewel eyes anchored in the lower third of the head so forehead bangs clear the upper lash line cleanly.
- **Iris Polish:** Two-tone character iris gradient + pupil + upper crescent shadow + crisp twin catchlights (one main top highlight, one smaller lower-opposite sparkle) consistent across characters.
- **Blush & Emotion:** Warm coral-peach radial cheek blush plus delicate anime hatch strokes (`////`) for `happy` and `shy`; outer-corner shimmering teardrops for `sad`; clean oval `"o"` mouth and widened iris ring for `surprised`.
- **Canonical Props:** Characters with permanent facial props—especially **Nezuko Kamado's green bamboo muzzle (`z=78`)**—must NEVER render open/smiling mouth sprites that clip through or cover the muzzle across `happy`, `sad`, `surprised`, or `shy`.

---

## 3. Standardized 2.5D `RigRenderer` Layer Separation

All redesigned characters map cleanly onto Desktop Buddy's existing `RigRenderer` (`z`-sorted parent-child part transforms, expression variant swaps, and seasonal overlays) without rewriting animation code:

| `z` | `part_id` | `parent` | Role & Jointing Requirement |
| --- | --- | --- | --- |
| `12` | `hair_back` | `head` | Back hair silhouette, curls, braids, and neck locks |
| `20` | `leg_left` | `torso` | Left leg with upper thigh extended under hem seam (no hip gaps on bounce/walk) |
| `21` | `leg_right` | `torso` | Right leg with upper thigh extended under hem seam |
| `24` | `arm_back` | `torso` | Left/back arm tucked comfortably with rounded overlapping shoulder cap |
| `32` | `torso` | *(root)* | Compact uniform/kimono/haori body + clean collar |
| `45` | `arm_front` | `torso` | Right/front arm with `>= 14 px` rounded shoulder overlap cap (prevents detached elbow seams) |
| `50` | `head` | `torso` | Clean oval face base (anchors blush, eyes, mouth/muzzle, ears) |
| `55` | `blush` | `head` | Additive/translucent cheek blush scaled cleanly by state |
| `58` | `eyes` | `head` | Swappable variants: `open`, `half`, `closed` (blink), `happy`, `sad`, `surprised`, `shy` |
| `62` | `mouth` | `head` | Swappable variants: `neutral`, `happy`, `sad`, `surprised`, `shy`, `talking_1` *(omitted for `nezuko`)* |
| `66` | `tears` | `head` | Outer-corner teardrops (`sad` state only) |
| `76` | `hair_front` | `head` | Front bangs & framing side locks sitting cleanly above eyes/brows |
| `78` | `bamboo_muzzle` | `head` | Permanent face prop (`nezuko` only) sitting over cheeks cleanly |
| `84` | `hair_accessory` | `head` | Character ornaments (`shinobu` twin-wing butterfly hairpin, `nezuko` pink bow) |
| `85` | `ahoge` | `head` | Springy top hair curl (`mitsuri`, etc.) for playful secondary motion |
| `92` | `christmas_hat` | `head` | **Seasonal opt-in only** (`christmas_default = false`): plush red Santa hat tilted to clear signature pins, bows, and ahoge |

---

## 4. Locked Expansion Standards (All 13 Characters)

- **Demon Slayer Crew (`tanjiro`, `giyu`, `obanai`):** Match Shinobu V3 / Mitsuri V2 `~1:1.75` Nendoroid chibi proportions and `#3B2836` warm plum linework; `obanai` keeps **permanent white surgical lower-face bandages** (`z=78`) across `neutral` and all 4 expressions alongside heterochromatic amber/teal irises and curled white Kaburamaru companion.
- **Original Companions (`snowman`, `minecraft_steve`):**
  - `snowman`: Two-sphere frost-shaded SD mascot (`~1:1.70`) with glossy twin-highlight crystal-coal eyes, earmuffs replaced cleanly by Santa hat in Christmas mode.
  - `minecraft_steve`: Beveled cube-chibi adaptation matching `~1:1.75` studio compactness, clean plum/charcoal outlines, expressive rounded-rectangular cobalt eyes, and classic cyan tunic + voxel Santa cap.
- **Christmas & Winter Companions (`yuki`, `holly`, `lumi`, `ginger`, `peppermint`):** Individually sculpted faces, distinct hair/icing/fur/wing/antler silhouettes, and custom Christmas headwear tailored to clear fox ears (`yuki`), wooden antlers (`holly`), floating golden halo (`lumi`), royal-icing twin buns (`ginger`), and strawberry-cream twintails (`peppermint`).

**Stage 4 Reference Checkpoints (`13/13` Prototypes Verified):**  
Complete 13-character showcase and Before/After grids reside in [screenshots/redesign_v2_review/final_13_character_showcase.png](file:///d:/projects%202.0/main/D-buddy/screenshots/redesign_v2_review/final_13_character_showcase.png) and [screenshots/redesign_v2_review/progress_13_characters_comparison.png](file:///d:/projects%202.0/main/D-buddy/screenshots/redesign_v2_review/progress_13_characters_comparison.png).

---

## 5. Compatibility & Non-Destructive Invariants

1. Preserve all existing character IDs, personality profiles, Per-Character State Isolation (Phase 02), Dialogue Behaviour metadata (Phase 03), 2.5D idle wake architecture (Phase 04), and seasonal opt-in defaults (`christmas` OFF by default, Phase 05).
2. Keep Online/Groq mode globally locked (`ONLINE_INTELLIGENCE_ENABLED = False`).
3. Maintain standalone clean RGBA transparency with zero green/mint fringe on light backgrounds and zero jagged white halos on dark wallpapers.
