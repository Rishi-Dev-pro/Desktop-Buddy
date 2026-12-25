# Phase 16B — Known Limitations & Scope Boundaries

1. **Deterministic Pattern & Motion Sensing Only**
   - Motion detection tracks pointer/window drag trajectories (`DesktopMotionTracker`) rather than OS-wide cursor snooping or computer vision; characters only sense movement when dragged or relocated by the user.
   - Companion voice lines remain deterministic and offline-only (`ONLINE_INTELLIGENCE_LOCKED = true`), selecting and realizing lines safely through the TypeScript `PersonalityEngine` (or Python offline fallback when Node is unavailable).

2. **Original 5 Built-in Companions Intentionally Excluded**
   - `default_buddy` (Mochi), `byte`, `bubbles`, `boo`, and `cutie_gadhi` intentionally return `None` from `get_character_motion_profile` and retain their pre-Phase-16B sprite behavior and personality separation without Demon Slayer traits or `motion_*` rig clips.

3. **2.5D Rig Limb Constraints**
   - Expansion characters share articulated `body`, `head`, `arm_left`, `arm_right`, `hair_back`, `tail`/`wings`/`halo`, and seasonal attachment transforms; because hands are not separately rigged fingers, expressive motion relies on cohesive multi-part silhouette arcs, expression switching (`12` face variants), and timing curves rather than skeletal inverse kinematics.

4. **Offscreen Test & Software-Rasterizer Timing Environment**
   - PySide6 UI, multi-monitor normalization, and rig rendering verification ran under `QT_QPA_PLATFORM=offscreen` with synthetic `ScreenBounds` geometry for secondary scaled monitors; interactive desktop dragging across heterogeneous physical DPI monitors in an active Explorer session was not live-tested in this headless verification pass.
   - Because `QT_QPA_PLATFORM=offscreen` renders layered 2.5D sprites on CPU software rasterization, `tests/test_phase04_2_5d_rig_and_animation.py::test_idle_timer_discipline_performance_and_visual_demo` measured `8.279 ms` (full suite) / `8.622 ms` (isolated) against its fixed `< 8.0 ms` composite loop assertion. Isolated timing confirms animation evaluation (`advance_ms`) takes `0.25 ms` median while untouched `RigRenderer.render` software scaling takes ~`8–9.8 ms` under current CPU clock/load.
