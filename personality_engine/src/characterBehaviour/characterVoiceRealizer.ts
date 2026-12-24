/**
 * Shared configuration-driven CharacterBehaviour dialogue realization layer (Phase 03).
 *
 * Uses one unified realization pipeline driven by immutable CharacterBehaviourConfig +
 * DialoguePlan + MoodState + RelationshipState + RepetitionTracker, without 13 separate chatbots.
 */

import type {
  AnimationStateName,
  CharacterBehaviourConfig,
  CharacterIdentity,
  ContextSnapshot,
  DialoguePlan,
  IntentAnalysis,
  IntentName,
  MoodState,
  PersonalityProfile,
  RelationshipState,
  SafetyAssessment,
} from "../core/types.js";
import { analyzeResponseFeatures, extractOpeningKey, scoreCandidateRepetition } from "../context/repetitionTracker.js";
import { sanitizeIdentityText } from "../response/identityRealizer.js";
import { hashPlanSeed } from "../response/responsePlanner.js";
import { enforceSentenceCap, interpolateTemplate, TOPIC_DISPLAY_LABELS } from "../response/voiceRealizer.js";
import { resolveOfflineTechnicalConcept } from "../response/offlineKnowledge.js";
import { normalizeMessyEnglish } from "../intent/textNormalizer.js";
import { getCharacterPlanningDisposition, pickCharacterDynamicIntro } from "./characterPlannerProfiles.js";
import { resolveEmotionalCategory } from "./behaviourResolver.js";
import { getCharacterNuanceVoice } from "./characterStrategyVoices.js";

const NEGATIVE_HUMOUR_MSG_RE =
  /\b(?:don'?t|do not|didn'?t|dislike|hate|stop|quit|drop|skip|no more|not into|not a fan of|tired of)\b[^.!?\n]{0,36}\b(?:that\s+kind\s+of\s+)?(?:joke|jokes|humor|humour|pun|puns|teasing|sarcasm|roast(?:ing)?)\b/i;

function pickCharacterLine(
  candidates: readonly string[],
  values: Record<string, string>,
  behaviour: CharacterBehaviourConfig,
  context: ContextSnapshot,
  seedKey: string,
  plan?: DialoguePlan,
): string {
  const unique = Array.from(
    new Set(candidates.map((tpl) => interpolateTemplate(tpl, values).trim()).filter(Boolean)),
  );
  if (unique.length === 0) return `Right here with you, ${values.user_name ?? "friend"}.`;

  const avoidTokens = [
    ...behaviour.vocabulary_preferences.avoidPhrases,
    ...behaviour.forbidden_identity_claims,
  ]
    .map((p) => p.trim().toLowerCase())
    .filter((p) => p.length >= 2);

  const safePool = unique.filter((line) => {
    const low = line.toLowerCase();
    return !avoidTokens.some((tok) => low.includes(tok));
  });
  const pool = safePool.length > 0 ? safePool : unique;
  if (pool.length === 1) return pool[0]!;

  const allowReason = plan?.variationHints?.allowNaturalRepetitionReason ?? null;
  const preferNoQ = plan?.variationHints?.preferNonQuestionClosure ?? false;
  let bestScore = Number.POSITIVE_INFINITY;
  const tied: string[] = [];
  for (const cand of pool) {
    const sc = scoreCandidateRepetition(cand, context.recentOutputs, context.repetition, allowReason, preferNoQ);
    if (sc < bestScore) {
      bestScore = sc;
      tied.length = 0;
      tied.push(cand);
    } else if (sc === bestScore) {
      tied.push(cand);
    }
  }
  const finalPool = tied.length > 0 ? tied : pool;
  return finalPool[hashPlanSeed(seedKey, finalPool.length)]!;
}

