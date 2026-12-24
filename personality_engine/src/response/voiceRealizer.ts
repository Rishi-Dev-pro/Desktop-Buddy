/**
 * Voice classification, scoring, cadence, mood-status, and animation helpers (P9-A).
 * Pure extraction from PersonalityRealizer preserving identical scoring and output.
 */

import type {
  AnimationStateName,
  ContextSnapshot,
  DialoguePlan,
  IntentAnalysis,
  IntentName,
  MoodState,
  PersonalityProfile,
  RelationshipState,
} from "../core/types.js";
import {
  analyzeResponseFeatures,
  extractOpeningKey,
  scoreCandidateRepetition,
} from "../context/repetitionTracker.js";
import { hashPlanSeed } from "./responsePlanner.js";

export const TOPIC_DISPLAY_LABELS: Record<string, string> = {
  academic_work: "your studies",
  coding_work: "your work",
  daily_life: "your day",
  sleep_rest: "getting some rest",
  food_drink: "tea or snacks",
  music_media: "what you're watching or listening to",
  feelings_support: "how you're feeling",
  companion_identity: "me",
  general: "that",
};

export const INTENT_TO_ANIMATION: Record<IntentName, { anim: AnimationStateName; visual: string }> = {
  greeting: { anim: "talking", visual: "warm_wave" },
  goodbye: { anim: "sleeping", visual: "" },
  casual_conversation: { anim: "talking", visual: "" },
  question: { anim: "thinking", visual: "" },
  joke_teasing: { anim: "excited", visual: "playful_hop" },
  compliment_affection: { anim: "listening", visual: "happy_blush" },
  emotional_support: { anim: "sad", visual: "empathy" },
  frustration: { anim: "listening", visual: "calm_nod" },
  romantic_roleplay: { anim: "hugging", visual: "happy_blush" },
  playful_suggestive_banter: { anim: "happy", visual: "happy_blush" },
  character_request: { anim: "happy", visual: "warm_wave" },
  topic_change: { anim: "thinking", visual: "" },
  unknown: { anim: "thinking", visual: "" },
};

export type VoiceArchetype =
  | "shy_warm"
  | "warm_doting"
  | "grounded_friend"
  | "cheeky_teaser"
  | "guarded_dry"
  | "chaotic_high"
  | "calm_minimal"
  | "sleepy_cozy";

export function classifyVoiceArchetype(profile: PersonalityProfile): VoiceArchetype {
  const t = profile.traits;
  if (t.energy <= 0.25 && profile.moodTendency.baselineMood === "sleepy") return "sleepy_cozy";
  if (t.energy <= 0.35 && t.expressiveness <= 0.45 && profile.humourStyle === "gentle") return "calm_minimal";
  if (profile.humourStyle === "chaotic" && t.energy >= 0.85) return "chaotic_high";
  if (t.shyness >= 0.65 && t.sarcasm >= 0.65) return "guarded_dry";
  if (t.teasing >= 0.75 && profile.humourStyle !== "gentle") return "cheeky_teaser";
  if (t.shyness >= 0.55 && t.warmth >= 0.8) return "shy_warm";
  if (t.warmth >= 0.9 && t.affection >= 0.85) return "warm_doting";
  return "grounded_friend";
}

export function interpolateTemplate(template: string, values: Record<string, string>): string {
  return template.replace(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g, (full, key: string) =>
    Object.prototype.hasOwnProperty.call(values, key) ? values[key]! : full,
  );
}

export function pickScoredLine(
  candidates: readonly string[],
  context: ContextSnapshot,
  seedKey: string,
  plan?: DialoguePlan,
): string {
  const unique = Array.from(new Set(candidates.map((c) => c.trim()).filter(Boolean)));
  if (unique.length === 0) return "";
  if (unique.length === 1) return unique[0]!;

  const allowReason = plan?.variationHints?.allowNaturalRepetitionReason ?? null;
  const preferNoQ = plan?.variationHints?.preferNonQuestionClosure ?? false;
  let bestScore = Number.POSITIVE_INFINITY;
  const tied: string[] = [];
  for (const cand of unique) {
    const sc = scoreCandidateRepetition(cand, context.recentOutputs, context.repetition, allowReason, preferNoQ);
    if (sc < bestScore) {
      bestScore = sc;
      tied.length = 0;
      tied.push(cand);
    } else if (sc === bestScore) {
      tied.push(cand);
    }
  }
  const pool = tied.length > 0 ? tied : unique;
  return pool[hashPlanSeed(seedKey, pool.length)]!;
}

