# Desktop Buddy — Full Character Visual Audit Report

**Audit scope:** All **18 companions** (5 built-in sprite characters + 13 Phase 06/06.1 `layered_2_5d` expansion characters) rendered through the live `CharacterRegistry`, `CharacterAssetLoader`, `AnimationController`, `SeasonalThemeManager`, `RigRenderer`, and `BuddyCharacterLibrary` production pipeline.  
**Evidence directory:** [`screenshots/visual_audit/`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit)

---

## 1. Executive Verdict

**The five original built-in characters (`Mochi`, `Byte`, `Bubbles`, `Boo`, `cutie gadhi`) are cohesive, readable, and charming, whereas the 13 expansion characters range from passable (`Snowball`, `Obanai`) to broken or uncanny (`Minecraft Steve`, `Mitsuri`, `Tanjiro`, `Giyu`, `Nezuko`, `Yuki`, `Holly`, `Ginger`, `Peppermint`).**

The core visual failure across the expansion roster is **not** a rendering bug in Qt — `RigRenderer` draws layers cleanly — it is **cheap, uniform paper-doll asset construction paired with one-size-fits-all rig keyframes**:

1. **Rubber-Stamp Expression Overlays (`eyes`, `eyebrows`, `mouth`):** Almost all 12 humanoid expansion characters reuse nearly identical oversized black `U`-mouths, creepy half-open brown `eyes_sleepy.png` ovals (making sleeping look drowsy/stoned), broken `eyes_sad.png` upward-curving `^^` arcs ("smiling while crying" on Obanai/Tanjiro/Yuki, and vanished eyes on Mitsuri), and unshaded cheek blobs.
2. **Rigid Front-Facing Paper-Doll A-Pose & Shoulder/Hip Detachment:** Characters stand stiffly bolt-upright with straight arms flared ~35°–45° outward. Because `rig_animations.py` rotates single-piece rigid `arm_left`/`arm_right`/`leg_left`/`leg_right` cutouts without elbows, knees, or torso twist, `waving` barely twitches arms outward instead of raising a hand near the face, `arm_right` opens shoulder/armpit gaps (`minecraft_steve`, `tanjiro`, `holly`), `typing` just flaps straight arms in mid-air without a desk or leaned posture, and `walking` scissors legs into an X (`yuki`, `tanjiro`).
3. **Missing `hair_front` Layer on 5 Characters:** `mitsuri`, `giyu`, `tanjiro`, `nezuko`, and `yuki` bake their bangs onto `parts/head.png` with **no** `hair_front` occlusion layer, causing `eyebrows` and `eyes` variants (`sad`, `surprised`) to clip visibly with bangs or double eyebrows.
4. **Weak or Mismatched Christmas Accessories:** `giyu` (`winter_pin.png` = tiny 2D snowflake pasted flat on hair), `tanjiro` (`character.json` claims `"Warm Festive Scarf Band"` while actually attaching `seasonal/christmas/holly_clasp.png` onto `'head'` — zero scarf!), `nezuko` (`festive_ribbon.png` = minor bow recolor), and `lumi` (`starlight_wreath.png`) look ~95% unchanged in Christmas mode; `minecraft_steve` slaps a curved cartoon Santa hat onto a 3/4 isometric pixel block.
5. **Declared vs. Runtime State Gap:** Every expansion `character.json` declares only 6 `supported_states` (`idle, happy, thinking, sleeping, talking, excited`) and omits `typing`, `sad`, `walking`, etc., relying implicitly on `RigAnimationPlayer` default clips — whereas `default_buddy`, `byte`, `bubbles`, and `boo` genuinely lack native `typing`, `walking`, `waving`, `shy`, and `surprised` sprites.

---

## 2. Summary Scoreboard (1–10 Scale, Brutally Honest)

