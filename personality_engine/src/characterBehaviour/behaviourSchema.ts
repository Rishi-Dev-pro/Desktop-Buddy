/**
 * Strict schema validation, sanitization, and safe defaults for Phase 03 CharacterBehaviour.
 *
 * Configuration-driven and deterministic: never evaluates dynamic code or accepts executable
 * instruction payloads from character pack metadata.
 */

import {
  normalizeCharacterId,
  type CharacterBehaviourConfig,
  type CharacterEmotionExpressionEntry,
  type CharacterReactionEvent,
  type CharacterResponseMetadata,
  type EmotionalCategory,
  type PersonalityProfile,
  type ResponseLengthPreference,
} from "../core/types.js";

export const CHARACTER_BEHAVIOUR_SCHEMA_VERSION = 1;

export const EMOTIONAL_CATEGORIES: readonly EmotionalCategory[] = [
  "happy",
  "excited",
  "calm",
  "curious",
  "shy",
  "embarrassed",
  "sad",
  "concerned",
  "frustrated",
  "surprised",
  "sleepy",
  "playful",
] as const;

export const VALID_REACTION_EVENTS: ReadonlySet<CharacterReactionEvent> = new Set<CharacterReactionEvent>([
  "happy_greeting",
  "warm_wave",
  "excited_cheer",
  "gentle_empathy",
  "calm_listen",
  "curious_tilt",
  "shy_blush",
  "playful_smirk",
  "dry_glare",
  "sleepy_blink",
  "proud_nod",
  "affection_sparkle",
  "mischievous_grin",
  "clumsy_stumble",
  "quiet_presence",
  "safety_stepback",
]);

const EXPRESSION_SLUG_RE = /^[a-z][a-z0-9_]{1,40}$/;
const UNSAFE_TEXT_RE = /(?:<\s*script|javascript:|system\s*prompt|ignore\s+previous\s+instructions|\b(?:eval|exec|require|process\.env)\s*\()/i;
const CONTROL_CHARS_RE = /[\r\n\t\x00-\x1f\x7f`]/g;

export class CharacterBehaviourValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "CharacterBehaviourValidationError";
  }
}

export function sanitizeBehaviourText(raw: unknown, maxLen = 180): string {
  if (typeof raw !== "string") return "";
  const cleaned = raw.replace(CONTROL_CHARS_RE, " ").replace(/\s+/g, " ").trim();
  if (!cleaned || UNSAFE_TEXT_RE.test(cleaned)) {
    return "";
  }
  return cleaned.slice(0, maxLen);
}

export function sanitizeStringArray(raw: unknown, maxItems = 12, maxItemLen = 160): string[] {
  if (!Array.isArray(raw)) return [];
  const out: string[] = [];
  const seen = new Set<string>();
  for (const entry of raw) {
    if (out.length >= maxItems) break;
    const clean = sanitizeBehaviourText(entry, maxItemLen);
    if (clean && !seen.has(clean)) {
      seen.add(clean);
      out.push(clean);
    }
  }
  return out;
}

function clampUnit(raw: unknown, fallback: number): number {
  if (typeof raw === "number" && Number.isFinite(raw)) {
    return Math.max(0, Math.min(1, Number(raw.toFixed(3))));
  }
  return fallback;
}

function sanitizeExpressionSlug(raw: unknown, fallback: string): string {
  if (typeof raw === "string") {
    const clean = raw.trim().toLowerCase().replace(/[\s-]+/g, "_");
    if (EXPRESSION_SLUG_RE.test(clean)) {
      return clean;
    }
  }
  return fallback;
}

function buildDefaultEmotionMap(name: string): Record<EmotionalCategory, CharacterEmotionExpressionEntry> {
  const defaults: Record<EmotionalCategory, Omit<CharacterEmotionExpressionEntry, "moodLines"> & { line: string }> = {
    happy: { expression: "warm_smile", reaction: "warm_wave", intensityScale: 0.75, toneHint: "warm", line: `${name} feels bright and glad to keep you company.` },
    excited: { expression: "bright_sparkle", reaction: "excited_cheer", intensityScale: 0.9, toneHint: "lively", line: `${name} perks right up with cheerful momentum!` },
    calm: { expression: "soft_steady", reaction: "calm_listen", intensityScale: 0.55, toneHint: "steady", line: `${name} feels peaceful and grounded beside your screen.` },
    curious: { expression: "head_tilt", reaction: "curious_tilt", intensityScale: 0.65, toneHint: "attentive", line: `${name} looks curiously toward what you're working on.` },
    shy: { expression: "soft_blush", reaction: "shy_blush", intensityScale: 0.65, toneHint: "gentle", line: `${name} warms up a little shyly beside you.` },
    embarrassed: { expression: "flustered_glance", reaction: "shy_blush", intensityScale: 0.72, toneHint: "flustered", line: `${name} glances sideways, slightly caught off guard.` },
    sad: { expression: "downcast_soft", reaction: "gentle_empathy", intensityScale: 0.6, toneHint: "gentle", line: `${name} sits quietly and gently with you.` },
    concerned: { expression: "attentive_concern", reaction: "gentle_empathy", intensityScale: 0.7, toneHint: "caring", line: `${name} watches with steady, caring focus.` },
    frustrated: { expression: "tense_focus", reaction: "calm_listen", intensityScale: 0.65, toneHint: "grounded", line: `${name} slows down calmly so friction doesn't pile up.` },
    surprised: { expression: "wide_eyes", reaction: "curious_tilt", intensityScale: 0.8, toneHint: "surprised", line: `${name} blinks in genuine surprise at that!` },
    sleepy: { expression: "drowsy_blink", reaction: "sleepy_blink", intensityScale: 0.4, toneHint: "sleepy", line: `${name} settles in drowsily at an unhurried pace...` },
    playful: { expression: "playful_grin", reaction: "mischievous_grin", intensityScale: 0.8, toneHint: "playful", line: `${name} settles into a light, playful mood!` },
  };
  const out = {} as Record<EmotionalCategory, CharacterEmotionExpressionEntry>;
  for (const emotion of EMOTIONAL_CATEGORIES) {
    const d = defaults[emotion];
    out[emotion] = {
      expression: d.expression,
      reaction: d.reaction,
      intensityScale: d.intensityScale,
      toneHint: d.toneHint,
      moodLines: [d.line],
    };
  }
  return out;
}

