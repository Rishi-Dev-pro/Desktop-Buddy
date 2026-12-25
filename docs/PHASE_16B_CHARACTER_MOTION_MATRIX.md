# PHASE 16B — 13-Character Motion Personality Matrix

This matrix defines the typed capability model and character-specific motion policies for the 13 expansion characters (`CharacterMotionProfile`). Missing capabilities resolve cleanly to neutral defaults and are never shared indiscriminately.

Notice: The 5 original companions (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`) have **no** `CharacterMotionProfile` and keep their existing Phase 16A behaviour untouched.

---

## Capability Summary Table

| Character ID | Preferred Pos | Enjoyment | Sensitivity | Fast Tol. | Fear Heights | Attention Seek | Centre Pref | Corner/Quiet Pref | Dizzy | Embarrassed On Pickup | Primary Recovery |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `shinobu` | `no_preference` | `0.35` | `0.72` | `0.35` | `False` (`0.0`) | `False` (`0.15`) | `False` | `False` | `False` | `False` | `graceful_poise` |
| `mitsuri` | `centre` | `0.90` | `0.35` | `0.62` | `False` (`0.0`) | `True` (`0.88`) | `True` | `False` | `True` | `False` | `bouncy_shake` |
| `nezuko` | `no_preference` | `0.80` | `0.45` | `0.65` | `False` (`0.0`) | `False` (`0.35`) | `False` | `False` | `False` | `False` | `playful_blink` |
| `giyu` | `quiet_corner` | `0.15` | `0.82` | `0.25` | `False` (`0.0`) | `False` (`0.05`) | `False` | `True` | `False` | `False` | `still_settle` |
| `tanjiro` | `no_preference` | `0.65` | `0.42` | `0.68` | `False` (`0.0`) | `False` (`0.25`) | `False` | `False` | `False` | `False` | `steady_wave` |
| `obanai` | `quiet_corner` | `0.20` | `0.86` | `0.25` | `False` (`0.0`) | `True` (`0.42`, indirect) | `False` | `True` | `False` | `True` | `guarded_huff` |
| `yuki` | `bottom` | `0.35` | `0.75` | `0.30` | `True` (`0.84`) | `False` (`0.18`) | `False` | `True` | `False` | `False` | `gentle_relief` |
| `ginger` | `no_preference` | `0.92` | `0.22` | `0.82` | `False` (`0.0`) | `False` (`0.40`) | `False` | `False` | `True` | `False` | `playful_bounce` |
| `peppermint` | `no_preference` | `0.88` | `0.32` | `0.70` | `False` (`0.0`) | `True` (`0.82`) | `False` | `False` | `True` | `False` | `sparkle_flutter` |
| `lumi` | `quiet_corner` | `0.30` | `0.85` | `0.22` | `True` (`0.72`) | `False` (`0.08`) | `False` | `True` | `False` | `False` | `soft_float` |
| `holly` | `no_preference` | `0.86` | `0.30` | `0.75` | `False` (`0.0`) | `False` (`0.35`) | `False` | `False` | `True` | `False` | `clumsy_hop` |
| `snowman` | `no_preference` | `0.85` | `0.28` | `0.72` | `False` (`0.0`) | `False` (`0.30`) | `False` | `False` | `True` | `False` | `boing_settle` |
| `minecraft_steve` | `no_preference` | `0.58` | `0.40` | `0.65` | `False` (`0.0`) | `False` (`0.15`) | `False` | `False` | `False` | `False` | `practical_step` |

---

## Per-Character Detailed Policy

1. **`shinobu` (Graceful & Composed)**
   - **Active Traits:** `movement_sensitivity=0.72`, low `fast_movement_tolerance=0.35`, `sudden_movement_response="composed_tease"`, `recovery_behaviour="graceful_poise"`.
   - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `corner_preference=False`, `dizzy_reaction=False`.
   - **Reactions:** Gentle drag settles gracefully without chatter; pickup draws poised curiosity (`"Oh? Where are we going?"`); fast/sudden acceleration draws calm, lightly teasing disapproval + composed expression recovery.

2. **`mitsuri` (Affectionate Attention Seeker)**
   - **Active Traits:** `movement_enjoyment=0.90`, `pickup_comfort=0.88`, `playful_movement=True`, `centre_preference=True`, `preferred_screen_position="centre"`, `attention_seeking=True` (`0.88`), `dizzy_reaction=True` (excessive speed).
   - **Disabled Traits:** `fear_of_heights=False`, `corner_preference=False`, `embarrassment_response=False`.
   - **Reactions:** Enthusiastic pickup (`surprised`/`excited` lift), beams when placed near monitor center (`happy`), playfully requests gentle attention when idle for long gaps (strictly guarded by cooldown/no-dependency rules), gets adorably dizzy at very high drag speeds (`motion_dizzy`).

3. **`nezuko` (Playful & Curious)**
   - **Active Traits:** `movement_enjoyment=0.80`, `pickup_comfort=0.75`, `playful_movement=True`, `sudden_movement_response="curious_startle"`, `recovery_behaviour="playful_blink"`.
   - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `dizzy_reaction=False`.
   - **Reactions:** Expressive head-tilts & ribbon/hair bounce; meaningful concise humming cues paired with clear physical action notes (matching Nezuko's canonical voice rules without random filler).

4. **`giyu` (Reserved & Quiet)**
   - **Active Traits:** `movement_sensitivity=0.82`, low `fast_movement_tolerance=0.25`, `corner_preference=True`, `preferred_screen_position="quiet_corner"`, `sudden_movement_response="calm_minimal"`, concise low-frequency initiative (`preferred_interaction_frequency=0.2`).
   - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `dizzy_reaction=False`, `playful_movement=False`.
   - **Reactions:** Animation-only on normal gentle drags; ultra-brief restrained lines (`"Too fast."`, `"Please be careful."`) only on abrupt speed or sudden jumps; appreciates corners quietly without excessive chatter.

5. **`tanjiro` (Considerate & Adventurous)**
   - **Active Traits:** `movement_enjoyment=0.65`, `pickup_comfort=0.78`, `fast_movement_tolerance=0.68`, `playful_movement=True`, `recovery_behaviour="steady_wave"`.
   - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `corner_preference=False`, `dizzy_reaction=False`.
   - **Reactions:** Comfortable exploring across screens, warm wave on settling in a new position, polite alert on truly abrupt jumps without fearfulness.

6. **`obanai` (Reserved Tsundere)**
   - **Active Traits:** `movement_sensitivity=0.86`, low `fast_movement_tolerance=0.25`, `corner_preference=True`, `preferred_screen_position="quiet_corner"`, `embarrassment_response=True` (`pickup_comfort=0.20`), `attention_seeking=True` (`0.42`, indirect reluctant style), `sudden_movement_response="defensive_fluster"`.
   - **Disabled Traits:** `fear_of_heights=False`, `centre_preference=False`, `dizzy_reaction=False`, `playful_movement=False`.
   - **Reactions:** Defensive/flustered look-away on unexpected pickup and repeated poking/dragging (`"H-Hey! What are you doing?"`, `"Hmph. This spot is acceptable."`); never insulting, hostile, or controlling.

7. **`yuki` (Shy Snow Fox Girl)**
   - **Active Traits:** `movement_sensitivity=0.75`, low `fast_movement_tolerance=0.30`, `fear_of_heights=True` (`0.84`), `corner_preference=True`, `preferred_screen_position="bottom"`, `recovery_behaviour="gentle_relief"`.
   - **Disabled Traits:** `attention_seeking=False`, `centre_preference=False`, `dizzy_reaction=False`, `playful_movement=False`.
   - **Reactions:** Nervous when dragged high toward the upper monitor edge (`y_ratio <= 0.24` with sustained upward travel); droops snow-fox tail (`tail` slot) and trembles lightly, then relaxes visibly with relief when returned lower.

8. **`ginger` (Energetic Gingerbread Girl)**
   - **Active Traits:** `movement_enjoyment=0.92`, high `fast_movement_tolerance=0.82`, `playful_movement=True`, `dizzy_reaction=True` (humorous extreme speed), `recovery_behaviour="playful_bounce"`.
   - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `corner_preference=False`.
   - **Reactions:** Bouncy body excitement on pickups and normal swings; humorous roller-coaster/brakes quips on extreme speed or sudden stops.

9. **`peppermint` (Bubbly Candy Fairy)**
   - **Active Traits:** `movement_enjoyment=0.88`, `playful_movement=True`, `attention_seeking=True` (`0.82`), `dizzy_reaction=True`, `recovery_behaviour="sparkle_flutter"`.
   - **Disabled Traits:** `fear_of_heights=False`, `centre_preference=False`, `corner_preference=False`.
   - **Reactions:** Wing-fluttering fairy curiosity on lifts & new vantage points, dramatic `"MY WINGS! TOO FAST!"` on extreme speed, occasional cheerful `"Psst!"` curiosities when idle.

10. **`lumi` (Peaceful Winter Angel)**
    - **Active Traits:** `movement_sensitivity=0.85`, low `fast_movement_tolerance=0.22`, `fear_of_heights=True` (`0.72`), `corner_preference=True`, `preferred_screen_position="quiet_corner"`, `recovery_behaviour="soft_float"`.
    - **Disabled Traits:** `attention_seeking=False`, `centre_preference=False`, `dizzy_reaction=False`, `playful_movement=False`.
    - **Reactions:** Soft angel-wing + halo gentle float on slow drags, gentle discomfort at high elevations (`"It's a little frightening up here."`), serene relief when resting quietly in a calm corner.

11. **`holly` (Adventurous Reindeer Girl)**
    - **Active Traits:** `movement_enjoyment=0.86`, `playful_movement=True`, `fast_movement_tolerance=0.75`, `dizzy_reaction=True` (comical dizzy wobble at high speed), `recovery_behaviour="clumsy_hop"`.
    - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `corner_preference=False`.
    - **Reactions:** Upbeat adventure lines on pickups/exploration and playful clumsy hops/wobbles on sudden stops.

12. **`snowman` (Innocent & Playful)**
    - **Active Traits:** `movement_enjoyment=0.85`, `playful_movement=True`, `fast_movement_tolerance=0.72`, `dizzy_reaction=True`, `recovery_behaviour="boing_settle"`.
    - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `corner_preference=False`.
    - **Reactions:** Squash-and-stretch bouncy excitement on movement and innocent `"Boing!"` / `"WAAAA! My snowballs!"` on sudden speed/stops.

13. **`minecraft_steve` (Practical & Adventurous)**
    - **Active Traits:** `movement_enjoyment=0.58`, `pickup_comfort=0.72`, `fast_movement_tolerance=0.65`, `recovery_behaviour="practical_step"`.
    - **Disabled Traits:** `fear_of_heights=False`, `attention_seeking=False`, `centre_preference=False`, `corner_preference=False`, `dizzy_reaction=False`, `embarrassment_response=False`.
    - **Reactions:** Practical coordinate/location remarks, crisp squared step animations (`motion_practical_step` / squared surprise & stop poses), calm fast-movement caution.
