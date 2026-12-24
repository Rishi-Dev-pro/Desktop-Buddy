/**
 * Schema validation and backward-compatible normalization for PersonalityProfile JSON definitions.
 */

import {
  TRAIT_KEYS,
  type BehaviouralBoundaries,
  type BehaviouralPreferences,
  type DialoguePatternConfig,
  type HumourStyle,
  type MoodName,
  type MoodTendencyConfig,
  type PersonalityProfile,
  type ResponseLengthPreference,
  type TraitWeights,
  type VocabularyPreferences,
} from "../core/types.js";

export class ProfileValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ProfileValidationError";
  }
}

const VALID_RESPONSE_LENGTHS = new Set<ResponseLengthPreference>(["short", "medium", "expressive"]);
const VALID_HUMOUR_STYLES = new Set<HumourStyle>(["warm", "witty", "dry", "chaotic", "gentle", "deadpan"]);
const VALID_MOODS = new Set<MoodName>([
  "happy",
  "excited",
  "curious",
  "calm",
  "shy",
  "sleepy",
  "bored",
  "sad",
  "playful",
  "concerned",
  "frustrated",
]);

export const DEFAULT_EXTENDED_TRAITS: TraitWeights = {
  affection: 0.6,
  warmth: 0.65,
  playfulness: 0.55,
  teasing: 0.35,
  shyness: 0.35,
  sarcasm: 0.2,
  energy: 0.55,
  confidence: 0.58,
  empathy: 0.72,
  curiosity: 0.62,
  expressiveness: 0.6,
};

export const DEFAULT_BEHAVIOURAL_PREFERENCES: BehaviouralPreferences = {
  prioritizeEmpathyOnDistress: true,
  avoidTeasingWhenFrustrated: true,
  allowPlayfulBanter: true,
  adaptToFamiliarity: true,
  preferConciseRepliesWhenBusy: true,
};

function assertNonEmptyString(value: unknown, fieldName: string): string {
  if (typeof value !== "string" || !value.trim()) {
    throw new ProfileValidationError(`Profile missing or invalid required string field '${fieldName}'.`);
  }
  return value.trim();
}

function validateOptionalUnit(value: unknown, fieldName: string, fallback: number): number {
  if (value === undefined || value === null) {
    return fallback;
  }
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 1) {
    throw new ProfileValidationError(`Field '${fieldName}' must be a finite number in [0, 1].`);
  }
  return Number(value.toFixed(3));
}

function normalizeStringList(value: unknown, fallback: string[] = []): string[] {
  if (!Array.isArray(value)) {
    return [...fallback];
  }
  return value.map((item) => String(item ?? "").trim()).filter(Boolean);
}

function inferExtendedTraitFallback(
  rawTraits: Record<string, unknown>,
  key: keyof TraitWeights,
): number {
  const getNum = (k: string, def: number) =>
    typeof rawTraits[k] === "number" && Number.isFinite(rawTraits[k]) ? (rawTraits[k] as number) : def;

  if (key === "confidence") {
    const shy = getNum("shyness", 0.35);
    return Number(Math.max(0.15, Math.min(0.95, 1 - shy * 0.65)).toFixed(3));
  }
  if (key === "empathy") {
    const warm = getNum("warmth", 0.65);
    const aff = getNum("affection", 0.6);
    return Number(Math.max(0.25, Math.min(0.98, warm * 0.65 + aff * 0.35)).toFixed(3));
  }
  if (key === "curiosity") {
    const play = getNum("playfulness", 0.55);
    const eng = getNum("energy", 0.55);
    return Number(Math.max(0.25, Math.min(0.95, play * 0.55 + eng * 0.4)).toFixed(3));
  }
  if (key === "expressiveness") {
    const eng = getNum("energy", 0.55);
    const play = getNum("playfulness", 0.55);
    return Number(Math.max(0.2, Math.min(0.98, eng * 0.6 + play * 0.4)).toFixed(3));
  }
  return DEFAULT_EXTENDED_TRAITS[key];
}