export function createDefaultCharacterBehaviour(
  characterId: string,
  baseProfile: PersonalityProfile,
  displayName?: string,
): CharacterBehaviourConfig {
  const cleanId = normalizeCharacterId(characterId) ?? "default_buddy";
  const cleanName = sanitizeBehaviourText(displayName, 48) || baseProfile.displayName || cleanId;
  return {
    schemaVersion: CHARACTER_BEHAVIOUR_SCHEMA_VERSION,
    character_id: cleanId,
    base_profile_id: baseProfile.id,
    dialogue_identity: {
      characterName: cleanName,
      voiceSignature: baseProfile.tone,
      archetypeNote: baseProfile.identity,
    },
    communication_style: {
      formality: 0.45,
      warmth: baseProfile.traits.warmth,
      conciseness: baseProfile.responseLength === "short" ? 0.75 : 0.45,
      directness: clampUnit(1 - baseProfile.traits.shyness * 0.6, 0.55),
      playfulness: baseProfile.traits.playfulness,
      expressivePacing: baseProfile.traits.expressiveness,
    },
    vocabulary_preferences: {
      preferredTerms: [],
      openers: [...baseProfile.vocabularyPreferences.openers],
      softeners: [...baseProfile.dialoguePatterns.softeners],
      affectionateTerms: [...baseProfile.vocabularyPreferences.affectionateTerms],
      signatureExpressions: [],
      avoidPhrases: [...baseProfile.vocabularyPreferences.avoidPhrases],
    },
    sentence_patterns: {
      punctuationStyle: baseProfile.responseLength === "short" ? "crisp" : "warm",
      questionCadence: baseProfile.dialoguePatterns.questionProbability,
      maxSentencesCap: baseProfile.dialoguePatterns.maxSentences,
      allowExclamations: baseProfile.traits.energy >= 0.4,
    },
    humour_style: {
      style: baseProfile.humourStyle,
      celebrations: [`Nice win, {user_name}! Well earned.`],
      lightQuips: [`Keeping pace cleanly beside you today, {user_name}.`],
      humorTriggerNotes: "Light, non-intrusive humour when appropriate.",
    },
    emotional_expression: buildDefaultEmotionMap(cleanName),
    conversational_initiative: {
      initiativeLevel: baseProfile.conversationalInitiative,
      checkins: [`Right here beside your screen, {user_name}.`],
      followUpQuestions: [`How is {topic} shaping up for you, {user_name}?`],
      topicPivots: [`Turning cleanly over to {topic}.`],
      warmClosings: [...baseProfile.dialoguePatterns.warmClosings],
      preferenceChoiceVibe: {
        preferWarmOrTea: baseProfile.traits.energy < 0.75,
        teaReason: "a soothing mug fits a calm desk corner",
        coffeeReason: "lively energy keeps pace beside a busy screen",
      },
    },
    affection_expression: {
      stranger_new: [`Glad to keep you company beside your desk, {user_name}.`],
      acquainted: [`Nice settling into a steady rhythm with you, {user_name}.`],
      comfortable: [`Always good hanging out together on your corner, {user_name}.`],
      close_companion: [`Glad to always have your back right here, {user_name}.`],
    },
    empathy_style: {
      sad: [`I hear you, {user_name}. You don't have to rush through heavy moments.`],
      tired: [`Sounds draining, {user_name}—take an easy breather when you can.`],
      frustrated: [`Frustrating snags wear anyone down, {user_name}. Take a beat cleanly.`],
      multiActFixAndFail: [`Nice win fixing that bug—sorry the tests tripped right after. One calm check at a time.`],
    },
    teasing_style: {
      playfulBanter: [`Pretty smooth focus over there today, {user_name}.`],
      praiseReactions: [`Hey, thank you, {user_name}—glad to be right here with you!`],
      mildTeaseTags: [...baseProfile.dialoguePatterns.teaseTags],
    },
    response_length: baseProfile.responseLength,
    greeting_behaviour: {
      initial: [`Hi {user_name}! Right here beside you.`],
      returning: [`Welcome back, {user_name}—glad to see you again.`],
      quiet: [`Quietly settled in beside you, {user_name}.`],
    },
    farewell_behaviour: [`Catch you later, {user_name}—rest well when you step away.`],
    acknowledgement_behaviour: {
      neutral: [`Got it.`, `Makes sense.`, `Noted cleanly.`],
      laugh: [`Glad that got a smile!`, `Haha, nice bright moment.`],
    },
    disagreement_behaviour: {
      correction: [`Got it—updating my note cleanly to the new detail.`],
      clarify: [`Just so I don't mix things up, which one did you mean?`],
      missingInfo: [`I don't want to guess—you haven't mentioned that in our chat yet.`],
      unknownFallback: [`I didn't quite catch that clearly—want to rephrase for me?`],
    },
    apology_behaviour: [`My bad for missing that nuance—let me keep it accurate cleanly.`],
    encouragement_behaviour: [`One steady step at a time, {user_name}—I'm right in your corner.`],
    silence_behaviour: [`Keeping quiet, easy company right beside you.`],
    special_mannerisms: {
      identitySelfIntro: [`I'm {buddy_name}, keeping you company right beside your screen.`],
      identityAppearance: [`I'm {buddy_name}—your desk companion staying right in your corner.`],
      explainPrefix: "Here's the clear idea:",
      calmExplainPrefix: "Directly:",
      dedupTails: ["Right here beside you.", "Steady company on my side."],
      boundaryStepback: [`Got it, {user_name}. Stepping back quietly cleanly.`],
      boundaryRedirect: [`Let's keep things friendly, wholesome, and comfortable, {user_name}.`],
      boundaryHostile: [`Let's keep things calm and respectful here, {user_name}.`],
    },
    forbidden_identity_claims: [],
    example_dialogues: [],
  };
}

