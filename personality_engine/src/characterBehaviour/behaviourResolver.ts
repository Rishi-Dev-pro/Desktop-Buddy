/**
 * Cached CharacterBehaviourResolver & animation-compatible CharacterResponseMetadata builder (Phase 03).
 */

import { getExpansionBehaviourPreset } from "./behaviourPresets.js";
import {
  createDefaultCharacterBehaviour,
  deepFreezeBehaviour,
  sanitizeBehaviourText,
  validateAndNormalizeCharacterBehaviour,
  validateResponseMetadata,
} from "./behaviourSchema.js";
import {
  normalizeCharacterId,
  type CharacterBehaviourConfig,
  type CharacterIdentity,
  type CharacterReactionEvent,
  type CharacterResponseMetadata,
  type DialoguePlan,
  type EmotionalCategory,
  type IntentAnalysis,
  type MoodState,
  type PersonalityProfile,
  type ResolvedCharacterBehaviour,
  type SafetyAssessment,
} from "../core/types.js";
import { hashPlanSeed } from "../response/responsePlanner.js";

const MAX_BEHAVIOUR_CACHE_ENTRIES = 64;
const SURPRISE_RE = /\b(?:whoa|wait what|seriously|no way|plot twist|unexpected|shocked)\b/i;

function computeSimpleHash(obj: unknown): string {
  const json = JSON.stringify(obj) ?? "";
  let h = 2166136261;
  for (let i = 0; i < json.length; i += 1) {
    h ^= json.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(36);
}

export class CharacterBehaviourResolver {
  private readonly cache = new Map<string, ResolvedCharacterBehaviour>();

  resolve(input: {
    characterId?: string | null;
    characterIdentity?: CharacterIdentity;
    profile: PersonalityProfile;
  }): ResolvedCharacterBehaviour {
    const rawCharId = input.characterId ?? input.characterIdentity?.characterId ?? "";
    const cleanId = normalizeCharacterId(rawCharId);
    const meta = input.characterIdentity?.behaviourMetadata;
    const hasCustomMeta = Boolean(meta && typeof meta === "object" && !Array.isArray(meta) && Object.keys(meta).length > 0);
    const metaHash = hasCustomMeta ? computeSimpleHash(meta) : "none";
    const cacheKey = `${cleanId ?? "legacy"}:${input.profile.id}:${metaHash}`;

    const cached = this.cache.get(cacheKey);
    if (cached) {
      return cached;
    }

    let resolved: ResolvedCharacterBehaviour;
    const preset = cleanId ? getExpansionBehaviourPreset(cleanId) : undefined;

    if (preset && !hasCustomMeta) {
      resolved = Object.freeze({
        config: preset,
        source: "expansion_preset",
        isActiveCharacterVoice: true,
        warnings: [],
      });
    } else if (hasCustomMeta && cleanId) {
      try {
        const baseForMerge = preset ?? createDefaultCharacterBehaviour(cleanId, input.profile, input.characterIdentity?.displayName);
        const { config, warnings } = validateAndNormalizeCharacterBehaviour(
          meta,
          cleanId,
          input.profile,
          input.characterIdentity?.displayName ?? baseForMerge.dialogue_identity.characterName,
        );
        // Preserve expansion preset voice depth when custom metadata only supplies minor manifest hints
        const finalConfig = preset ? mergePresetWithManifestHints(preset, config) : config;
        resolved = Object.freeze({
          config: deepFreezeBehaviour(finalConfig),
          source: preset ? "expansion_preset" : "custom_config",
          isActiveCharacterVoice: true,
          warnings,
        });
      } catch (err) {
        const fallback = preset ?? createDefaultCharacterBehaviour(cleanId, input.profile, input.characterIdentity?.displayName);
        resolved = Object.freeze({
          config: deepFreezeBehaviour(fallback),
          source: preset ? "expansion_preset" : "default_fallback",
          isActiveCharacterVoice: Boolean(preset),
          warnings: [err instanceof Error ? err.message : "Invalid custom behaviour metadata ignored."],
        });
      }
    } else {
      const targetId = cleanId ?? input.profile.id;
      const fallback = createDefaultCharacterBehaviour(
        targetId,
        input.profile,
        input.characterIdentity?.displayName,
      );
      resolved = Object.freeze({
        config: deepFreezeBehaviour(fallback),
        source: "default_fallback",
        isActiveCharacterVoice: false,
        warnings: [],
      });
    }

    if (this.cache.size >= MAX_BEHAVIOUR_CACHE_ENTRIES) {
      const oldestKey = this.cache.keys().next().value;
      if (oldestKey !== undefined) {
        this.cache.delete(oldestKey);
      }
    }
    this.cache.set(cacheKey, resolved);
    return resolved;
  }

  clearCache(): void {
    this.cache.clear();
  }
}

function mergePresetWithManifestHints(
  preset: CharacterBehaviourConfig,
  custom: CharacterBehaviourConfig,
): CharacterBehaviourConfig {
  return {
    ...preset,
    vocabulary_preferences: {
      ...preset.vocabulary_preferences,
      signatureExpressions: Array.from(
        new Set([
          ...preset.vocabulary_preferences.signatureExpressions,
          ...custom.vocabulary_preferences.signatureExpressions,
        ]),
      ).slice(0, 12),
      avoidPhrases: Array.from(
        new Set([
          ...preset.vocabulary_preferences.avoidPhrases,
          ...custom.vocabulary_preferences.avoidPhrases,
        ]),
      ).slice(0, 20),
    },
    forbidden_identity_claims: Array.from(
      new Set([...preset.forbidden_identity_claims, ...custom.forbidden_identity_claims]),
    ).slice(0, 20),
  };
}

export function resolveEmotionalCategory(input: {
  mood: MoodState;
  plan: DialoguePlan;
  intentAnalysis: IntentAnalysis;
  userMessage: string;
  safety: SafetyAssessment;
  behaviour: CharacterBehaviourConfig;
}): EmotionalCategory {
  const { mood, plan, intentAnalysis, userMessage, safety, behaviour } = input;
  const primary = intentAnalysis.primary.intent;

  if (safety.action !== "allow") {
    return mood.mood === "frustrated" ? "frustrated" : "calm";
  }
  if (plan.primaryAct === "celebrate_win" || (intentAnalysis.secondary.length === 0 && mood.mood === "excited")) {
    return "excited";
  }
  if (SURPRISE_RE.test(userMessage) && primary !== "frustration" && primary !== "emotional_support") {
    return "surprised";
  }
  if (primary === "compliment_affection") {
    if (behaviour.base_profile_id === "tsundere" || behaviour.communication_style.directness >= 0.88 && behaviour.communication_style.warmth < 0.5) {
      return "embarrassed";
    }
    if (mood.mood === "shy" || behaviour.dialogue_identity.characterName === "Yuki") {
      return "shy";
    }
    return "happy";
  }
  if (primary === "emotional_support" || mood.mood === "sad") {
    return mood.mood === "concerned" ? "concerned" : "sad";
  }
  if (primary === "frustration" || mood.mood === "frustrated") {
    return "frustrated";
  }
  if (mood.mood === "concerned") return "concerned";
  if (mood.mood === "sleepy" || primary === "goodbye") return "sleepy";
  if (mood.mood === "shy") return "shy";
  if (mood.mood === "playful" || primary === "joke_teasing") return "playful";
  if (mood.mood === "curious" || primary === "question" || plan.requiresClarification) return "curious";
  if (mood.mood === "happy" || primary === "greeting") return "happy";
  return "calm";
}

export function buildCharacterResponseMetadata(input: {
  behaviour: CharacterBehaviourConfig;
  mood: MoodState;
  plan: DialoguePlan;
  intentAnalysis: IntentAnalysis;
  userMessage: string;
  safety: SafetyAssessment;
}): CharacterResponseMetadata {
  const { behaviour, mood, plan, intentAnalysis, userMessage, safety } = input;
  const emotion = resolveEmotionalCategory({
    mood,
    plan,
    intentAnalysis,
    userMessage,
    safety,
    behaviour,
  });
  const entry = behaviour.emotional_expression[emotion];

  let reaction: CharacterReactionEvent = entry.reaction;
  if (safety.action !== "allow" || plan.primaryAct === "safety_boundary") {
    reaction = "safety_stepback";
  } else if (plan.primaryAct === "greeting") {
    reaction = behaviour.communication_style.expressivePacing < 0.35 ? "calm_listen" : "happy_greeting";
  } else if (plan.primaryAct === "celebrate_win") {
    reaction = "excited_cheer";
  } else if (plan.primaryAct === "validate_distress") {
    reaction = "gentle_empathy";
  }

  let reactionTag: string | undefined = undefined;
  const cid = behaviour.character_id;
  if (cid === "nezuko") {
    const tags = ["happy_hum", "protective_nod", "mischievous_peek", "warm_pat"];
    reactionTag =
      emotion === "sad" || emotion === "concerned"
        ? "protective_nod"
        : emotion === "playful"
          ? "mischievous_peek"
          : tags[hashPlanSeed(plan.seedKey, 2)]!;
  } else if (cid === "obanai" && emotion === "embarrassed") {
    reactionTag = "guarded_deflect";
  } else if (cid === "shinobu" && (emotion === "playful" || plan.primaryAct === "banter_or_affection")) {
    reactionTag = "poised_tease";
  } else if (cid === "giyu" && emotion === "calm") {
    reactionTag = "still_water";
  } else if (cid === "holly" && reaction === "clumsy_stumble") {
    reactionTag = "jingle_oops";
  }

  const baseIntensity = Number.isFinite(mood.intensity) ? mood.intensity : 0.65;
  const scaled = Math.max(0.15, Math.min(1.0, (baseIntensity + entry.intensityScale) / 2));

  return validateResponseMetadata({
    characterId: sanitizeBehaviourText(cid, 48) || cid,
    emotion,
    expression: entry.expression,
    intensity: Number(scaled.toFixed(3)),
    reaction,
    ...(reactionTag ? { reactionTag } : {}),
  });
}
