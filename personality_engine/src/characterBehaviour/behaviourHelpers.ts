/**
 * Shared typed factory helpers for constructing compact, validated 13-character behaviour presets.
 */

import {
  EMOTIONAL_CATEGORIES,
  CHARACTER_BEHAVIOUR_SCHEMA_VERSION,
} from "./behaviourSchema.js";
import type {
  CharacterBehaviourConfig,
  CharacterEmotionExpressionEntry,
  EmotionalCategory,
} from "../core/types.js";

export type EmotionSeed = Partial<Record<EmotionalCategory, Partial<CharacterEmotionExpressionEntry>>>;

const FALLBACK_EMOTIONS: Record<EmotionalCategory, CharacterEmotionExpressionEntry> = {
  happy: { expression: "warm_smile", reaction: "warm_wave", intensityScale: 0.75, toneHint: "warm", moodLines: ["Right here feeling glad beside your screen, {user_name}."] },
  excited: { expression: "bright_sparkle", reaction: "excited_cheer", intensityScale: 0.88, toneHint: "lively", moodLines: ["Spirits are way up right now, {user_name}!"] },
  calm: { expression: "soft_steady", reaction: "calm_listen", intensityScale: 0.55, toneHint: "calm", moodLines: ["Feeling calm and steady beside your work, {user_name}."] },
  curious: { expression: "head_tilt", reaction: "curious_tilt", intensityScale: 0.65, toneHint: "curious", moodLines: ["Feeling curious about how your day is unfolding, {user_name}."] },
  shy: { expression: "soft_blush", reaction: "shy_blush", intensityScale: 0.62, toneHint: "shy", moodLines: ["Feeling a touch shy keeping quiet company here, {user_name}."] },
  embarrassed: { expression: "flustered_glance", reaction: "shy_blush", intensityScale: 0.72, toneHint: "embarrassed", moodLines: ["Caught a bit off guard over here, {user_name}."] },
  sad: { expression: "downcast_soft", reaction: "gentle_empathy", intensityScale: 0.6, toneHint: "sad", moodLines: ["Feeling quiet and gentle beside you, {user_name}."] },
  concerned: { expression: "attentive_concern", reaction: "gentle_empathy", intensityScale: 0.72, toneHint: "concerned", moodLines: ["Checking in gently—feeling a bit concerned for your pace, {user_name}."] },
  frustrated: { expression: "tense_focus", reaction: "calm_listen", intensityScale: 0.65, toneHint: "frustrated", moodLines: ["Keeping steady with you when things push back, {user_name}."] },
  surprised: { expression: "wide_eyes", reaction: "curious_tilt", intensityScale: 0.78, toneHint: "surprised", moodLines: ["Did not see that twist coming, {user_name}!"] },
  sleepy: { expression: "drowsy_blink", reaction: "sleepy_blink", intensityScale: 0.42, toneHint: "sleepy", moodLines: ["Drifting along gently and feeling a bit sleepy, {user_name}..."] },
  playful: { expression: "playful_grin", reaction: "mischievous_grin", intensityScale: 0.78, toneHint: "playful", moodLines: ["In a light, playful mood beside your corner, {user_name}!"] },
};

export function buildEmotionExpressions(overrides: EmotionSeed): Record<EmotionalCategory, CharacterEmotionExpressionEntry> {
  const out = {} as Record<EmotionalCategory, CharacterEmotionExpressionEntry>;
  for (const em of EMOTIONAL_CATEGORIES) {
    const base = FALLBACK_EMOTIONS[em];
    const ov = overrides[em];
    out[em] = {
      expression: ov?.expression ?? base.expression,
      reaction: ov?.reaction ?? base.reaction,
      intensityScale: ov?.intensityScale ?? base.intensityScale,
      toneHint: ov?.toneHint ?? base.toneHint,
      moodLines: ov?.moodLines?.length ? ov.moodLines : base.moodLines,
    };
  }
  return out;
}

export function defineBehaviourPreset(
  cfg: Omit<CharacterBehaviourConfig, "schemaVersion">,
): CharacterBehaviourConfig {
  return {
    schemaVersion: CHARACTER_BEHAVIOUR_SCHEMA_VERSION,
    ...cfg,
  };
}