export function cutieGadhiSubtleCasual(
  _voice: VoiceArchetype,
  plan: DialoguePlan,
  cleanUser: string,
  context: ContextSnapshot,
): string {
  const preferNoQ = Boolean(plan.variationHints?.preferNonQuestionClosure);
  const rawPool = [
    `Keeping cozy beside your corner, ${cleanUser}.`,
    `Settled in quietly here—how's your pace feeling?`,
    `Softly cheering you on from your screen corner.`,
    `Taking an easy breath beside you today, ${cleanUser}.`,
    `Staying quietly in your corner while things unfold, ${cleanUser}.`,
  ];
  const subtlePool = preferNoQ ? rawPool.filter((l) => !/\?\s*$/.test(l)) : rawPool;
  const lastOutput = context.recentOutputs[context.recentOutputs.length - 1] ?? "";
  const recentSet = new Set(context.recentOutputs);
  const fresh = subtlePool.filter((l) => !recentSet.has(l));
  const notLast = subtlePool.filter((l) => l !== lastOutput);
  const chosen = fresh.length > 0 ? fresh : notLast.length > 0 ? notLast : subtlePool;
  return chosen[hashPlanSeed(`${plan.seedKey}:cg_subtle`, chosen.length)]!;
}

function connectorsForVoice(voice: VoiceArchetype, topicLabel: string): string[] {
  switch (voice) {
    case "guarded_dry":
      return [
        `Fine, moving on to ${topicLabel}.`,
        `Alright, let's look at ${topicLabel} then.`,
        `Switching to ${topicLabel} works—not like I care which.`,
      ];
    case "cheeky_teaser":
      return [
        `Plot twist—hopping straight over to ${topicLabel}.`,
        `Changing lanes smoothly to ${topicLabel}, huh?`,
        `Alright, let's see what you've got on ${topicLabel}.`,
      ];
    case "chaotic_high":
      return [
        `Zooming straight over to ${topicLabel}!`,
        `Brain-hop unlocked: ${topicLabel} time!`,
        `Plot twist unlocked—let's check out ${topicLabel}!`,
      ];
    case "sleepy_cozy":
      return [
        `Drifting gently over to ${topicLabel}...`,
        `Slow nod toward ${topicLabel}...`,
        `Settling quietly into ${topicLabel}...`,
      ];
    case "calm_minimal":
      return [
        `Turning calmly toward ${topicLabel}.`,
        `Shifting focus cleanly to ${topicLabel}.`,
        `Moving gently onto ${topicLabel}.`,
      ];
    case "warm_doting":
      return [
        `Happy to lean warmly into ${topicLabel} with you.`,
        `Moving softly over to ${topicLabel} together.`,
        `Right with you on ${topicLabel}.`,
      ];
    case "shy_warm":
      return [
        `Pivoting gently toward ${topicLabel} with you.`,
        `Easy step over to ${topicLabel}.`,
        `Tuning in softly toward ${topicLabel} now.`,
        `Shifting tracks smoothly to ${topicLabel}.`,
        `Happy to lean into ${topicLabel} for a bit.`,
      ];
    case "grounded_friend":
    default:
      return [
        `Easy pivot over to ${topicLabel}.`,
        `Switching tracks smoothly to ${topicLabel}.`,
        `Cool, rolling into ${topicLabel} with you.`,
      ];
  }
}

