# Phase 04 — Character Rig, Animation System & Response Metadata

## 1. Parent-Child Rig Hierarchy & Kinematics

Implemented in `src/desktop_buddy/animation/rig_models.py`:

```text
ground (static identity; stays fixed when character jumps)
 └─ ground_shadow (z=10, slot="shadow")

root (anchor_ground=(128, 232); handles whole-character hops/tilt)
 ├─ back_effects / legs / base_body (z=20..50, slot="body")
 │   ├─ back_accessories (e.g. scarf tail / butterfly haori, swing_lag)
 │   ├─ arm_left (z=60, parent="body")
 │   ├─ arm_right (z=60, parent="body")
 │   └─ head (z=70, parent="body", neck pivot)
 │       ├─ back_hair (z=28, parent="head")
 │       ├─ cheeks (z=76, variants: soft/blush)
 │       ├─ eyes (z=80, variants: neutral/blink/happy/excited/sad/curious/surprised/sleepy/shy/frustrated)
 │       ├─ eyebrows (z=85, variants: neutral/happy/sad/tilted/stern)
 │       ├─ mouth (z=90, variants: neutral/smile/open/pout/surprised)
 │       ├─ hair_front (z=100)
 │       ├─ head_decoration (z=105..108, slot="head_decoration", e.g. earmuffs / kanzashi)
 │       └─ seasonal_accessory (z=120, e.g. santa_hat with swing_lag & replaces_slots)
```

### Exact Transform Composition (Zero Drift)
- `resolve_topological_part_order()` visits parents before children and breaks any accidental manifest parent cycle safely back to `"root"`.
- `compute_world_transforms()` recalculates every `QTransform` fresh from rest pose on every tick:
  - `M_child = local_tf * M_parent`, where `local_tf = T(pivot_child - pivot_parent + offset + anim_tx/ty) * R(rot + swing_lag) * S(sx, sy)`.
- Verified behavioral invariants:
  - Rotating or scaling `head` transforms face layers (`eyes`, `eyebrows`, `mouth`, `cheeks`), `hair_front`, `kanzashi`, and mounted `santa_hat` together without detachment.
  - Rotating arms does not affect `head` or face alignment.
  - Vertical `root` jumps lift `body` and `head` while keeping `ground_shadow` anchored at `(128, 232)`.
  - 500 back-and-forth animation transitions accumulate zero transform drift.

## 2. Animation Primitives, Blending & Coordinated Timer Loop

Implemented in `src/desktop_buddy/animation/rig_animations.py` and `src/desktop_buddy/animation/rig_player.py`:
- **Supported Clip Categories (`build_default_clips`):**
  - **Idle:** `idle` (parameterized by preset: `"default_gentle"`, `"bouncy_chibi"`, `"composed_grace"`, configurable `idle_amplitude`, `bounce_scale`, `breath_period_ms`, plus non-conflicting periodic eye blink).
  - **Movement:** `walking`, `hopping` (and landing/settling).
  - **Interaction:** `waving`, `watching`, `nodding`, `head_tilt`, `happy`, `surprised`, `shy`, `thinking`, `listening`, `hugging`, `talking`, `typing`.
  - **Emotional Expressions (`EXPRESSION_PRESETS`):** `happy`, `sad`, `angry` / `frustrated`, `curious`, `surprised`, `sleepy`, `embarrassed` / `shy`, `calm`, `excited`, `comforting`, `playful`.
- **Smooth Transitions:** Starting a new clip captures active part transforms into `_blend_from` and cross-fades smoothly over `motion_smoothing_ms` (default `160 ms`) using easing curves (`ease_in_out`, `ease_out_cubic`, `ease_out_back`, `linear`), eliminating pose snapping.
- **Priority & Ownership:** Single `RigAnimationPlayer` owns limb/body motion tracks, blink window, and active expression overlay without property contention. Uninterruptible high-priority reactions (`excited`) ignore lower-priority requests (`thinking`), and one-shot clips return automatically to `idle`.
- **Idle Resource Discipline:** Only a single `33 ms` `QTimer` ticks during active clips or transition blends. Settled `idle`, `sleeping`, paused state, or `reduced_visual_effects=True` stops the `33 ms` timer (`0 Hz`), scheduling lightweight one-shot wakeups for periodic blinking when idle and visible.

## 3. Accessory Attachment Foundation & Christmas Mode Policy

- **Default OFF:** `DEFAULT_SETTINGS["seasonal_appearance_enabled"] == False` and `DEFAULT_SETTINGS["active_seasonal_theme"] == "none"`.
- **Configurable Mounts:** `AccessoryAttachmentSpec` supports `parent` mount target (`"head"`, `"body"`, etc.), custom `pivot`, `offset`, `rotation`, `scale`, `z`, optional follow-through `swing_lag`, and `replaces_slots` (e.g. Snowman hides `head_decoration` earmuffs while wearing `santa_hat`, restoring earmuffs when detached).

## 4. Phase 03 Response Metadata Integration

Implemented in `src/desktop_buddy/animation/response_metadata.py` and connected through `InteractionController._finalize_user_chat_reply()` → `AnimationController.apply_response_metadata()`:
- `validate_response_metadata()` strictly verifies:
  1. Non-empty `characterId` equals active manifest `character_id` (blocks cross-character animations).
  2. `emotion` belongs to the 12 Phase 03 `VALID_EMOTIONS` set and `reaction` belongs to `VALID_REACTION_EVENTS`.
  3. `intensity` is finite numeric in `[0.0, 1.0]` (`bool`/`NaN` rejected) and `reactionTag` is bounded and free of control characters.
- `map_metadata_to_rig_reaction()` maps reactions and emotions (`gentle_empathy` → `comforting`, `curious_tilt` → `head_tilt`, `shy_blush` → `shy`, `excited_cheer` → `excited`, etc.), suppressing duplicate consecutive signatures and preserving default playback whenever metadata is absent.

## 5. Prototype Characters (`snowman` and `shinobu`)

Both prototypes live under `assets/prototypes/` (isolated from `assets/characters/`) and run on the identical renderer and animator with differences driven solely by Schema v2 manifest configuration and layer PNGs:
- **Snowman (`snowman`, "Snowball"):** Spherical snow torso & head, twig arms, carrot nose, red scarf + tail, blue earmuffs, `bouncy_chibi` profile (`idle_amplitude: 1.15`, `bounce_scale: 1.2`), Christmas Santa hat (`offset: [2.0, -4.0]`, `rotation: -6.0`, `replaces_slots: ["head_decoration"]`).
- **Shinobu (`shinobu`, "Shinobu"):** Layered chibi body, butterfly *haori* cloak, butterfly kimono sleeves, purple-tipped hair, violet anime eyes, butterfly *kanzashi*, `composed_grace` profile (`idle_amplitude: 0.72`, `bounce_scale: 0.65`), angled Santa hat (`offset: [-6.0, 5.0]`, `rotation: -10.0`, `scale: 0.94`).
