/**
 * Multi-dimensional, bounded repetition tracker for extended conversations (P5).
 *
 * Tracks 10 distinct surface and behavioural dimensions with fixed small sliding windows
 * instead of relying solely on exact string matching. Zero external dependencies.
 */

import type { RepetitionDimensionSnapshot } from "../core/types.js";

const WINDOW_SMALL = 6;
const WINDOW_MEDIUM = 8;
const WINDOW_SUGGESTIONS = 10;

const REACTION_PREFIX_RE = /^(?:aww+|oh+|ooh+|hmm+|mmm+|hmph|ugh|hehe+|haha+|yay|woohoo|wait|um+|tch|eep|mhm|boop|peek-a-boo)\b/i;

const SUGGESTION_RULES: ReadonlyArray<{ tag: string; re: RegExp }> = [
  { tag: "water", re: /\b(?:sip of water|drink (?:some )?water|hydrate|glass of water)\b/i },
  { tag: "breath", re: /\b(?:slow|soft|deep|calm|gentle)\s+breath|\bbreathe\b/i },
  { tag: "step_away", re: /\bstep(?:ping)?\s+(?:away|back)|take (?:a )?(?:quick )?(?:two-minute |five|mini )?(?:break|breather|pause)\b/i },
  { tag: "tiny_step", re: /\b(?:one|tiny|small|single|first)\s+(?:step|piece|failure|task)\b/i },
  { tag: "shoulders", re: /\bdrop your shoulders\b/i },
  { tag: "rest_sleep", re: /\bget some rest|time to sleep|blanket time|rest right after|total crash|grab a nap\b/i },
  { tag: "tell_me_more", re: /\btell me more\b/i },
];

