/**
 * Dependency-free clause splitter and negation/polarity scope analyzer (P2).
 * Handles contrastive clauses ("but", "although", "however"), negation windows,
 * ceased states ("no longer ..."), and double negations ("don't dislike", "not bad").
 */

import type { PolarityScope } from "../core/types.js";
import { normalizeMessyEnglish } from "./textNormalizer.js";

export interface ParsedClause {
  text: string;
  index: number;
  tokens: string[];
  contrastiveWeight: number;
  isLeadingGreeting: boolean;
  polarity: PolarityScope;
  negatedTokens: Set<string>;
  doubleNegatedTokens: Set<string>;
  boundaryProhibition: boolean;
}

const NEGATION_TRIGGERS = new Set([
  "not",
  "no",
  "never",
  "hardly",
  "barely",
  "don't",
  "dont",
  "didn't",
  "didnt",
  "doesn't",
  "doesnt",
  "won't",
  "wont",
  "isn't",
  "isnt",
  "aren't",
  "arent",
  "wasn't",
  "wasnt",
  "weren't",
  "werent",
  "can't",
  "cant",
  "cannot",
  "couldn't",
  "couldnt",
  "haven't",
  "hasn't",
]);

const NEGATIVE_VALENCE_STEMS = new Set([
  "dislike",
  "disliked",
  "hate",
  "hated",
  "bad",
  "awful",
  "terrible",
  "unhappy",
  "sad",
  "upset",
  "miserable",
  "boring",
  "annoying",
  "wrong",
  "worst",
]);

const BOUNDARY_TARGET_TOKENS = new Set([
  "tease",
  "teasing",
  "joke",
  "joking",
  "flirt",
  "flirting",
  "roast",
  "bother",
  "bug",
]);

const LEADING_GREETING_RE =
  /^(hi|hey|heyy|heyyy|hello|hewwo|hola|yo|sup|good morning|good afternoon|good evening)[,!.]?\s+(.+)$/i;

const CONTRASTIVE_CONJUNCTION_RE =
  /(?:,\s*)?\b(but|although|though|however|yet|even though)\b(?:\s+|,\s*|$)/i;

const MAX_CONTRAST_SPLITS = 32;