| # | Character ID | Name | Mode | Resemblance | Cuteness | Artwork | Expression | Animation | Overall | Classification |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `default_buddy` | Mochi | sprite | 9 | 9 | 8 | 9 | 8 | **8.5** | **Acceptable** |
| 2 | `byte` | Byte | sprite | 9 | 8 | 8 | 8 | 8 | **8.0** | **Acceptable** |
| 3 | `bubbles` | Bubbles | sprite | 8 | 8 | 8 | 8 | 8 | **8.0** | **Acceptable** |
| 4 | `boo` | Boo | sprite | 9 | 8 | 8 | 8 | 8 | **8.0** | **Acceptable** |
| 5 | `cutie_gadhi` | cutie gadhi | sprite | 9 | 9 | 8 | 8 | 7 | **8.0** | **Acceptable** |
| 6 | `snowman` | Snowball | 2.5D | 8 | 7 | 7 | 6 | 5 | **6.5** | **Needs visual polish** |
| 7 | `minecraft_steve` | Steve | 2.5D | 4 | 2 | 3 | 2 | 2 | **2.5** | **Major redesign required** |
| 8 | `shinobu` | Shinobu | 2.5D | 6 | 5 | 5 | 4 | 3 | **4.5** | **Major redesign required** |
| 9 | `mitsuri` | Mitsuri | 2.5D | 5 | 4 | 4 | 2 | 3 | **3.5** | **Major redesign required** |
| 10 | `obanai` | Obanai | 2.5D | 7 | 5 | 6 | 3 | 3 | **4.5** | **Major redesign required** |
| 11 | `giyu` | Giyu | 2.5D | 6 | 4 | 5 | 4 | 3 | **4.0** | **Major redesign required** |
| 12 | `tanjiro` | Tanjiro | 2.5D | 6 | 4 | 5 | 3 | 2 | **3.5** | **Major redesign required** |
| 13 | `nezuko` | Nezuko | 2.5D | 6 | 5 | 5 | 3 | 3 | **4.0** | **Major redesign required** |
| 14 | `yuki` | Yuki | 2.5D | 6 | 6 | 5 | 3 | 2 | **4.0** | **Major redesign required** |
| 15 | `ginger` | Ginger | 2.5D | 5 | 4 | 4 | 3 | 3 | **3.5** | **Major redesign required** |
| 16 | `peppermint` | Peppermint | 2.5D | 5 | 4 | 4 | 3 | 3 | **3.5** | **Major redesign required** |
| 17 | `lumi` | Lumi | 2.5D | 6 | 5 | 5 | 4 | 3 | **4.5** | **Needs visual polish** *(borderline redesign)* |
| 18 | `holly` | Holly | 2.5D | 5 | 4 | 4 | 3 | 2 | **3.5** | **Major redesign required** |

---

## 3. State Support Matrix & Animation Assessment

- **Built-in sprites (`default_buddy`, `byte`, `bubbles`, `boo`):** Support `idle`, `happy`, `sad`, `thinking`, `talking`, `sleeping`, `excited` (plus `watching` on `byte`, `hugging` on `bubbles`, `listening` on `boo`). **Unsupported natively:** `surprised`, `shy`, `waving`, `walking`, `hopping`, `typing` (and `hugging` except `bubbles`). When typing/walking occur at runtime, manifests fall back to `thinking`/`watching`/`happy`/`idle`.
- **`cutie_gadhi`:** Supports 10 of 14 audited states (`idle`, `happy`, `sad`, `thinking`, `walking`, `talking`, `typing`, `sleeping`, `excited`, `hugging`, plus `watching`, `listening`). **Unsupported natively:** `surprised`, `shy`, `waving`, `hopping`.
- **All 13 expansion 2.5D rigs:** Manifest `supported_states` declare only `idle, happy, thinking, sleeping, talking, excited`, while `RigAnimationPlayer` (`rig_animations.py`) generates runtime clips for all 14 audited poses (`idle, happy, sad, surprised, thinking, shy, waving, walking, hopping, talking, typing, sleeping, excited, hugging`). Visually, however, those generated poses suffer from universal paper-doll stiffness across all 13 characters.

---

## 4. Character-by-Character Audit

### Built-In Characters (`Original Companions`)

1. **`default_buddy` (Mochi) — 8.5 / 10 (`Acceptable`)**
   - Clean, consistent rounded line weight, appealing squishy cat proportions, unmistakable mood silhouettes (`thinking` thought bubbles, `sleeping` peaceful closed eye + bubble, `sad` teardrop + drooping brows). Smooth 4-frame idle blink loop. Only weakness: lacks native `typing`, `waving`, `surprised`, and `shy` sprites.
2. **`byte` (Byte) — 8.0 / 10 (`Acceptable`)**
   - Cohesive chibi CRT-bot silhouette with readable cyan LED eyes/mouth (`sad` angled brows + frown, `happy` sparkling jump frames). Clean multi-frame bounce in `happy_frames.png`. Lacks dedicated `typing`/`waving`/`surprised` sprites.
3. **`bubbles` (Bubbles) — 8.0 / 10 (`Acceptable`)**
   - Glossy blue slime with clean specular highlights, readable `hugging` heart bubbles and `sad` expression. Lacks dedicated `typing`/`waving` poses.