const ADVICE_RULES: ReadonlyArray<{ tag: string; re: RegExp }> = [
  { tag: "paced_work", re: /\b(?:steady pace|one thing at a time|easy pace|slow down)\b/i },
  { tag: "take_break", re: /\b(?:step back|step away|short break|quick pause|five minutes)\b/i },
  { tag: "gentle_self", re: /\b(?:don't have to rush|take your time|be gentle|no pressure)\b/i },
  { tag: "focus_first", re: /\b(?:focus on the first|check the first|poke one)\b/i },
];

const EMOTION_PATTERN_RULES: ReadonlyArray<{ tag: string; re: RegExp }> = [
  { tag: "soft_comfort", re: /\b(?:right beside you|staying right beside you|quieter? corner|carrying it alone)\b/i },
  { tag: "tired_rest", re: /\b(?:drained|low-battery|sleepy|rest cleanly|shut your eyes|rest a little)\b/i },
  { tag: "calm_grounding", re: /\b(?:slow breather|steady as we go|one steady step|calm sip)\b/i },
  { tag: "warm_proud", re: /\b(?:proud of you|well earned|victory lap|nice win|rare miracle)\b/i },
  { tag: "shy_flustered", re: /\b(?:beet pink|rosy pink|yarn blush|flustered|waiting around or anything)\b/i },
];

const PERSONALITY_TAG_RULES: ReadonlyArray<{ tag: string; re: RegExp }> = [
  { tag: "octopus_yarn", re: /\b(?:tentacle|pink yarn|yarn|crochet|bead eyes|stitches)\b/i },
  { tag: "tsundere_hmph", re: /\b(?:hmph|tch|not that i was|don't get weird|b-barely|not like i)\b/i },
  { tag: "sleepy_mmm", re: /^(?:mmm|mhm|yawn|\*yawns?\*)/i },
  { tag: "gremlin_caps", re: /\b[A-Z]{4,}\b|!!+/ },
  { tag: "affection_pet", re: /\b(?:sweet one|sunshine|sparkly)\b/i },
];

const TOPIC_CONNECTOR_RE = /\b(?:let's chat about|happy to pivot to|shifting gears toward|swapping tracks|switching over to|turning the spotlight toward)\b/i;

export interface ExtractedResponseFeatures {
  openingKey: string;
  reactionTag: string | null;
  emotionPatterns: string[];
  humourTags: string[];
  endedWithQuestion: boolean;
  questionStem: string | null;
  suggestionTags: string[];
  adviceTags: string[];
  followUpBehaviours: string[];
  personalityTags: string[];
}

export function extractOpeningKey(text: string): string {
  return text
    .toLowerCase()
    .replace(/\*[^*]{1,48}\*\s*/g, "")
    .replace(/[^a-z0-9\s']/g, " ")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .join(" ");
}

export function extractReactionTag(text: string): string | null {
  const cleaned = text.replace(/\*[^*]{1,48}\*\s*/g, "").trim();
  const match = cleaned.match(REACTION_PREFIX_RE);
  if (!match) return null;
  return match[0].toLowerCase().replace(/(.)\1+$/g, "$1");
}

export function extractQuestionStem(text: string): string | null {
  if (!/\?\s*$/.test(text)) return null;
  const tail = text.split(/(?<=[.!])\s+/).pop()?.toLowerCase() ?? text.toLowerCase();
  if (/\bwhat part of\b/.test(tail)) return "what_part";
  if (/\btell me more\b/.test(tail)) return "tell_me_more";
  if (/\bexplain it simply\b/.test(tail)) return "explain_simply";
  if (/\bsteady pace\b/.test(tail)) return "steady_pace";
  if (/\bwhich one|did you mean\b/.test(tail)) return "clarify_which";
  if (/\bhow(?:'s| is) (?:your|that|the)\b/.test(tail)) return "how_is_x";
  if (/\bwant to (?:unpack|tell|share|keep)\b/.test(tail)) return "want_to_x";
  return tail.replace(/[^a-z0-9\s]/g, " ").trim().split(/\s+/).slice(0, 3).join("_") || "generic_q";
}

export function analyzeResponseFeatures(
  text: string,
  meta?: { primaryAct?: string; suppressHumour?: boolean; usedWarmClosing?: boolean; usedTeaseTag?: boolean; usedShyStammer?: boolean },
): ExtractedResponseFeatures {
  const clean = text.trim();
  const openingKey = extractOpeningKey(clean);
  const reactionTag = extractReactionTag(clean);
  const endedWithQuestion = /\?\s*$/.test(clean);
  const questionStem = extractQuestionStem(clean);

  const emotionPatterns = EMOTION_PATTERN_RULES.filter((r) => r.re.test(clean)).map((r) => r.tag);
  const suggestionTags = SUGGESTION_RULES.filter((r) => r.re.test(clean)).map((r) => r.tag);
  const adviceTags = ADVICE_RULES.filter((r) => r.re.test(clean)).map((r) => r.tag);
  const personalityTags = PERSONALITY_TAG_RULES.filter((r) => r.re.test(clean)).map((r) => r.tag);

  const humourTags: string[] = [];
  if (!meta?.suppressHumour) {
    if (/\b(?:skill issue|rare miracle|mind-reading|plot twist|gremlin)\b/i.test(clean)) humourTags.push("playful_quip");
    if (/\b(?:hehe|boop|peek-a-boo|chaos|zoom)\b/i.test(clean)) humourTags.push("chaotic_or_cute_quip");
    if (meta?.usedTeaseTag) humourTags.push("tease_tag");
  }

  const followUpBehaviours: string[] = [];
  if (TOPIC_CONNECTOR_RE.test(clean)) followUpBehaviours.push("topic_connector");
  if (endedWithQuestion) followUpBehaviours.push("followup_question");
  if (meta?.usedWarmClosing) followUpBehaviours.push("warm_closing");
  if (meta?.usedTeaseTag) followUpBehaviours.push("tease_tag");
  if (meta?.usedShyStammer || /^(?:um\.\.\.)/i.test(clean)) followUpBehaviours.push("shy_stammer");

  return {
    openingKey,
    reactionTag,
    emotionPatterns,
    humourTags,
    endedWithQuestion,
    questionStem,
    suggestionTags,
    adviceTags,
    followUpBehaviours,
    personalityTags,
  };
}

function pushBounded<T>(arr: T[], value: T, maxLen: number): void {
  arr.push(value);
  if (arr.length > maxLen) {
    arr.shift();
  }
}

export class RepetitionTracker {
  private recentOpenings: string[] = [];
  private recentReactionTags: string[] = [];
  private recentEmotionPatterns: string[] = [];
  private recentHumourTags: string[] = [];
  private recentQuestionEndings: boolean[] = [];
  private recentQuestionStems: string[] = [];
  private recentSuggestionTags: string[] = [];
  private recentAdviceTags: string[] = [];
  private recentFollowUpBehaviours: string[] = [];
  private recentActSignatures: string[] = [];
  private recentPersonalityTags: string[] = [];
  private recentTwoTurnSignatures: string[] = [];
  private recentStrategies: string[] = [];

  recordTurn(
    text: string,
    meta?: {
      primaryAct?: string;
      secondaryActs?: string[];
      suppressHumour?: boolean;
      usedWarmClosing?: boolean;
      usedTeaseTag?: boolean;
      usedShyStammer?: boolean;
      strategy?: string;
    },
  ): void {
    const features = analyzeResponseFeatures(text, meta);

    if (features.openingKey) pushBounded(this.recentOpenings, features.openingKey, WINDOW_MEDIUM);
    if (features.reactionTag) pushBounded(this.recentReactionTags, features.reactionTag, WINDOW_MEDIUM);
    for (const tag of features.emotionPatterns) pushBounded(this.recentEmotionPatterns, tag, WINDOW_MEDIUM);
    for (const tag of features.humourTags) pushBounded(this.recentHumourTags, tag, WINDOW_MEDIUM);
    pushBounded(this.recentQuestionEndings, features.endedWithQuestion, WINDOW_SMALL);
    if (features.questionStem) pushBounded(this.recentQuestionStems, features.questionStem, WINDOW_MEDIUM);
    for (const tag of features.suggestionTags) pushBounded(this.recentSuggestionTags, tag, WINDOW_SUGGESTIONS);
    for (const tag of features.adviceTags) pushBounded(this.recentAdviceTags, tag, WINDOW_MEDIUM);
    for (const tag of features.followUpBehaviours) pushBounded(this.recentFollowUpBehaviours, tag, WINDOW_MEDIUM);
    for (const tag of features.personalityTags) pushBounded(this.recentPersonalityTags, tag, WINDOW_MEDIUM);

    const actSig = meta?.primaryAct
      ? meta.secondaryActs?.length
        ? `${meta.primaryAct}+${meta.secondaryActs.join("+")}`
        : meta.primaryAct
      : "unknown";
    pushBounded(this.recentActSignatures, actSig, WINDOW_MEDIUM);
    pushBounded(
      this.recentTwoTurnSignatures,
      `${actSig}|${features.reactionTag ?? features.openingKey}`,
      WINDOW_SMALL,
    );
    if (meta?.strategy) pushBounded(this.recentStrategies, meta.strategy, WINDOW_MEDIUM);
  }

  getSnapshot(): RepetitionDimensionSnapshot {
    return {
      recentOpenings: [...this.recentOpenings],
      recentReactionTags: [...this.recentReactionTags],
      recentEmotionPatterns: [...this.recentEmotionPatterns],
      recentHumourTags: [...this.recentHumourTags],
      recentQuestionEndings: [...this.recentQuestionEndings],
      recentQuestionStems: [...this.recentQuestionStems],
      recentSuggestionTags: [...this.recentSuggestionTags],
      recentAdviceTags: [...this.recentAdviceTags],
      recentFollowUpBehaviours: [...this.recentFollowUpBehaviours],
      recentActSignatures: [...this.recentActSignatures],
      recentPersonalityTags: [...this.recentPersonalityTags],
      recentTwoTurnSignatures: [...this.recentTwoTurnSignatures],
      recentStrategies: [...this.recentStrategies],
    };
  }

  reset(): void {
    this.recentOpenings = [];
    this.recentReactionTags = [];
    this.recentEmotionPatterns = [];
    this.recentHumourTags = [];
    this.recentQuestionEndings = [];
    this.recentQuestionStems = [];
    this.recentSuggestionTags = [];
    this.recentAdviceTags = [];
    this.recentFollowUpBehaviours = [];
    this.recentActSignatures = [];
    this.recentPersonalityTags = [];
    this.recentTwoTurnSignatures = [];
    this.recentStrategies = [];
  }
}

export function scoreCandidateRepetition(
  candidateText: string,
  recentOutputs: readonly string[],
  rep: RepetitionDimensionSnapshot | undefined,
  allowNaturalRepetitionReason: string | null = null,
  preferNonQuestionClosure = false,
): number {
  const clean = candidateText.trim();
  if (!clean) return 9999;

  // Authoritative safety boundaries & exact repeated user recall prioritize consistency over variety
  const relaxed =
    allowNaturalRepetitionReason === "safety_boundary" ||
    allowNaturalRepetitionReason === "repeated_user_recall";

  let score = 0;
  const lastOutput = recentOutputs[recentOutputs.length - 1] ?? "";
  const twoTurnsAgo = recentOutputs[recentOutputs.length - 2] ?? "";

  if (clean === lastOutput) score += relaxed ? 5 : 200;
  else if (clean === twoTurnsAgo) score += relaxed ? 4 : 95;
  else if (recentOutputs.includes(clean)) score += relaxed ? 3 : 60;

  if (!rep) return score;

  const features = analyzeResponseFeatures(clean);
  const openerWindow = rep.recentOpenings.slice(-5);
  const lastOpener = rep.recentOpenings[rep.recentOpenings.length - 1];
  const twoAgoOpener = rep.recentOpenings[rep.recentOpenings.length - 2];

  if (features.openingKey) {
    if (features.openingKey === lastOpener) score += relaxed ? 2 : 70;
    else if (features.openingKey === twoAgoOpener) score += relaxed ? 1 : 48;
    else if (openerWindow.includes(features.openingKey)) score += relaxed ? 1 : 32;
  }

  if (features.reactionTag) {
    const reactWindow = rep.recentReactionTags.slice(-4);
    const idx = reactWindow.lastIndexOf(features.reactionTag);
    if (idx !== -1) {
      score += relaxed ? 1 : 36 + idx * 4;
    }
  }

  for (const sugg of features.suggestionTags) {
    if (rep.recentSuggestionTags.slice(-7).includes(sugg)) {
      score += 46;
    }
  }

  for (const adv of features.adviceTags) {
    if (rep.recentAdviceTags.slice(-5).includes(adv)) {
      score += 30;
    }
  }

  for (const emo of features.emotionPatterns) {
    if (rep.recentEmotionPatterns.slice(-4).includes(emo)) {
      score += relaxed ? 1 : 18;
    }
  }

  if (features.questionStem && rep.recentQuestionStems.slice(-5).includes(features.questionStem)) {
    score += 34;
  }
  if (!relaxed && preferNonQuestionClosure && features.endedWithQuestion) {
    score += 95;
  }

  for (const ptag of features.personalityTags) {
    const count = rep.recentPersonalityTags.slice(-4).filter((t) => t === ptag).length;
    if (count >= 1) {
      score += ptag === "sleepy_mmm" || ptag === "octopus_yarn" ? 26 * count : 16 * count;
    }
  }

  return score;
}