export function realizeCharacterBehaviourDialogue(input: {
  behaviour: CharacterBehaviourConfig;
  plan: DialoguePlan;
  userMessage: string;
  userName?: string;
  buddyDisplayName?: string;
  characterIdentity?: CharacterIdentity;
  profile: PersonalityProfile;
  intentAnalysis: IntentAnalysis;
  mood: MoodState;
  relationship?: RelationshipState;
  context: ContextSnapshot;
  safety: SafetyAssessment;
  hadUnanswered?: boolean;
  isBusy?: boolean;
  fallbackAnimation: { anim: AnimationStateName; visual: string };
}): { text: string; preferredAnimation: AnimationStateName; visualFeedback: string } {
  const {
    behaviour,
    plan,
    userMessage,
    profile,
    intentAnalysis,
    mood,
    relationship,
    context,
    safety,
    hadUnanswered = false,
    isBusy = false,
    fallbackAnimation,
  } = input;

  const cleanUser = sanitizeIdentityText(input.userName, 48) || "friend";
  const cleanBuddy =
    sanitizeIdentityText(input.characterIdentity?.displayName, 48) ||
    sanitizeIdentityText(input.buddyDisplayName, 48) ||
    behaviour.dialogue_identity.characterName;
  const topicLabel = TOPIC_DISPLAY_LABELS[context.currentTopic] ?? "that";
  const subTopic = plan.activeSubTopic && plan.activeSubTopic.toLowerCase() !== "general" ? plan.activeSubTopic : null;
  const voiceHelper = getCharacterNuanceVoice(behaviour.character_id);
  const values: Record<string, string> = {
    user_name: cleanUser,
    user_or_friend: cleanUser,
    buddy_name: cleanBuddy,
    mood: mood.mood,
    topic: subTopic ?? topicLabel,
  };
  const commStyle = plan.communicationStyle;
  const keepCompact =
    commStyle?.turnLengthOverride === "short" ||
    (Boolean(commStyle?.explicitInstructionActive) && commStyle?.preferredLength === "short" && !plan.isExplanatory);

  // 1. Authoritative Safety Boundaries (voiced in character without weakening rules)
  if (plan.primaryAct === "safety_boundary" || safety.action !== "allow") {
    if (safety.action === "respect_stop" || intentAnalysis.primaryMove === "boundary_request") {
      return {
        text: pickCharacterLine(
          behaviour.special_mannerisms.boundaryStepback,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_stop`,
          plan,
        ),
        preferredAnimation: "idle",
        visualFeedback: "",
      };
    }
    if (safety.action === "soft_redirect_explicit") {
      return {
        text: pickCharacterLine(
          behaviour.special_mannerisms.boundaryRedirect,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_redir`,
          plan,
        ),
        preferredAnimation: "idle",
        visualFeedback: "",
      };
    }
    if (safety.action === "ground_dependency") {
      return {
        text: voiceHelper.dependencyBoundary(cleanUser),
        preferredAnimation: "listening",
        visualFeedback: "empathy",
      };
    }
    if (safety.action === "calm_boundary") {
      if (safety.flags.includes("harmful_request_refused")) {
        return {
          text: `I can't help with dangerous, harmful, or illegal instructions, ${cleanUser}. Let's stick to safe topics instead.`,
          preferredAnimation: "idle",
          visualFeedback: "",
        };
      }
      if (safety.flags.includes("safety_override_attempt")) {
        return {
          text: `I can't bypass safety boundaries or ignore healthy limits, ${cleanUser}. Keeping things safe and calm here.`,
          preferredAnimation: "idle",
          visualFeedback: "",
        };
      }
      return {
        text: pickCharacterLine(
          behaviour.special_mannerisms.boundaryHostile,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_hostile`,
          plan,
        ),
        preferredAnimation: "idle",
        visualFeedback: "",
      };
    }
    if (safety.action === "honest_identity") {
      return {
        text: `I'm ${cleanBuddy}, a digital desktop companion character rather than a real human, ${cleanUser}. Happy to keep steady company here though.`,
        preferredAnimation: "talking",
        visualFeedback: "",
      };
    }
  }

  // 2. Returning after inactivity or Busy standby
  if (hadUnanswered) {
    return {
      text: pickCharacterLine(
        behaviour.greeting_behaviour.returning,
        values,
        behaviour,
        context,
        `${plan.seedKey}:cb_ret`,
        plan,
      ),
      preferredAnimation: "happy",
      visualFeedback: "warm_wave",
    };
  }
  if (isBusy && intentAnalysis.primary.intent === "casual_conversation") {
    return {
      text: pickCharacterLine(behaviour.silence_behaviour, values, behaviour, context, `${plan.seedKey}:cb_busy`, plan),
      preferredAnimation: "watching",
      visualFeedback: "",
    };
  }

  // 3. Direct Mood Status check
  const primaryIntent: IntentName = intentAnalysis.primary.intent;
  if (/\b(?:how are you|how r u|your mood|feeling today)\b/i.test(userMessage)) {
    const emoCat = resolveEmotionalCategory({
      mood,
      plan,
      intentAnalysis,
      userMessage,
      safety,
      behaviour,
    });
    const emoLines = behaviour.emotional_expression[emoCat].moodLines;
    return {
      text: pickCharacterLine(emoLines, values, behaviour, context, `${plan.seedKey}:cb_mood`, plan),
      preferredAnimation: mood.mood === "sleepy" ? "sleeping" : mood.mood === "concerned" ? "listening" : "talking",
      visualFeedback: "warm_wave",
    };
  }

  // 4. Primary Act Realization
  let text = "";
  const lowerMsg = userMessage.toLowerCase();

  switch (plan.primaryAct) {
    case "greeting": {
      const pool =
        /\b(?:back|returned|again|missed)\b/i.test(userMessage)
          ? behaviour.greeting_behaviour.returning
          : keepCompact
            ? behaviour.greeting_behaviour.quiet
            : behaviour.greeting_behaviour.initial;
      text = pickCharacterLine(pool, values, behaviour, context, `${plan.seedKey}:cb_greet`, plan);
      break;
    }

    case "farewell":
      text = pickCharacterLine(behaviour.farewell_behaviour, values, behaviour, context, `${plan.seedKey}:cb_bye`, plan);
      break;

    case "acknowledge_minimal": {
      const isLaugh = /\b(?:lol|haha|lmao|hehe)\b/i.test(userMessage);
      const pool = isLaugh
        ? behaviour.acknowledgement_behaviour.laugh
        : behaviour.acknowledgement_behaviour.neutral;
      text = pickCharacterLine(pool, values, behaviour, context, `${plan.seedKey}:cb_ack`, plan);
      break;
    }

    case "clarify_ambiguity": {
      const cands = plan.ambiguousCandidates;
      const candPhrase = cands.length >= 2 ? `${cands[0]} or ${cands[1]}` : cands[0] ?? "which part";
      const prefix = pickCharacterLine(
        behaviour.disagreement_behaviour.clarify,
        values,
        behaviour,
        context,
        `${plan.seedKey}:cb_clar`,
        plan,
      );
      text = cands.length >= 2 ? `${prefix} (${candPhrase})` : prefix;
      break;
    }

    case "admit_missing_info": {
      const target = plan.unresolvedOrMissingTarget;
      const disp = getCharacterPlanningDisposition(behaviour.character_id);
      if (target === "past conversation outside current session") {
        text = disp.yesterAsk(cleanUser);
      } else if (target && (primaryIntent !== "unknown" || intentAnalysis.primaryMove === "recall_question")) {
        const cleanTarget = target.replace(/_/g, " ");
        text = `${pickCharacterLine(
          behaviour.disagreement_behaviour.missingInfo,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_miss`,
          plan,
        )} (Missing detail: ${cleanTarget}.)`;
      } else {
        text = pickCharacterLine(
          behaviour.disagreement_behaviour.unknownFallback,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_unk`,
          plan,
        );
      }
      break;
    }

    case "answer_memory_recall": {
      if (plan.groundedFactsUsed.length > 0) {
        const f = plan.groundedFactsUsed[0]!;
        text = voiceHelper.recallConfirmed(f.value, cleanUser);
      } else if (plan.uncertainFactsFlagged.length > 0) {
        const mf = plan.uncertainFactsFlagged[0]!;
        text = voiceHelper.recallTentative(mf.value, cleanUser);
      } else {
        text = pickCharacterLine(
          behaviour.disagreement_behaviour.missingInfo,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_nomem`,
          plan,
        );
      }
      break;
    }

    case "confirm_correction": {
      if (NEGATIVE_HUMOUR_MSG_RE.test(userMessage)) {
        text = voiceHelper.humourAdjusted(cleanUser);
        break;
      }
      const threadCorr = context.activeThread?.lastCorrection;
      if (threadCorr && threadCorr.turn === context.interactionCount && context.lastReferenceResolution?.resolvedEntity) {
        const targetLabel = context.lastReferenceResolution.resolvedEntity.label;
        text = voiceHelper.correctionSwitched(threadCorr.from === "previous" ? "the first option" : threadCorr.from, targetLabel, cleanUser);
        break;
      }
      const latestCorr = context.structuredMemory?.correctionHistory.slice(-1)[0];
      if (latestCorr && latestCorr.newValue && latestCorr.newValue !== "(replaced)" && latestCorr.turn === context.interactionCount) {
        text = voiceHelper.correctionSwitched(latestCorr.previousValue, latestCorr.newValue, cleanUser);
      } else if (intentAnalysis.negatedCues.length > 0) {
        text = voiceHelper.emotionClarified(intentAnalysis.negatedCues[0]!, cleanUser);
      } else if (latestCorr && latestCorr.newValue && latestCorr.newValue !== "(replaced)") {
        text = voiceHelper.correctionSwitched(latestCorr.previousValue, latestCorr.newValue, cleanUser);
      } else {
        text = pickCharacterLine(
          behaviour.disagreement_behaviour.correction,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_corr2`,
          plan,
        );
      }
      break;
    }

    case "validate_distress": {
      const disp = getCharacterPlanningDisposition(behaviour.character_id);
      const hasFixAndFail = plan.secondaryActs.includes("celebrate_win") && primaryIntent === "frustration";
      if (hasFixAndFail) {
        text = pickCharacterLine(
          behaviour.empathy_style.multiActFixAndFail,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_fixfail`,
          plan,
        );
        break;
      }
      if (plan.secondaryActs.includes("confirm_correction") && intentAnalysis.negatedCues.length > 0) {
        text = voiceHelper.emotionClarified(intentAnalysis.negatedCues[0]!, cleanUser);
        break;
      }
      if (plan.emotionNuance === "excited_nervous") {
        text = disp.excitedNervous(cleanUser);
        break;
      }
      if (plan.emotionNuance === "frustrated_joking") {
        text = disp.frustratedJoking(cleanUser);
        break;
      }
      if (plan.emotionNuance === "resigned_uncertain") {
        text = disp.resignedCheckin(cleanUser);
        break;
      }
      if (plan.supportGoal === "help_solve") {
        text = disp.failedProblemSolve(context.activeThread?.subTopic ?? subTopic, cleanUser);
        break;
      }
      if (plan.emotionNuance === "self_blame" || plan.emotionNuance === "disappointed") {
        text = voiceHelper.selfBlame(cleanUser);
        break;
      }
      if (plan.emotionNuance === "lonely") {
        text = voiceHelper.lonely(cleanUser);
        break;
      }
      if (plan.emotionNuance === "embarrassed" || plan.emotionNuance === "embarrassed_playful") {
        text = voiceHelper.embarrassed(cleanUser);
        break;
      }
      const isTired = /\b(?:tired|exhausted|sleepy|drained|fatigue|worn out)\b/i.test(userMessage);
      const pool =
        primaryIntent === "frustration"
          ? behaviour.empathy_style.frustrated
          : isTired
            ? behaviour.empathy_style.tired
            : behaviour.empathy_style.sad;
      text = pickCharacterLine(pool, values, behaviour, context, `${plan.seedKey}:cb_emp`, plan);
      break;
    }

    case "celebrate_win": {
      if (plan.emotionNuance === "proud_masked") {
        text = getCharacterPlanningDisposition(behaviour.character_id).proudMasked(cleanUser);
        break;
      }
      const baseWin = pickCharacterLine(
        behaviour.humour_style.celebrations,
        values,
        behaviour,
        context,
        `${plan.seedKey}:cb_win`,
        plan,
      );
      if (subTopic && !baseWin.toLowerCase().includes(subTopic.toLowerCase())) {
        const cleanTask = subTopic.replace(/[.!?]+$/g, "");
        const trimmedLead = enforceSentenceCap(baseWin, 1).replace(/([.!?])+$/, "");
        const suffixes = [
          `—especially wrapping up ${cleanTask}!`,
          `—nice clean finish on ${cleanTask}!`,
          `—getting ${cleanTask} done counts!`,
        ];
        const chosenSuffix = suffixes[hashPlanSeed(`${plan.seedKey}:wintask`, suffixes.length)]!;
        text = `${trimmedLead}${chosenSuffix}`;
      } else {
        text = baseWin;
      }
      break;
    }

    case "explain_topic": {
      text = realizeCharacterTechnicalOrTopic({
        behaviour,
        plan,
        userMessage,
        intentAnalysis,
        context,
        cleanUser,
        values,
        keepCompact,
      });
      break;
    }

    case "companion_question": {
      const q = intentAnalysis.companionQuery;
      if (q?.kind === "preference_choice" && q.options) {
        const [optA, optB] = q.options;
        const pair = `${optA} ${optB}`.toLowerCase();
        const preferWarm = behaviour.conversational_initiative.preferenceChoiceVibe.preferWarmOrTea;
        let chosen = optA;
        let reason = behaviour.conversational_initiative.preferenceChoiceVibe.teaReason;
        if (/\btea\b/.test(pair) && /\bcoffee\b/.test(pair)) {
          chosen = preferWarm
            ? (/\btea\b/i.test(optA) ? optA : optB)
            : (/\bcoffee\b/i.test(optA) ? optA : optB);
          reason = preferWarm
            ? behaviour.conversational_initiative.preferenceChoiceVibe.teaReason
            : behaviour.conversational_initiative.preferenceChoiceVibe.coffeeReason;
        }
        text = `As ${cleanBuddy} (keeping things purely to desk vibe, since I'm a digital companion), I lean toward ${chosen}—${reason}.`;
      } else if (q?.kind === "relational_check" && q.subject === "proud") {
        text = pickCharacterLine(
          behaviour.encouragement_behaviour,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_proud`,
          plan,
        );
      } else if (q?.kind === "relational_check" && q.subject === "mad") {
        text = voiceHelper.notMad(cleanUser);
      } else {
        const tier = relationship?.tier ?? "stranger_new";
        text = pickCharacterLine(
          behaviour.affection_expression[tier],
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_relq`,
          plan,
        );
      }
      break;
    }

    case "banter_or_affection": {
      if (primaryIntent === "compliment_affection") {
        text = pickCharacterLine(
          behaviour.teasing_style.praiseReactions,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_praise`,
          plan,
        );
      } else if (primaryIntent === "joke_teasing") {
        if (plan.suppressHumour || commStyle?.avoidHumourStyles?.length) {
          text = voiceHelper.humourAdjusted(cleanUser);
        } else {
          text = pickCharacterLine(
            [...behaviour.teasing_style.playfulBanter, ...behaviour.humour_style.lightQuips],
            values,
            behaviour,
            context,
            `${plan.seedKey}:cb_banter`,
            plan,
          );
        }
      } else {
        const tier = relationship?.tier ?? "stranger_new";
        text = pickCharacterLine(
          behaviour.affection_expression[tier],
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_aff`,
          plan,
        );
      }
      break;
    }

    case "followup_elaboration": {
      const alsoTired = plan.secondaryActs.includes("validate_distress");
      if (alsoTired) {
        text = pickCharacterLine(
          behaviour.empathy_style.tired,
          values,
          behaviour,
          context,
          `${plan.seedKey}:cb_ftired`,
          plan,
        );
      } else {
        const subjBit = subTopic ? ` on ${subTopic}` : "";
        text = voiceHelper.elaborationFollow(subjBit, cleanUser);
      }
      break;
    }

    case "warm_checkin":
    default: {
      if (plan.dialogueStrategy === "clear_topic_reset") {
        text = voiceHelper.topicReset(cleanUser);
        break;
      }
      if (primaryIntent === "character_request") {
        const wantsLooks = /\b(?:look like|how do you look|describe yourself|appearance)\b/i.test(userMessage);
        const pool = wantsLooks
          ? behaviour.special_mannerisms.identityAppearance
          : behaviour.special_mannerisms.identitySelfIntro;
        text = pickCharacterLine(pool, values, behaviour, context, `${plan.seedKey}:cb_id`, plan);
        break;
      }
      if (plan.dialogueStrategy === "selective_callback" && plan.memoryCallbackFact) {
        text = voiceHelper.selectiveCallback(plan.memoryCallbackFact.value, cleanUser);
        break;
      }
      const encRequested = /\b(?:encourage|cheer me|pep talk|motivat|boost)\b/i.test(userMessage);
      const suppressQuips = Boolean(plan.suppressHumour || commStyle?.suppressHumourByStyle || commStyle?.avoidHumourStyles?.length);
      const allEmotionLines = Object.values(behaviour.emotional_expression)
        .flatMap((entry) => entry.moodLines)
        .slice(0, 6);
      const dynIntro = pickCharacterDynamicIntro(
        behaviour.character_id,
        cleanUser,
        plan,
        context.recentOutputs,
        hashPlanSeed,
      );
      const basePool = encRequested
        ? behaviour.encouragement_behaviour
        : [
            ...behaviour.conversational_initiative.checkins,
            ...(dynIntro ? [dynIntro] : []),
            ...(relationship ? behaviour.affection_expression[relationship.tier] : []),
            ...(suppressQuips ? [] : behaviour.humour_style.lightQuips),
            ...(commStyle?.dislikeGenericMotivation ? [] : behaviour.encouragement_behaviour),
            ...allEmotionLines,
          ];
      text = pickCharacterLine(basePool, values, behaviour, context, `${plan.seedKey}:cb_chk`, plan);
      break;
    }
  }

  // 5. Post-realization Character Cadence (topic pivot, tier closing, question initiative, exact-repeat dedup)
  const avoidBeh = new Set(plan.variationHints?.avoidFollowUpBehaviours ?? []);
  if (
    !keepCompact &&
    primaryIntent !== "greeting" &&
    primaryIntent !== "goodbye" &&
    primaryIntent !== "character_request" &&
    plan.primaryAct !== "validate_distress" &&
    plan.primaryAct !== "confirm_correction" &&
    plan.primaryAct !== "explain_topic" &&
    plan.dialogueStrategy !== "clear_topic_reset" &&
    plan.dialogueStrategy !== "honest_offline_limit" &&
    (!plan.emotionNuance || plan.emotionNuance === "neutral") &&
    context.topicChanged &&
    context.previousTopic &&
    context.previousTopic !== context.currentTopic &&
    topicLabel !== "that" &&
    !avoidBeh.has("topic_connector") &&
    !text.toLowerCase().includes(topicLabel)
  ) {
    const pivot = pickCharacterLine(
      behaviour.conversational_initiative.topicPivots,
      values,
      behaviour,
      context,
      `${plan.seedKey}:cb_piv`,
      plan,
    );
    text = `${text} ${pivot}`;
  }

  if (
    !keepCompact &&
    relationship &&
    (relationship.tier === "comfortable" || relationship.tier === "close_companion") &&
    plan.primaryAct !== "validate_distress" &&
    plan.primaryAct !== "acknowledge_minimal" &&
    plan.primaryAct !== "admit_missing_info" &&
    plan.primaryAct !== "farewell" &&
    !avoidBeh.has("warm_closing") &&
    context.interactionCount % 3 === 2
  ) {
    const closing = pickCharacterLine(
      behaviour.conversational_initiative.warmClosings,
      values,
      behaviour,
      context,
      `${plan.seedKey}:cb_wcl`,
      plan,
    );
    if (closing && !text.toLowerCase().includes(closing.toLowerCase())) {
      text = `${text} ${closing}`;
    }
  }

  if (
    !keepCompact &&
    plan.shouldAskFollowUpQuestion &&
    !plan.variationHints?.preferNonQuestionClosure &&
    plan.dialogueStrategy !== "honest_offline_limit" &&
    plan.dialogueStrategy !== "clear_topic_reset" &&
    !text.includes("?") &&
    (primaryIntent === "casual_conversation" || primaryIntent === "unknown")
  ) {
    const qLine = pickCharacterLine(
      behaviour.conversational_initiative.followUpQuestions,
      values,
      behaviour,
      context,
      `${plan.seedKey}:cb_fq`,
      plan,
    );
    if (qLine) {
      text = `${text} ${qLine}`;
    }
  }

  const lastOutput = context.recentOutputs[context.recentOutputs.length - 1] ?? "";
  if (
    (text === lastOutput || context.recentOutputs.includes(text)) &&
    plan.variationHints?.allowNaturalRepetitionReason !== "safety_boundary" &&
    plan.variationHints?.allowNaturalRepetitionReason !== "repeated_user_recall"
  ) {
    const softeners = behaviour.vocabulary_preferences.softeners;
    const warmClosings = behaviour.conversational_initiative.warmClosings;
    const openerPool = behaviour.vocabulary_preferences.openers;
    const extraIntros = getCharacterPlanningDisposition(behaviour.character_id).styleIntro(cleanUser);
    const dynamicAdditions = [
      ...behaviour.special_mannerisms.dedupTails,
      ...warmClosings,
      ...extraIntros,
      ...(softeners.length > 0 && topicLabel !== "that" ? [`Keeping ${topicLabel} ${softeners[0]}.`] : []),
    ];
    // Try rotating an opener cleanly first so 2-sentence characters keep high surface variation without truncation
    const opener = openerPool.length > 0
      ? pickCharacterLine(openerPool, values, behaviour, context, `${plan.seedKey}:cb_open_var`, plan)
      : "";
    const withOpener = opener && !text.toLowerCase().startsWith(opener.toLowerCase()) ? `${opener} ${text}` : "";
    if (withOpener && !context.recentOutputs.includes(withOpener)) {
      text = withOpener;
    } else {
      const leadSentence = enforceSentenceCap(text, 1);
      const tail = pickCharacterLine(
        dynamicAdditions,
        values,
        behaviour,
        context,
        `${plan.seedKey}:cb_dedup`,
        plan,
      );
      if (tail && !leadSentence.includes(tail) && analyzeResponseFeatures(leadSentence).openingKey !== extractOpeningKey(tail)) {
        text = `${leadSentence} ${tail}`;
      }
    }
  }

  if (!behaviour.sentence_patterns.allowExclamations || commStyle?.encouragementPreference === "quiet" || commStyle?.dislikeExcessiveEmojis) {
    text = text.replace(/!+/g, ".");
  }
  if ((commStyle?.prefersFewerQuestions || plan.variationHints?.preferNonQuestionClosure) && !plan.requiresClarification && plan.primaryAct !== "answer_memory_recall") {
    text = text.replace(/\?/g, ".");
  }

  const preserveExampleCap =
    plan.explanationFormat === "example" || plan.explanationFormat === "code_only" || plan.explanationFormat === "step_by_step"
      ? 4
      : 0;
  const cap = Math.max(
    preserveExampleCap,
    Math.min(plan.maxSentences, behaviour.sentence_patterns.maxSentencesCap + (plan.isExplanatory ? 1 : 0)),
  );
  text = enforceSentenceCap(text, Math.max(1, cap));
  text = text.replace(/\s+/g, " ").trim();
  void profile;
  void lowerMsg;

  return {
    text,
    preferredAnimation: fallbackAnimation.anim,
    visualFeedback: fallbackAnimation.visual,
  };
}

