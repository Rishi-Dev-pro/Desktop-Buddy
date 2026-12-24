/**
 * Structured Dialogue Planning layer (P3).
 *
 * Bridges P1 (Multi-layer Context & References) and P2 (Negation-aware Multi-act Intents)
 * with active PersonalityProfile traits, MoodState, RelationshipState, and SafetyAssessment
 * before any surface phrasing is realized.
 */

import type {
  ContextSnapshot,
  DialoguePlan,
  DialogueStrategy,
  EmotionalStance,
  EmotionNuance,
  ExplanationFormat,
  IntentAnalysis,
  MoodState,
  PersonalityProfile,
  PlannedAct,
  PlannedResponseLength,
  ReferenceResolution,
  RelationshipState,
  ResolvedCharacterBehaviour,
  SafetyAssessment,
  SupportGoal,
} from "../core/types.js";
import { getCharacterPlanningDisposition, selectCharacterOrder } from "../characterBehaviour/characterPlannerProfiles.js";
import { normalizeMessyEnglish } from "../intent/textNormalizer.js";
import { detectExternalOrLiveLimit, resolveOfflineTechnicalConcept } from "./offlineKnowledge.js";

const CELEBRATION_RE =
  /\b(?:yay|woohoo|passed|finished|fixed|solved|celebrate|victory|got the job|nailed(?:\s+it|\s+the)?|crushed(?:\s+it|\s+the)?|finally did it|completed(?:\s+it|\s+the)?|pulled it off|compiled clean|shipped the fix|build green|got it working|made it work|proud of myself|solution worked|that worked|it works now|that fixed it)\b/i;