4. **`boo` (Boo) — 8.0 / 10 (`Acceptable`)**
   - Charming pastel-lavender ghost, smooth floating idle and cute `sleeping` frame cycle with clean `Zzz` progression. Lacks dedicated `typing`/`waving`/`surprised` sprites.
5. **`cutie_gadhi` (cutie gadhi) — 8.0 / 10 (`Acceptable`)**
   - Unique photographic/sculpted crocheted pink octopus look; includes dedicated keyboard sprite for `typing_frames.png`. Motion across frames (`walking_frames.png`, `typing_frames.png`) is very subtle bobbing/tentacle shifting rather than distinct multi-step walk cycles, and misses `surprised`, `shy`, `waving`.

---

### Expansion Characters (`Demon Slayer Collection` & `Christmas & Original Collection`)

6. **`snowman` (Snowball) — 6.5 / 10 (`Needs visual polish`)**
   - **What works:** Classic storybook silhouette, clean red striped scarf, carrot nose, Santa hat in `christmas_idle.png` / `christmas_waving.png` fits head angle cleanly.
   - **What looks wrong:** Thin blue arc line along the top crown of `parts/earmuffs.png` looks like a stray outline seam; stick arms (`parts/arm_left.png`, `parts/arm_right.png`) only wiggle a few degrees in `waving`/`typing`; `eyes_sleepy.png` looks half-awake rather than peacefully asleep; `surprised` (`surprised.png`) + `typing` have no props or body curl.
7. **`minecraft_steve` (Steve) — 2.5 / 10 (`Major redesign required`)**
   - **What works:** Recognizable teal-shirt/blue-pants cube silhouette at first glance.
   - **What looks wrong:** **Severe 2.5D rig failure & style clash.** Drawn in rigid **3/4 isometric perspective** (`parts/head.png`, `parts/body.png`, `parts/leg_*.png`), so flat 2D rotation of `parts/arm_right.png` in `waving` (`waving_frames.png`) and `happy` detaches cleanly from his teal sleeve, opening a visible transparent gap at the shoulder. Slapping anime blush ovals (`cheeks`), curved black `^^` `eyes_happy.png`, half-open brown `eyes_sleepy.png`, and a rounded cartoon Santa hat (`voxel_santa_hat.png` + `holly_badge.png`) onto a blocky pixel character creates severe aesthetic dissonance.
8. **`shinobu` (Shinobu Kocho) — 4.5 / 10 (`Major redesign required`)**
   - **What works:** Butterfly `kanzashi.png` and butterfly-wing haori pattern (`parts/back_haori.png`) are recognizable; `parts/hair_front.png` separates nicely; Christmas angled hat (`seasonal/christmas/santa_hat.png`) fits around her butterfly pin and tilts cleanly with her head.
   - **What looks wrong:** Stiff bolt-upright A-pose; `waving` (`waving_frames.png`) merely twitches her rigid lowered sleeve ~15° downward instead of raising a hand near her face; her oversized thick black `U`-mouth sits too low on a flat chin (`shy.png`, `idle.png`) with zero grace or teasing poise; `sleeping` (`all_character_sleeping.png`) uses creepy half-open brown ovals.
9. **`mitsuri` (Mitsuri Kanroji) — 3.5 / 10 (`Major redesign required`)**
   - **What works:** Pink-to-lime braided hair palette and white haori uniform read as Mitsuri.
   - **What looks wrong:** **Broken facial rig & stray alpha artifacts.** In [`sad.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/mitsuri/sad.png), `eyes_sad` renders nearly invisible behind vertical scratch artifacts while three dark spots appear above her frown; lacks `hair_front` (bangs baked into `parts/head.png`); double-chin/necklace line artifact sits under her thick `U`-mouth (`idle.png`, `christmas_check.png`); stray green pixel specks float beside her left hand/braid tip; `waving` shows hair braids clipping awkwardly behind stiff outstretched arms; Christmas `festive_bow.png` is just two flat cartoon ribbons pasted above her forehead.
10. **`obanai` (Obanai Iguro) — 4.5 / 10 (`Major redesign required`)**
    - **What works:** Heterochromatic yellow/blue eyes, striped haori, white bandages, and Kaburamaru (`parts/back_snake.png`) capture his identity well; dark Christmas cap (`seasonal/christmas/winter_cap.png`) fits naturally.
    - **What looks wrong:** In [`sad.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/obanai/sad.png), his `sad` eyes curve upward like `^^` smiling eyes with pale blue dots and a clipped grey mouth line poking over his bandage rim — making him look happy while crying. Extremely rigid lower body (`leg_left`, `leg_right`) and stiff short sleeves make `waving`, `typing`, and `walking` barely distinguishable from `idle`.
