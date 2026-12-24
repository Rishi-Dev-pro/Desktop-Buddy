# Phase 14 — Living Idle System Documentation & Verification Report

**Project:** Desktop Buddy (`D:\projects 2.0\main\D-buddy`)  
**Phase:** Phase 14 — Living Idle System  
**Verdict:** **PASS WITH KNOWN LIMITATIONS** *(All 338 Python tests, Ruff checks on all Phase 14 files, compileall, and 6 visual review sheets passed with zero failures; live non-offscreen desktop inspection remains manual.)*

---

## 1. Architecture Overview

Phase 14 enriches settled companion idle behaviour across all 13 redesigned 2.5D chibi rigs without introducing continuous 30 FPS background polling, rewriting approved artwork, or breaking existing animation contracts:

1. **Declarative Character Idle Profiles ([living_idle.py](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/living_idle.py)):**
   - `CharacterIdleProfile` configures per-character `breath_amplitude`, `breath_period_ms`, `shoulder_breath_ratio`, `head_sway_scale`, natural `blink_interval_ms`, `blink_duration_ms`, `double_blink_chance`, bounded `action_interval_ms`, secondary part motion (`arm_rest_left`, `arm_rest_right`, `hair_back`, `back_accessory`, `halo`, `root`, `ground_shadow`), and `micro_actions` (`IdleMicroActionSpec`).