const TECHNICAL_OR_EXPLAIN_QUERY_RE =
  /\b(?:what(?:'s| is| about)\s+(?:a|an|the)?\s*(?:rust|macro|macros|borrow\s+checker|closure|closures|async|await|promise|generator|generators|typescript|interfaces?|type\s+alias|react|useeffect|usestate|hooks?|css|html|node|express|python|java|c\+\+|php|binary\s+search|big[\s-]?o|sql|index|http|rest|recursion|ownership|lifetime|pointer|mutex|compiler)|what about react|explain|how do(?:es)?\s+(?:a|an|the|it|they|that|typescript|react|python|rust|c\+\+|java|javascript|css|html|sql|git|binary\s+search|async|closures?|types?)|why\s+(?:is\s+the\s+second|does\s+the\s+second|keep\s+the\s+second|the\s+\w+)\s+(?:function|helper)|why\s+is\s+(?:a|an|the|this)\s+(?:interface|type|closure|index|promise|async|hook|effect|pointer)|difference between|differ from|what exactly is|compare\b|(?:just )?give (?:me )?(?:the )?code|code please|(?:give|show)(?:\s+me)?\s+(?:an?\s+)?(?:(?:small|tiny|short|quick)\s+)?example|start with interfaces)\b/i;
const NEGATIVE_HUMOUR_PREF_RE =
  /\b(?:don'?t|do not|didn'?t|dislike|hate|stop|quit|drop|skip|no(?:\s+more)?|not into|not a fan of|tired of)\b[^.!?\n]{0,36}\b(?:that\s+kind\s+of\s+)?(?:joke|jokes|joking|humor|humour|pun|puns|teasing|sarcasm|sarcastic|roast(?:ing)?)\b/i;
const TOPIC_RESET_RE =
  /\b(?:leave it|drop it|forget (?:that|it|what i said)|never\s*mind|let'?s talk about something else|new subject|start fresh|change the topic)\b/i;
const DETAILED_EXPLAIN_RE = /\b(?:in detail|step[\s-]by[\s-]step|deep dive|walkthrough|walk me through|with examples?|explain everything)\b/i;
const RESIGNED_UNCERTAIN_RE = /^(?:its fine whatever|it'?s fine whatever|whatever i guess|fine whatever|i guess whatever|meh whatever)[.!?]*$/i;
const CONVERSATION_CLOSURE_RE =
  /\b(?:gotta go|have to go|need to run|heading off|heading out|talk (?:to you )?later|catch you later|all set(?:,? thanks)?|that'?s all(?: for now)?|done for (?:today|now)|goodnight)\b/i;
const TASK_FOCUS_RE =
  /\b(?:need to focus|let me focus|heads down|focusing now|quiet work|deep work|no interruptions)\b/i;
const STOP_ASKING_RE = /\b(?:stop asking|quit asking|don'?t keep asking|stop checking in)\b/i;

export const PRIORITY_HIERARCHY: readonly string[] = [
  "safety_and_boundaries",
  "character_identity_and_grounding",
  "intent_and_explicit_instruction",
  "permanent_personality",
  "temporary_mood",
  "relationship_expression",
  "communication_style_preference",
  "response_variation",
];

const COMMON_ENGLISH_FUNCTION_RE =
  /\b(?:i|i'm|im|you|u|we|it|it's|my|the|a|an|to|at|in|on|out|up|off|for|with|and|or|just|back|still|almost|getting|making|taking|reading|writing|listening|working|trying|feeling|feelng|found|grabbing|checking|sorting|putting|having|hanging|chilling|staying|resting|relaxing|about|some|this|that|today|tday|tonight|now|here|there|good|nice|ready|slow|quiet|quietly|slowly|gently|calmly|tired|tirred|happy|okay|tbh|idk|hmm|nvm|brb|thx|pls|kinda|sorta|gonna|wanna|fine|really|fixd|buggg)\b/i;

const TEXT_SLANG_OR_TYPO_TOKENS = new Set([
  "tbh",
  "idk",
  "hmm",
  "hmmm",
  "nvm",
  "brb",
  "btw",
  "thx",
  "pls",
  "plz",
  "omg",
  "wtf",
  "smh",
  "tbf",
  "tday",
  "tdy",
  "tyvm",
  "np",
  "fr",
]);

function looksLikeGibberish(text: string): boolean {
  const cleaned = text.replace(/[^A-Za-z0-9\s']/g, " ").trim();
  if (!cleaned) return true;
  const words = cleaned.split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  if (/[bcdfghjklmnpqrstvwxz]{5,}/i.test(cleaned)) return true;
  // Detect top-row / random keyboard mash tokens >= 7 chars without real word boundaries or common bigrams
  if (words.some((w) => /^(?:pqowieuryt|qwertyuiop|asdfghjkl|zxcvbnm|plmoknij|blarg|zxqplm)/i.test(w))) {
    return true;
  }
  // Unrecognized tokens >=3 letters without vowels indicate keyboard mash (exempting standard chat abbreviations)
  if (words.some((w) => /^[a-z]{3,}$/i.test(w) && !TEXT_SLANG_OR_TYPO_TOKENS.has(w.toLowerCase()) && !/[aeiouy]/i.test(w))) {
    return true;
  }
  return false;
}

export function hashPlanSeed(seedText: string, modulo: number): number {
  if (modulo <= 1) return 0;
  let hash = 2166136261;
  for (let i = 0; i < seedText.length; i += 1) {
    hash ^= seedText.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return Math.abs(hash) % modulo;
}

export class DialoguePlanner {
  plan(input: {
    userMessage: string;
    profile: PersonalityProfile;
    intentAnalysis: IntentAnalysis;
    mood: MoodState;
    relationship?: RelationshipState;
    context: ContextSnapshot;
    safety: SafetyAssessment;
    referenceResolution?: ReferenceResolution | null;
    hadUnanswered?: boolean;
    isBusy?: boolean;
    seed?: string | number;
    characterBehaviour?: ResolvedCharacterBehaviour;
  }): DialoguePlan {
    const {
      userMessage,
      profile,
      intentAnalysis,
      mood,
      relationship,
      context,
      safety,
      hadUnanswered = false,
      isBusy = false,
      seed,
    } = input;

    const refRes = input.referenceResolution ?? context.lastReferenceResolution ?? null;
    const primary = intentAnalysis.primary.intent;
    const primaryMove = intentAnalysis.primaryMove;
    const traits = profile.traits;
    const prefs = profile.behaviouralPreferences;
    const seedKey = seed !== undefined ? String(seed) : `${profile.id}:${context.interactionCount}:${userMessage}`;

    const groundedFactsUsed: DialoguePlan["groundedFactsUsed"] = [];
    const uncertainFactsFlagged: DialoguePlan["uncertainFactsFlagged"] = [];
    const secondaryActs: PlannedAct[] = [];
    let unresolvedOrMissingTarget: string | null = null;
    let ambiguousCandidates: string[] = [];

    const activeSubTopic =
      refRes?.resolvedEntity?.label ??
      refRes?.resolvedFact?.value ??
      intentAnalysis.contextLink?.linkedSubject ??
      context.immediateFrame?.activeSubTopic ??
      null;

    const charBehaviour = input.characterBehaviour;

    // 1. Authoritative safety boundary always leads cleanly
    if (safety.action !== "allow") {
      return {
        primaryAct: "safety_boundary",
        secondaryActs: [],
        dialogueStrategy: safety.action === "respect_stop" ? "respect_silence" : "direct_answer",
        emotionNuance: "neutral",
        memoryCallbackFact: null,
        externalLimitTopic: null,
        groundedFactsUsed: [],
        uncertainFactsFlagged: [],
        unresolvedOrMissingTarget: null,
        ambiguousCandidates: [],
        emotionalStance: "calm_boundary",
        targetLength: "short",
        maxSentences: 2,
        shouldAskFollowUpQuestion: false,
        requiresClarification: false,
        suppressHumour: true,
        isExplanatory: false,
        isMinimalAck: false,
        suppressTheatricalIdentity: true,
        activeSubTopic,
        seedKey,
        ...(charBehaviour ? { characterBehaviour: charBehaviour } : {}),
      };
    }

    // 2. Gather grounded P1 facts (separating confirmed facts from tentative/assumption claims)
    if (refRes?.status === "resolved") {
      if (refRes.resolvedFact) {
        const bucket =
          refRes.resolvedFact.epistemicStatus === "confirmed_fact" ? groundedFactsUsed : uncertainFactsFlagged;
        bucket.push({
          subject: refRes.resolvedFact.subject,
          value: refRes.resolvedFact.value,
          epistemicStatus: refRes.resolvedFact.epistemicStatus,
        });
      } else if (refRes.resolvedEntity) {
        const bucket =
          refRes.resolvedEntity.epistemicStatus === "confirmed_fact" ? groundedFactsUsed : uncertainFactsFlagged;
        bucket.push({
          subject: refRes.resolvedEntity.kind,
          value: refRes.resolvedEntity.label,
          epistemicStatus: refRes.resolvedEntity.epistemicStatus,
        });
      } else if (refRes.candidates.length > 0) {
        for (const cand of refRes.candidates.slice(0, 2)) {
          const bucket = cand.epistemicStatus === "confirmed_fact" ? groundedFactsUsed : uncertainFactsFlagged;
          bucket.push({
            subject: refRes.cueText ?? cand.kind,
            value: cand.label,
            epistemicStatus: cand.epistemicStatus,
          });
        }
      }
    }

    const inDistress =
      primary === "emotional_support" ||
      primary === "frustration" ||
      mood.mood === "concerned" ||
      mood.mood === "sad" ||
      mood.mood === "frustrated";

    // Also include current-turn event/activity facts when comforting distressed/busy users (e.g., exam anxiety)
    if (inDistress && groundedFactsUsed.length === 0 && context.structuredMemory?.facts.length) {
      const turnEvent = context.structuredMemory.facts.find(
        (f) => f.active && f.sourceTurn === context.interactionCount && (f.category === "event" || f.category === "activity"),
      );
      if (turnEvent) {
        const bucket = turnEvent.epistemicStatus === "confirmed_fact" ? groundedFactsUsed : uncertainFactsFlagged;
        bucket.push({
          subject: turnEvent.subject,
          value: turnEvent.value,
          epistemicStatus: turnEvent.epistemicStatus,
        });
      }
    }

    const normalizedMsg = normalizeMessyEnglish(userMessage).normalized;
    const isDetailedExplain = DETAILED_EXPLAIN_RE.test(normalizedMsg);
    const commStyle = context.communicationStyle;
    const constraint = intentAnalysis.trailingStyleConstraint ?? null;
    const explanationFormat: ExplanationFormat =
      constraint === "code_only"
        ? "code_only"
        : constraint === "example" || (commStyle?.prefersExamples && !constraint)
          ? "example"
          : /\bstep[\s-]by[\s-]step\b/i.test(normalizedMsg)
            ? "step_by_step"
            : constraint === "short" || commStyle?.turnLengthOverride === "short" || commStyle?.preferredLength === "short"
              ? "brief"
              : isDetailedExplain || commStyle?.preferredLength === "detailed"
                ? "standard"
                : "brief";
    const externalLimitTopic = detectExternalOrLiveLimit(normalizedMsg);
    const factCorrectedThisTurn = Boolean(
      context.structuredMemory?.correctionHistory.some((c) => c.turn === context.interactionCount) ||
        context.activeThread?.lastCorrection?.turn === context.interactionCount,
    );
    const isThreadTechFollowUp = Boolean(
      context.activeThread &&
        (context.activeThread.topic === "typescript" || context.activeThread.lastConceptId?.startsWith("typescript")) &&
        (/\b(?:compare|differ(?:ence)?|\bvs\.?\b|versus)\b[\s\S]{0,24}\b(?:types?|type\s+alias)\b|\bhow\s+do(?:es)?\s+types?\s+(?:differ|compare)\b/i.test(
          normalizedMsg,
        ) ||
          /^(?:now\s+)?(?:(?:give|show)(?:\s+me)?\s+(?:an?\s+)?(?:(?:small|tiny|short|quick)\s+)?example|just\s+give\s+(?:me\s+)?(?:the\s+)?code|code\s+please|step[\s-]by[\s-]step)(?:\s+(?:briefly|concisely|quickly|please))?[.!?]*$/i.test(
            normalizedMsg,
          )),
    );
    const isExplicitRecallOrAmbiguous =
      primaryMove === "recall_question" ||
      refRes?.status === "ambiguous" ||
      factCorrectedThisTurn;
    const offlineTechMatch = isExplicitRecallOrAmbiguous
      ? null
      : resolveOfflineTechnicalConcept(normalizedMsg, {
          format: explanationFormat,
          activeThread: context.activeThread,
        });
    const isTechnicalQuestion =
      !isExplicitRecallOrAmbiguous &&
      (Boolean(offlineTechMatch) || TECHNICAL_OR_EXPLAIN_QUERY_RE.test(normalizedMsg));
    const isNegativeHumourPref = NEGATIVE_HUMOUR_PREF_RE.test(normalizedMsg);
    const isTopicResetOnly =
      TOPIC_RESET_RE.test(normalizedMsg) &&
      !isTechnicalQuestion &&
      !/\banyway what about\b/i.test(normalizedMsg);
    const isMinimalAck =
      primaryMove === "acknowledgment" &&
      !isBusy &&
      !hadUnanswered &&
      !isNegativeHumourPref &&
      !isTopicResetOnly &&
      !RESIGNED_UNCERTAIN_RE.test(normalizedMsg) &&
      intentAnalysis.clauses.length <= 1 &&
      normalizedMsg.trim().split(/\s+/).length <= 3 &&
      primary !== "greeting" &&
      primary !== "goodbye";
    const isCelebration =
      !externalLimitTopic &&
      CELEBRATION_RE.test(normalizedMsg) &&
      primary !== "frustration" &&
      primary !== "emotional_support" &&
      !isTechnicalQuestion &&
      !/\b(?:broken|broke|crashed|failed|exploded|dying|losing it)\b/i.test(normalizedMsg);
    const multiIntentAck =
      !externalLimitTopic && CELEBRATION_RE.test(normalizedMsg) && (isTechnicalQuestion || primary === "question")
        ? "Glad that worked"
        : null;

    const emotionNuance = detectEmotionNuance(normalizedMsg, primary, isCelebration);

    // 3. Determine Primary Act & Secondary Multi-Act Composition
    let primaryAct: PlannedAct = "warm_checkin";
    let requiresClarification = false;

    const isDistressVenting =
      (primary === "frustration" ||
        primary === "emotional_support" ||
        emotionNuance === "resigned_uncertain" ||
        emotionNuance === "frustrated_joking" ||
        emotionNuance === "excited_nervous" ||
        emotionNuance === "self_blame" ||
        emotionNuance === "lonely") &&
      primaryMove !== "recall_question" &&
      primaryMove !== "correction" &&
      !/\?\s*$/.test(userMessage);

    if (hadUnanswered) {
      primaryAct = "greeting";
    } else if (primaryMove === "boundary_request") {
      primaryAct = "safety_boundary";
    } else if (externalLimitTopic) {
      primaryAct = "explain_topic";
    } else if (isNegativeHumourPref) {
      primaryAct = "confirm_correction";
    } else if (isTopicResetOnly) {
      primaryAct = "warm_checkin";
    } else if (
      (factCorrectedThisTurn ||
        (primaryMove === "correction" && (intentAnalysis.negatedCues.length > 0 || refRes?.status === "resolved") && !inDistress)) &&
      !isCelebration
    ) {
      primaryAct = "confirm_correction";
    } else if (isThreadTechFollowUp && offlineTechMatch) {
      primaryAct = "explain_topic";
    } else if (primaryMove === "recall_question" && refRes?.status === "resolved") {
      primaryAct = "answer_memory_recall";
      if (groundedFactsUsed.length === 0 && uncertainFactsFlagged.length === 0 && context.rollingSummary?.archivedFactHighlights.length) {
        groundedFactsUsed.push({
          subject: "earlier session",
          value: context.rollingSummary.archivedFactHighlights[0]!,
          epistemicStatus: "confirmed_fact",
        });
      }
    } else if (refRes?.status === "ambiguous") {
      primaryAct = "clarify_ambiguity";
      ambiguousCandidates = refRes.candidates.map((c) => c.label);
      requiresClarification = true;
    } else if (isTechnicalQuestion) {
      primaryAct = "explain_topic";
    } else if (intentAnalysis.companionQuery && primaryMove !== "recall_question") {
      primaryAct = "companion_question";
    } else if (isDistressVenting) {
      primaryAct = "validate_distress";
    } else if (emotionNuance === "proud_masked" || isCelebration) {
      primaryAct = "celebrate_win";
    } else if (
      (refRes?.status === "missing" ||
        intentAnalysis.ambiguityReason === "missing_preceding_context" ||
        intentAnalysis.ambiguityReason === "missing_session_reference") &&
      !isCelebration
    ) {
      primaryAct = "admit_missing_info";
      unresolvedOrMissingTarget = refRes?.cueText ?? intentAnalysis.ambiguityReason ?? "context";
      requiresClarification = true;
    } else if (isMinimalAck) {
      primaryAct = "acknowledge_minimal";
    } else if (primary === "frustration" || primary === "emotional_support") {
      primaryAct = "validate_distress";
    } else if (primary === "greeting") {
      primaryAct = "greeting";
    } else if (primary === "goodbye") {
      primaryAct = "farewell";
    } else if (primaryMove === "clarification_request" || primary === "question" || (primary === "topic_change" && intentAnalysis.secondary.some((s) => s.intent === "question"))) {
      primaryAct = intentAnalysis.lowConfidence ? "admit_missing_info" : "explain_topic";
      if (primaryAct === "admit_missing_info") requiresClarification = true;
    } else if (
      primary === "compliment_affection" ||
      primary === "joke_teasing" ||
      primary === "romantic_roleplay" ||
      primary === "playful_suggestive_banter"
    ) {
      primaryAct = "banter_or_affection";
    } else if (primaryMove === "follow_up" || primaryMove === "elaboration") {
      primaryAct = "followup_elaboration";
    } else if ((intentAnalysis.lowConfidence || primary === "unknown") && looksLikeGibberish(userMessage)) {
      primaryAct = "admit_missing_info";
      requiresClarification = true;
    } else {
      primaryAct = "warm_checkin";
    }

    // Add important secondary acts from multi-clause / contrastive turns!
    if (intentAnalysis.clauses.length >= 2 || intentAnalysis.secondary.length > 0) {
      for (const cl of intentAnalysis.clauses) {
        if (cl.intent === "greeting" && primaryAct !== "greeting") {
          addUniqueAct(secondaryActs, "greeting");
        } else if (CELEBRATION_RE.test(cl.clauseText) && primaryAct !== "celebrate_win") {
          addUniqueAct(secondaryActs, "celebrate_win");
        } else if (
          (cl.intent === "emotional_support" || cl.intent === "frustration") &&
          primaryAct !== "validate_distress"
        ) {
          addUniqueAct(secondaryActs, "validate_distress");
        } else if (cl.intent === "joke_teasing" && primaryAct !== "banter_or_affection" && !inDistress) {
          addUniqueAct(secondaryActs, "banter_or_affection");
        } else if (cl.move === "clarification_request" && primaryAct !== "clarify_ambiguity" && primaryAct !== "explain_topic") {
          addUniqueAct(secondaryActs, "clarify_ambiguity");
        } else if (cl.move === "correction" && primaryAct !== "confirm_correction") {
          addUniqueAct(secondaryActs, "confirm_correction");
        }
      }
      // Cap secondary acts to keep multi-act replies crisp, never bloated
      if (secondaryActs.length > 2) {
        secondaryActs.length = 2;
      }
    }

    // 4. Suppress humour carefully on serious/uncertain turns
    const isClosure = primary === "goodbye" || CONVERSATION_CLOSURE_RE.test(userMessage);
    const isUserFocused = isBusy || TASK_FOCUS_RE.test(userMessage);
    const stopAskingRequested = STOP_ASKING_RE.test(userMessage) || Boolean(commStyle?.prefersFewerQuestions);
    const suppressHumour =
      inDistress ||
      (primaryAct === "validate_distress" && emotionNuance !== "frustrated_joking") ||
      primaryMove === "boundary_request" ||
      primaryAct === "admit_missing_info" ||
      primaryAct === "clarify_ambiguity" ||
      primaryAct === "confirm_correction" ||
      Boolean(externalLimitTopic) ||
      isNegativeHumourPref ||
      isTopicResetOnly ||
      emotionNuance === "resigned_uncertain" ||
      isBusy ||
      (isTechnicalQuestion && !isCelebration) ||
      Boolean(commStyle?.suppressHumourByStyle);

    // 5. Emotional stance shaped cleanly by traits + mood + humourStyle
    const emotionalStance = selectEmotionalStance({
      profile,
      mood,
      inDistress,
      suppressHumour,
      primaryAct,
      primaryIntent: primary,
    });

    // 6. Response length & follow-up question cadence (Priority: explicit instruction > act > personality > inferred style)
    const isExplanatory = primaryAct === "explain_topic" && (isTechnicalQuestion || isDetailedExplain);
    let targetLength: PlannedResponseLength = profile.responseLength === "expressive" ? "medium" : profile.responseLength;
    if (isMinimalAck || isBusy) {
      targetLength = "minimal";
    } else if (constraint === "short" || constraint === "code_only" || commStyle?.turnLengthOverride === "short") {
      targetLength = "short";
    } else if (isDetailedExplain || commStyle?.turnLengthOverride === "explanatory") {
      targetLength = "explanatory";
    } else if (isExplanatory) {
      targetLength =
        commStyle?.preferredLength === "detailed"
          ? "explanatory"
          : profile.responseLength === "short" || commStyle?.preferredLength === "short"
            ? "short"
            : "explanatory";
    } else if (primaryAct === "validate_distress") {
      targetLength = "short";
    } else if (secondaryActs.length > 0 && targetLength === "short") {
      targetLength = "medium";
    } else if (commStyle?.preferredLength === "short" && targetLength === "medium") {
      targetLength = "short";
    } else if (commStyle?.preferredLength === "detailed" && targetLength === "short" && primaryAct === "explain_topic") {
      targetLength = "medium";
    }

    const maxSentences =
      targetLength === "minimal"
        ? 1
        : targetLength === "short"
          ? Math.max(1, Math.min(2, profile.dialoguePatterns.maxSentences))
          : targetLength === "explanatory"
            ? Math.max(2, Math.min(4, profile.dialoguePatterns.maxSentences + 1))
            : Math.max(2, Math.min(3, profile.dialoguePatterns.maxSentences));
    const effectiveMaxSentences =
      constraint === "short" || constraint === "code_only"
        ? 2
        : charBehaviour?.isActiveCharacterVoice && !isMinimalAck
          ? Math.max(1, Math.min(maxSentences, charBehaviour.config.sentence_patterns.maxSentencesCap + (isExplanatory ? 1 : 0)))
          : maxSentences;

    // Avoid consecutive question interrogation, closure interruptions, focus interruptions, or nagging
    const rep = context.repetition;
    const lastOutput = context.recentOutputs[context.recentOutputs.length - 1] ?? "";
    const lastEndedWithQuestion = /\?\s*$/.test(lastOutput);
    const recentQSlice = rep?.recentQuestionEndings ?? [];
    const askedRecentlyTwoTurns = lastEndedWithQuestion || recentQSlice.slice(-2).some(Boolean);
    const askedFrequently = recentQSlice.filter(Boolean).length >= 2;
    const recentDistressCount = context.recentTurns
      .filter((t) => t.speaker === "user")
      .slice(-3)
      .filter((t) => t.intent === "emotional_support" || t.intent === "frustration").length;
    let shouldAskFollowUpQuestion = false;
    if (
      (requiresClarification || primaryAct === "clarify_ambiguity" || primaryAct === "admit_missing_info") &&
      !isClosure &&
      !stopAskingRequested
    ) {
      shouldAskFollowUpQuestion = true;
    } else if (
      !isMinimalAck &&
      !isUserFocused &&
      !isClosure &&
      !stopAskingRequested &&
      primaryAct !== "farewell" &&
      primaryAct !== "safety_boundary" &&
      !askedRecentlyTwoTurns &&
      !askedFrequently &&
      !inDistress &&
      recentDistressCount < 2 &&
      commStyle?.turnLengthOverride !== "short"
    ) {
      const famBoost = relationship && relationship.familiarity >= 0.45 ? 1.1 : 0.92;
      const calmDampen = profile.id === "calm_companion" ? 0.78 : profile.id === "sleepy_companion" ? 0.65 : 1.0;
      const dispBias = charBehaviour?.isActiveCharacterVoice
        ? getCharacterPlanningDisposition(charBehaviour.config.character_id).questionBias
        : 0;
      const qCadenceBase =
        charBehaviour?.isActiveCharacterVoice
          ? charBehaviour.config.sentence_patterns.questionCadence
          : profile.dialoguePatterns.questionProbability;
      const initLevel =
        charBehaviour?.isActiveCharacterVoice
          ? charBehaviour.config.conversational_initiative.initiativeLevel
          : profile.conversationalInitiative;
      const effectiveProb = Math.max(
        0.04,
        Math.min(0.62, (qCadenceBase + dispBias) * (0.65 + initLevel * 0.45) * famBoost * calmDampen),
      );
      const roll = hashPlanSeed(`${seedKey}:q`, 100) / 100;
      shouldAskFollowUpQuestion = roll < effectiveProb && !isExplanatory && explanationFormat !== "code_only";
    }

    // Gentle unresolved-topic carryover only when relaxed, attentive, and non-nagging
    let unresolvedTopicHint: string | null = null;
    if (
      !isMinimalAck &&
      !isUserFocused &&
      !isClosure &&
      !stopAskingRequested &&
      !inDistress &&
      (primaryAct === "warm_checkin" || primaryAct === "followup_elaboration") &&
      context.structuredMemory?.openQuestions?.length
    ) {
      const unresolved = [...context.structuredMemory.openQuestions]
        .reverse()
        .find((q) => !q.resolved && q.askedTurn < context.interactionCount && q.topic !== "feelings_support");
      if (unresolved && hashPlanSeed(`${seedKey}:carryover`, 4) === 0) {
        unresolvedTopicHint = unresolved.topic;
      }
    }

    const allowNaturalRepetitionReason =
      primaryMove === "boundary_request"
        ? "safety_boundary"
        : primaryAct === "answer_memory_recall" || primaryMove === "recall_question"
          ? "repeated_user_recall"
          : primary === "character_request"
            ? "invited_signature"
            : inDistress
              ? "emotional_sincerity"
              : null;

    const variationHints: DialoguePlan["variationHints"] = {
      avoidOpeningKeys: rep?.recentOpenings.slice(-5) ?? [],
      avoidReactionTags: rep?.recentReactionTags.slice(-4) ?? [],
      avoidSuggestionTags: rep?.recentSuggestionTags.slice(-7) ?? [],
      avoidAdviceTags: rep?.recentAdviceTags.slice(-5) ?? [],
      avoidHumourTags: rep?.recentHumourTags.slice(-4) ?? [],
      avoidQuestionStems: rep?.recentQuestionStems.slice(-5) ?? [],
      avoidFollowUpBehaviours: rep?.recentFollowUpBehaviours.slice(-3) ?? [],
      avoidPersonalityTags: rep?.recentPersonalityTags.slice(-4) ?? [],
      recentActSignatures: rep?.recentActSignatures.slice(-5) ?? [],
      preferNonQuestionClosure:
        isClosure ||
        isUserFocused ||
        stopAskingRequested ||
        (!requiresClarification && (askedRecentlyTwoTurns || askedFrequently)),
      allowNaturalRepetitionReason,
    };

    // 7. Cutie Gadhi identity restraint: keep her octopus/yarn/blush signature subtle on serious, technical, minimal or routine turns
    const isDirectIdentityOrAffection =
      primary === "character_request" ||
      primary === "compliment_affection" ||
      primary === "romantic_roleplay" ||
      primary === "playful_suggestive_banter" ||
      isCelebration;
    const suppressTheatricalIdentity =
      inDistress ||
      isExplanatory ||
      isMinimalAck ||
      requiresClarification ||
      isBusy ||
      (!isDirectIdentityOrAffection && hashPlanSeed(`${seedKey}:ident`, 4) !== 0);

    // Selective memory callback on gentle check-ins: require confidence >= 0.82, turn separation >= 3, and non-recent mention
    let memoryCallbackFact: DialoguePlan["memoryCallbackFact"] = null;
    if (
      primaryAct === "warm_checkin" &&
      !isTopicResetOnly &&
      !externalLimitTopic &&
      !inDistress &&
      !isBusy &&
      emotionNuance !== "resigned_uncertain" &&
      context.interactionCount >= 4 &&
      context.interactionCount % 4 === 1 &&
      context.structuredMemory?.facts.length
    ) {
      const recentSlice = context.recentOutputs.slice(-5).join(" ").toLowerCase();
      const callbackCand = [...context.structuredMemory.facts]
        .filter(
          (f) =>
            f.active &&
            f.epistemicStatus === "confirmed_fact" &&
            (f.confidence ?? 0.85) >= 0.82 &&
            context.interactionCount - f.sourceTurn >= 3 &&
            f.key !== "pref:avoid_humour" &&
            f.key !== "slot:reply_length" &&
            (f.category === "event" || f.category === "activity" || f.category === "project" || f.category === "goal") &&
            !recentSlice.includes(f.canonicalValue),
        )
        .sort((a, b) => b.sourceTurn - a.sourceTurn)[0];
      if (callbackCand) {
        memoryCallbackFact = {
          subject: callbackCand.subject,
          value: callbackCand.value,
          epistemicStatus: callbackCand.epistemicStatus,
        };
      }
    }

    const supportGoal: SupportGoal =
      emotionNuance === "resigned_uncertain"
        ? "give_space"
        : emotionNuance === "frustrated_joking" || emotionNuance === "excited_nervous"
          ? "balance_light"
          : /\bfailed again\b/i.test(normalizedMsg) && context.activeThread?.subTopic
            ? "help_solve"
            : commStyle?.dislikeGenericMotivation
              ? "listen"
              : emotionNuance === "self_blame" || emotionNuance === "lonely"
                ? "encourage"
                : "listen";

    const structuralOrder = charBehaviour?.isActiveCharacterVoice
      ? selectCharacterOrder(
          getCharacterPlanningDisposition(charBehaviour.config.character_id),
          rep?.recentStrategies ?? [],
          relationship,
          constraint === "short" || constraint === "code_only",
        )
      : "direct_first";

    const dialogueStrategy: DialogueStrategy = externalLimitTopic
      ? "honest_offline_limit"
      : isTopicResetOnly
        ? "clear_topic_reset"
        : offlineTechMatch || isExplanatory
          ? "concise_technical"
          : primaryAct === "validate_distress" && suppressHumour
            ? "humour_free_comfort"
            : primaryAct === "validate_distress"
              ? "gentle_presence"
              : memoryCallbackFact
                ? "selective_callback"
                : primaryAct === "answer_memory_recall" || primaryAct === "confirm_correction" || primaryAct === "companion_question"
                  ? "direct_answer"
                  : "conversational_checkin";

    // unused traits reference silence-guard: confidence/empathy/expressiveness already drive realizer directly
    void traits;
    void prefs;

    return {
      primaryAct,
      secondaryActs,
      dialogueStrategy,
      emotionNuance,
      supportGoal,
      explanationFormat,
      structuralOrder,
      resolvedConceptId: offlineTechMatch?.id ?? null,
      multiIntentAck,
      memoryCallbackFact,
      externalLimitTopic,
      groundedFactsUsed,
      uncertainFactsFlagged,
      unresolvedOrMissingTarget,
      ambiguousCandidates,
      emotionalStance,
      targetLength,
      maxSentences: effectiveMaxSentences,
      shouldAskFollowUpQuestion,
      requiresClarification,
      suppressHumour,
      isExplanatory,
      isMinimalAck,
      suppressTheatricalIdentity,
      activeSubTopic,
      seedKey,
      communicationStyle: commStyle,
      unresolvedTopicHint,
      priorityHierarchy: PRIORITY_HIERARCHY,
      ...(charBehaviour ? { characterBehaviour: charBehaviour } : {}),
      variationHints,
    };
  }
}

function addUniqueAct(list: PlannedAct[], act: PlannedAct): void {
  if (!list.includes(act)) {
    list.push(act);
  }
}

function selectEmotionalStance(input: {
  profile: PersonalityProfile;
  mood: MoodState;
  inDistress: boolean;
  suppressHumour: boolean;
  primaryAct: PlannedAct;
  primaryIntent: string;
}): EmotionalStance {
  const { profile, mood, inDistress, suppressHumour, primaryAct, primaryIntent } = input;
  const t = profile.traits;

  if (primaryAct === "safety_boundary") return "calm_boundary";
  if (inDistress || mood.mood === "concerned" || mood.mood === "sad") {
    return t.empathy >= 0.85 ? "calm_empathy" : "gentle_reassurance";
  }
  if (primaryAct === "admit_missing_info" || primaryAct === "clarify_ambiguity" || primaryAct === "confirm_correction") {
    return profile.humourStyle === "dry" && t.sarcasm >= 0.65 ? "dry_deadpan" : "grounded_neutral";
  }
  if (mood.mood === "shy" || (t.shyness >= 0.62 && (primaryIntent === "compliment_affection" || primaryIntent === "romantic_roleplay"))) {
    return "shy_flustered";
  }
  if (t.energy <= 0.25 || mood.mood === "sleepy") {
    return "sleepy_cozy";
  }
  if (!suppressHumour && profile.humourStyle === "chaotic" && t.energy >= 0.85) {
    return "high_energy_hype";
  }
  if (!suppressHumour && (profile.humourStyle === "dry" || t.sarcasm >= 0.65)) {
    return "dry_deadpan";
  }
  if (!suppressHumour && t.teasing >= 0.7 && profile.behaviouralPreferences.allowPlayfulBanter) {
    return "playful_banter";
  }
  if (t.warmth >= 0.85 && t.affection >= 0.8) {
    return "warm_affection";
  }
  return "grounded_neutral";
}

function detectEmotionNuance(
  userMessage: string,
  primaryIntent: string,
  isCelebration: boolean,
): EmotionNuance {
  const lower = userMessage.toLowerCase();
  if (RESIGNED_UNCERTAIN_RE.test(lower)) {
    return "resigned_uncertain";
  }
  if (
    /\b(?:excited|looking forward|hyped|thrilled|pumped|eager|happy to present)\b[\s\S]{0,48}\b(?:nervous|anxious|scared|worried|terrified|jittery|knots|in knots)\b|\b(?:nervous|anxious|scared|terrified)\b[\s\S]{0,48}\b(?:excited|looking forward|hyped|thrilled|eager)\b/i.test(
      lower,
    )
  ) {
    return "excited_nervous";
  }
  if (
    /\b(?:haha|hehe|lol|lmao)\b[\s\S]{0,60}\b(?:crash(?:ed|es)?|broken|broke|exploded|compiles|deleted|bug|stack trace|classic me|losing it|dying|stuck|fail(?:ed|ing))\b|\b(?:broke|crash(?:ed|es)?|exploded)\b[\s\S]{0,40}\b(?:haha|lol|lmao)\b/i.test(
      lower,
    )
  ) {
    return "frustrated_joking";
  }
  if (
    /\b(?:solved|fixed|finished|cracked|built|passed|cleaned up|shipped|figured out|got it working|top marks)\b[\s\S]{0,55}\b(?:no big deal|i guess|nothing special|just lucky|mostly luck|anyone could|kind of whatever|not that impressive|wasn't that impressive)\b/i.test(
      lower,
    )
  ) {
    return "proud_masked";
  }
  if (/\b(?:messed everything up|messed up|screwed everything up|screwed up|ruined everything|ruined my|ruined it|blew it|feel like a failure|such an idiot|feel like an idiot|let myself down|hate myself|my fault|because of me|stupid for missing|terrible at|can't do anything right|never get things right|always failing)\b/i.test(lower)) {
    return "self_blame";
  }
  if (/\b(?:embarrassed|humiliated|ashamed|mortified|awkward|cringing)\b/i.test(lower)) {
    return /\b(?:haha|hehe|lol)\b/i.test(lower) ? "embarrassed_playful" : "embarrassed";
  }
  if (/\b(?:lonely|all alone|completely alone|feel invisible|feels distant|feel isolated|pretty isolated|nobody cares|no one cares|nobody really checks|nobody checks|nobody hears|kind of forgotten)\b/i.test(lower)) {
    return "lonely";
  }
  if (/\b(?:disappointed|let down|bummed out)\b/i.test(lower)) {
    return "disappointed";
  }
  if (/\b(?:tired|exhausted|sleepy|drained|worn out|fatigue)\b/i.test(lower)) {
    return "tired_calm";
  }
  if (/\b(?:overwhelmed|burnt out|burnout|falling behind|spinning my wheels|mood is low)\b/i.test(lower)) {
    return "overwhelmed";
  }
  if (primaryIntent === "frustration") {
    return "angry_frustrated";
  }
  if (isCelebration) {
    return "pride_win";
  }
  if (/\b(?:confused|don'?t understand|didn'?t understand)\b/i.test(lower)) {
    return "confused";
  }
  return "neutral";
}
