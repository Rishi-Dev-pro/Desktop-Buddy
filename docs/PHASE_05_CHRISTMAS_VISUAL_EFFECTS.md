# Phase 05 — Christmas Visual Effects

## 1. Lightweight Vector Effects Engine

Environmental seasonal effects are implemented in `src/desktop_buddy/seasonal/effects.py` via `SeasonalEffectsEngine`, `EnvironmentalEffectConfig`, and `SeasonalParticle` using pure CPU `QPainter` vector primitives (`drawEllipse`, `drawLine`, `QPainterPath`)—no video loops, GIFs, shaders, OpenGL, or heavy particle sprites are used.

### Supported Presets (`VALID_EFFECT_PRESETS`)
| Preset | Motion & Depth | Particle Type | Base Opacity | Primary / Secondary Colors |
|---|---|---|---|---|
| `none` | Inactive (`0` particles) | — | `0.0` | — |
| `gentle_snow` | Downward drift (`16–32 px/s`) | Soft haloed snowflakes + crisp crystal glints on large foreground flakes | `0.82` | `#FFFFFF` / `#E0F2FE` |
| `floating_snowflakes` | Slow drifting (`9–18 px/s`, wide sway) | Soft snowflakes tuned for calm characters | `0.72` | `#FFFFFF` / character secondary accent |
| `festive_sparkle` | Gently rising (`-16` to `-7 px/s`) | 4-point star shimmer | `0.78` | character accent / `#FDE68A` |
| `festive_glimmer` | Subtle downward glow (`6–14 px/s`) | Compact cool shimmer | `0.66` | character secondary / `#F8FAFC` |

To preserve readability over bright desktop backgrounds and light-colored companions (such as `snowman`), snow particles render with a subtle translucent `#64748B` contrast halo (`alpha // 3`) beneath crisp white/ice cores.

## 2. Strict Resource & Timer Discipline

- **Hard Particle Cap:** `MAX_SEASONAL_PARTICLES = 28` enforced inside `SeasonalEffectsEngine.configure()` alongside clamped speed/size/opacity/intensity parameters. Default preset allocations stay between `8` and `15` particles.
- **Zero Background Cost When Inactive (`0 Hz`):** `BuddySurface._env_fx_timer` (`33 ms` / ~30 FPS) runs **only** when `SeasonalEffectsEngine.is_active()` is `True`, the widget is visible (`hideEvent` stops it, `showEvent` resumes if active), and seasonal effects are not paused.
- **Immediate Shutdown on Deactivation or Reduced Effects:** Enabling `reduced_seasonal_effects` or global `reduced_visual_effects`, or disabling snowfall/Christmas mode, calls `SeasonalEffectsEngine.clear()`, removes all particles immediately, and halts `_env_fx_timer`.
- **Smooth Resize & Edge Wrapping:** `BuddySurface.resizeEvent()` rescales particle coordinates proportionally inside `SeasonalEffectsEngine.resize(w, h)`; `step(dt_ms)` clamps delta-time (`<= 0.25 s`) and wraps/respawns flakes at viewport boundaries so window scaling (`128×128`, `160×160`, `256×256`, `320×200`) never leaves orphaned particles.

## 3. Seasonal Animation Variations

`SeasonalThemeManager.apply_animation_variation()` applies small, reversible personality-aligned motion refinements (`SeasonalAnimationVariation`) on top of each character's `RigAnimationProfile` without modifying `base_profile` or breaking Phase 03 metadata compatibility (`happy`, `curious`, `head_tilt`, `waving`, `nodding`, `excited`, `calm`, `hopping`):

- Energetic companions (`snowman`, `mitsuri`, `ginger`, `peppermint`, `holly`) gain slightly livelier bounce and cheerful seasonal head/arm deltas.
- Composed companions (`shinobu`, `obanai`, `giyu`, `lumi`) keep restrained motion scaling (`0.75–0.95` amplitude/bounce) so seasonal flair never contradicts character temperament.
- Disabling Christmas mode (or enabling reduced seasonal/visual effects) restores the exact unmodified `base_profile`.
