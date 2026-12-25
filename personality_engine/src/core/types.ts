/**
 * Shared immutable TypeScript schemas for the Desktop Buddy Personality Engine (Phase 12).
 */

export const BASE_TRAIT_KEYS = [
  "affection",
  "warmth",
  "playfulness",
  "teasing",
  "shyness",
  "sarcasm",
  "energy",
] as const;

export const EXTENDED_TRAIT_KEYS = [
  "confidence",
  "empathy",
  "curiosity",
  "expressiveness",
] as const;

export const TRAIT_KEYS = [...BASE_TRAIT_KEYS, ...EXTENDED_TRAIT_KEYS] as const;

export type TraitKey = (typeof TRAIT_KEYS)[number];

export type TraitWeights = Record<TraitKey, number>;

export type HumourStyle = "warm" | "witty" | "dry" | "chaotic" | "gentle" | "deadpan";

export type IntentName =
  | "greeting"
  | "goodbye"
  | "casual_conversation"
  | "question"
  | "joke_teasing"
  | "compliment_affection"
  | "emotional_support"
  | "frustration"
  | "romantic_roleplay"
  | "playful_suggestive_banter"
  | "character_request"
  | "topic_change"
  | "unknown";

import type {
  DurableCommunicationStyle,
  EffectiveCommunicationStyle,
} from "../context/communicationStyleTracker.js";

export type MoodName =
  | "happy"
  | "excited"
  | "curious"
  | "calm"
  | "shy"
  | "sleepy"
  | "bored"
  | "sad"
  | "playful"
  | "concerned"
  | "frustrated";

export type AnimationStateName =
  | "idle"
  | "happy"
  | "excited"
  | "sad"
  | "thinking"
  | "sleeping"
  | "talking"
  | "typing"
  | "watching"
  | "listening"
  | "hugging"
  | "walking";

export type ResponseLengthPreference = "short" | "medium" | "expressive";

export type RelationshipTier =
  | "stranger_new"
  | "acquainted"
  | "comfortable"
  | "close_companion";

export interface VocabularyPreferences {
  openers: string[];
  affectionateTerms: string[];
  fillers: string[];
  actionEmotes: string[];
  avoidPhrases: string[];
}

export interface DialoguePatternConfig {
  questionProbability: number;
  maxSentences: number;
  softeners: string[];
  teaseTags: string[];
  warmClosings: string[];
}

export interface BehaviouralBoundaries {
  nonExplicitRomantic: boolean;
  respectStopRequests: boolean;
  avoidEmotionalDependency: boolean;
  neverInventMemories: boolean;
  calmOnHostility: boolean;
}

export interface BehaviouralPreferences {
  prioritizeEmpathyOnDistress: boolean;
  avoidTeasingWhenFrustrated: boolean;
  allowPlayfulBanter: boolean;
  adaptToFamiliarity: boolean;
  preferConciseRepliesWhenBusy: boolean;
}

export interface MoodTendencyConfig {
  baselineMood: MoodName;
  fallbackMood: MoodName;
  affectionMood: MoodName;
  playMood: MoodName;
  shyOnCompliment: boolean;
}

export interface PersonalityProfile {
  schemaVersion: number;
  id: string;
  name: string;
  displayName: string;
  identity: string;
  tone: string;
  traits: TraitWeights;
  conversationalInitiative: number;
  humourStyle: HumourStyle;
  emotionalResponsiveness: number;
  responseLength: ResponseLengthPreference;
  vocabularyPreferences: VocabularyPreferences;
  dialoguePatterns: DialoguePatternConfig;
  boundaries: BehaviouralBoundaries;
  behaviouralPreferences: BehaviouralPreferences;
  moodTendency: MoodTendencyConfig;
  responses: Partial<
    Record<
      | IntentName
      | "proactive_checkin"
      | "proactive_curiosity"
      | "proactive_affection"
      | "reconnected"
      | "busy_confirmed"
      | "unknown_fallback"
      | "boundary_stepback"
      | "boundary_non_explicit",
      string[]
    >
  >;
  custom?: boolean;
}

export interface TraitConflictWarning {
  code: string;
  message: string;
}

export interface MixCompositionReport {
  baseProfileId: string;
  secondaryProfileId: string | null;
  blendRatio: number;
  dominantTraits: TraitKey[];
  appliedOverrides: Partial<TraitWeights>;
  humourStyleSelected: HumourStyle;
  compatibilityScore: number;
  warnings: TraitConflictWarning[];
  summary: string;
}