11. **`giyu` (Giyu Tomioka) — 4.0 / 10 (`Major redesign required`)**
    - **What works:** Split red/geometric haori and spiky dark hair identify him immediately.
    - **What looks wrong:** **Textbook stiff A-pose paper doll.** Arms stick rigidly out at 45° (`idle`, `typing_frames.png`, `waving`) like a cardboard T-pose cutout; lacks `hair_front` (eyebrows clash against static bangs); same oversized thick `U`-mouth stamped on a stoic character; Christmas `winter_pin.png` is a flat blue clip-art snowflake stuck awkwardly onto his front hair with zero 3D fit (`christmas_check.png`).
12. **`tanjiro` (Tanjiro Kamado) — 3.5 / 10 (`Major redesign required`)**
    - **What works:** Checkered green/black haori, forehead scar, and hanafuda earrings are clearly present.
    - **What looks wrong:** **Joint detachment + broken `sad` face + wrong Christmas prop.** In [`waving_frames.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/tanjiro/waving_frames.png), raising `parts/arm_right.png` detaches cleanly at the shoulder seam (`25%`–`75%`), leaving a jagged armpit gap; in [`walking_frames.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/tanjiro/walking_frames.png), `leg_left`/`leg_right` overlap into an X at `0%` and pull apart at the hip at `50%`; in [`sad.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/tanjiro/sad.png), upward-curving `^^` crying eyes + stray eyebrow dashes distort his expression; lacks `hair_front`; `character.json` advertises `"Warm Festive Scarf Band"` while actually attaching `seasonal/christmas/holly_clasp.png` to `'head'` (no scarf exists!).
13. **`nezuko` (Nezuko Kamado) — 4.0 / 10 (`Major redesign required`)**
    - **What works:** Pink kimono, flame-tipped dark hair, and green bamboo muzzle read immediately.
    - **What looks wrong:** Lacks `hair_front`; in [`surprised.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/nezuko/surprised.png), duplicate curved eyebrow/lid lines float weirdly above pinkish eye smudges while a green chin-loop dangles under the bamboo gag; in `waving`, `arm_right` juts stiffly sideways like a board (`christmas_check.png`) with an armpit notch; Christmas `festive_ribbon.png` only swaps her tiny ribbon color slightly, looking almost identical to `OFF`.
14. **`yuki` (Yuki) — 4.0 / 10 (`Major redesign required`)**
    - **What works:** Soft pastel snow-fox palette, fluffy tail (`back_accessories.png`), and winter dress concept have high potential.
    - **What looks wrong:** **Scissoring walk legs + floating pixel specks + clipped ear hat.** In [`walking_frames.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/yuki/walking_frames.png), `leg_left` and `leg_right` cross over each other like scissors (`0%`) and splay awkwardly (`50%`); stray blue artifact pixels float in mid-air beside her skirt/right hand; generic stamped `^^` `sad.png` ("smiling while crying") and thick `U`-mouth; lacks `hair_front`; Christmas `mini_winter_cap.png` wedges flatly over the inner edge of her fox ears.
15. **`ginger` (Ginger) — 3.5 / 10 (`Major redesign required`)**
    - **What works:** Gingerbread-cookie hair buns and warm red apron silhouette are thematic.
    - **What looks wrong:** Flat paper-doll coloring and proportions, stiff outward-angled arms with visible shoulder seam creases when waving (`christmas_check.png`), identical copy-pasted thick `U`-mouth and half-open `sleepy` ovals, chunky flat eyebrows sitting awkwardly over hair bangs, and an `icing_beanie.png` squeezed rigidly between her two buns.
16. **`peppermint` (Peppermint) — 3.5 / 10 (`Major redesign required`)**
    - **What works:** Candy-stripe dress and pastel fairy wings are cute conceptually.
    - **What looks wrong:** `leg_left` and `leg_right` cross/pinch awkwardly even in `idle` (`all_character_idle.png`, `christmas_check.png`), rigid A-pose arms, thick blocky dark-pink eyebrows stamped high above eyes, rubber-stamp `U`-mouth + creepy half-lidded `sleeping`, and a tiny `candy_fascinator.png` that blends invisibly into her pink pigtails.
17. **`lumi` (Lumi) — 4.5 / 10 (`Needs visual polish` — borderline redesign)**
    - **What works:** Angel wings, gold halo, and pale winter-blue coat are cohesive and soft.
    - **What looks wrong:** Same pasted `U`-mouth and stiff A-pose cutout stance; `sleeping` half-lidded eyes look eerie; `typing`/`waving` barely animate meaningfully; Christmas `starlight_wreath.png` wraps faintly around her existing halo and barely reads as Christmas mode at desktop scale.
18. **`holly` (Holly) — 3.5 / 10 (`Major redesign required`)**
    - **What works:** Reindeer antlers, ears, and cozy red winter dress are readable.
    - **What looks wrong:** **Severe shoulder seam detachment** in `waving` (`christmas_check.png` shows the red sleeve splitting off the red sweater torso); grey headband rim edge sticks visibly out beside her hair bangs; tiny peg-like feet detach rigidly above the ground shadow in [`hopping_frames.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual/holly/hopping_frames.png); generic copy-pasted `U`-mouth & `eyes_sleepy.png`; `holly_bells.png` sits glued across her left antler.