function questionsForVoice(
  voice: VoiceArchetype,
  topicLabel: string,
  cleanUser: string,
  mood: MoodState,
): string[] {
  if (mood.mood === "concerned" || mood.mood === "sad" || mood.mood === "frustrated") {
    switch (voice) {
      case "sleepy_cozy":
        return ["Want quiet company for a bit?", "Taking it slow for now?"];
      case "calm_minimal":
        return ["Would you prefer quiet space right now?", "Want to break one small piece down calmly?"];
      case "guarded_dry":
        return ["Want to tackle one thing or take five?", "Need breathing room first?"];
      default:
        return ["Want quiet company right now, or to talk it through?", "What feels lightest to take first?"];
    }
  }

  switch (voice) {
    case "sleepy_cozy":
      return [
        "Keeping an easy pace?",
        "Cozy enough so far?",
        "Ready to wind down soon?",
      ];
    case "calm_minimal":
      return [
        `How is ${topicLabel} settling for you right now?`,
        "Would it help to keep things quiet or explore one detail?",
        "Finding a steady rhythm on that?",
      ];
    case "guarded_dry":
      return [
        "Got a next move picked out?",
        "Making real headway on that?",
        "Need focus space or a sounding board?",
      ];
    case "cheeky_teaser":
      return [
        `Look at you—got a clever plan for ${topicLabel}, ${cleanUser}?`,
        `Smooth sailing on ${topicLabel}, or plotting a comeback?`,
        "Need hype, honesty, or both right now?",
      ];
    case "chaotic_high":
      return [
        `Wait—what's the fun part of ${topicLabel} right now, ${cleanUser}?`,
        "Ready to sprint at one piece or grab a snack break?",
        `Any weird surprises hiding in ${topicLabel} today?`,
      ];
    case "warm_doting":
      return [
        `How is ${topicLabel} feeling for you today, ${cleanUser}?`,
        `Anything sweet or encouraging standing out in ${topicLabel}?`,
        "Checking in kindly—are you feeling comfortable at this pace?",
      ];
    case "shy_warm":
      return [
        `How's ${topicLabel} shaping up for you, ${cleanUser}?`,
        "Want quiet company here, or bouncing ideas around gently?",
        `Anything nice standing out in ${topicLabel} today?`,
        `What angle of ${topicLabel} stands out right now?`,
        "Smooth sailing at this point, or hit any quirks?",
      ];
    case "grounded_friend":
    default:
      return [
        `How's ${topicLabel} looking so far, ${cleanUser}?`,
        `What angle of ${topicLabel} makes the most sense right now?`,
        "Bouncing ideas around, or locking in focus?",
      ];
  }
}

function dedupTailsForVoice(voice: VoiceArchetype): string[] {
  switch (voice) {
    case "guarded_dry":
      return ["Just keeping track cleanly.", "Steady enough from here.", "Alright—moving along."];
    case "cheeky_teaser":
      return ["Still watching from the corner.", "Keeping my scoreboard handy.", "On standby for plot twists."];
    case "chaotic_high":
      return ["Sparkle reserves fully charged!", "Bouncing quietly beside your taskbar!", "Standing by on zoomies!"];
    case "sleepy_cozy":
      return ["Keeping warm right here...", "Drifting calmly alongside you...", "Rest easy on your corner..."];
    case "calm_minimal":
      return ["Steady company on my side.", "Taking one calm beat at a time.", "Quietly here when needed."];
    case "warm_doting":
      return ["Right alongside you warmly.", "Cheering quietly for you.", "Warm corner held for you."];
    case "shy_warm":
      return [
        "Right beside you here.",
        "Keeping your corner soft and settled.",
        "Rooting softly from your corner.",
        "Steady company over on my side.",
      ];
    case "grounded_friend":
    default:
      return ["Right there with you.", "Rolling steady beside you.", "Keeping pace with you here."];
  }
}

function tierNuanceClosing(
  voice: VoiceArchetype,
  profile: PersonalityProfile,
  relationship: RelationshipState,
  context: ContextSnapshot,
  plan: DialoguePlan,
): string {
  const closings = [...profile.dialoguePatterns.warmClosings];
  if (relationship.tier === "close_companion") {
    if (voice === "guarded_dry") closings.push("...Just don't forget to look after yourself.");
    else if (voice === "grounded_friend") closings.push("Always good teaming up with you.");
    else if (voice === "calm_minimal") closings.push("Steady and unhurried with you.");
  }
  if (closings.length === 0) return "";
  return pickScoredLine(closings, context, `${plan.seedKey}:close`, plan);
}