2. **Enriched Character Manifest Idle Clips ([upgrade_phase14_living_idle.py](file:///d:/projects%202.0/main/D-buddy/scripts/upgrade_phase14_living_idle.py)):**
   - Updated `animation_profile.clips.idle` and blink/breath timings in each `assets/redesign_rigs/<cid>/character.json` while keeping `t = 0.0` and `t = 1.0` strictly at neutral identity `(tx=0, ty=0, rot=0, sx=1, sy=1)` and preserving all PNG/expression assets untouched.
3. **Zero-Drift Runtime Integration ([rig_player.py](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/rig_player.py), [animation_controller.py](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/animation/animation_controller.py), [application.py](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/core/application.py)):**
   - `RigAnimationPlayer` layers active `IdleMicroActionSpec` deltas cleanly atop evaluated base `idle` keyframes without mutating stored transforms (`evaluate_active_transforms` using `add_transforms`), restores neutral `"calm"` expression upon completion, handles queued double-blinks accurately across arbitrary frame steps, and cancels any running micro-action immediately on interaction, sleeping, character switch, reduced visual effects, or quiet/busy mode (`set_quiet_idle()`).

---

## 2. Scheduler Design & Timer Discipline

- **0 Hz Resting Idle Preserved:** Once entry cross-fading finishes, `RigAnimationPlayer._sync_timers()` stops the 33 ms `_tick_timer` (`timer_active is False`) and arms the single-shot `_idle_wake_timer` using `LivingIdleScheduler.next_wake_delay_ms()`.
- **Bounded Active Bursts:** When `_idle_wake_timer` triggers (`_on_idle_wake_timeout`), `trigger_idle_action()` activates the selected weighted micro-action (`1220–1850 ms`) and optional single, slow, or double blink (`240 ms` inter-blink delay), runs the 33 ms tick loop *only* for that burst, and automatically settles back to `0 Hz` neutral upon completion.
- **Anti-Repetition & Cooldowns:** `LivingIdleScheduler.select_next_action()` filters out actions still in per-action `cooldown_ms` and disallows consecutive repeats (`spec.action_id != _last_action_id`).
- **Pause & Mode Safety:** Hidden windows (`pause()`), `sleeping`, `reduced_effects=True`, and `quiet_idle=True` (`busy_mode_active` or `interaction_preference == "quiet"`) immediately stop active ticks and suppress spontaneous wake scheduling (`timer_active is False`, `idle_scheduler_active is False`).

---

## 3. All 13 Character-Specific Idle Behaviours

| # | Character | Archetype | Breath Amp / Period | Blink & Double % | Key Micro-Actions & Secondary Motion |
| ---: | --- | --- | ---: | --- | --- |
| 1 | `shinobu` (`Shinobu`) | `calm_grace` | `0.88` / `2750 ms` | `185 ms` slow / `12%` | `graceful_head_tilt` (`curious`), `composed_smile` (`happy`), `playful_butterfly_poise`, `gentle_breath_sway` |
| 2 | `mitsuri` (`Mitsuri`) | `bright_cheerful` | `1.24` / `2150 ms` | `130 ms` / `40%` | `happy_mini_bounce`, `excited_head_tilt` (`playful`), `braid_sway_joy` (`shy`), `cheerful_breath_pulse` |
| 3 | `nezuko` (`Nezuko`) | `cute_playful` | `1.10` / `2280 ms` | `140 ms` / `28%` | `cute_head_tilt_curious` (`hair_back.rot`), `happy_kimono_bob`, `playful_peek_blink`, `ribbon_hair_breath` |
| 4 | `tanjiro` (`Tanjiro`) | `warm_attentive` | `1.04` / `2350 ms` | `140 ms` / `18%` | `friendly_smile` (`happy`), `attentive_posture_adjust`, `curious_look_around`, `warm_breath_settle` |
| 5 | `giyu` (`Giyu`) | `quiet_composed` | `0.76` / `3150 ms` | `175 ms` slow / `5%` | `reserved_glance_left`, `reserved_glance_right`, `calm_quiet_exhale` |
| 6 | `obanai` (`Obanai`) | `reserved_tsundere` | `0.82` / `2850 ms` | `155 ms` / `10%` | `shy_micro_tuck`, `kaburamaru_shoulder_weave`, `guarded_glance`, `poised_breath` |
| 7 | `snowman` (`Snowball`) | `bouncy_snowball` | `1.26` / `2100 ms` | `135 ms` / `26%` | `snowball_squish_bounce`, `twig_wave_gesture`, `curious_carrot_tilt`, `soft_snow_breath` |
| 8 | `minecraft_steve` (`Steve`) | `blocky_voxel` | `0.90` / `2500 ms` | `125 ms` / `14%` | `blocky_look_left` / `blocky_look_right` (linear step), `voxel_posture_shift`, `voxel_idle_breath` |
| 9 | `yuki` (`Yuki`) | `curious_snow_fox` | `1.02` / `2400 ms` | `140 ms` / `24%` | `fox_ear_twitch_and_tilt`, `fluffy_tail_sway` (`back_accessory.rot`), `shy_fox_peek`, `snow_fox_breath_wag` |
| 10 | `ginger` (`Ginger`) | `energetic_gingerbread` | `1.30` / `1980 ms` | `125 ms` / `34%` | `ginger_happy_bounce`, `playful_icing_wiggle`, `curious_cookie_peek`, `perky_breath_hop` |
| 11 | `peppermint` (`Peppermint`) | `bubbly_candy_fairy` | `1.22` / `2080 ms` | `130 ms` / `35%` | `mint_wing_flutter` (`back_accessory.sx/sy/rot`), `twintail_bounce_tilt`, `candy_curious_glance`, `bubbly_wing_breath` |
| 12 | `lumi` (`Lumi`) | `serene_angel` | `0.88` / `2900 ms` | `180 ms` slow / `14%` | `serene_angel_float` (`halo.ty`, `root.ty`, wings), `halo_shimmer_tilt`, `peaceful_calm_sigh` |
| 13 | `holly` (`Holly`) | `festive_reindeer` | `1.18` / `2120 ms` | `130 ms` / `30%` | `reindeer_ear_twitch`, `festive_bell_hop`, `playful_antler_tilt`, `energetic_holly_breath` |

---

## 4. Verification, Performance & Visual Evidence

### Verification Suite Results (After Final Edit)
- **Bytecode compile:** `.\.venv\Scripts\python.exe -m compileall -q src scripts tests` -> **`exit=0`**
- **Ruff check (all modified/added Phase 14 files):** `.\.venv\Scripts\python.exe -m ruff check src/desktop_buddy/animation/__init__.py src/desktop_buddy/animation/living_idle.py src/desktop_buddy/animation/rig_player.py scripts/upgrade_phase14_living_idle.py scripts/generate_phase14_review_sheets.py tests/test_phase14_living_idle.py` -> **`All checks passed!` (`exit=0`)**
- **Focused Phase 14 tests:** `tests/test_phase14_living_idle.py` (`3 passed`) covering all 13 profiles, breathing, double blinks, cooldowns/non-repetition, interruption, hidden pause, quiet/busy suppression, sleeping silence, Christmas hat attachment tracking, and 500-cycle zero transform drift.
- **Full Pytest Suite:** `.\.venv\Scripts\python.exe -m pytest -q -rs` -> **`338 passed, 1 skipped` in `172.79s (0:02:52)` (`exit=0`)**, retaining only the intentional global online-lock skip (`tests/test_phase13_groq_and_credentials.py:205`).

### Performance & Resource Footprint (`260` idle actions across all 13 chars, `256×256`)
- **Action scheduling + pose evaluation overhead:** **`0.207 ms`** average
- **256×256 active Living Idle frame render:** **`1.822 ms/frame`**
- **Process RSS across 260 scheduled idle bursts:** `54.00 MB -> 57.75 MB` (`+3.75 MB`), live leaked widgets: **`0`**
- **Settled idle CPU timer:** `0 Hz` (`timer_active is False`)

### Visual Evidence Sheets (`screenshots/phase14/`)
Generated via [generate_phase14_review_sheets.py](file:///d:/projects%202.0/main/D-buddy/scripts/generate_phase14_review_sheets.py) and visually inspected:
- [all_13_idle_profiles.png](file:///d:/projects%202.0/main/D-buddy/screenshots/phase14/all_13_idle_profiles.png)
- [all_13_breathing_comparison.png](file:///d:/projects%202.0/main/D-buddy/screenshots/phase14/all_13_breathing_comparison.png)
- [all_13_micro_actions.png](file:///d:/projects%202.0/main/D-buddy/screenshots/phase14/all_13_micro_actions.png)
- [all_13_secondary_motion.png](file:///d:/projects%202.0/main/D-buddy/screenshots/phase14/all_13_secondary_motion.png)
- [idle_animation_sequences.png](file:///d:/projects%202.0/main/D-buddy/screenshots/phase14/idle_animation_sequences.png)
- [idle_to_interaction_transitions.png](file:///d:/projects%202.0/main/D-buddy/screenshots/phase14/idle_to_interaction_transitions.png)

---

## 5. Known Limitations

- Automated Qt verification executed under `QT_QPA_PLATFORM=offscreen`; live desktop GPU/DWM compositing cadence during spontaneous wake bursts remains a recommended visual smoke check before releasing.
- Subtle arm-lift angles (`arm_rest_left/right.rot`) intentionally stay within `±14°`–`18°` so resting sleeve separation remains crisp without exposing upper-arm shoulder seams.
