# Phase 16B — Character Evaluation Report

## 1. Per-Character Behavioural Differentiation & Capability Gating

All 13 expansion characters were evaluated across `MotionReactionPlanner`, TypeScript `PersonalityEngine.processInteractionEvent` (plus `stdioServer` JSON-RPC dispatch), and offline Python fallback (`select_motion_fallback_text`). Observed sample outputs from the live Node bridge (`benchmark_phase16b.py`):

| Character | Base Profile | Special Capabilities | Observed `motion_pickup` | Observed `motion_fast` | Special Event Sample |
| --- | --- | --- | --- | --- | --- |
| **Shinobu Kocho** (`shinobu`) | `calm_companion` | Graceful poise, no dizziness/heights | *"Ara, relocating me for a better view?"* | *"Careful now—grace tends to survive slower speeds better."* | `motion_position_preferred`: *"Poise restored. Now then, back to quiet company."* |
| **Mitsuri Kanroji** (`mitsuri`) | `affectionate` | `centre_preference`, `attention_seeking`, `dizzy_reaction` | *"Waaah, picked up!! Keep holding steady!"* | *"WAAAA!! Fast, fast!! Hang onto my ribbons!!"* | `motion_dizzy`: *"Whoa-whoa-whoa, too fast—little dizzy stars over here!"* / `motion_attention_seek`: *"Heyyy! I want some attention too, Rishi!"* |
| **Nezuko Kamado** (`nezuko`) | `affectionate` | Canonical hums & action cues, no fear/dizzy | *"Mmm?! *blinks curiously as she tilts her head*"* | *"Mmph!! *wide eyes at the sudden breeze*"* | `motion_recovery`: *"Mm! *blinks cheerfully and settles back into place*"* |
| **Giyu Tomioka** (`giyu`) | `calm_companion` | `corner_preference`, minimal terse phrasing | *"Where are we going?"* | *"Please slow down."* | `motion_position_preferred`: *"Peaceful spot."* |
| **Tanjiro Kamado** (`tanjiro`) | `best_friend` | Warm cooperative recovery | *"Up we go! Keeping steady balance here!"* | *"Whoa! A little slower, please!"* | `motion_recovery`: *"All balanced and ready right beside you!"* |
| **Obanai Iguro** (`obanai`) | `tsundere` | `corner_preference`, `attention_seeking` (`reluctant_indirect`), `embarrassment_response` | *"H-Hey! What are you doing?!"* | *"Tch—stop flinging me across the desktop carelessly."* | `motion_attention_seek`: *"I wasn't asking you to stay... idiot."* |
| **Yuki** (`yuki`) | `shy` | `supports_fear_of_heights`, `bottom`/`quiet_corner` preference, `embarrassment_response` | *"U-Um... where are we going, Rishi?"* | *"Eep—too breezy, my fox tail can't keep up!"* | `motion_height_nervous`: *"That's... a little high up here..."* -> `motion_height_relief`: *"Phew... much calmer closer to the bottom."* |
| **Ginger** (`ginger`) | `chaotic_gremlin` | `dizzy_reaction`, `playful_movement` | *"Wheeee! Where are we going, Rishi?!"* | *"Turbo sprinkles!! Watch the icing at those speeds!"* | `motion_dizzy`: *"WHOAAA—spinning like a merry-go-round cookie!!"* |
| **Peppermint** (`peppermint`) | `playful_teaser` | `attention_seeking`, `dizzy_reaction`, `playful_movement` | *"Ooooh! A new adventure, Rishi?"* | *"Whoa-whoa—aerodynamics warning at max zoom!!"* | `motion_dizzy`: *"Swirling twintails! Total candy-cane spinout!!"* / `motion_attention_seek`: *"Heyyy, tiny sparkle check-in over here!"* |
| **Lumi** (`lumi`) | `calm_companion` | `supports_fear_of_heights`, `corner_preference` | *"Softly drifting upward... I trust your pace."* | *"Please... a little more gently."* | `motion_height_nervous`: *"Quite high near the top... a lower spot would feel steadier."* -> `motion_height_relief`: *"Lower and calmer—soft wings resting easy."* |
| **Holly** (`holly`) | `best_friend` | `dizzy_reaction`, `playful_movement` | *"Adventure time, Rishi!!"* | *"Steady reins!! Too fast around that bend!"* | `motion_dizzy`: *"Bells ringing upside-down!! Head's spinning!"* |
| **Snowman** (`snowman`) | `best_friend` | `dizzy_reaction`, `playful_movement` | *"Snowball flight!! Let's drift!"* | *"WAAAA! My snowballs!!"* | `motion_dizzy`: *"Wheee-oops—snowy spinout!!"* |
| **Minecraft Steve** (`minecraft_steve`) | `best_friend` | Grounded practical spatial phrasing | *"Relocating base camp?"* | *"Whoa! That's a bit too fast."* | `motion_recovery`: *"Grounded and oriented at new coordinates."* |

## 2. Capability & Safety Verification Results

- **Fear of heights strictly gated**: Confirmed in `phase16b_motion_dialogue.test.ts` and `test_phase16b_motion_personalities.py` that only `yuki` and `lumi` enter `frightened` or emit `motion_height_nervous` / `motion_height_relief`. Small nudges near the top edge do not trigger false panics.
- **Dizzy & attention-seeking gated**: Non-dizzy characters (`shinobu`, `nezuko`, `giyu`, `tanjiro`, `obanai`, `yuki`, `lumi`, `minecraft_steve`) never trigger `motion_dizzy`; only `mitsuri`, `obanai`, and `peppermint` trigger `motion_attention_seek` / `motion_attention_wave`.
- **Original 5 companions preserved**: `default_buddy`, `byte`, `bubbles`, `boo`, and `cutie_gadhi` return `None` from `get_character_motion_profile` and never receive Demon Slayer or expansion motion lore (`phase16b_motion_dialogue.test.ts`, `test_phase16b_motion_personalities.py`, `test_phase16b_motion_animations.py`).
- **Online Lock & Memory Purity**: `ONLINE_INTELLIGENCE_LOCKED === true`, `onlineProviderUsed === false`, `groundingPassed === true`, and `getMemoryItems(true).length === 0` after all motion reactions across all 13 characters.