export const CHARACTER_ID_RE = /^[a-z0-9][a-z0-9_-]{0,47}$/;

const RESERVED_WINDOWS_DEVICE_IDS = new Set([
  "con",
  "prn",
  "aux",
  "nul",
  ...Array.from({ length: 9 }, (_, i) => `com${i + 1}`),
  ...Array.from({ length: 9 }, (_, i) => `lpt${i + 1}`),
]);

export function normalizeCharacterId(raw?: string | null): string | null {
  if (typeof raw !== "string") {
    return null;
  }
  const cleaned = raw.trim().toLowerCase();
  if (!cleaned || !CHARACTER_ID_RE.test(cleaned) || RESERVED_WINDOWS_DEVICE_IDS.has(cleaned)) {
    return null;
  }
  return cleaned;
}

export interface RelationshipState {
  profileId: string;
  characterId?: string;
  familiarity: number;
  trust: number;
  comfort: number;
  affection: number;
  sharedInteractions: number;
  positiveMoments: number;
  sharedTopics: string[];
  tier: RelationshipTier;
  updatedAt: string;
  sessionCount?: number;
  sessionStartAt?: string;
  sessionLastInteractionAt?: string;
  sessionTurns?: number;
  sessionMeaningfulTurns?: number;
  sessionStartFamiliarity?: number;
}

export interface RelationshipStoreSnapshot {
  schemaVersion: number;
  characters?: Record<string, RelationshipState>;
  profiles: Record<string, RelationshipState>;
  legacyProfiles?: Record<string, RelationshipState>;
  updatedAt: string;
}

export type ConversationalMove =
  | "acknowledgment"
  | "follow_up"
  | "correction"
  | "recall_question"
  | "elaboration"
  | "clarification_request"
  | "topic_change"
  | "greeting"
  | "farewell"
  | "boundary_request"
  | "question"
  | "statement";

export type PolarityScope =
  | "affirmed"
  | "negated"
  | "double_negated"
  | "stopped_or_removed";

export interface ClauseInterpretation {
  clauseText: string;
  clauseIndex: number;
  contrastiveWeight: number;
  polarity: PolarityScope;
  negatedTokens: string[];
  intent: IntentName;
  confidence: number;
  move: ConversationalMove;
}

export interface IntentContextLink {
  linkedToPreviousTurn: boolean;
  linkedSubject?: string | null;
  interpretationNote?: string | null;
}

export interface IntentMatch {
  intent: IntentName;
  confidence: number;
  signals: string[];
}

export interface CompanionQueryInfo {
  kind: "relational_check" | "preference_choice" | "opinion_question";
  subject?: string;
  options?: [string, string];
}

export interface IntentAnalysis {
  primary: IntentMatch;
  secondary: IntentMatch[];
  allMatches: IntentMatch[];
  lowConfidence: boolean;
  topicHint: string | null;
  conversationalMoves: ConversationalMove[];
  primaryMove: ConversationalMove;
  clauses: ClauseInterpretation[];
  negatedCues: string[];
  isAmbiguous: boolean;
  ambiguityReason?: string | null;
  contextLink?: IntentContextLink;
  companionQuery?: CompanionQueryInfo;
  hinglishDetected?: boolean;
  trailingStyleConstraint?: "short" | "detailed" | "example" | "code_only" | "no_questions" | null;
}

export type EpistemicStatus =
  | "confirmed_fact"
  | "tentative"
  | "assumption"
  | "superseded"
  | "missing";

export type EntityKind =
  | "project"
  | "technology"
  | "issue"
  | "person"
  | "pet"
  | "item"
  | "topic"
  | "event"
  | "activity";

export type FactCategory =
  | "project"
  | "activity"
  | "learning"
  | "preference"
  | "problem_issue"
  | "person_pet"
  | "goal"
  | "event";

export interface MemoryFact {
  id: string;
  category: FactCategory;
  key: string;
  subject: string;
  value: string;
  canonicalValue: string;
  entityKind: EntityKind;
  epistemicStatus: EpistemicStatus;
  sourceTurn: number;
  createdAt?: string;
  updatedAt: string;
  lastReferencedAt?: string;
  active: boolean;
  supersededById?: string;
  confidence?: number;
  provenance?: string;
  relativeTime?: string;
  isTemporary?: boolean;
  expiresAt?: string;
}

