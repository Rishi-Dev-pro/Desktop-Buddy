# PHASE 16A — Known Limitations & Scope Notes

1. **Phase 16B Motion Lore & Animations Deferred**:
   - Per Phase 16 consolidation, Demon Slayer-specific drag reactions (such as height fear, tsundere center preference, or character-specific fast-drag complaints) and custom drag animation clips are intentionally excluded from Phase 16A.
   - `MotionReactionInterface.register_behavior_hook(character_id, hook)` provides the clean runtime seam for Phase 16B without modifying drag sensing or gate logic.

2. **Cursor Sampling Scope**:
   - Motion tracking operates solely on `BuddyWindow` Qt mouse events (`mousePressEvent`, `mouseMoveEvent`, `mouseReleaseEvent`) during left-button window drags; global OS cursor tracking or background mouse hooks are intentionally avoided for privacy and battery efficiency.

3. **Spontaneous Initiative Boundaries**:
   - Spontaneous dialogue ticks remain gated behind `spontaneous_dialogue_enabled`, `proactive_interactions_enabled`, non-quiet `interaction_preference`, non-sleeping/non-inactive user state, Focus/Busy/DND/Quiet Hours suppression, and visual idle micro-action coordination.

4. **Packaging & Releases Untouched**:
   - Installer specs, release manifests, PyInstaller configuration, and Git history were not altered in Phase 16A.