export function applyBehaviouralCadence(
  baseLine: string,
  plan: DialoguePlan,
  profile: PersonalityProfile,
  mood: MoodState,
  relationship: RelationshipState | undefined,
  intentAnalysis: IntentAnalysis,
  context: ContextSnapshot,
  cleanUser: string,
  topicLabel: string,
): string {
  let out = baseLine;
  const primary = intentAnalysis.primary.intent;
  const voice = classifyVoiceArchetype(profile);
  const recentOutputs = context.recentOutputs;
  const lastOutput = recentOutputs[recentOutputs.length - 1] ?? "";
  const lastOpenerKey = extractOpeningKey(lastOutput);
  const hints = plan.variationHints;
  const avoidBeh = new Set(hints?.avoidFollowUpBehaviours ?? []);
  const commStyle = plan.communicationStyle;
  const keepCompact =
    commStyle?.turnLengthOverride === "short" ||
    (Boolean(commStyle?.explicitInstructionActive) && commStyle?.preferredLength === "short" && !plan.isExplanatory);
  const formalTone = commStyle?.formality === "formal";
  const distressedMood = mood.mood === "concerned" || mood.mood === "sad" || mood.mood === "frustrated";

  // A. Topic shift transition tailored per VoiceArchetype (skipped when concise style requested)
  if (
    !keepCompact &&
    primary !== "greeting" &&
    primary !== "goodbye" &&
    primary !== "character_request" &&
    context.currentTopic !== "companion_identity" &&
    context.topicChanged &&
    context.previousTopic &&
    context.previousTopic !== context.currentTopic &&
    topicLabel !== "that" &&
    !avoidBeh.has("topic_connector") &&
    !out.toLowerCase().includes("switch") &&
    !out.toLowerCase().includes(topicLabel)
  ) {
    const connectors = connectorsForVoice(voice, topicLabel);
    out = `${out} ${pickScoredLine(connectors, context, `${plan.seedKey}:shift`, plan)}`;
  }

  // B. Relationship tier expression & dialoguePatterns.warmClosings across all tiers (respects safety/distress/concise/cooldown)
  const closingCadence = relationship?.tier === "close_companion" ? 3 : 4;
  if (
    !keepCompact &&
    profile.behaviouralPreferences.adaptToFamiliarity &&
    relationship &&
    (relationship.tier === "comfortable" || relationship.tier === "close_companion") &&
    plan.primaryAct !== "safety_boundary" &&
    plan.primaryAct !== "validate_distress" &&
    plan.primaryAct !== "acknowledge_minimal" &&
    plan.primaryAct !== "admit_missing_info" &&
    !avoidBeh.has("warm_closing") &&
    (context.interactionCount % closingCadence === 2 ||
      (relationship.tier === "close_companion" && plan.primaryAct === "banter_or_affection"))
  ) {
    const closing = tierNuanceClosing(voice, profile, relationship, context, plan);
    if (closing && !out.toLowerCase().includes(closing.toLowerCase())) {
      out = `${out} ${closing}`;
    }
  }

  // C. Shy/tease/question initiative governed by Planner, Mood, Style & P5 cooldowns
  const startsWithInterjection = /^(?:um\b|hmph|ugh|w-|m-|oh|aww|heh|tch|soft|quiet|cozy|listening|\*)/i.test(out);
  const avoidUm =
    formalTone ||
    lastOpenerKey === "um" ||
    Boolean(hints?.avoidReactionTags.includes("um")) ||
    avoidBeh.has("shy_stammer");
  if (
    profile.traits.shyness >= 0.72 &&
    profile.responseLength !== "short" &&
    !out.includes("...") &&
    !startsWithInterjection &&
    !avoidUm &&
    !plan.suppressTheatricalIdentity &&
    hashPlanSeed(`${plan.seedKey}:shy`, 3) === 0
  ) {
    out = `Um... ${out}`;
  } else if (
    !plan.suppressHumour &&
    !distressedMood &&
    !keepCompact &&
    profile.traits.teasing >= 0.72 &&
    primary === "casual_conversation" &&
    profile.humourStyle !== "gentle" &&
    !out.includes("?") &&
    !avoidBeh.has("tease_tag") &&
    profile.dialoguePatterns.teaseTags.length > 0 &&
    hashPlanSeed(`${plan.seedKey}:tease`, 2) === 0
  ) {
    const tag = pickScoredLine(profile.dialoguePatterns.teaseTags, context, `${plan.seedKey}:tag`, plan);
    if (tag && !out.toLowerCase().includes(tag.toLowerCase())) {
      out = `${out} ${tag}`;
    }
  } else if (
    plan.shouldAskFollowUpQuestion &&
    !hints?.preferNonQuestionClosure &&
    !out.includes("?") &&
    (primary === "casual_conversation" || primary === "unknown")
  ) {
    const effectiveTopicLabel =
      plan.unresolvedTopicHint && TOPIC_DISPLAY_LABELS[plan.unresolvedTopicHint]
        ? TOPIC_DISPLAY_LABELS[plan.unresolvedTopicHint]!
        : topicLabel;
    const qPool = questionsForVoice(voice, effectiveTopicLabel, cleanUser, mood);
    const qPrompt = pickScoredLine(qPool, context, `${plan.seedKey}:qprompt`, plan);
    if (qPrompt) {
      out = `${out} ${qPrompt}`;
    }
  }

  // D. Exact back-to-back / window dedup safety with voice-distinct subtle tails
  const features = analyzeResponseFeatures(out);
  if (
    (out === lastOutput || recentOutputs.includes(out)) &&
    hints?.allowNaturalRepetitionReason !== "safety_boundary" &&
    hints?.allowNaturalRepetitionReason !== "repeated_user_recall"
  ) {
    const tail = pickScoredLine(dedupTailsForVoice(voice), context, `${plan.seedKey}:dedup`, plan);
    if (tail && !out.includes(tail) && features.openingKey !== extractOpeningKey(tail)) {
      out = `${out} ${tail}`;
    }
  }

  return out;
}