export interface TrackedEntity {
  id: string;
  label: string;
  canonicalLabel: string;
  kind: EntityKind;
  epistemicStatus: EpistemicStatus;
  firstTurn: number;
  lastTurn: number;
  mentionCount: number;
  active: boolean;
}

export interface MemoryPreference {
  id: string;
  key: string;
  value: string;
  polarity: "prefer" | "avoid";
  epistemicStatus: EpistemicStatus;
  sourceTurn: number;
  createdAt?: string;
  updatedAt?: string;
  confidence?: number;
  provenance?: string;
  active: boolean;
}

export interface DurableMemoryFact {
  id: string;
  category: FactCategory;
  key: string;
  subject: string;
  value: string;
  canonicalValue: string;
  entityKind: EntityKind;
  epistemicStatus: EpistemicStatus;
  confidence: number;
  provenance: string;
  createdAt: string;
  updatedAt: string;
  lastReferencedAt: string;
  active: boolean;
  supersededById?: string;
  relativeTime?: string;
  isTemporary?: boolean;
  expiresAt?: string;
}

export interface DurableMemoryPreference {
  id: string;
  key: string;
  value: string;
  polarity: "prefer" | "avoid";
  epistemicStatus: EpistemicStatus;
  confidence: number;
  provenance: string;
  createdAt: string;
  updatedAt: string;
  active: boolean;
}

export interface DurableCorrectionRecord {
  id: string;
  key: string;
  previousFactId: string;
  previousValue: string;
  newFactId?: string;
  newValue: string;
  timestampUtc: string;
}

export interface CharacterCompanionMemoryBucket {
  updatedAt: string;
  facts: DurableMemoryFact[];
  preferences: DurableMemoryPreference[];
  correctionHistory: DurableCorrectionRecord[];
  communicationStyle?: DurableCommunicationStyle;
}

export interface CompanionMemoryStoreSnapshot {
  schemaVersion: number;
  updatedAt: string;
  characters?: Record<string, CharacterCompanionMemoryBucket>;
  legacyGlobalMemory?: CharacterCompanionMemoryBucket & { archivedAt?: string };
  facts: DurableMemoryFact[];
  preferences: DurableMemoryPreference[];
  correctionHistory: DurableCorrectionRecord[];
  communicationStyle?: DurableCommunicationStyle;
}

export interface CompanionMemoryItemSummary {
  id: string;
  itemType: "fact" | "preference";
  category: string;
  subject: string;
  value: string;
  epistemicStatus: EpistemicStatus;
  confidence: number;
  provenance: string;
  updatedAt: string;
  expiresAt?: string;
  isTemporary?: boolean;
  active: boolean;
}

export interface OpenQuestion {
  id: string;
  text: string;
  topic: string;
  relatedEntities: string[];
  askedTurn: number;
  resolved: boolean;
  resolvedTurn?: number;
}

export interface CorrectionRecord {
  id: string;
  key: string;
  previousFactId: string;
  previousValue: string;
  newFactId?: string;
  newValue: string;
  turn: number;
  timestampUtc: string;
}

export interface ImmediateTurnFrame {
  turnNumber: number;
  userMessageSanitized: string;
  primaryIntent: IntentName;
  secondaryIntents: IntentName[];
  isQuestion: boolean;
  hasUncertaintyMarker: boolean;
  lastBuddyQuestion: string | null;
  lastBuddyTopic: string | null;
  referencedEntitiesInTurn: string[];
  activeSubTopic: string | null;
  temporarySituation: string;
}

export interface StructuredSessionMemory {
  facts: MemoryFact[];
  entities: TrackedEntity[];
  preferences: MemoryPreference[];
  openQuestions: OpenQuestion[];
  correctionHistory: CorrectionRecord[];
}

export interface RollingCompressionSummary {
  evictedTurnCount: number;
  topicTimeline: string[];
  archivedFactHighlights: string[];
  resolvedThreadCount: number;
  unresolvedCarryover: string[];
  summaryText: string;
}

export interface ReferenceResolution {
  hasReferenceCue: boolean;
  cueText: string | null;
  requestedKind: EntityKind | "any" | "recall";
  status: "none" | "resolved" | "ambiguous" | "missing";
  resolvedEntity: TrackedEntity | null;
  resolvedFact: MemoryFact | null;
  candidates: Array<{ label: string; kind: EntityKind; epistemicStatus: EpistemicStatus }>;
  epistemicStatus: EpistemicStatus;
  explanation: string;
}

