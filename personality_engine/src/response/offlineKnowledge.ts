/**
 * Deterministic, zero-dependency offline technical explainer & external live-data
 * boundary detector (Phase 15 Parts F & G + Phase 15.1 Parts C & H).
 *
 * Supports thread-aware concept continuation ("Start with interfaces" -> "Now compare it
 * with types" -> "Give me a small example") and format adaptation (`brief`, `standard`,
 * `step_by_step`, `example`, `code_only`) while never inventing APIs, versions, or file access.
 */

import type { ActiveConversationThread, ExplanationFormat } from "../core/types.js";
import { OFFLINE_KNOWLEDGE_CATALOG, type OfflineTechnicalTopic } from "./offlineKnowledgeTopics.js";

export type { OfflineTechnicalTopic };

export interface TechnicalMatchResult {
  id: string;
  label: string;
  parentTopic?: string;
  explanation: string;
  codeExample?: string;
}

const EXTERNAL_LIVE_QUERY_RE =
  /\b(?:weather|temperature|forecast|rain(?:ing)?|snowing\s+outside)\b|\b(?:today'?s|latest|current|breaking|live)\s+(?:[a-z]+\s+)?(?:news|headlines?|scores?|price|prices|stock|crypto|bitcoin|exchange\s+rate|standings)\b|\b(?:stock|crypto|bitcoin)\s+prices?\b|\bwho\s+won\b[\s\S]{0,28}\b(?:last\s+night|yesterday|today|the\s+(?:game|match))\b|\bwhat\s+time\s+is\s+it\s+in\b|\bcheck\s+(?:online|the\s+web|google|internet)\b|\bsearch\s+(?:the\s+(?:web|internet)|google)\b/i;

const CODING_APP_CONTEXT_RE =
  /\b(?:app|project|bug|repo|code|component|api\s+mock|fixture|test|my\s+website)\b/i;

export function detectExternalOrLiveLimit(text: string): string | null {
  const cleaned = String(text ?? "").trim();
  if (!cleaned) return null;
  if (/\bweather\s+(?:project|app|cli|tool|service|widget|module|bug)\b/i.test(cleaned)) {
    return null;
  }
  if (!EXTERNAL_LIVE_QUERY_RE.test(cleaned)) return null;
  if (CODING_APP_CONTEXT_RE.test(cleaned) && !/\?\s*$/.test(cleaned)) {
    return null;
  }
  const weatherLoc = cleaned.match(/\bweather\s+(?:in|at|for)\s+([A-Za-z0-9\s,'-]{2,32})/i);
  if (weatherLoc?.[1]) {
    return `live weather in ${weatherLoc[1].replace(/[?.!]+$/g, "").trim()}`;
  }
  if (/\b(?:weather|forecast|temperature)\b/i.test(cleaned)) return "live weather or forecasts";
  if (/\b(?:stock|crypto|bitcoin|price|exchange\s+rate)\b/i.test(cleaned)) return "live market prices";
  if (/\b(?:news|headlines?|scores?|won)\b/i.test(cleaned)) return "live news or current events";
  return "live online or real-time information";
}

export function formatConceptAnswer(topic: OfflineTechnicalTopic, format: ExplanationFormat): string {
  if (format === "code_only") {
    return topic.codeExample
      ? `Example (${topic.label}): \`${topic.codeExample.replace(/\n/g, " ; ")}\``
      : topic.brief;
  }
  if (format === "example") {
    return topic.codeExample
      ? `${topic.brief} Example: \`${topic.codeExample.replace(/\n/g, " ; ")}\``
      : topic.detailed;
  }
  if (format === "step_by_step") {
    return topic.stepByStep;
  }
  if (format === "standard") {
    return topic.detailed;
  }
  return topic.brief;
}

export function resolveOfflineTechnicalConcept(
  text: string,
  options: boolean | { format?: ExplanationFormat; activeThread?: ActiveConversationThread | null } = false,
): TechnicalMatchResult | null {
  const cleaned = String(text ?? "").trim();
  if (!cleaned) return null;

  const opts = typeof options === "boolean" ? { format: options ? ("standard" as const) : ("brief" as const) } : options;
  const format: ExplanationFormat = opts.format ?? "brief";
  const thread = opts.activeThread ?? null;

  // 1. Thread-aware follow-up comparison: e.g. "Now compare it with types" while subTopic/lastConcept involves TypeScript interfaces
  if (
    thread &&
    (thread.topic === "typescript" || thread.lastConceptId?.startsWith("typescript")) &&
    /\b(?:compare|differ(?:ence)?|\bvs\.?\b|versus)\b[\s\S]{0,24}\b(?:types?|type\s+alias)\b|\bhow\s+do(?:es)?\s+types?\s+(?:differ|compare)\b/i.test(
      cleaned,
    )
  ) {
    const cmpTopic = OFFLINE_KNOWLEDGE_CATALOG.find((t) => t.id === "typescript_interface_vs_type")!;
    return {
      id: cmpTopic.id,
      label: cmpTopic.label,
      parentTopic: cmpTopic.parentTopic,
      explanation: formatConceptAnswer(cmpTopic, format),
      codeExample: cmpTopic.codeExample,
    };
  }

  // 2. Pure continuation prompt: "Give me a small example" / "Show an example" / "Just give me the code"
  const isPureFollowUpFormat =
    /^(?:now\s+)?(?:(?:give|show)(?:\s+me)?\s+(?:an?\s+)?(?:(?:small|tiny|short|quick)\s+)?example|just\s+give\s+(?:me\s+)?(?:the\s+)?code|code\s+please|step[\s-]by[\s-]step|explain\s+more|go\s+deeper)(?:\s+(?:briefly|concisely|quickly|please))?[.!?]*$/i.test(
      cleaned,
    );
  if (isPureFollowUpFormat && thread?.lastConceptId) {
    const prev = OFFLINE_KNOWLEDGE_CATALOG.find((t) => t.id === thread.lastConceptId);
    if (prev) {
      return {
        id: prev.id,
        label: prev.label,
        parentTopic: prev.parentTopic,
        explanation: formatConceptAnswer(prev, format),
        codeExample: prev.codeExample,
      };
    }
  }

  // 3. Direct catalog pattern lookup — only when user is asking/requesting an explanation, comparison, or learning help
  // (never fire on personal memory switches like "Actually I switched from Python to Rust" or recall questions)
  const isMemoryRecallOrSwitch =
    /\b(?:did\s+i\s+(?:say|tell|mention)|what\s+i\s+(?:was|am)\s+(?:learning|working\s+on)|remind\s+me\s+what|(?:switched|changed|moved)\s+(?:from|over\s+to|to)\s+|maybe\s+i\s+will\s+(?:learn|try)|i(?:'m|\s+am)\s+(?:building|working\s+on)\s+(?:a|an|the|my))\b/i.test(
      cleaned,
    );
  const hasConceptQueryCue =
    /\b(?:what(?:'s| is| are| about| does)|explain|how\s+(?:do|does|can|to)|why\s+(?:do|does|is|are)|difference\s+between|differ\s+from|compare|\bvs\.?\b|tell\s+me\s+about|teach|walk\s+(?:me\s+)?through|start\s+with|want\s+to\s+learn|example|code\s+only|give\s+me\s+(?:the\s+|a\s+)?(?:small\s+)?(?:code|example)|step[\s-]by[\s-]step)\b|\?\s*$/i.test(
      cleaned,
    );
  if (isMemoryRecallOrSwitch || !hasConceptQueryCue) {
    return null;
  }
  for (const topic of OFFLINE_KNOWLEDGE_CATALOG) {
    if (topic.pattern.test(cleaned)) {
      return {
        id: topic.id,
        label: topic.label,
        parentTopic: topic.parentTopic,
        explanation: formatConceptAnswer(topic, format),
        codeExample: topic.codeExample,
      };
    }
  }

  return null;
}