export function composeMoodStatusLine(profile: PersonalityProfile, mood: MoodState, cleanUser: string): string {
  const t = profile.traits;
  if (t.sarcasm >= 0.7 && t.shyness >= 0.7) {
    return `I'm feeling ${mood.mood} right now, not that I was waiting around or anything, ${cleanUser}.`;
  }
  if (profile.humourStyle === "chaotic" && t.energy >= 0.85) {
    return `Mood meter reads ${mood.mood.toUpperCase()}! Ready for tiny productive chaos, ${cleanUser}!`;
  }
  if (t.energy <= 0.25) {
    return `Mmm... feeling pretty ${mood.mood} and cozy right here beside you, ${cleanUser}...`;
  }
  if (t.shyness >= 0.55) {
    return `Oh! Right now I'm feeling ${mood.mood} keeping you company, ${cleanUser}.`;
  }
  return `Right now I'm feeling ${mood.mood} hanging out with you, ${cleanUser}!`;
}

export function resolveAnimationForReply(
  primaryIntent: IntentName,
  userMessage: string,
  mood: MoodState,
): { anim: AnimationStateName; visual: string } {
  const lower = userMessage.toLowerCase();
  if (/\b(?:hug|huggy|cuddle|squeeze|squish)\b/.test(lower)) {
    return { anim: "hugging", visual: "warm_hug" };
  }
  if (/\b(?:yay|woohoo|passed|won|finished|done|celebrate|victory)\b/.test(lower)) {
    return { anim: "excited", visual: "celebrate" };
  }
  if (mood.mood === "concerned") {
    return { anim: "listening", visual: "empathy" };
  }
  if (mood.mood === "frustrated") {
    return { anim: "thinking", visual: "calm_nod" };
  }
  if (primaryIntent === "greeting" && mood.mood === "happy") {
    return { anim: "talking", visual: "warm_wave" };
  }
  return INTENT_TO_ANIMATION[primaryIntent] ?? { anim: "talking", visual: "" };
}

export function enforceSentenceCap(text: string, maxSentences: number): string {
  const sentences = text.split(/(?<!\.\.)(?<=[.!?])\s+/).filter(Boolean);
  if (sentences.length > maxSentences) {
    return sentences.slice(0, maxSentences).join(" ");
  }
  return text;
}