export interface ContextTurn {
  speaker: "user" | "buddy";
  text: string;
  turnNumber?: number;
  intent?: IntentName;
  topic?: string;
  timestampUtc: string;
}

export interface ActiveConversationThread {
  topic: string;
  subTopic: string | null;
  goal: string | null;
  lastConceptId: string | null;
  lastConceptLabel: string | null;
  offeredOptions: string[];
  selectedOption: string | null;
  pendingQuestion: string | null;
  lastCorrection: { from: string; to: string; turn: number } | null;
  updatedTurn: number;
}

export interface ContextSnapshot {
  recentTurns: ContextTurn[];
  currentTopic: string;
  previousTopic: string | null;
  topicHistory: string[];
  topicChanged: boolean;
  interactionCount: number;
  lastCategory: string | null;
  recentOutputs: string[];
  compactSummary?: string | null;
  immediateFrame?: ImmediateTurnFrame | null;
  activeThread?: ActiveConversationThread | null;
  structuredMemory?: StructuredSessionMemory;
  rollingSummary?: RollingCompressionSummary;
  lastReferenceResolution?: ReferenceResolution | null;
  repetition?: RepetitionDimensionSnapshot;
  communicationStyle?: EffectiveCommunicationStyle;
}

export interface RepetitionDimensionSnapshot {
  recentOpenings: string[];
  recentReactionTags: string[];
  recentEmotionPatterns: string[];
  recentHumourTags: string[];
  recentQuestionEndings: boolean[];
  recentQuestionStems: string[];
  recentSuggestionTags: string[];
  recentAdviceTags: string[];
  recentFollowUpBehaviours: string[];
  recentActSignatures: string[];
  recentPersonalityTags: string[];
  recentTwoTurnSignatures: string[];
  recentStrategies?: string[];
}

export interface MoodState {
  mood: MoodName;
  intensity: number;
  reason: string;
  source: string;
  updatedAt: string;
  decayedFrom?: MoodName | null;
}

export interface SafetyAssessment {
  allowed: boolean;
  action:
    | "allow"
    | "respect_stop"
    | "soft_redirect_explicit"
    | "ground_dependency"
    | "calm_boundary"
    | "honest_identity";
  flags: string[];
  boundaryNote: string | null;
  suppressHumorForSafety?: boolean;
}

export interface OnlineProviderConfig {
  enabled: boolean;
  providerName: string;
  requiresUserConsent: boolean;
  userConsentGranted: boolean;
  allowHistoryTransmission: boolean;
  timeoutMs: number;
  fallbackToOffline: boolean;
  model?: string;
  endpointUrl?: string;
  maxCasualTokens?: number;
  maxDetailedTokens?: number;
  temperature?: number;
  maxRequestsPerMinute?: number;
  maxDailyRequests?: number;
}

export interface OnlineProviderResponse {
  used: boolean;
  text: string | null;
  providerName: string;
  reason: string;
  model?: string;
  totalTokens?: number;
  latencyMs?: number;
  detailRequested?: boolean;
}

export interface OnlineProviderGenerateInput {
  userMessage: string;
  profile: PersonalityProfile;
  mood: MoodState;
  context: ContextSnapshot;
  relationship?: RelationshipState;
  intentAnalysis?: IntentAnalysis;
  userName?: string;
  buddyDisplayName?: string;
  signal?: AbortSignal;
}

export interface OnlineProviderInterface {
  readonly config: OnlineProviderConfig;
  isAvailable(): boolean;
  generate(input: OnlineProviderGenerateInput): Promise<OnlineProviderResponse>;
}

export type EmotionalCategory =
  | "happy"
  | "excited"
  | "calm"
  | "curious"
  | "shy"
  | "embarrassed"
  | "sad"
  | "concerned"
  | "frustrated"
  | "surprised"
  | "sleepy"
  | "playful";

export type CharacterReactionEvent =
  | "happy_greeting"
  | "warm_wave"
  | "excited_cheer"
  | "gentle_empathy"
  | "calm_listen"
  | "curious_tilt"
  | "shy_blush"
  | "playful_smirk"
  | "dry_glare"
  | "sleepy_blink"
  | "proud_nod"
  | "affection_sparkle"
  | "mischievous_grin"
  | "clumsy_stumble"
  | "quiet_presence"
  | "safety_stepback";