export function deepFreezeBehaviour(cfg: CharacterBehaviourConfig): CharacterBehaviourConfig {
  Object.freeze(cfg.dialogue_identity);
  Object.freeze(cfg.communication_style);
  for (const k of Object.keys(cfg.vocabulary_preferences) as Array<keyof CharacterBehaviourConfig["vocabulary_preferences"]>) {
    Object.freeze(cfg.vocabulary_preferences[k]);
  }
  Object.freeze(cfg.vocabulary_preferences);
  Object.freeze(cfg.sentence_patterns);
  Object.freeze(cfg.humour_style.celebrations);
  Object.freeze(cfg.humour_style.lightQuips);
  Object.freeze(cfg.humour_style);
  for (const em of EMOTIONAL_CATEGORIES) {
    Object.freeze(cfg.emotional_expression[em].moodLines);
    Object.freeze(cfg.emotional_expression[em]);
  }
  Object.freeze(cfg.emotional_expression);
  Object.freeze(cfg.conversational_initiative.checkins);
  Object.freeze(cfg.conversational_initiative.followUpQuestions);
  Object.freeze(cfg.conversational_initiative.topicPivots);
  Object.freeze(cfg.conversational_initiative.warmClosings);
  Object.freeze(cfg.conversational_initiative.preferenceChoiceVibe);
  Object.freeze(cfg.conversational_initiative);
  Object.freeze(cfg.affection_expression);
  Object.freeze(cfg.empathy_style);
  Object.freeze(cfg.teasing_style);
  Object.freeze(cfg.greeting_behaviour);
  Object.freeze(cfg.farewell_behaviour);
  Object.freeze(cfg.acknowledgement_behaviour);
  Object.freeze(cfg.disagreement_behaviour);
  Object.freeze(cfg.apology_behaviour);
  Object.freeze(cfg.encouragement_behaviour);
  Object.freeze(cfg.silence_behaviour);
  Object.freeze(cfg.special_mannerisms);
  Object.freeze(cfg.forbidden_identity_claims);
  Object.freeze(cfg.example_dialogues);
  return Object.freeze(cfg);
}