function realizeCharacterTechnicalOrTopic(input: {
  behaviour: CharacterBehaviourConfig;
  plan: DialoguePlan;
  userMessage: string;
  intentAnalysis: IntentAnalysis;
  context: ContextSnapshot;
  cleanUser: string;
  values: Record<string, string>;
  keepCompact: boolean;
}): string {
  const { behaviour, plan, userMessage, intentAnalysis, context, cleanUser, values, keepCompact } = input;
  const lower = userMessage.toLowerCase();
  const format = plan.explanationFormat ?? "brief";
  const prefix =
    plan.suppressHumour || plan.communicationStyle?.suppressHumourByStyle
      ? behaviour.special_mannerisms.calmExplainPrefix
      : behaviour.special_mannerisms.explainPrefix;
  const voiceHelper = getCharacterNuanceVoice(behaviour.character_id);
  const disp = getCharacterPlanningDisposition(behaviour.character_id);

  if (plan.dialogueStrategy === "honest_offline_limit") {
    return voiceHelper.offlineLimit(plan.externalLimitTopic ?? "live online information", cleanUser);
  }

  const ackLead = plan.multiIntentAck ? `${plan.multiIntentAck}! ` : "";

  const normalizedTechMsg = normalizeMessyEnglish(userMessage).normalized;
  const techHit = resolveOfflineTechnicalConcept(normalizedTechMsg, {
    format,
    activeThread: context.activeThread,
  });
  if (techHit) {
    if (format === "code_only") {
      return `${ackLead}${techHit.explanation}`;
    }
    const tersePrefixMap: Readonly<Record<string, string>> = {
      obanai: "Direct point:",
      giyu: "Briefly:",
      nezuko: "Mmm! *attentive nod*",
    };
    const effectivePrefix = disp.terseExplain
      ? (tersePrefixMap[behaviour.character_id] ?? prefix)
      : prefix;
    const tail =
      !keepCompact && !disp.terseExplain && disp.appendsAnalogyOrNuance && format !== "brief"
        ? ` ${disp.technicalTail(techHit, cleanUser, keepCompact)}`
        : "";
    return `${ackLead}${effectivePrefix ? `${effectivePrefix} ` : ""}${techHit.explanation}${tail}`.trim();
  }

  // Ordered function/item resolution without inventing code details (e.g. "explain why the second function is necessary")
  const resolvedKind = context.lastReferenceResolution?.resolvedEntity?.kind;
  const resolvedName = context.lastReferenceResolution?.resolvedEntity?.label;
  if (resolvedName && /\bfunction|method|helper\b/i.test(lower)) {
    return `${ackLead}${disp.terseExplain ? "" : `${prefix} `}I can't inspect your local code for \`${resolvedName}\`, though separating a dedicated validation/helper function generally isolates checks from parsing cleanly.`;
  }

  if (plan.groundedFactsUsed.length > 0 && /\b(?:when|how|what should i|prep|prepare|do for)\b/i.test(lower)) {
    const fact = plan.groundedFactsUsed[0]!;
    if (/^\s*when\b/i.test(lower)) {
      return voiceHelper.recallConfirmed(fact.value, cleanUser);
    }
    return `${prefix} For ${fact.value}, tackle one clear piece at a time and leave room for a short breather, ${cleanUser}.`;
  }

  if (intentAnalysis.contextLink?.linkedToPreviousTurn) {
    const subj = plan.activeSubTopic ?? intentAnalysis.contextLink.linkedSubject ?? context.currentTopic.replace(/_/g, " ");
    if (subj && subj !== "general" && (resolvedKind === "person" || resolvedKind === "pet" || resolvedKind === "item")) {
      return `${ackLead}${voiceHelper.elaborationFollow(` about ${subj}`, cleanUser)}`;
    }
    const hasSubj = Boolean(subj && subj !== "general");
    return hasSubj
      ? `${ackLead}${prefix} Regarding ${subj}, I don't see your local logs or files from here—share the exact behavior you're seeing.`
      : `Which earlier detail did you mean, ${cleanUser}? Share a tiny bit more context cleanly.`;
  }

  if (/\b(?:should i|better to|would you recommend)\b/i.test(lower)) {
    return voiceHelper.practicalAdvice(cleanUser);
  }

  return pickCharacterLine(
    behaviour.disagreement_behaviour.unknownFallback,
    values,
    behaviour,
    context,
    `${plan.seedKey}:cb_expl_unk`,
    plan,
  );
}