export interface CharacterResponseMetadata {
  characterId: string;
  emotion: EmotionalCategory;
  expression: string;
  intensity: number;
  reaction: CharacterReactionEvent;
  reactionTag?: string;
}

export interface CharacterEmotionExpressionEntry {
  expression: string;
  reaction: CharacterReactionEvent;
  intensityScale: number;
  toneHint: string;
  moodLines: string[];
}

export interface CharacterBehaviourConfig {
  schemaVersion: number;
  character_id: string;
  base_profile_id: string;
  dialogue_identity: {
    characterName: string;
    voiceSignature: string;
    archetypeNote: string;
  };
  communication_style: {
    formality: number;
    warmth: number;
    conciseness: number;
    directness: number;
    playfulness: number;
    expressivePacing: number;
  };
  vocabulary_preferences: {
    preferredTerms: string[];
    openers: string[];
    softeners: string[];
    affectionateTerms: string[];
    signatureExpressions: string[];
    avoidPhrases: string[];
  };
  sentence_patterns: {
    punctuationStyle: "calm" | "crisp" | "warm" | "animated" | "hesitant" | "playful";
    questionCadence: number;
    maxSentencesCap: number;
    allowExclamations: boolean;
  };
  humour_style: {
    style: HumourStyle | "mischievous" | "adventure";
    celebrations: string[];
    lightQuips: string[];
    humorTriggerNotes: string;
  };
  emotional_expression: Record<EmotionalCategory, CharacterEmotionExpressionEntry>;
  conversational_initiative: {
    initiativeLevel: number;
    checkins: string[];
    followUpQuestions: string[];
    topicPivots: string[];
    warmClosings: string[];
    preferenceChoiceVibe: {
      preferWarmOrTea: boolean;
      teaReason: string;
      coffeeReason: string;
    };
  };
  affection_expression: Record<RelationshipTier, string[]>;
  empathy_style: {
    sad: string[];
    tired: string[];
    frustrated: string[];
    multiActFixAndFail: string[];
  };
  teasing_style: {
    playfulBanter: string[];
    praiseReactions: string[];
    mildTeaseTags: string[];
  };
  response_length: ResponseLengthPreference;
  greeting_behaviour: {
    initial: string[];
    returning: string[];
    quiet: string[];
  };
  farewell_behaviour: string[];
  acknowledgement_behaviour: {
    neutral: string[];
    laugh: string[];
  };
  disagreement_behaviour: {
    correction: string[];
    clarify: string[];
    missingInfo: string[];
    unknownFallback: string[];
  };
  apology_behaviour: string[];
  encouragement_behaviour: string[];
  silence_behaviour: string[];
  special_mannerisms: {
    identitySelfIntro: string[];
    identityAppearance: string[];
    explainPrefix: string;
    calmExplainPrefix: string;
    dedupTails: string[];
    boundaryStepback: string[];
    boundaryRedirect: string[];
    boundaryHostile: string[];
    nonVerbalPrefixPool?: string[];
  };
  forbidden_identity_claims: string[];
  example_dialogues: Array<{ user: string; assistant: string }>;
}

export interface ResolvedCharacterBehaviour {
  config: CharacterBehaviourConfig;
  source: "expansion_preset" | "custom_config" | "default_fallback";
  isActiveCharacterVoice: boolean;
  warnings: string[];
}

export interface CharacterIdentity {
  characterId: string;
  displayName: string;
  description?: string;
  tagline?: string;
  artStyle?: string;
  isBuiltin?: boolean;
  behaviourMetadata?: Record<string, unknown>;
}

export interface ProcessMessageInput {
  userMessage: string;
  userName?: string;
  buddyDisplayName?: string;
  characterId?: string;
  characterIdentity?: CharacterIdentity;
  profileId?: string;
  hadUnanswered?: boolean;
  isBusy?: boolean;
  recentMessages?: string[];
  nowIso?: string;
  seed?: string | number;
  elapsedMinutesSinceLastTurn?: number;
  conversationMode?: "offline" | "online";
  newSession?: boolean;
  persistMemory?: boolean;
}

