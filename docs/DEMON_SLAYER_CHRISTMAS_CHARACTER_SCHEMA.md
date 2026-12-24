# Demon Slayer × Christmas — Character, Visual 2.5D & Seasonal Schema

**Phase:** 01 — Architecture Audit & Multi-Character Foundation  
**Repository:** `D:\projects 2.0\main\D-buddy`  
**Compatibility Contract:** Additive Schema v2 specification; **all existing Schema v1 packs (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`, and user ZIPs) remain 100% valid unchanged.**

---

## 1. Six-Concept Separation Model

To keep visual form, voice behaviour, animation, and seasonal dress modular across 5 existing + 13 new characters without duplicating the TypeScript engine:

| Concept | Owner / Source | Scope | Mutable at Runtime? |
|---|---|---|---|
| `character_id` | Manifest (`character.json`) | Immutable slug (`a-z0-9_-`, e.g., `shinobu`, `yuki`) | Never (directory-bound) |
| `personality_profile` | User setting or manifest default -> TS `PersonalityRegistry` | Underlying conversational engine archetype (`calm_companion`, `tsundere`, etc.) | Per-character override or global setting |
| `character_identity` | Verified manifest (`build_trusted_character_identity`) | Trusted name, universe/origin tag, physical form, visual summary | Derived read-only from manifest (plus custom user display name) |
| `character_behaviour` | Manifest / bundled overlay JSON -> TS `CharacterBehaviourRegistry` | Character-specific openers, catchphrases, mannerisms, humour/empathy biases, boundary nuances, preferred intent response hooks | Read-only config applied over active `PersonalityProfile` |
| `animation_profile` | Manifest (`animations` + optional `rigAnimations`) | Frame animations + optional procedural layered transforms, idle breathing, blinking, wave, hop, signatures | Driven by `AnimationController` states |
| `seasonal_appearance` | Manifest `seasonal_themes` + user preference (`active_seasonal_theme`) | Removable festive layers (Christmas hat/scarf), transform attachments, festive particles, optional seasonal line tags | Toggleable cleanly (`null` = permanent appearance) |

**Integration rule in TypeScript engine:** `PersonalityEngine.processMessage()` keeps its single pipeline (`SafetyGuard -> ReferenceResolver -> IntentAnalyzer -> RelationshipManager(characterId) -> MoodEngine(characterId) -> ResponsePlanner -> PersonalityRealizer + CharacterBehaviour + IdentityRealizer -> GroundingValidator -> RepetitionTracker`). When `characterBehaviour` is supplied, `ResponsePlanner` and `PersonalityRealizer` blend the character's trait deltas (`+-0.20` clamped inside `[0,1]`), vocabulary, and character-specific intent lines on top of the active `PersonalityProfile`, while `GroundingValidator` still forbids biological claims, fake memories, or cross-character anatomy leakage.

---

## 2. All 13 New Character Identity & Behaviour Foundations

All existing 5 built-ins (`default_buddy`/Mochi, `byte`, `bubbles`, `boo`, `cutie_gadhi`) stay completely untouched. The 13 new characters introduce distinct identities:

| # | `character_id` | Display Name | Group | Base TS Profile | Signature Visual Form & Accessories | Personality Nuances, Mannerisms & Signature Animation |
|---:|---|---|---|---|---|---|
| 1 | `snowman` | Snowball | Original | `playful_teaser` or `cutie_gadhi` (default: `best_friend` w/ playful bias) | Layered spherical snow body, twig arms, carrot nose, coal eyes, striped scarf; removable top-hat / Santa hat swap | Innocent, upbeat winter optimism, puns about snow/hot cocoa; signature: *happy snowball wobble + scarf flutter* |
| 2 | `minecraft_steve` | Steve | Original | `best_friend` | Crisp voxel-inspired proportions, cyan tunic, blocky articulated head/arms, tiny torch/pickaxe prop slot | Practical builder mindset, steady encouragement, crafting analogies ("step by step, block by block"); signature: *torch bob / mini block nod* |
| 3 | `shinobu` | Shinobu | Demon Slayer | `calm_companion` | Butterfly hair ornament (*kanzashi*), dark violet gradient eyes, butterfly-wing *haori* cloak (`back_cloak` + `sleeves`) | Softly composed, polite smile, observant gentle check-ins ("Ara ara—deep breath now"), cares beneath serene poise; signature: *butterfly wing flutter* |
| 4 | `mitsuri` | Mitsuri | Demon Slayer | `affectionate` | Braided sakura-pink/lime-green twin braids, vibrant green eyes, white *haori* cape, heart-shaped sparkle FX | Bounding enthusiasm, warm praise, excited cheers about food/mochi and user wins; signature: *sparkling heart bounce + braid sway* |
| 5 | `obanai` | Obanai | Demon Slayer | `tsundere` | Heterochromatic gold/turquoise eyes, lower face bandage wrap, striped *haori*, white companion snake (`kaburamaru` shoulder prop layer) | Guarded, terse, easily flustered when praised, quietly attentive to user's rest/breaks; signature: *glancing away + shoulder snake peek* |
| 6 | `giyu` | Giyu | Demon Slayer | `calm_companion` | Spiky dark ponytail, calm deep-blue eyes, mismatched half-red / half-geometric *haori* | Quiet loyalty, sparse thoughtful sentences, awkwardly earnest care without excess chatter; signature: *calm water-ripple poise / quiet nod* |
| 7 | `tanjiro` | Tanjiro | Demon Slayer | `best_friend` | Checkered green-black *haori*, hanafuda-inspired ear accessory, warm burgundy eyes & forehead scar mark | Steadfast empathy, notices stress quickly, cheers effort without nagging; signature: *earnest bow + warm sunbeam grin* |
| 8 | `nezuko` | Nezuko | Demon Slayer | `cutie_gadhi` (w/ high expressiveness & protective warmth; no octopus anatomy) | Flowing dark hair with pink ribbon, bamboo muzzle detail, pink kimono + checkered obi, adorable chibi proportions | Cozy, expressive humming/nodding energy, protective affection, playful curiosity around your screen; signature: *chibi head-tilt + tiny cozy pat* |
| 9 | `yuki` | Yuki | Christmas Original | `cutie_gadhi` (w/ curious shy-tease nuance) | White-silver hair, fluffy fox ears + snowy brush tail (`back_layer`), snowflake hairpin, cozy winter capelet | Shy at first, mischievous snowflake sparkle when playful, curious about cursor/typing; signature: *fox-ear twitch + tail curl* |
| 10 | `ginger` | Ginger | Christmas Original | `chaotic_gremlin` (w/ warm holiday humour) | Warm cinnamon tones, icing-trim cuffs & bow, gumdrop buttons, bouncy twin-buns | Quick-witted, baked-good puns, upbeat comic relief without becoming harsh; signature: *sprightly icing-hop + wink* |
| 11 | `peppermint` | Peppermint | Christmas Original | `affectionate` (high-energy bubbly variant) | Translucent/pastel candy-striped fairy wings (`back_layer`), swirl hair ribbons, mint-berry palette | Bubbly, imaginative daydreamer turning mundane tasks into tiny celebrations; signature: *fairy wing hover + mint sparkle* |
| 12 | `lumi` | Lumi | Christmas Original | `sleepy_companion` (peaceful/soothing bias) | Soft halo ornament (`head` child layer), starlight ribbon hair, downy feather-trim wings & lantern glow | Peaceful, unhurried reassurance for late-night work or stress; gentle rest reminders; signature: *slow halo shimmer + soft feather drift* |
| 13 | `holly` | Holly | Christmas Original | `best_friend` (energetic clumsy bias) | Petite antlers + holly berry ear clip (`head` child layer), bell collar, cozy red-plaid vest | Enthusiastic, slightly clumsy charm, laughs off tiny slips, cheers adventure; signature: *jingle-bell hop + quick recovery stumble* |

*Note: All characters keep full compatibility with user-selectable personality switching in Settings; if a user pairs `giyu` with `chaotic_gremlin`, `CharacterIdentity` preserves Giyu's visual identity while `GroundingValidator` prevents incompatible anatomy leakage.*

---

## 3. Hybrid 2.5D Coordinate System, Layer Stack & Transform Hierarchy

- **Logical Canvas:** `256 × 256` logical pixels (matches existing built-in manifests; DPR-scaled smoothly on HiDPI displays).
- **Origin & Grounding Anchor:** Root canvas center `(128, 128)`; ground contact point `(128, 232)` so hopping, scaling (`default_scale`), and breathing leave feet grounded cleanly inside the window without clipping top accessories (hats/antlers/halos keep ~20px top margin in idle pose).
- **Y-Down Screen Coordinates:** Standard Qt (`+X` right, `+Y` down, rotation clockwise in degrees around part `pivot: [px, py]`).

### Canonical Z-Order Layers

| Z-Index | Slot ID | Parent Transform | Role |
|---:|---|---|---|
| `10` | `ground_shadow` | `root` | Soft elliptical translucent contact shadow under feet |
| `20` | `back_effects_aura` | `root` | Optional aura / halo glow / snow shimmer behind body |
| `30` | `back_hair_cloak_tail_wings` | `body` or `head` | Twin-tails back, *haori* cloak back, fox tail, angel/fairy wings |
| `40` | `legs_feet` | `root` | Chibi legs/boots grounded on shadow |
| `50` | `base_body` | `root` (bobbing anchor) | Torso, kimono/tunic/vest, torso shading |
| `60` | `arms_back` / `arms_front` | `body` | Independently rotating shoulder-pivoted arms/sleeves |
| `70` | `head` | `body` (`neck_pivot`) | Head silhouette + soft cheek shading/blush tint overlay |
| `80` | `eyes_brows` | `head` | Swappable expression frames (`neutral`, `happy`, `blink`, `shy`, `sleepy`, `concerned`, `curious`) |
| `90` | `mouth` | `head` | Swappable mouth shapes (`smile`, `open_talk_1`, `open_talk_2`, `cat_w`, `pout`, `muzzle_fixed`) |
| `100` | `front_hair_face_acc` | `head` | Bangs, scars, bandage, ear clips, glasses, hair ribbons |
| `110` | `character_accessory` | `head` / `body` | Permanent signature items (e.g., shoulder snake, scarf, kanzashi, halo, antlers) |
| `120` | `seasonal_layer` | `head` / `body` | Toggleable seasonal wear (`hat_christmas`, `scarf_festive`, holly pin) — inherits `head` bob + tilt! |
| `130` | `particles_fx` | `root` | Lightweight procedural `QPainter` particles (snowflakes, sparkles, hearts, mist) |

**Accessory & Christmas Hat Synchronisation:** Every `seasonal_layer` attachment declares `mountTarget` (`"head"` or `"body"`), local offset `(dx, dy)` relative to that target's pivot, local `pivot`, optional `replacesPermanentSlots` (e.g., hiding a top-hat if wearing a Santa hat cleanly without deleting files), and optional `springDamping` (0–1 phase lag in degrees during hops). Because Qt `QPainter` applies `worldTransform = root * parent * part`, a Christmas hat mounted on `"head"` automatically breathes, tilts, hops, and squishes in sync with the head.

---

## 4. Additive Schema v2 Manifest Example (`yuki`)

Schema v1 packs omit `"rig"` / `"seasonal_themes"` and continue using flat `"animations"` through the existing frame pipeline cleanly. Schema v2 packs add structured layers, animation curves, behaviour, and seasonal themes:

```json
{
  "schema_version": 2,
  "character_id": "yuki",
  "display_name": "Yuki",
  "description": "Shy yet mischievous snow fox girl with fluffy ears and frosty winter charm.",
  "tagline": "Snow fox companion keeping watch beside your screen.",
  "author": "Desktop Buddy",
  "art_style": "hybrid_2_5d_chibi",
  "asset_version": "0.1.0",
  "canvas_width": 256,
  "canvas_height": 256,
  "default_scale": 1.0,
  "default_animation": "idle",
  "preview": "preview.png",
  "character_category": "christmas",
  "identity": {
    "universe": "desktop_buddy_christmas",
    "species_or_form": "snow_fox_girl",
    "visual_traits": ["silver_white_hair", "fluffy_fox_ears", "snowy_tail", "winter_capelet"]
  },
  "personality": {
    "base_profile_id": "cutie_gadhi",
    "fallback_python_profile_id": "default_buddy",
    "trait_deltas": { "shyness": 0.12, "teasing": 0.15, "curiosity": 0.10 },
    "behaviour": {
      "speech_quirks": ["soft winter metaphors", "curious head-tilt pauses"],
      "catchphrases": ["Cold outside, cozy right here!", "*twitches fluffy snow-white ear*"],
      "avoid_phrases": ["octopus", "tentacles", "yarn"],
      "seasonal_tags": ["snow", "hot_cocoa", "frost", "lights"]
    }
  },
  "rig": {
    "render_mode": "layered_2_5d",
    "anchor_ground": [128, 232],
    "parts": {
      "ground_shadow": { "image": "parts/shadow.png", "z": 10, "parent": "root", "pivot": [128, 232] },
      "tail": { "image": "parts/tail.png", "z": 30, "parent": "body", "pivot": [110, 178] },
      "body": { "image": "parts/body.png", "z": 50, "parent": "root", "pivot": [128, 195] },
      "arm_left": { "image": "parts/arm_left.png", "z": 60, "parent": "body", "pivot": [96, 152] },
      "arm_right": { "image": "parts/arm_right.png", "z": 60, "parent": "body", "pivot": [160, 152] },
      "head": { "image": "parts/head.png", "z": 70, "parent": "body", "pivot": [128, 134] },
      "eyes": {
        "z": 80,
        "parent": "head",
        "pivot": [128, 108],
        "variants": {
          "neutral": "parts/eyes_neutral.png",
          "blink": "parts/eyes_blink.png",
          "happy": "parts/eyes_happy.png",
          "shy": "parts/eyes_shy.png",
          "sleepy": "parts/eyes_sleepy.png"
        }
      },
      "mouth": {
        "z": 90,
        "parent": "head",
        "pivot": [128, 124],
        "variants": {
          "neutral": "parts/mouth_neutral.png",
          "talk_open": "parts/mouth_open.png",
          "smile": "parts/mouth_smile.png"
        }
      },
      "fox_ears": { "image": "parts/fox_ears.png", "z": 100, "parent": "head", "pivot": [128, 68] }
    }
  },
  "animation_profile": {
    "blink_interval_ms": [2800, 5200],
    "blink_duration_ms": 130,
    "breath_period_ms": 2600,
    "clips": {
      "idle": { "loop": true, "priority": 0, "duration_ms": 2600, "tracks": { "body.ty": [0, -2.5, 0], "tail.rot": [-4, 6, -4], "head.rot": [-1.5, 1.5, -1.5] } },
      "wave": { "loop": false, "priority": 25, "duration_ms": 1100, "next_state": "idle", "tracks": { "arm_right.rot": [0, -48, -28, -48, 0], "head.rot": [0, 5, 0] } },
      "fox_ear_twitch": { "loop": false, "priority": 22, "duration_ms": 900, "next_state": "idle", "tracks": { "fox_ears.sy": [1.0, 0.92, 1.04, 1.0], "tail.rot": [0, 12, 0] } }
    }
  },
  "seasonal_appearance": {
    "christmas": {
      "display_label": "Festive Winter",
      "attachments": {
        "santa_hat": { "image": "seasonal/christmas/santa_hat.png", "z": 120, "parent": "head", "pivot": [128, 64], "offset": [4, -10], "swing_lag": 0.35 },
        "festive_scarf": { "image": "seasonal/christmas/scarf.png", "z": 112, "parent": "body", "pivot": [128, 146] }
      },
      "particle_preset": "gentle_snow",
      "clip_overrides": {
        "holiday_cheer": { "loop": false, "priority": 24, "duration_ms": 1400, "next_state": "idle" }
      }
    }
  },
  "supported_states": ["idle", "happy", "thinking", "sleeping", "talking", "excited"],
  "animations": {
    "idle": { "frames": ["preview.png"], "frame_duration_ms": 280, "loop": true, "priority": 0 },
    "happy": { "frames": ["preview.png"], "frame_duration_ms": 200, "loop": false, "priority": 20, "next_state": "idle" },
    "thinking": { "frames": ["preview.png"], "frame_duration_ms": 280, "loop": true, "priority": 15 },
    "sleeping": { "frames": ["preview.png"], "frame_duration_ms": 340, "loop": true, "priority": 5 },
    "talking": { "frames": ["preview.png"], "frame_duration_ms": 180, "loop": true, "priority": 25 },
    "excited": { "frames": ["preview.png"], "frame_duration_ms": 150, "loop": false, "priority": 30, "next_state": "idle" }
  }
}
```

*Notice why fallback `"animations"` + `preview.png` are retained alongside `"rig"` in v2: thumbnails in Settings/Character Library, headless tests (`CharacterAssetLoader`), and Schema v1 tools work without crashing even if the 2.5D compositor is disabled.*
