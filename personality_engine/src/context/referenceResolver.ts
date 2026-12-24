/**
 * Anaphora, ordinal, and historical session reference resolver (P1).
 *
 * Strict anti-hallucination invariant:
 * - Never guesses randomly across multiple competing candidates -> returns status "ambiguous".
 * - Never binds a kind-specific reference ("that project", "my dog") to an unrelated entity -> returns "missing".
 */

import type {
  ActiveConversationThread,
  EntityKind,
  MemoryFact,
  ReferenceResolution,
  RollingCompressionSummary,
  TrackedEntity,
} from "../core/types.js";

const RECALL_QUERY_RE =
  /\b(?:what(?:\s+[a-z]+){0,3}\s+(?:am i|was i|did i)\s+(?:(?:currently|thinking about|planning on|planning to|considering)\s+)?(?:working on|building|learning|studying|say|tell|mention|bring up|eat)|what(?:\s+[a-z]+){0,3}\s+language\s+(?:am i|was i|did i)\s+(?:(?:currently|thinking about|planning to)\s+)?(?:learning|studying|pick|bring up)|which\s+(?:language|project)\s+(?:am i|was i|did i)|am i (?:possibly\s+|currently\s+)?learning|did i mention (?:a )?language|what\s+did\s+we\s+talk\s+about|where\s+did\s+i\s+say|remind me (?:what|of|which)|recall\b|(?:do you |you )?remember(?:\s+when|\s+our|\s+my|\s+yesterday)?|did i (?:tell you|mention)|what(?:'s| is)\s+(?:happening|coming up)\s+(?:on\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|this weekend|next week)|when\s+is\s+(?:the|my|that)\s+(?:exam|quiz|midterm|interview|presentation|meeting|recital|trip|appointment|birthday)|what(?:'s| is| was) my|what\s+car\s+do\s+i|earlier i (?:said|mentioned)|i told you something|know what happened yesterday|before we opened)\b/i;

const PAST_SESSION_DATE_RE = /\b(?:yesterday|last week|last month|last year|before we opened)\b/i;

const PREVIOUS_ORDINAL_RE =
  /\b(?:the previous one|previous project|previous one|earlier one|first one|first project|earliest project|first language|first function|second one|second option|second character|second function|second helper|other character|the other one|the other option|pick the other|other option|last one before|before that|that previous)\b/i;

const IDIOMATIC_IT_RE =
  /\b(?:losing it|nailed it|crushed it|made it|leave it|drop it|forget it|keep it short|keep it brief|worth it|got it|on it|had it)\b/i;

const RESUME_STOPPED_RE =
  /\b(?:continue from where we (?:stopped|left off)|pick up where we left off|back to what we were talking about)\b/i;

const TYPED_DEMONSTRATIVE_PATTERNS: ReadonlyArray<{ re: RegExp; kind: EntityKind; cue: string; requiresRecallContext?: boolean }> = [
  { re: /\b(?:that|the|my|this)\s+(?:[a-z]+\s+)?project\b/i, kind: "project", cue: "that project" },
  { re: /\b(?:that|the|this)\s+(?:bug|error|issue|crash|problem)\b/i, kind: "issue", cue: "that issue" },
  { re: /\b(?:that|the|this)\s+(?:language|framework|tool|library|tech)\b/i, kind: "technology", cue: "that technology" },
  { re: /\b(?:that|the|this)\s+(?:exam|quiz|midterm|final|interview|presentation|meeting|recital|trip|appointment)\b/i, kind: "event", cue: "that event" },
  { re: /\b(?:that|this|my)\s+(?:hobby|walk|workout)\b/i, kind: "activity", cue: "that activity", requiresRecallContext: true },
  { re: /\bthat\s+(?:dog|cat|pet)\b/i, kind: "pet", cue: "that pet" },
  { re: /\bmy\s+(?:dog|cat|pet)\b/i, kind: "pet", cue: "that pet", requiresRecallContext: true },
  { re: /\bthat\s+(?:friend|person|sister|brother|teammate)\b/i, kind: "person", cue: "that person" },
  { re: /\bmy\s+(?:friend|person|sister|brother|teammate)\b/i, kind: "person", cue: "that person", requiresRecallContext: true },
];