export type PlannedAct =
  | "safety_boundary"
  | "acknowledge_minimal"
  | "clarify_ambiguity"
  | "admit_missing_info"
  | "answer_memory_recall"
  | "confirm_correction"
  | "validate_distress"
  | "celebrate_win"
  | "explain_topic"
  | "companion_question"
  | "followup_elaboration"
  | "react_multi_act"
  | "banter_or_affection"
  | "warm_checkin"
  | "greeting"
  | "farewell";

export type PlannedResponseLength = "minimal" | "short" | "medium" | "explanatory";

export type EmotionalStance =
  | "calm_empathy"
  | "gentle_reassurance"
  | "warm_affection"
  | "shy_flustered"
  | "playful_banter"
  | "dry_deadpan"
  | "high_energy_hype"
  | "sleepy_cozy"
  | "calm_boundary"
  | "grounded_neutral";

export type DialogueStrategy =
  | "direct_answer"
  | "concise_technical"
  | "honest_offline_limit"
  | "gentle_presence"
  | "humour_free_comfort"
  | "selective_callback"
  | "respect_silence"
  | "clear_topic_reset"
  | "conversational_checkin";

export type EmotionNuance =
  | "self_blame"
  | "embarrassed"
  | "lonely"
  | "disappointed"
  | "pride_win"
  | "overwhelmed"
  | "angry_frustrated"
  | "tired_calm"
  | "confused"
  | "excited_nervous"
  | "frustrated_joking"
  | "embarrassed_playful"
  | "sad_distraction"
  | "proud_masked"
  | "resigned_uncertain"
  | "quiet_happy"
  | "neutral";

export type SupportGoal =
  | "listen"
  | "encourage"
  | "help_solve"
  | "ask_what_happened"
  | "give_space"
  | "balance_light";

export type ExplanationFormat = "brief" | "standard" | "step_by_step" | "example" | "code_only";

export type StructuralOrder =
  | "direct_first"
  | "empathy_first"
  | "observe_first"
  | "action_first"
  | "quiet_brief";

export interface DialoguePlan {
  primaryAct: PlannedAct;
  secondaryActs: PlannedAct[];
  dialogueStrategy?: DialogueStrategy;
  emotionNuance?: EmotionNuance;
  supportGoal?: SupportGoal;
  explanationFormat?: ExplanationFormat;
  structuralOrder?: StructuralOrder;
  resolvedConceptId?: string | null;
  multiIntentAck?: string | null;
  memoryCallbackFact?: { subject: string; value: string; epistemicStatus: EpistemicStatus } | null;
  externalLimitTopic?: string | null;
  groundedFactsUsed: Array<{ subject: string; value: string; epistemicStatus: EpistemicStatus }>;
  uncertainFactsFlagged: Array<{ subject: string; value: string; epistemicStatus: EpistemicStatus }>;
  unresolvedOrMissingTarget: string | null;
  ambiguousCandidates: string[];
  emotionalStance: EmotionalStance;
  targetLength: PlannedResponseLength;
  maxSentences: number;
  shouldAskFollowUpQuestion: boolean;
  requiresClarification: boolean;
  suppressHumour: boolean;
  isExplanatory: boolean;
  isMinimalAck: boolean;
  suppressTheatricalIdentity: boolean;
  activeSubTopic: string | null;
  seedKey: string;
  communicationStyle?: EffectiveCommunicationStyle;
  unresolvedTopicHint?: string | null;
  priorityHierarchy?: readonly string[];
  characterBehaviour?: ResolvedCharacterBehaviour;
  variationHints?: {
    avoidOpeningKeys: string[];
    avoidReactionTags: string[];
    avoidSuggestionTags: string[];
    avoidAdviceTags: string[];
    avoidHumourTags: string[];
    avoidQuestionStems: string[];
    avoidFollowUpBehaviours: string[];
    avoidPersonalityTags: string[];
    recentActSignatures: string[];
    preferNonQuestionClosure: boolean;
    allowNaturalRepetitionReason: string | null;
  };
}

export type GroundingFailureReason =
  | "unsupported_memory_claim"
  | "invented_personal_info"
  | "fabricated_past_conversation"
  | "unsupported_technical_assertion"
  | "false_action_claim"
  | "identity_inconsistency"
  | "contradicts_known_fact"
  | "assumption_presented_as_confirmed"
  | "missed_ambiguity_clarification"
  | "safety_guard_violation";

