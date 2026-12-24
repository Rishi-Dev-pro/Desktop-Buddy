/**
 * Modular, negation-aware, clause-level, and context-sensitive multi-label intent analyzer (P2).
 * Combines:
 *  - Per-clause scoring & contrastive weighting ("but", "although", "however")
 *  - Negation & double-negation polarity scope ("not sad", "no longer frustrated", "don't dislike")
 *  - Explicit conversational move classification (acknowledgment, follow-up, correction, recall, etc.)
 *  - Pre-turn P1 context & reference linking without inventing missing context
 */

import type {
  ClauseInterpretation,
  ContextSnapshot,
  ConversationalMove,
  IntentAnalysis,
  IntentContextLink,
  IntentMatch,
  IntentName,
  ReferenceResolution,
} from "../core/types.js";
import { parseClausesWithNegation, type ParsedClause } from "./clauseParser.js";
import { normalizeMessyEnglish } from "./textNormalizer.js";
import {
  BARE_WHY_FOLLOWUP_RE,
  CLARIFICATION_MOVE_RE,
  CORRECTION_MOVE_RE,
  INTENT_RULES,
  LEADING_AUX_QUESTION_RE,
  NEGATIVE_OR_UNCERTAIN_ACK_RE,
  RECALL_MOVE_RE,
  SHORT_ACK_RE,
  TOPIC_SHIFT_HINT_RE,
  detectCompanionQuery,
  prioritizeMoves,
} from "./intentRules.js";

export interface IntentAnalyzeOptions {
  contextSnapshot?: ContextSnapshot;
  referenceResolution?: ReferenceResolution;
}