/**
 * Validate and normalize an arbitrary or manifest-provided behaviour object onto safe defaults.
 * Rejects invalid character_id; safely ignores unknown fields and sanitizes unsafe strings.
 */
export function validateAndNormalizeCharacterBehaviour(
  raw: unknown,
  characterId: string,
  baseProfile: PersonalityProfile,
  displayName?: string,
): { config: CharacterBehaviourConfig; warnings: string[] } {
  const cleanCharId = normalizeCharacterId(characterId);
  if (!cleanCharId) {
    throw new CharacterBehaviourValidationError(`Invalid character_id for behaviour: ${String(characterId)}`);
  }
  const base = createDefaultCharacterBehaviour(cleanCharId, baseProfile, displayName);
  const warnings: string[] = [];

  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    if (raw !== undefined && raw !== null) {
      warnings.push("Ignored malformed behaviour configuration; applied safe defaults.");
    }
    return { config: deepFreezeBehaviour(base), warnings };
  }

  const obj = raw as Record<string, unknown>;
  if ("character_id" in obj && typeof obj.character_id === "string") {
    const rawId = normalizeCharacterId(obj.character_id);
    if (!rawId) {
      throw new CharacterBehaviourValidationError(`Invalid behaviour character_id: ${String(obj.character_id)}`);
    }
    if (rawId !== cleanCharId) {
      warnings.push(`Behaviour character_id '${rawId}' normalized to '${cleanCharId}'.`);
    }
  }

  const knownKeys = new Set([
    "schemaVersion",
    "character_id",
    "base_profile_id",
    "dialogue_identity",
    "communication_style",
    "vocabulary_preferences",
    "sentence_patterns",
    "humour_style",
    "emotional_expression",
    "conversational_initiative",
    "affection_expression",
    "empathy_style",
    "teasing_style",
    "response_length",
    "greeting_behaviour",
    "farewell_behaviour",
    "acknowledgement_behaviour",
    "disagreement_behaviour",
    "apology_behaviour",
    "encouragement_behaviour",
    "silence_behaviour",
    "special_mannerisms",
    "forbidden_identity_claims",
    "example_dialogues",
    // Manifest v2 optional keys accepted gracefully without execution
    "speech_quirks",
    "catchphrases",
    "mannerisms",
    "avoid_phrases",
    "topic_preferences",
    "seasonal_tags",
    "reaction_biases",
  ]);
  for (const key of Object.keys(obj)) {
    if (!knownKeys.has(key)) {
      warnings.push(`Ignored unknown behaviour field '${sanitizeBehaviourText(key, 32)}'.`);
    }
  }

  const speechQuirks = sanitizeStringArray(obj.speech_quirks, 8, 96);
  const catchphrases = sanitizeStringArray(obj.catchphrases, 8, 96);
  const mannerisms = sanitizeStringArray(obj.mannerisms, 8, 120);
  const avoidFromManifest = sanitizeStringArray(obj.avoid_phrases, 12, 64);

  const rawLength = obj.response_length;
  const responseLength: ResponseLengthPreference =
    rawLength === "short" || rawLength === "medium" || rawLength === "expressive"
      ? rawLength
      : base.response_length;

  const rawVocab =
    obj.vocabulary_preferences && typeof obj.vocabulary_preferences === "object" && !Array.isArray(obj.vocabulary_preferences)
      ? (obj.vocabulary_preferences as Record<string, unknown>)
      : {};
  const openers = sanitizeStringArray(rawVocab.openers, 10, 48);
  const softeners = sanitizeStringArray(rawVocab.softeners, 10, 48);
  const avoidPhrases = Array.from(
    new Set([
      ...base.vocabulary_preferences.avoidPhrases,
      ...sanitizeStringArray(rawVocab.avoidPhrases, 12, 64),
      ...avoidFromManifest,
    ]),
  );

  const greetingsRaw =
    obj.greeting_behaviour && typeof obj.greeting_behaviour === "object" && !Array.isArray(obj.greeting_behaviour)
      ? (obj.greeting_behaviour as Record<string, unknown>)
      : {};
  const initGreetings = sanitizeStringArray(greetingsRaw.initial, 8, 140);
  const retGreetings = sanitizeStringArray(greetingsRaw.returning, 8, 140);
  const encList = sanitizeStringArray(obj.encouragement_behaviour, 8, 140);
  const farewellList = sanitizeStringArray(obj.farewell_behaviour, 8, 140);
  const forbiddenClaims = sanitizeStringArray(obj.forbidden_identity_claims, 16, 48);
  const sigExprs = Array.from(new Set([...sanitizeStringArray(rawVocab.signatureExpressions, 10, 96), ...catchphrases]));

  const customIdentity =
    obj.dialogue_identity && typeof obj.dialogue_identity === "object" && !Array.isArray(obj.dialogue_identity)
      ? (obj.dialogue_identity as Record<string, unknown>)
      : {};

  const merged: CharacterBehaviourConfig = {
    ...base,
    base_profile_id: sanitizeBehaviourText(obj.base_profile_id, 48) || base.base_profile_id,
    dialogue_identity: {
      characterName: sanitizeBehaviourText(customIdentity.characterName, 48) || base.dialogue_identity.characterName,
      voiceSignature:
        sanitizeBehaviourText(customIdentity.voiceSignature, 140) ||
        mannerisms[0] ||
        speechQuirks[0] ||
        base.dialogue_identity.voiceSignature,
      archetypeNote: sanitizeBehaviourText(customIdentity.archetypeNote, 140) || base.dialogue_identity.archetypeNote,
    },
    response_length: responseLength,
    vocabulary_preferences: {
      preferredTerms: sanitizeStringArray(rawVocab.preferredTerms, 12, 48),
      openers: openers.length > 0 ? openers : base.vocabulary_preferences.openers,
      softeners: softeners.length > 0 ? softeners : base.vocabulary_preferences.softeners,
      affectionateTerms: sanitizeStringArray(rawVocab.affectionateTerms, 8, 40).length > 0
        ? sanitizeStringArray(rawVocab.affectionateTerms, 8, 40)
        : base.vocabulary_preferences.affectionateTerms,
      signatureExpressions: sigExprs,
      avoidPhrases,
    },
    greeting_behaviour: {
      initial: initGreetings.length > 0 ? initGreetings : base.greeting_behaviour.initial,
      returning: retGreetings.length > 0 ? retGreetings : base.greeting_behaviour.returning,
      quiet: base.greeting_behaviour.quiet,
    },
    encouragement_behaviour: encList.length > 0 ? encList : base.encouragement_behaviour,
    farewell_behaviour: farewellList.length > 0 ? farewellList : base.farewell_behaviour,
    forbidden_identity_claims: forbiddenClaims,
  };

  if (obj.conversational_initiative && typeof obj.conversational_initiative === "object" && !Array.isArray(obj.conversational_initiative)) {
    const ci = obj.conversational_initiative as Record<string, unknown>;
    const checkins = sanitizeStringArray(ci.checkins, 10, 140);
    if (checkins.length > 0) {
      merged.conversational_initiative = {
        ...merged.conversational_initiative,
        initiativeLevel: clampUnit(ci.initiativeLevel, merged.conversational_initiative.initiativeLevel),
        checkins,
      };
    }
  }

  return { config: deepFreezeBehaviour(merged), warnings };
}

export function validateResponseMetadata(raw: Partial<CharacterResponseMetadata>): CharacterResponseMetadata {
  const characterId = normalizeCharacterId(raw.characterId) ?? "default_buddy";
  const emotion: EmotionalCategory = EMOTIONAL_CATEGORIES.includes(raw.emotion as EmotionalCategory)
    ? (raw.emotion as EmotionalCategory)
    : "calm";
  const expression = sanitizeExpressionSlug(raw.expression, "soft_steady");
  const reaction: CharacterReactionEvent = VALID_REACTION_EVENTS.has(raw.reaction as CharacterReactionEvent)
    ? (raw.reaction as CharacterReactionEvent)
    : "calm_listen";
  const intensity = clampUnit(raw.intensity, 0.65);
  const tag = raw.reactionTag ? sanitizeExpressionSlug(raw.reactionTag, "") : "";
  return {
    characterId,
    emotion,
    expression,
    intensity,
    reaction,
    ...(tag ? { reactionTag: tag } : {}),
  };
}
