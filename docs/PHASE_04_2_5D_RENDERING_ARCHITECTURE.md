# Phase 04 — 2.5D Character Rendering Architecture

## 1. Overview & Rendering Technology

Phase 04 introduces a lightweight, native **PySide6 (`QPainter` / `QTransform` / `QPixmap` / `QImage`)** layered 2.5D compositor for Desktop Buddy, designed for ordinary integrated GPUs / CPU software rasterization with zero OpenGL, QML, browser, 3D, or ML dependencies.

The existing flat PNG/GIF frame renderer inside `BuddySurface` (`set_frame`) and `AnimationPlayer` remains completely intact so Schema v1 packs and the five existing built-in companions (`default_buddy`, `byte`, `bubbles`, `boo`, `cutie_gadhi`) continue running unmodified through the legacy path.

## 2. Dual-Path Renderer Selection

```mermaid
flowchart TD
    M[CharacterManifest loaded] --> Q{rig.render_mode == 'layered_2_5d'<br/>and RigAssetBundle non-empty?}
    Q -- No --> LEGACY[Legacy AnimationPlayer + flat PNG/GIF]
    Q -- Yes --> RIG[RigAnimationPlayer + CharacterRigDefinition]
    LEGACY --> FRAME[AnimationController.frame_ready]
    RIG --> POSE[AnimationController.pose_ready + rig_bundle_changed]
    FRAME --> BS[BuddySurface.paintEvent]
    POSE --> BS
    BS --> CHECK{has_layered_rig?}
    CHECK -- Yes --> R25[RigRenderer.render -> QPainter parent-child layers + FX]
    CHECK -- No --> RFLAT[Scaled QPixmap + math FX]
```

- **Renderer Selection:** `AnimationController` inspects `CharacterAssetLoader.load_rig_bundle(manifest)` during `start()` and `switch_character()`. When valid layered rig assets load, it activates `RigAnimationPlayer` and clears legacy frame state cleanly; when `rig` is absent, `render_mode != "layered_2_5d"`, or rig assets fail to load, it deactivates the rig and runs the legacy `AnimationPlayer`.
- **Composite Snapshot Support:** `AnimationController.current_pixmap()` calls `RigRenderer.render_to_pixmap()` when a 2.5D rig is active so system tray icons and `ChatWindow` header avatars automatically display the active 2.5D character without special-case UI code.

## 3. Logical Coordinate System & Aspect Scaling

- **Logical Rig Canvas:** `256 × 256` logical pixels (configurable via `rig.logical_width` and `rig.logical_height`).
- **Ground Anchor:** `(128, 232)` (`rig.anchor_ground`), centering the character cleanly with top margin headroom for tall accessories (Santa hats, kanzashi, antlers, halos).
- **Y-Down Screen Kinematics:** `+X` right, `+Y` down, clockwise rotation in degrees around per-part `pivot: [px, py]`.
- **Window Independence:** `BuddySurface.render_rect()` maps logical rig dimensions onto any buddy widget size (`128×128`, `160×160`, `256×256`, `320×200`) through `compute_centered_aspect_rect()`, scaling uniformly via `Qt.AspectRatioMode.KeepAspectRatio` without distorting proportions.

## 4. Compositor Execution (`RigRenderer`)

Implemented in `src/desktop_buddy/animation/rig_renderer.py`:
1. Computes logical-to-widget viewport scaling (`viewport_tf = translate(left + fx_dx, top + fx_dy) * scale(scale_x, scale_y)`).
2. Collects visible permanent rig parts (excluding any slots hidden by active accessory `replaces_slots`, e.g. Snowman's earmuffs when wearing a Santa hat) and visible attached accessories.
3. Resolves facial layer variants (`eyes`, `eyebrows`, `mouth`, `cheeks`) from `pose.variant_overrides` with graceful fallback to `default_variant` / `image_path` (missing optional layers are skipped without crashing).
4. Sorts draw calls stably by `(z, layer_kind, id)` and paints using each part's fresh world `QTransform` and `opacity`.
5. Renders procedural interaction particles (`_paint_fx_particles`) cleanly over the composited character when `reduced_visual_effects` is `False`.

## 5. Performance Summary

Measured offscreen on the active Phase 04 implementation:
- **160 × 160 active continuous `talking` render (300 frames, Christmas hat mounted):** `6.095 ms` median (`7.258 ms` P95) — comfortably within a `33 ms` (~30 FPS) active frame budget.
- **Process RSS:** `53.05 MB` baseline → `63.35 MB` after 40 rapid `snowman`/`shinobu` switches → `63.85 MB` after 300 rendered frames.
- **Settled Idle / Sleeping / Reduced Motion (`0 Hz`):** `RigAnimationPlayer` halts its `33 ms` tick timer completely when settled in `idle`, `sleeping`, hidden, or `reduced_visual_effects=True`, waking via a single-shot scheduler only for brief blinks/micro-pulses.