function extractPhraseWords(phrase: string): string[] {
  return phrase.toLowerCase().match(/[a-z0-9']+/g) ?? [];
}

function isPhraseNegated(clause: ParsedClause, phrase: string): boolean {
  if (clause.polarity === "affirmed") {
    return false;
  }
  const pWords = extractPhraseWords(phrase);
  return pWords.some((w) => clause.negatedTokens.has(w) && !clause.doubleNegatedTokens.has(w));
}

function isWordNegated(clause: ParsedClause, word: string): boolean {
  return clause.negatedTokens.has(word) && !clause.doubleNegatedTokens.has(word);
}

const NEGATIVE_HUMOUR_PREF_RE =
  /\b(?:don'?t|do not|didn'?t|dislike|hate|stop|quit|drop|skip|no more|not into|not a fan of|tired of)\b[^.!?\n]{0,36}\b(?:that\s+kind\s+of\s+)?(?:joke|jokes|humor|humour|pun|puns|teasing|sarcasm|roast(?:ing)?)\b/i;

function scoreSingleClause(
  clause: ParsedClause,
  allNegatedCues: string[],
  fullMessageSarcasm: boolean,
): { matches: IntentMatch[]; move: ConversationalMove } {
  const lower = clause.text.toLowerCase();
  const tokens = new Set(clause.tokens);

  const sarcasmNegativeRe =
    /\b(?:oh\s+(?:great|awesome|wonderful|fantastic|lovely|perfect)|just\s+what\s+i\s+wanted|love\s+it\s+when|thanks\s+a\s+lot|totally\s+my\s+favorite|merge\s+conflict|another\s+bug|build\s+broke|broke\s+right\s+before|error|broken|crash(?:ing)?|fails?|failing|stuck)\b/i;
  const hasPositiveResolutionCue = /\b(?:fixed|solved|yay|woohoo|passed|won)\b/i.test(lower);
  const hasSarcasticFrustrationCue =
    (sarcasmNegativeRe.test(lower) || fullMessageSarcasm) && !hasPositiveResolutionCue;
  const isNegativeHumourPref = NEGATIVE_HUMOUR_PREF_RE.test(lower);
  const prettyAdverbCue =
    /\bpretty\s+(?:sleepy|tired|sad|rough|bad|hard|heavy|annoying|frustrated|exhausted|stressed|slow|late|bored|okay|good|cool|chill|busy)\b/i.test(
      lower,
    );

  // Explicit boundary prohibition clause ("Don't tease me", "Stop joking")
  if (clause.boundaryProhibition) {
    return {
      matches: [
        {
          intent: "casual_conversation",
          confidence: 0.72,
          signals: ["negated_boundary_request"],
        },
      ],
      move: "boundary_request",
    };
  }

  const rawMatches: IntentMatch[] = [];
  for (const rule of INTENT_RULES) {
    if (hasSarcasticFrustrationCue && rule.intent === "compliment_affection") {
      const onlyIronicCompliments =
        !/\b(?:you're|you are|thank|thanks|cute|adorable|sweet|hug|pat|pet|love you|proud of)\b/i.test(lower);
      if (onlyIronicCompliments) {
        continue;
      }
    }
    if (isNegativeHumourPref && rule.intent === "joke_teasing") {
      continue;
    }
    if (hasPositiveResolutionCue && rule.intent === "frustration") {
      continue;
    }

    let bestScore = 0;
    const signals: string[] = [];

    if (
      rule.intent === "emotional_support" &&
      /\b(?:wasn't|isn't|not|never|hardly)\s+(?:really\s+)?(?:having\s+)?(?:a\s+)?(?:good|great|okay|ok|nice|happy)\s+(?:day|morning|night|evening)\b/i.test(
        lower,
      )
    ) {
      signals.push("phrase:negated_good_day");
      bestScore = Math.max(bestScore, 0.86);
    }

    for (const [phrase, weight] of rule.phrases) {
      if (
        rule.intent === "character_request" &&
        phrase === "what are you" &&
        /\bwhat are you\s+(?:up to|doing|working|eating|watching|listening|thinking)\b/i.test(lower)
      ) {
        continue;
      }
      if (lower.includes(phrase)) {
        if (isPhraseNegated(clause, phrase) && phrase !== "didn't understand" && phrase !== "don't understand" && phrase !== "not okay") {
          allNegatedCues.push(phrase);
          continue;
        }
        signals.push(`phrase:${phrase}`);
        bestScore = Math.max(bestScore, weight);
      }
    }

    const nonQuestionHow =
      /\b(?:appreciate|love|like|enjoy)\s+how\b|\bhow\s+(?:chill|nice|sweet|cute|cozy|kind|cool|awesome|great|funny)\s+you\b/i.test(
        lower,
      ) && !/\?\s*$/.test(clause.text);

    let wordBonus = 0;
    const isNervousLaughter = /\bnervous laughter\b/i.test(lower);
    const isReassuranceWorry = /\b(?:don't|do not|no need to)\s+worry\b/i.test(lower);
    for (const [word, weight] of rule.words) {
      if (rule.intent === "compliment_affection" && word === "pretty" && prettyAdverbCue) {
        continue;
      }
      if (rule.intent === "emotional_support" && word === "nervous" && isNervousLaughter) {
        continue;
      }
      if (rule.intent === "emotional_support" && word === "worried" && isReassuranceWorry) {
        continue;
      }
      if (rule.intent === "question" && word === "how" && nonQuestionHow) {
        continue;
      }
      if (tokens.has(word)) {
        if (isWordNegated(clause, word)) {
          allNegatedCues.push(word);
          continue;
        }
        signals.push(`word:${word}`);
        if (weight > bestScore) {
          bestScore = weight;
        } else {
          wordBonus += 0.05;
        }
      }
    }

    if (rule.intent === "question" && LEADING_AUX_QUESTION_RE.test(lower) && /\?\s*$/.test(clause.text)) {
      signals.push("syntax:aux_question");
      bestScore = Math.max(bestScore, 0.64);
    }

    if (rule.pattern && rule.pattern.test(clause.text)) {
      // Do not promote pure gibberish ending in '?' (with zero lexical cues) to "question"
      const hasOtherSignalsInClause = signals.length > 0;
      const isLegitimateAuxOrWord = LEADING_AUX_QUESTION_RE.test(lower);
      if (hasOtherSignalsInClause || isLegitimateAuxOrWord) {
        signals.push("pattern:question_mark");
        bestScore = Math.max(bestScore, rule.patternWeight ?? 0.6);
      }
    }

    if (signals.length > 0) {
      const weighted = (bestScore + Math.min(0.12, wordBonus)) * clause.contrastiveWeight;
      const confidence = Math.min(0.99, Number(weighted.toFixed(3)));
      rawMatches.push({
        intent: rule.intent,
        confidence,
        signals,
      });
    }
  }

  // Handle negated emotion/sentiment recovery ("I'm not sad", "I'm no longer frustrated")
  // and double negation ("I don't dislike it", "not bad") cleanly as calm casual statement / correction
  if (isNegativeHumourPref && !rawMatches.some((m) => m.confidence >= 0.55)) {
    rawMatches.push({
      intent: "casual_conversation",
      confidence: 0.72,
      signals: ["negative_humour_preference"],
    });
  } else if (clause.polarity === "double_negated" && rawMatches.length === 0) {
    rawMatches.push({
      intent: "casual_conversation",
      confidence: 0.64,
      signals: ["double_negation_positive"],
    });
  } else if (
    (clause.polarity === "negated" || clause.polarity === "stopped_or_removed") &&
    allNegatedCues.length > 0 &&
    !rawMatches.some((m) => m.confidence >= 0.55)
  ) {
    rawMatches.push({
      intent: "casual_conversation",
      confidence: 0.66,
      signals: ["negated_state_calm"],
    });
  }

  rawMatches.sort((a, b) => b.confidence - a.confidence);
  const topIntent = rawMatches[0]?.intent ?? "unknown";

  let move: ConversationalMove = "statement";
  if (clause.isLeadingGreeting || topIntent === "greeting") {
    move = "greeting";
  } else if (topIntent === "goodbye") {
    move = "farewell";
  } else if (RECALL_MOVE_RE.test(lower)) {
    move = "recall_question";
  } else if (CLARIFICATION_MOVE_RE.test(lower)) {
    move = "clarification_request";
  } else if (CORRECTION_MOVE_RE.test(lower) || clause.polarity === "stopped_or_removed") {
    move = "correction";
  } else if (topIntent === "topic_change") {
    move = "topic_change";
  } else if (SHORT_ACK_RE.test(clause.text.trim())) {
    move = "acknowledgment";
  } else if (topIntent === "question" || /\?\s*$/.test(clause.text)) {
    move = "question";
  } else if (clause.index > 0 && clause.contrastiveWeight > 1.0) {
    move = "elaboration";
  }

  return { matches: rawMatches, move };
}

export class IntentAnalyzer {
  analyze(rawMessage: string, options: IntentAnalyzeOptions = {}): IntentAnalysis {
    const cleanedRaw = String(rawMessage ?? "").trim();
    const { normalized: cleaned, hadHinglish } = normalizeMessyEnglish(cleanedRaw);
    const lower = cleaned.toLowerCase();
    const allTokens = new Set(lower.match(/[a-z0-9']+/g) ?? []);
    const snap = options.contextSnapshot;
    const refRes = options.referenceResolution;

    const trailingStyleConstraint: IntentAnalysis["trailingStyleConstraint"] =
      /\b(?:just give (?:me )?(?:the )?code|code only|only the code|code please)\b/i.test(lower)
        ? "code_only"
        : /\b(?:(?:give|show)(?:\s+me)?\s+(?:a\s+|an\s+)?(?:small\s+|short\s+|quick\s+|tiny\s+)?examples?|with\s+examples?|examples?\s+please)\b/i.test(lower)
          ? "example"
          : /\b(?:keep it short|keep (?:replies|answers|responses) (?:short|brief|concise)|short answer|shorter|briefly|concisely|keep it brief|keep it concise|tl;dr)\b/i.test(lower)
            ? "short"
            : /\b(?:don'?t ask questions|stop asking|no questions)\b/i.test(lower)
              ? "no_questions"
              : /\b(?:explain everything|step[\s-]by[\s-]step|in detail|deep dive)\b/i.test(lower)
                ? "detailed"
                : null;

    if (!cleaned || allTokens.size === 0) {
      const unknownMatch: IntentMatch = { intent: "unknown", confidence: 0.15, signals: ["empty_or_non_lexical"] };
      return {
        primary: unknownMatch,
        secondary: [],
        allMatches: [unknownMatch],
        lowConfidence: true,
        topicHint: null,
        conversationalMoves: ["statement"],
        primaryMove: "statement",
        clauses: [],
        negatedCues: [],
        isAmbiguous: false,
        ambiguityReason: null,
      };
    }

    const parsedClauses = parseClausesWithNegation(cleaned);
    const fullMessageSarcasm =
      /\b(?:oh\s+(?:great|awesome|wonderful|fantastic|lovely|perfect)|just\s+what\s+i\s+wanted|totally\s+my\s+favorite)\b/i.test(
        lower,
      ) && /\b(?:broke|broken|crashed|crash|failed|failing|bug|error|conflict|stuck)\b/i.test(lower);
    const negatedCues: string[] = [];
    const clauseInterpretations: ClauseInterpretation[] = [];
    const intentAggregate = new Map<IntentName, { maxConf: number; signals: Set<string> }>();
    const moveSet = new Set<ConversationalMove>();

    for (const pc of parsedClauses) {
      const { matches, move } = scoreSingleClause(pc, negatedCues, fullMessageSarcasm);
      const top = matches[0] ?? { intent: "unknown" as IntentName, confidence: 0.25, signals: ["unmatched_clause"] };
      clauseInterpretations.push({
        clauseText: pc.text,
        clauseIndex: pc.index,
        contrastiveWeight: pc.contrastiveWeight,
        polarity: pc.polarity,
        negatedTokens: Array.from(pc.negatedTokens),
        intent: top.intent,
        confidence: top.confidence,
        move,
      });
      moveSet.add(move);

      for (const m of matches) {
        const entry = intentAggregate.get(m.intent);
        if (!entry) {
          intentAggregate.set(m.intent, { maxConf: m.confidence, signals: new Set(m.signals) });
        } else {
          // Multi-clause reinforcement gives minor bonus, capped strictly <= 0.99
          entry.maxConf = Math.min(0.99, Number((Math.max(entry.maxConf, m.confidence) + 0.03).toFixed(3)));
          for (const sig of m.signals) entry.signals.add(sig);
        }
      }
    }

    // Context-dependent resolution of short acknowledgments, bare why follow-ups & P1 references
    const prevFrame = snap?.immediateFrame;
    const prevBuddyAskedQuestion =
      Boolean(prevFrame?.lastBuddyQuestion) ||
      Boolean(
        snap?.recentTurns.length &&
          snap.recentTurns[snap.recentTurns.length - 1]?.speaker === "buddy" &&
          /\?\s*$/.test(snap.recentTurns[snap.recentTurns.length - 1]!.text),
      );
    const hasPrecedingHistory = Boolean(snap && (snap.recentTurns.length > 0 || (snap.interactionCount ?? 0) > 0));
    const hasResolvedRef = refRes?.status === "resolved";

    let contextLink: IntentContextLink = {
      linkedToPreviousTurn: false,
      linkedSubject: null,
      interpretationNote: null,
    };
    let isAmbiguous = false;
    let ambiguityReason: string | null = null;

    if (SHORT_ACK_RE.test(cleaned)) {
      if (NEGATIVE_OR_UNCERTAIN_ACK_RE.test(cleaned)) {
        moveSet.add("acknowledgment");
        const entry = intentAggregate.get("casual_conversation") ?? { maxConf: 0.56, signals: new Set<string>() };
        entry.maxConf = Math.max(entry.maxConf, 0.64);
        entry.signals.add("short_neutral_or_uncertain_ack");
        intentAggregate.set("casual_conversation", entry);
        contextLink = {
          linkedToPreviousTurn: prevBuddyAskedQuestion,
          linkedSubject: null,
          interpretationNote: "neutral_or_uncertain_ack",
        };
      } else if (prevBuddyAskedQuestion) {
        moveSet.add("follow_up");
        moveSet.add("acknowledgment");
        const entry = intentAggregate.get("casual_conversation") ?? { maxConf: 0.56, signals: new Set<string>() };
        entry.maxConf = Math.max(entry.maxConf, 0.74);
        entry.signals.add("context:affirms_companion_question");
        intentAggregate.set("casual_conversation", entry);
        contextLink = {
          linkedToPreviousTurn: true,
          linkedSubject: prevFrame?.activeSubTopic ?? snap?.currentTopic ?? null,
          interpretationNote: "affirms_companion_question",
        };
      } else {
        moveSet.add("acknowledgment");
      }
    } else if (BARE_WHY_FOLLOWUP_RE.test(lower)) {
      if (hasResolvedRef || hasPrecedingHistory) {
        moveSet.add("follow_up");
        moveSet.add("clarification_request");
        const entry = intentAggregate.get("question") ?? { maxConf: 0.68, signals: new Set<string>() };
        entry.maxConf = Math.max(entry.maxConf, 0.78);
        entry.signals.add("context:follows_preceding_explanation");
        intentAggregate.set("question", entry);
        contextLink = {
          linkedToPreviousTurn: true,
          linkedSubject:
            refRes?.resolvedEntity?.label ??
            refRes?.resolvedFact?.value ??
            prevFrame?.activeSubTopic ??
            snap?.currentTopic ??
            null,
          interpretationNote: "follow_up_to_preceding_turn",
        };
      } else {
        isAmbiguous = true;
        ambiguityReason = "missing_preceding_context";
        moveSet.add("clarification_request");
        // Do NOT force high confidence when zero prior turns exist for bare "Why?"
        intentAggregate.set("question", { maxConf: 0.39, signals: new Set(["bare_why_without_context"]) });
      }
    } else if (hasResolvedRef) {
      moveSet.add("follow_up");
      if (!CORRECTION_MOVE_RE.test(lower) && allTokens.size >= 4) {
        moveSet.add("elaboration");
      }
      contextLink = {
        linkedToPreviousTurn: true,
        linkedSubject: refRes?.resolvedEntity?.label ?? refRes?.resolvedFact?.value ?? null,
        interpretationNote: `resolved_${refRes?.requestedKind ?? "reference"}`,
      };
    }

    if (refRes?.status === "ambiguous") {
      isAmbiguous = true;
      ambiguityReason = "ambiguous_session_reference";
    } else if (refRes?.status === "missing") {
      isAmbiguous = true;
      ambiguityReason = "missing_session_reference";
    }

    const rawMatches: IntentMatch[] = Array.from(intentAggregate.entries())
      .map(([intent, data]) => ({
        intent,
        confidence: data.maxConf,
        signals: Array.from(data.signals),
      }))
      .sort((a, b) => b.confidence - a.confidence);

    if (rawMatches.length === 0) {
      const hasLongAlphabeticWord = [...allTokens].some((t) => /^[a-z]{3,}$/.test(t) && /[aeiouy]/.test(t));
      const conf = hasLongAlphabeticWord && allTokens.size >= 2 ? 0.38 : 0.22;
      const fallback: IntentMatch = {
        intent: "unknown",
        confidence: conf,
        signals: [hasLongAlphabeticWord ? "low_confidence_unmatched_text" : "unrecognized_tokens"],
      };
      return {
        primary: fallback,
        secondary: [],
        allMatches: [fallback],
        lowConfidence: true,
        topicHint: null,
        conversationalMoves: Array.from(moveSet.size ? moveSet : ["statement"]),
        primaryMove: Array.from(moveSet)[0] ?? "statement",
        clauses: clauseInterpretations,
        negatedCues: Array.from(new Set(negatedCues)),
        isAmbiguous: true,
        ambiguityReason: ambiguityReason ?? "insufficient_evidence",
        contextLink,
        ...(hadHinglish ? { hinglishDetected: true } : {}),
        ...(trailingStyleConstraint ? { trailingStyleConstraint } : {}),
      };
    }

    const primary = rawMatches[0]!;
    const secondary = rawMatches.slice(1).filter((m) => m.confidence >= 0.45);
    const topicMatch = lower.match(TOPIC_SHIFT_HINT_RE);

    // Check close-tie uncertainty on underspecified single-clause inputs
    if (
      primary.confidence < 0.45 ||
      (secondary.length > 0 && primary.confidence < 0.72 && primary.confidence - secondary[0]!.confidence <= 0.05)
    ) {
      isAmbiguous = true;
      ambiguityReason = ambiguityReason ?? (primary.confidence < 0.45 ? "low_confidence" : "close_competing_intents");
    }

    // Prioritize discourse move order naturally: context-linked follow_up / correction / recall / clarification > bare statement
    const movesOrdered = prioritizeMoves(Array.from(moveSet));
    const primaryMove = movesOrdered[0] ?? "statement";
    const companionQuery = detectCompanionQuery(cleaned);

    return {
      primary,
      secondary,
      allMatches: rawMatches,
      lowConfidence: primary.confidence < 0.45,
      topicHint: topicMatch ? topicMatch[1] ?? null : null,
      conversationalMoves: movesOrdered,
      primaryMove,
      clauses: clauseInterpretations,
      negatedCues: Array.from(new Set(negatedCues)),
      isAmbiguous,
      ambiguityReason,
      contextLink,
      companionQuery,
      ...(hadHinglish ? { hinglishDetected: true } : {}),
      ...(trailingStyleConstraint ? { trailingStyleConstraint } : {}),
    };
  }
}