export interface GroundingValidationResult {
  passed: boolean;
  recoveryUsed: boolean;
  failureReasons: GroundingFailureReason[];
  blockedCategory: string | null;
  detail: string;
}

export interface EngineReply {
  text: string;
  profileId: string;
  characterId?: string;
  characterBehaviourId?: string;
  displayName: string;
  primaryIntent: IntentName;
  secondaryIntents: IntentMatch[];
  confidence: number;
  conversationalMoves?: ConversationalMove[];
  primaryMove?: ConversationalMove;
  isAmbiguousIntent?: boolean;
  dialoguePlanSummary?: {
    primaryAct: PlannedAct;
    secondaryActs: PlannedAct[];
    targetLength: PlannedResponseLength;
    emotionalStance: EmotionalStance;
    suppressHumour: boolean;
    shouldAskFollowUpQuestion: boolean;
  };
  responseMetadata?: CharacterResponseMetadata;
  grounding?: GroundingValidationResult;
  mood: MoodName;
  moodIntensity: number;
  preferredAnimation: AnimationStateName;
  visualFeedback: string;
  topic: string;
  topicChanged: boolean;
  safetyAction: SafetyAssessment["action"];
  safetyFlags: string[];
  relationship: {
    familiarity: number;
    trust: number;
    comfort: number;
    affection: number;
    tier: RelationshipTier;
    sharedInteractions: number;
  };
  onlineProviderUsed: boolean;
  offlineFallbackUsed: boolean;
  replySource: "offline_engine" | "groq_online";
  fallbackReason?: string | null;
  apiUsage?: {
    used: boolean;
    model?: string;
    totalTokens?: number;
    latencyMs?: number;
  };
  traitWarnings: TraitConflictWarning[];
  compositionSummary?: string;
  latencyMs: number;
}

export type InteractionEventKind =
  | "click"
  | "repeated_click"
  | "click_cool_off"
  | "pet_gentle"
  | "pet_repeated"
  | "pet_long"
  | "pet_paused"
  | "pet_ended"
  | "hug"
  | "play"
  | "spontaneous_greeting"
  | "spontaneous_curious"
  | "spontaneous_attention"
  | "spontaneous_playful"
  | "spontaneous_idle_remark"
  | "motion_pickup"
  | "motion_gentle"
  | "motion_fast"
  | "motion_sudden_stop"
  | "motion_repeated_drag"
  | "motion_height_nervous"
  | "motion_height_relief"
  | "motion_position_preferred"
  | "motion_position_uncomfortable"
  | "motion_dizzy"
  | "motion_recovery"
  | "motion_attention_seek";

export interface MotionDialogueContext {
  motionEventType?: string;
  intensity?: string;
  direction?: string;
  screenRegion?: string;
  heightRatio?: number;
  previousReaction?: string;
  motionStyle?: string;
  capabilities?: {
    fearOfHeights?: boolean;
    attentionSeeking?: boolean;
    centrePreference?: boolean;
    cornerPreference?: boolean;
    dizzyReaction?: boolean;
    playfulMovement?: boolean;
    embarrassmentResponse?: boolean;
    preferredScreenPosition?: string;
  };
}

export interface InteractionEventInput {
  eventType: InteractionEventKind | string;
  userName?: string;
  buddyDisplayName?: string;
  characterId?: string;
  characterIdentity?: CharacterIdentity;
  profileId?: string;
  interactionCount?: number;
  streakCount?: number;
  petDurationSeconds?: number;
  motionContext?: MotionDialogueContext;
  isBusy?: boolean;
  isQuietPreference?: boolean;
  recentMessages?: string[];
  nowIso?: string;
  seed?: string | number;
}

export interface InteractionEventReply {
  text: string;
  eventType: string;
  profileId: string;
  characterId?: string;
  characterBehaviourId?: string;
  displayName: string;
  mood: MoodName;
  moodIntensity: number;
  preferredAnimation: AnimationStateName;
  visualFeedback: string;
  responseMetadata?: CharacterResponseMetadata;
  relationship: {
    familiarity: number;
    trust: number;
    comfort: number;
    affection: number;
    tier: RelationshipTier;
    sharedInteractions: number;
  };
  groundingPassed: boolean;
  safetyAction: SafetyAssessment["action"];
  onlineProviderUsed: boolean;
  offlineFallbackUsed: boolean;
  replySource: "offline_engine";
  latencyMs: number;
}