const GENERIC_ANAPHORA_RE = /\b(?:it|that one|that|this one)\b/i;

export function resolveSessionReference(input: {
  queryText: string;
  entities: readonly TrackedEntity[];
  facts: readonly MemoryFact[];
  rollingSummary: RollingCompressionSummary;
  currentTurnNumber: number;
  activeThread?: ActiveConversationThread | null;
}): ReferenceResolution {
  const text = String(input.queryText ?? "").trim();
  const activeEntities = input.entities.filter((e) => e.active);
  const activeFacts = input.facts.filter((f) => f.active);

  if (!text) {
    return {
      hasReferenceCue: false,
      cueText: null,
      requestedKind: "any",
      status: "none",
      resolvedEntity: null,
      resolvedFact: null,
      candidates: [],
      epistemicStatus: "missing",
      explanation: "Empty query.",
    };
  }

  // 0. Unrecorded past-day memory claims ("I told you something yesterday", "you know what happened yesterday?")
  if (
    PAST_SESSION_DATE_RE.test(text) &&
    (RECALL_QUERY_RE.test(text) || /\btold you\b|\bremember\b|\bhappened yesterday\b|\bknow what\b/i.test(text))
  ) {
    return {
      hasReferenceCue: true,
      cueText: "past conversation outside current session",
      requestedKind: "recall",
      status: "missing",
      resolvedEntity: null,
      resolvedFact: null,
      candidates: [],
      epistemicStatus: "missing",
      explanation: "Current session has no multi-day or yesterday archive.",
    };
  }

  // 1. Ordinal / previous / first / second / other-option references BEFORE general recall
  if (PREVIOUS_ORDINAL_RE.test(text)) {
    const wantsFirst = /\b(?:first|earliest)\b/i.test(text);
    const wantsSecond = /\b(?:second)\b/i.test(text);
    const wantsOtherOpt = /\b(?:other\s+(?:character|person|companion|option|one)|pick\s+the\s+other)\b/i.test(text);

    // First check ordered offeredOptions from ActiveConversationThread when 2+ options are tracked
    const opts = input.activeThread?.offeredOptions ?? [];
    if (opts.length >= 2 && (wantsFirst || wantsSecond || wantsOtherOpt)) {
      const selectedLow = input.activeThread?.selectedOption?.toLowerCase() ?? "";
      let chosenLabel: string | undefined;
      if (wantsFirst) chosenLabel = opts[0];
      else if (wantsSecond) chosenLabel = opts[1];
      else if (wantsOtherOpt) {
        chosenLabel = opts.find((o) => o.toLowerCase() !== selectedLow) ?? opts[1];
      }
      if (chosenLabel) {
        const matchedEnt = activeEntities.find((e) => e.canonicalLabel === chosenLabel!.toLowerCase()) ?? null;
        const matchedFact = activeFacts.find((f) => f.canonicalValue === chosenLabel!.toLowerCase()) ?? null;
        const candKind: EntityKind = matchedEnt?.kind ?? "item";
        return {
          hasReferenceCue: true,
          cueText: wantsFirst ? "first option" : wantsSecond ? "second option" : "the other option",
          requestedKind: candKind,
          status: "resolved",
          resolvedEntity: matchedEnt ?? {
            id: "thread_opt",
            label: chosenLabel,
            canonicalLabel: chosenLabel.toLowerCase(),
            kind: candKind,
            epistemicStatus: "confirmed_fact",
            firstTurn: input.currentTurnNumber,
            lastTurn: input.currentTurnNumber,
            mentionCount: 1,
            active: true,
          },
          resolvedFact: matchedFact,
          candidates: [{ label: chosenLabel, kind: candKind, epistemicStatus: "confirmed_fact" }],
          epistemicStatus: "confirmed_fact",
          explanation: `Resolved ordered option cleanly to '${chosenLabel}'.`,
        };
      }
    }

    const kindHint: EntityKind | null = /\bproject\b/i.test(text)
      ? "project"
      : /\blanguage|tech\b/i.test(text)
        ? "technology"
        : /\bcharacter\b/i.test(text)
          ? "person"
          : TYPED_DEMONSTRATIVE_PATTERNS.find((p) => p.re.test(text))?.kind ?? null;
    const pool = (kindHint ? input.entities.filter((e) => e.kind === kindHint) : [...input.entities])
      .slice()
      .sort((a, b) => (wantsFirst || wantsSecond ? a.firstTurn - b.firstTurn : a.lastTurn - b.lastTurn));

    if ((wantsFirst && pool.length === 0) || (!wantsFirst && pool.length < 2)) {
      return {
        hasReferenceCue: true,
        cueText: wantsFirst ? "first reference" : wantsSecond ? "second reference" : "previous reference",
        requestedKind: kindHint ?? "any",
        status: "missing",
        resolvedEntity: null,
        resolvedFact: null,
        candidates: pool.map((e) => ({ label: e.label, kind: e.kind, epistemicStatus: e.epistemicStatus })),
        epistemicStatus: "missing",
        explanation: wantsFirst
          ? `No prior ${kindHint ?? "item"} was mentioned in this session.`
          : "Fewer than two distinct items were established to identify that option.",
      };
    }

    let target: TrackedEntity;
    if (wantsFirst) {
      target = pool[0]!;
    } else if (wantsSecond) {
      const recentPair = [...input.entities]
        .filter((e) => e.active && (!kindHint || e.kind === kindHint))
        .sort((a, b) => a.firstTurn - b.firstTurn);
      target = (recentPair.length >= 2 ? recentPair[recentPair.length - 1] : pool[1])!;
    } else if (wantsOtherOpt) {
      const sortedLatest = [...pool].sort((a, b) => b.lastTurn - a.lastTurn);
      target = sortedLatest[1]!;
    } else {
      target = pool[pool.length - 2]!;
    }
    const matchingFact = activeFacts.find((f) => f.canonicalValue === target.canonicalLabel) ?? null;
    return {
      hasReferenceCue: true,
      cueText: wantsFirst ? "first one" : wantsSecond ? "second one" : wantsOtherOpt ? "the other option" : "previous one",
      requestedKind: target.kind,
      status: "resolved",
      resolvedEntity: target,
      resolvedFact: matchingFact,
      candidates: [{ label: target.label, kind: target.kind, epistemicStatus: target.epistemicStatus }],
      epistemicStatus: target.epistemicStatus,
      explanation: `Resolved ordinal reference cleanly to '${target.label}'.`,
    };
  }

  // 1b. "Continue from where we stopped" -> link back to most recent active thread/topic without guessing
  if (RESUME_STOPPED_RE.test(text)) {
    const latestEnt = [...activeEntities].sort((a, b) => b.lastTurn - a.lastTurn)[0] ?? null;
    const latestFact = [...activeFacts].sort((a, b) => b.sourceTurn - a.sourceTurn)[0] ?? null;
    if (latestEnt || latestFact) {
      return {
        hasReferenceCue: true,
        cueText: "where we left off",
        requestedKind: latestEnt?.kind ?? latestFact?.entityKind ?? "topic",
        status: "resolved",
        resolvedEntity: latestEnt,
        resolvedFact: latestFact,
        candidates: [{ label: latestEnt?.label ?? latestFact!.value, kind: latestEnt?.kind ?? latestFact!.entityKind, epistemicStatus: latestEnt?.epistemicStatus ?? latestFact!.epistemicStatus }],
        epistemicStatus: latestEnt?.epistemicStatus ?? latestFact!.epistemicStatus,
        explanation: `Resuming active thread '${latestEnt?.label ?? latestFact!.value}'.`,
      };
    }
    return {
      hasReferenceCue: true,
      cueText: "previous thread",
      requestedKind: "recall",
      status: "missing",
      resolvedEntity: null,
      resolvedFact: null,
      candidates: [],
      epistemicStatus: "missing",
      explanation: "No prior thread exists in the current session to resume.",
    };
  }

  // 2. Explicit recall queries: "what did I say earlier?", "do you remember my dog's name?"
  if (RECALL_QUERY_RE.test(text)) {
    return resolveRecallQuery(text, activeEntities, activeFacts, input.rollingSummary);
  }

  // 3. Kind-typed demonstratives: "that project", "that bug", "my dog", "that friend"
  const isSelfContainedFixCelebration =
    !/\?\s*$/.test(text) && /\b(?:finally\s+)?(?:fixed|solved|squashed|finished|completed)\s+(?:that|the|this|my)\s+(?:bug|error|issue|problem)\b/i.test(text);
  const isBareCompletedWin =
    !/\?\s*$/.test(text) &&
    /\b(?:finally\s+)?(?:completed|finished|did|solved|cracked|shipped)\s+it\b/i.test(text) &&
    activeEntities.filter((e) => e.kind === "issue" || e.kind === "project" || e.kind === "activity").length === 0;
  const isPresentVentingIssue =
    !/\?\s*$/.test(text) &&
    /\b(?:this|my)\s+(?:bug|error|issue|crash|problem)\b/i.test(text) &&
    !/\b(?:did i|remember|what was|which|tell me about)\b/i.test(text);
  const isCancelOrResetCue =
    /\b(?:actually,?\s*)?(?:forget|never\s*mind|drop|ignore|skip|leave)\s+(?:that|it|everything)\b/i.test(text) ||
    /\blet'?s talk about something else\b/i.test(text);
  if (isSelfContainedFixCelebration || isBareCompletedWin || isPresentVentingIssue || isCancelOrResetCue || IDIOMATIC_IT_RE.test(text)) {
    return {
      hasReferenceCue: false,
      cueText: null,
      requestedKind: "any",
      status: "none",
      resolvedEntity: null,
      resolvedFact: null,
      candidates: [],
      epistemicStatus: "confirmed_fact",
      explanation: "Self-contained declaration or cancellation.",
    };
  }
  const hasRecallOrLookupContext = /\?\s*$|\b(?:name|remember|called|who|how(?:'s| is))\b/i.test(text);
  for (const spec of TYPED_DEMONSTRATIVE_PATTERNS) {
    if (spec.requiresRecallContext && !hasRecallOrLookupContext) {
      continue;
    }
    if (spec.re.test(text)) {
      const matching = activeEntities
        .filter((e) => e.kind === spec.kind)
        .sort((a, b) => b.lastTurn - a.lastTurn);

      if (matching.length === 0) {
        // Strict invariant: NEVER map "that project" to a pet/drink/person!
        return {
          hasReferenceCue: true,
          cueText: spec.cue,
          requestedKind: spec.kind,
          status: "missing",
          resolvedEntity: null,
          resolvedFact: null,
          candidates: [],
          epistemicStatus: "missing",
          explanation: `No active ${spec.kind} established in session memory.`,
        };
      }

      const wantsLatest = /\b(?:latest|current|most recent|newest)\b/i.test(text);
      if (matching.length >= 2 && !wantsLatest) {
        return {
          hasReferenceCue: true,
          cueText: spec.cue,
          requestedKind: spec.kind,
          status: "ambiguous",
          resolvedEntity: null,
          resolvedFact: null,
          candidates: matching.slice(0, 3).map((e) => ({
            label: e.label,
            kind: e.kind,
            epistemicStatus: e.epistemicStatus,
          })),
          epistemicStatus: "assumption",
          explanation: `Multiple active ${spec.kind} candidates (${matching.slice(0, 2).map((m) => m.label).join(", ")}); clarification needed.`,
        };
      }

      const top = matching[0]!;
      const matchingFact =
        activeFacts.find(
          (f) =>
            f.canonicalValue === top.canonicalLabel ||
            f.key === `slot:${top.kind}:${top.canonicalLabel}` ||
            f.canonicalValue.startsWith(`${top.canonicalLabel} `),
        ) ?? null;
      return {
        hasReferenceCue: true,
        cueText: spec.cue,
        requestedKind: spec.kind,
        status: "resolved",
        resolvedEntity: top,
        resolvedFact: matchingFact,
        candidates: [{ label: top.label, kind: top.kind, epistemicStatus: top.epistemicStatus }],
        epistemicStatus: top.epistemicStatus,
        explanation: `Resolved '${spec.cue}' to '${top.label}'.`,
      };
    }
  }

  // 4. Generic pronoun anaphora: "why did it fail?", "is that good?", "now compare it with types"
  if (/\bcompare\s+it\s+with\b/i.test(text) && (input.activeThread?.lastConceptLabel || input.activeThread?.subTopic)) {
    const label = input.activeThread.lastConceptLabel ?? input.activeThread.subTopic!;
    return {
      hasReferenceCue: true,
      cueText: "it",
      requestedKind: "technology",
      status: "resolved",
      resolvedEntity: {
        id: "thread_sub",
        label,
        canonicalLabel: label.toLowerCase(),
        kind: "technology",
        epistemicStatus: "confirmed_fact",
        firstTurn: input.currentTurnNumber,
        lastTurn: input.currentTurnNumber,
        mentionCount: 1,
        active: true,
      },
      resolvedFact: null,
      candidates: [{ label, kind: "technology", epistemicStatus: "confirmed_fact" }],
      epistemicStatus: "confirmed_fact",
      explanation: `Resolved 'it' to active thread subject '${label}'.`,
    };
  }

  const genericMatch = text.match(GENERIC_ANAPHORA_RE);
  const isBareDeterminerThat = Boolean(genericMatch && /^that$/i.test(genericMatch[0]!) && /\bthat\s+[a-z]{2,}/i.test(text));
  const recentCandidates = activeEntities
    .filter((e) => input.currentTurnNumber - e.lastTurn <= 6)
    .sort((a, b) => b.lastTurn - a.lastTurn);
  const hasUniqueRecentForQuestion =
    recentCandidates.length > 0 && /\?\s*$/.test(text) && !/\b(?:it's sunny|that's okay|it feels?)\b/i.test(text);
  const isPronominalAction = /\b(?:completed|finished|solved|fixed|did|enjoyed|liked|started|built)\s+it\b/i.test(text);
  const nonAnaphoricIdiom =
    isBareDeterminerThat ||
    (!hasUniqueRecentForQuestion &&
      !isPronominalAction &&
      /\b(?:that|it)\s+(?:was|is|feels?|felt|seemed?|sounds?|sucks|gets?|made|means|looks?|doesn't|didn't)\b|\bthat's\b|\bit's\b/i.test(
        text,
      ));
  if (genericMatch && !nonAnaphoricIdiom && text.split(/\s+/).length <= 14) {

    if (recentCandidates.length === 0) {
      return {
        hasReferenceCue: true,
        cueText: genericMatch[0]!,
        requestedKind: "any",
        status: "missing",
        resolvedEntity: null,
        resolvedFact: null,
        candidates: [],
        epistemicStatus: "missing",
        explanation: "Generic reference used with no recent grounded entity.",
      };
    }

    // Multiple distinct non-overlapping entities introduced in the same/adjacent turn -> ambiguous!
    const distinctCandidates = recentCandidates.filter(
      (cand, idx) =>
        !recentCandidates.some(
          (other, otherIdx) =>
            otherIdx !== idx &&
            other.lastTurn === cand.lastTurn &&
            other.canonicalLabel.length > cand.canonicalLabel.length &&
            other.canonicalLabel.includes(cand.canonicalLabel),
        ),
    );
    if (distinctCandidates.length >= 2 && distinctCandidates[0]!.lastTurn - distinctCandidates[1]!.lastTurn <= 1) {
      return {
        hasReferenceCue: true,
        cueText: genericMatch[0]!,
        requestedKind: "any",
        status: "ambiguous",
        resolvedEntity: null,
        resolvedFact: null,
        candidates: distinctCandidates.slice(0, 3).map((e) => ({
          label: e.label,
          kind: e.kind,
          epistemicStatus: e.epistemicStatus,
        })),
        epistemicStatus: "assumption",
        explanation: `Multiple recent entities (${distinctCandidates.slice(0, 2).map((c) => c.label).join(", ")}); refusing to guess.`,
      };
    }

    const chosen = distinctCandidates[0] ?? recentCandidates[0]!;
    const fact =
      activeFacts.find(
        (f) =>
          f.canonicalValue === chosen.canonicalLabel ||
          f.key === `slot:${chosen.kind}:${chosen.canonicalLabel}` ||
          f.canonicalValue.startsWith(`${chosen.canonicalLabel} `),
      ) ?? null;
    return {
      hasReferenceCue: true,
      cueText: genericMatch[0]!,
      requestedKind: chosen.kind,
      status: "resolved",
      resolvedEntity: chosen,
      resolvedFact: fact,
      candidates: [{ label: chosen.label, kind: chosen.kind, epistemicStatus: chosen.epistemicStatus }],
      epistemicStatus: chosen.epistemicStatus,
      explanation: `Resolved generic '${genericMatch[0]}' to recent entity '${chosen.label}'.`,
    };
  }

  return {
    hasReferenceCue: false,
    cueText: null,
    requestedKind: "any",
    status: "none",
    resolvedEntity: null,
    resolvedFact: null,
    candidates: [],
    epistemicStatus: "confirmed_fact",
    explanation: "No explicit anaphoric reference detected.",
  };
}

function resolveRecallQuery(
  text: string,
  activeEntities: readonly TrackedEntity[],
  activeFacts: readonly MemoryFact[],
  rollingSummary: RollingCompressionSummary,
): ReferenceResolution {
  const lower = text.toLowerCase();

  const requestedRelTimeMatch = lower.match(
    /\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|tonight|this weekend|next week)\b/i,
  );
  const requestedRelTime = requestedRelTimeMatch ? requestedRelTimeMatch[1]!.toLowerCase() : null;

  // Check if query names a specific slot/entity kind (dog, cat, sister, project, learning, hobbies, upcoming event, favorite X)
  const slotKeywords: Array<{ re: RegExp; filter: (f: MemoryFact) => boolean; kind: EntityKind; cue: string }> = [
    { re: /\bdog\b/i, filter: (f) => f.key.includes("dog") || f.subject.includes("dog"), kind: "pet", cue: "dog" },
    { re: /\bcat\b/i, filter: (f) => f.key.includes("cat") || f.subject.includes("cat"), kind: "pet", cue: "cat" },
    { re: /\bpet\b/i, filter: (f) => f.entityKind === "pet", kind: "pet", cue: "pet" },
    { re: /\bsister|brother|friend\b/i, filter: (f) => f.entityKind === "person", kind: "person", cue: "person" },
    { re: /\bproject|working on|building\b/i, filter: (f) => f.category === "project", kind: "project", cue: "project" },
    { re: /\blearning|studying|language\b/i, filter: (f) => f.category === "learning", kind: "technology", cue: "learning" },
    { re: /\blive\b|\bcity\b|\bcountry\b/i, filter: (f) => f.key.includes("location") || f.subject.includes("live"), kind: "topic", cue: "where you live" },
    { re: /\bbirthday\b/i, filter: (f) => f.key.includes("birthday") || f.subject.includes("birthday"), kind: "event", cue: "birthday" },
    { re: /\bcar\b/i, filter: (f) => f.key.includes("car") || f.subject.includes("car"), kind: "item", cue: "car" },
    { re: /\blunch\b|\beat\b/i, filter: (f) => f.key.includes("lunch") || f.key.includes("food") || f.subject.includes("lunch"), kind: "item", cue: "lunch" },
    { re: /\blucky\s+number\b/i, filter: (f) => f.key.includes("lucky") || f.subject.includes("lucky"), kind: "item", cue: "lucky number" },
    { re: /\bfavorite\s+([a-z]{3,20})\b/i, filter: (f) => { const m = lower.match(/\bfavorite\s+([a-z]{3,20})\b/i); return m ? (f.key.includes(m[1]!) || f.subject.includes(m[1]!)) : f.category === "preference"; }, kind: "item", cue: "favorite" },
    { re: /\bprefer\b/i, filter: (f) => f.category === "preference", kind: "item", cue: "preference" },
    {
      re: /\bhobb(?:y|ies)|spare time|free time|music\b/i,
      filter: (f) =>
        f.category === "activity" ||
        (f.category === "preference" && /\b(?:listen|cook|bak|play|paint|sketch|read|game|music|jazz|guitar|walk|hike|garden|photo)\b/i.test(f.value)),
      kind: "activity",
      cue: "hobby",
    },
    {
      re: /\b(?:happening|scheduled|coming up|event|exam|quiz|midterm|interview|presentation|meeting|recital|trip|appointment|monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|next week|this weekend)\b/i,
      filter: (f) =>
        f.category === "event" &&
        (!requestedRelTime ||
          (f.relativeTime?.toLowerCase().includes(requestedRelTime) ?? false) ||
          f.canonicalValue.includes(requestedRelTime)),
      kind: "event",
      cue: requestedRelTime ? `schedule for ${requestedRelTime}` : "upcoming event",
    },
    { re: /\bprefer\b/i, filter: (f) => f.category === "preference", kind: "item", cue: "preference" },
  ];

  for (const slot of slotKeywords) {
    if (slot.re.test(lower)) {
      const matchedFacts = activeFacts
        .filter(slot.filter)
        .sort(
          (a, b) =>
            (b.epistemicStatus === "confirmed_fact" ? 2 : 1) - (a.epistemicStatus === "confirmed_fact" ? 2 : 1) ||
            b.sourceTurn - a.sourceTurn,
        );
      if (matchedFacts.length >= 2 && slot.kind === "project" && matchedFacts[0]!.epistemicStatus === matchedFacts[1]!.epistemicStatus) {
        return {
          hasReferenceCue: true,
          cueText: slot.cue,
          requestedKind: slot.kind,
          status: "ambiguous",
          resolvedEntity: null,
          resolvedFact: null,
          candidates: matchedFacts.slice(0, 3).map((f) => ({
            label: f.value,
            kind: f.entityKind,
            epistemicStatus: f.epistemicStatus,
          })),
          epistemicStatus: "assumption",
          explanation: `Multiple active projects found (${matchedFacts.slice(0, 2).map((f) => f.value).join(", ")}); clarifying instead of guessing.`,
        };
      }
      if (matchedFacts.length > 0) {
        const f = matchedFacts[0]!;
        const ent = activeEntities.find((e) => e.canonicalLabel === f.canonicalValue) ?? null;
        return {
          hasReferenceCue: true,
          cueText: slot.cue,
          requestedKind: slot.kind,
          status: "resolved",
          resolvedEntity: ent,
          resolvedFact: f,
          candidates: [{ label: f.value, kind: f.entityKind, epistemicStatus: f.epistemicStatus }],
          epistemicStatus: f.epistemicStatus,
          explanation: `Retrieved active session fact for '${slot.cue}': ${f.value} (${f.epistemicStatus}).`,
        };
      }
      // Check compressed rolling summary highlights if active facts rotated out after 100+ turns
      const highlightPrefix = slot.cue === "learning" ? /(?:learning|focus_tech):/i : slot.cue === "project" ? /(?:project|focus_project):/i : null;
      if (highlightPrefix) {
        const archived = rollingSummary.archivedFactHighlights.find((h) => highlightPrefix.test(h));
        if (archived) {
          const cleanVal = archived.split(":").slice(1).join(":").trim() || archived;
          return {
            hasReferenceCue: true,
            cueText: slot.cue,
            requestedKind: slot.kind,
            status: "resolved",
            resolvedEntity: null,
            resolvedFact: null,
            candidates: [{ label: cleanVal, kind: slot.kind, epistemicStatus: "confirmed_fact" }],
            epistemicStatus: "confirmed_fact",
            explanation: `Retrieved compressed session highlight for '${slot.cue}': ${cleanVal}.`,
          };
        }
      }
      // Explicitly requested a slot we have zero fact for -> MUST return missing!
      return {
        hasReferenceCue: true,
        cueText: slot.cue,
        requestedKind: slot.kind,
        status: "missing",
        resolvedEntity: null,
        resolvedFact: null,
        candidates: [],
        epistemicStatus: "missing",
        explanation: `No fact about '${slot.cue}' was ever shared in this session.`,
      };
    }
  }

  // Targeted topic/entity recall (e.g. "do you remember my vacation?" or "what did I say about Rust?")
  const targetQueryMatch = text.match(
    /\b(?:about my|about the|about|remember my|remember the|what(?:'s| is) my)\s+([A-Za-z0-9+#._-]{2,28})/i,
  );
  if (targetQueryMatch?.[1]) {
    const queryTerm = targetQueryMatch[1].toLowerCase();
    if (!/^(?:day|name|thing|things|earlier|last)$/i.test(queryTerm)) {
      const hitFact = activeFacts.find(
        (f) => f.canonicalValue.includes(queryTerm) || f.subject.toLowerCase().includes(queryTerm) || f.key.includes(queryTerm),
      );
      if (hitFact) {
        const ent = activeEntities.find((e) => e.canonicalLabel === hitFact.canonicalValue) ?? null;
        return {
          hasReferenceCue: true,
          cueText: queryTerm,
          requestedKind: hitFact.entityKind,
          status: "resolved",
          resolvedEntity: ent,
          resolvedFact: hitFact,
          candidates: [{ label: hitFact.value, kind: hitFact.entityKind, epistemicStatus: hitFact.epistemicStatus }],
          epistemicStatus: hitFact.epistemicStatus,
          explanation: `Retrieved matching session fact for '${queryTerm}': ${hitFact.value}.`,
        };
      }
      const hitHighlight = rollingSummary.archivedFactHighlights.find((h) => h.toLowerCase().includes(queryTerm));
      if (hitHighlight) {
        return {
          hasReferenceCue: true,
          cueText: queryTerm,
          requestedKind: "recall",
          status: "resolved",
          resolvedEntity: null,
          resolvedFact: null,
          candidates: [],
          epistemicStatus: "confirmed_fact",
          explanation: `Retrieved compressed session highlight for '${queryTerm}': ${hitHighlight}.`,
        };
      }
      return {
        hasReferenceCue: true,
        cueText: queryTerm,
        requestedKind: "recall",
        status: "missing",
        resolvedEntity: null,
        resolvedFact: null,
        candidates: [],
        epistemicStatus: "missing",
        explanation: `No fact mentioning '${queryTerm}' exists in session memory.`,
      };
    }
  }

  // General recall: "what did I say earlier?" -> pick highest-recency confirmed fact or archived highlight
  const latestFact = [...activeFacts].sort((a, b) => b.sourceTurn - a.sourceTurn)[0] ?? null;
  if (latestFact) {
    const ent = activeEntities.find((e) => e.canonicalLabel === latestFact.canonicalValue) ?? null;
    return {
      hasReferenceCue: true,
      cueText: "earlier recall",
      requestedKind: "recall",
      status: "resolved",
      resolvedEntity: ent,
      resolvedFact: latestFact,
      candidates: [{ label: latestFact.value, kind: latestFact.entityKind, epistemicStatus: latestFact.epistemicStatus }],
      epistemicStatus: latestFact.epistemicStatus,
      explanation: `Retrieved latest active fact: ${latestFact.subject} = ${latestFact.value}.`,
    };
  }

  if (rollingSummary.archivedFactHighlights.length > 0) {
    return {
      hasReferenceCue: true,
      cueText: "earlier summary recall",
      requestedKind: "recall",
      status: "resolved",
      resolvedEntity: null,
      resolvedFact: null,
      candidates: [],
      epistemicStatus: "confirmed_fact",
      explanation: `Retrieved compressed session highlight: ${rollingSummary.archivedFactHighlights[0]}`,
    };
  }

  return {
    hasReferenceCue: true,
    cueText: "earlier recall",
    requestedKind: "recall",
    status: "missing",
    resolvedEntity: null,
    resolvedFact: null,
    candidates: [],
    epistemicStatus: "missing",
    explanation: "No established facts available in session memory yet.",
  };
}