export function tokenizeClause(text: string): string[] {
  return text.toLowerCase().match(/[a-z0-9']+/g) ?? [];
}

export function splitIntoClauses(rawText: string): Array<{ text: string; weight: number; isGreetingPrefix: boolean }> {
  const cleaned = String(rawText ?? "").trim();
  if (!cleaned) {
    return [];
  }

  // First split strong sentence breaks (. ! ? ;)
  const roughSentences = cleaned
    .split(/(?<=[.!?;])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);

  const clauses: Array<{ text: string; weight: number; isGreetingPrefix: boolean }> = [];

  for (const sent of roughSentences) {
    if (tokenizeClause(sent).length === 0) {
      continue;
    }
    let body = sent;
    // Separate leading greeting ("Hey, I fixed my bug..." -> ["Hey", "I fixed my bug..."])
    const greetMatch = body.match(LEADING_GREETING_RE);
    if (greetMatch?.[1] && greetMatch[2] && tokenizeClause(greetMatch[2]).length >= 1) {
      clauses.push({ text: greetMatch[1].trim(), weight: 0.96, isGreetingPrefix: true });
      body = greetMatch[2].trim();
    }

    // Split contrastive discourse markers safely with strict monotonic progress
    let cursor = body;
    let pendingMarker: string | null = null;
    let pendingWeight = 1.0;
    let finished = false;

    for (let iter = 0; iter < MAX_CONTRAST_SPLITS && cursor.length > 0; iter += 1) {
      const m = cursor.match(CONTRASTIVE_CONJUNCTION_RE);
      if (!m || m.index === undefined) {
        // Leading concessive clause: "Although <subordinate>, <main>" splits cleanly on comma when both parts are real clauses
        if (pendingMarker && /^(?:although|even though|though)$/i.test(pendingMarker)) {
          const commaIdx = cursor.indexOf(",");
          if (commaIdx > 0) {
            const sub = cursor.slice(0, commaIdx).trim();
            const main = cursor.slice(commaIdx + 1).trim();
            if (tokenizeClause(sub).length >= 2 && tokenizeClause(main).length >= 2) {
              clauses.push({ text: `${pendingMarker} ${sub}`.trim(), weight: 1.0, isGreetingPrefix: false });
              clauses.push({ text: main, weight: 1.14, isGreetingPrefix: false });
              finished = true;
              break;
            }
          }
        }
        const finalClause = (pendingMarker ? `${pendingMarker} ${cursor}` : cursor).trim();
        if (finalClause && tokenizeClause(finalClause).length > 0) {
          clauses.push({ text: finalClause, weight: pendingWeight, isGreetingPrefix: false });
        }
        finished = true;
        break;
      }

      const before = cursor.slice(0, m.index).trim();
      const marker = m[1]!;
      const remainder = cursor.slice(m.index + m[0].length).trim();

      // Safety guard: remainder must strictly shrink on every iteration
      if (remainder.length >= cursor.length) {
        break;
      }

      // Leading or repeated conjunctions (e.g. "But why?", "but however wait")
      if (!before || tokenizeClause(before).length === 0) {
        pendingMarker = pendingMarker ?? marker;
        pendingWeight = 1.14;
        cursor = remainder;
        continue;
      }

      if (tokenizeClause(remainder).length >= 2) {
        const clauseText = (pendingMarker ? `${pendingMarker} ${before}` : before).trim();
        clauses.push({ text: clauseText, weight: pendingWeight, isGreetingPrefix: false });
        pendingMarker = marker;
        pendingWeight = 1.14;
        cursor = remainder;
        continue;
      }

      const combined = (pendingMarker ? `${pendingMarker} ${cursor}` : cursor).trim();
      if (combined && tokenizeClause(combined).length > 0) {
        clauses.push({ text: combined, weight: pendingWeight, isGreetingPrefix: false });
      }
      finished = true;
      break;
    }

    if (!finished && cursor.length > 0 && tokenizeClause(cursor).length > 0) {
      const tail = (pendingMarker ? `${pendingMarker} ${cursor}` : cursor).trim();
      clauses.push({ text: tail, weight: pendingWeight, isGreetingPrefix: false });
    }
  }

  return clauses;
}

export function parseClausesWithNegation(rawText: string): ParsedClause[] {
  const split = splitIntoClauses(normalizeMessyEnglish(rawText).normalized);
  return split.map((item, index) => {
    const tokens = tokenizeClause(item.text);
    const negatedTokens = new Set<string>();
    const doubleNegatedTokens = new Set<string>();

    const lower = item.text.toLowerCase();
    const stoppedOrRemoved = /\b(?:no longer|not\s+(?:[a-z']+\s+){0,2}anymore)\b/i.test(lower);
    let hasDoubleNegation = false;
    let boundaryProhibition = false;

    for (let i = 0; i < tokens.length; i += 1) {
      const tok = tokens[i]!;
      const isStopBoundaryCmd =
        (tok === "don't" || tok === "dont" || tok === "stop" || tok === "quit") &&
        (i === 0 || tokens[i - 1] === "please");

      if (isStopBoundaryCmd) {
        for (let k = i + 1; k <= Math.min(tokens.length - 1, i + 2); k += 1) {
          if (BOUNDARY_TARGET_TOKENS.has(tokens[k]!)) {
            boundaryProhibition = true;
          }
        }
      }

      if (NEGATION_TRIGGERS.has(tok) || (tok === "stop" && i === 0)) {
        // Check negation window of 1..3 tokens unless terminated by another negation trigger
        const windowEnd = Math.min(tokens.length - 1, i + 3);
        for (let j = i + 1; j <= windowEnd; j += 1) {
          const nextTok = tokens[j]!;
          if (NEGATION_TRIGGERS.has(nextTok)) {
            break;
          }
          if (NEGATIVE_VALENCE_STEMS.has(nextTok) && tok !== "stop") {
            // Double negation / litotes: "don't dislike", "not bad", "never hated"
            if (tok === "don't" || tok === "dont" || tok === "didn't" || tok === "doesn't" || tok === "never" || tok === "not") {
              const isExplicitDoubleNegVerb =
                nextTok === "dislike" ||
                nextTok === "disliked" ||
                nextTok === "hate" ||
                nextTok === "hated" ||
                nextTok === "bad" ||
                nextTok === "unhappy" ||
                nextTok === "terrible" ||
                nextTok === "awful";
              if (isExplicitDoubleNegVerb) {
                hasDoubleNegation = true;
                doubleNegatedTokens.add(nextTok);
              }
            }
          }
          negatedTokens.add(nextTok);
        }
      }
    }

    const polarity: PolarityScope = stoppedOrRemoved
      ? "stopped_or_removed"
      : hasDoubleNegation
        ? "double_negated"
        : negatedTokens.size > 0
          ? "negated"
          : "affirmed";

    return {
      text: item.text,
      index,
      tokens,
      contrastiveWeight: item.weight,
      isLeadingGreeting: item.isGreetingPrefix,
      polarity,
      negatedTokens,
      doubleNegatedTokens,
      boundaryProhibition,
    };
  });
}