---

## 5. Evidence Index & Audit Statistics

- **Characters inspected:** **18 / 18** (`5` built-in sprites + `13` expansion 2.5D rigs).
- **Main visual evidence sheets in [`screenshots/visual_audit/`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit):**
  - Contact sheet: [`character_contact_sheet.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/character_contact_sheet.png)
  - State comparisons: [`all_character_idle.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/all_character_idle.png), [`all_character_happy.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/all_character_happy.png), [`all_character_typing.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/all_character_typing.png), [`all_character_waving.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/all_character_waving.png), [`all_character_sleeping.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/all_character_sleeping.png), [`all_character_surprised.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/all_character_surprised.png), [`all_character_thinking.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/all_character_thinking.png)
  - Christmas OFF vs ON comparison: [`christmas_comparison.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/christmas_comparison.png)
  - Live Character Library UI preview: [`character_library_preview.png`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/character_library_preview.png)
  - Per-character state stills, 4-frame animation sequence strips (`*_frames.png`), and Christmas tilt checks: [`screenshots/visual_audit/individual/<character_id>/`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/individual) (all 18 subdirectories) and machine summary [`audit_metadata.json`](file:///d:/projects%202.0/main/D-buddy/screenshots/visual_audit/audit_metadata.json).

---

## 6. Recommended Redesign Priorities

1. **Priority P0 — True Chibi Proportion & Art Direction Unification (Replace Cutout Paper-Doll Assets):**
   - Abandon the skinny elongated `~1:2.6` A-pose cutout proportions on all 12 humanoid expansion characters and redesign them with cohesive **`~1:1.8` adorable chibi proportions**, relaxed arms-at-sides idle posture, separated `hair_front` occlusion layers, and consistent soft cel-shading matching the charm of `Mochi`/`Byte`/`Bubbles`.
   - Completely redesign **`minecraft_steve`** around a cohesive front/chibi-voxel design (`voxel_arm_*` pivots with overlapping shoulder caps) — no anime blush/curved-mouth stamps.
2. **Priority P1 — Custom Per-Character Expressions & Fix Broken Variants:**
   - Replace shared `eyes_sad.png` ("smiling while crying" / invisible eyes on Mitsuri), half-awake `eyes_sleepy.png` (proper closed lashes + floating `Zzz` accessory), and oversized `U`-mouth stamps with delicate anime chibi mouth/eye sets tailored to each character (stoic Giyu, energetic Tanjiro, gentle Shinobu, sweet Nezuko without bamboo-mouth clipping).
3. **Priority P2 — Joint Pivot Overlap, Elbow/Arm Restraints & Dedicated Action Poses:**
   - Add rounded shoulder/hip overlap sleeves inside `parts/arm_*` & `parts/leg_*` and adjust pivot anchors so rotating arms/legs never detaches or scissors.
   - Replace generic A-pose sleeve twitches (`waving`, `typing`) with genuine readable poses (dedicated raised-hand waving layer/clip, subtle desk/typing hand pose, and dedicated frame artwork or sprite props where skeletal single-pivot rotation cannot bend an elbow).
4. **Priority P3 — High-Impact Christmas Outfits / Metadata Parity:**
   - Fix `tanjiro`'s mismatch (`"Warm Festive Scarf Band"` vs `holly_clasp.png`) and replace tiny invisible pins (`giyu`, `nezuko`, `peppermint`, `lumi`) with unmistakable cozy winter/Christmas accessories (hats, scarves, capes, antlers/wreaths fitted cleanly around signature hair accessories).