export function validateAndNormalizeProfile(rawInput: unknown, isCustom = false): PersonalityProfile {
  if (!rawInput || typeof rawInput !== "object" || Array.isArray(rawInput)) {
    throw new ProfileValidationError("Personality profile payload must be a JSON object.");
  }

  const raw = rawInput as Record<string, unknown>;
  const id = assertNonEmptyString(raw.id, "id").toLowerCase();
  if (!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(id)) {
    throw new ProfileValidationError(`Profile id '${id}' contains unsupported characters.`);
  }

  const name = assertNonEmptyString(raw.name, "name");
  const displayName = assertNonEmptyString(raw.displayName, "displayName");
  const identity = assertNonEmptyString(raw.identity, "identity");
  const tone = assertNonEmptyString(raw.tone, "tone");

  const schemaVer = raw.schemaVersion === undefined ? 1 : Number(raw.schemaVersion);
  if (!Number.isInteger(schemaVer) || schemaVer < 1 || schemaVer > 2) {
    throw new ProfileValidationError(`Unsupported profile schemaVersion: ${String(raw.schemaVersion)}`);
  }

  if (!raw.traits || typeof raw.traits !== "object" || Array.isArray(raw.traits)) {
    throw new ProfileValidationError(`Profile '${id}' missing required 'traits' object.`);
  }
  const rawTraits = raw.traits as Record<string, unknown>;
  const traits = {} as TraitWeights;
  for (const key of TRAIT_KEYS) {
    const fallback = inferExtendedTraitFallback(rawTraits, key);
    traits[key] = validateOptionalUnit(rawTraits[key], `traits.${key}`, fallback);
  }

  const responseLengthRaw = String(raw.responseLength ?? "medium").trim() as ResponseLengthPreference;
  const responseLength: ResponseLengthPreference = VALID_RESPONSE_LENGTHS.has(responseLengthRaw)
    ? responseLengthRaw
    : "medium";

  const humourRaw = raw.humourStyle;
  let humourStyle: HumourStyle = "warm";
  if (humourRaw !== undefined) {
    const cand = String(humourRaw).trim() as HumourStyle;
    if (!VALID_HUMOUR_STYLES.has(cand)) {
      throw new ProfileValidationError(`Invalid humourStyle '${String(humourRaw)}' in profile '${id}'.`);
    }
    humourStyle = cand;
  } else if (traits.sarcasm >= 0.6) {
    humourStyle = "dry";
  } else if (traits.energy >= 0.85 && traits.playfulness >= 0.85) {
    humourStyle = "chaotic";
  } else if (traits.energy <= 0.35) {
    humourStyle = "gentle";
  }

  const conversationalInitiative = validateOptionalUnit(
    raw.conversationalInitiative,
    "conversationalInitiative",
    Number((traits.curiosity * 0.55 + traits.energy * 0.25).toFixed(3)),
  );
  const emotionalResponsiveness = validateOptionalUnit(
    raw.emotionalResponsiveness,
    "emotionalResponsiveness",
    Number((traits.empathy * 0.65 + traits.warmth * 0.35).toFixed(3)),
  );

  const rawVocab = (raw.vocabularyPreferences ?? {}) as Record<string, unknown>;
  const vocabularyPreferences: VocabularyPreferences = {
    openers: normalizeStringList(rawVocab.openers, ["Hey!"]),
    affectionateTerms: normalizeStringList(rawVocab.affectionateTerms, ["{user_name}"]),
    fillers: normalizeStringList(rawVocab.fillers, []),
    actionEmotes: normalizeStringList(rawVocab.actionEmotes, []),
    avoidPhrases: normalizeStringList(rawVocab.avoidPhrases, ["how may i assist you today", "as an ai"]),
  };

  const rawPatterns = (raw.dialoguePatterns ?? {}) as Record<string, unknown>;
  const maxSentRaw = rawPatterns.maxSentences;
  const maxSentences =
    typeof maxSentRaw === "number" && Number.isFinite(maxSentRaw) && maxSentRaw >= 1
      ? Math.min(6, Math.round(maxSentRaw))
      : responseLength === "short"
        ? 2
        : 3;

  const dialoguePatterns: DialoguePatternConfig = {
    questionProbability: validateOptionalUnit(rawPatterns.questionProbability, "dialoguePatterns.questionProbability", 0.3),
    maxSentences,
    softeners: normalizeStringList(rawPatterns.softeners, []),
    teaseTags: normalizeStringList(rawPatterns.teaseTags, []),
    warmClosings: normalizeStringList(rawPatterns.warmClosings, []),
  };

  const rawBoundaries = (raw.boundaries ?? {}) as Record<string, unknown>;
  const boundaries: BehaviouralBoundaries = {
    nonExplicitRomantic: rawBoundaries.nonExplicitRomantic !== false,
    respectStopRequests: rawBoundaries.respectStopRequests !== false,
    avoidEmotionalDependency: rawBoundaries.avoidEmotionalDependency !== false,
    neverInventMemories: rawBoundaries.neverInventMemories !== false,
    calmOnHostility: rawBoundaries.calmOnHostility !== false,
  };

  const rawPrefs = (raw.behaviouralPreferences ?? {}) as Record<string, unknown>;
  const behaviouralPreferences: BehaviouralPreferences = {
    prioritizeEmpathyOnDistress:
      rawPrefs.prioritizeEmpathyOnDistress !== undefined
        ? Boolean(rawPrefs.prioritizeEmpathyOnDistress)
        : DEFAULT_BEHAVIOURAL_PREFERENCES.prioritizeEmpathyOnDistress,
    avoidTeasingWhenFrustrated:
      rawPrefs.avoidTeasingWhenFrustrated !== undefined
        ? Boolean(rawPrefs.avoidTeasingWhenFrustrated)
        : DEFAULT_BEHAVIOURAL_PREFERENCES.avoidTeasingWhenFrustrated,
    allowPlayfulBanter:
      rawPrefs.allowPlayfulBanter !== undefined
        ? Boolean(rawPrefs.allowPlayfulBanter)
        : DEFAULT_BEHAVIOURAL_PREFERENCES.allowPlayfulBanter,
    adaptToFamiliarity:
      rawPrefs.adaptToFamiliarity !== undefined
        ? Boolean(rawPrefs.adaptToFamiliarity)
        : DEFAULT_BEHAVIOURAL_PREFERENCES.adaptToFamiliarity,
    preferConciseRepliesWhenBusy:
      rawPrefs.preferConciseRepliesWhenBusy !== undefined
        ? Boolean(rawPrefs.preferConciseRepliesWhenBusy)
        : DEFAULT_BEHAVIOURAL_PREFERENCES.preferConciseRepliesWhenBusy,
  };

  const rawMood = (raw.moodTendency ?? {}) as Record<string, unknown>;
  const pickMood = (val: unknown, def: MoodName): MoodName => {
    const str = String(val ?? def).trim() as MoodName;
    return VALID_MOODS.has(str) ? str : def;
  };
  const moodTendency: MoodTendencyConfig = {
    baselineMood: pickMood(rawMood.baselineMood, "calm"),
    fallbackMood: pickMood(rawMood.fallbackMood, "calm"),
    affectionMood: pickMood(rawMood.affectionMood, "happy"),
    playMood: pickMood(rawMood.playMood, "playful"),
    shyOnCompliment: Boolean(rawMood.shyOnCompliment ?? traits.shyness >= 0.55),
  };

  if (!raw.responses || typeof raw.responses !== "object" || Array.isArray(raw.responses)) {
    throw new ProfileValidationError(`Profile '${id}' missing required 'responses' map.`);
  }
  const cleanResponses: PersonalityProfile["responses"] = {};
  for (const [key, lines] of Object.entries(raw.responses as Record<string, unknown>)) {
    const cleanedLines = normalizeStringList(lines, []);
    if (cleanedLines.length > 0) {
      cleanResponses[key as keyof PersonalityProfile["responses"]] = cleanedLines;
    }
  }
  if (Object.keys(cleanResponses).length === 0) {
    throw new ProfileValidationError(`Profile '${id}' must define at least one response list.`);
  }

  return {
    schemaVersion: schemaVer,
    id,
    name,
    displayName,
    identity,
    tone,
    traits,
    conversationalInitiative,
    humourStyle,
    emotionalResponsiveness,
    responseLength,
    vocabularyPreferences,
    dialoguePatterns,
    boundaries,
    behaviouralPreferences,
    moodTendency,
    responses: cleanResponses,
    custom: Boolean(isCustom || raw.custom),
  };
}
