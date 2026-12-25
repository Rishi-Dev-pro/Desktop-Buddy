/**
 * Multi-layer, bounded, privacy-conscious conversation context architecture (P1).
 *
 * Implements 5 distinct layers with strict memory bounds:
 *   1. Immediate Turn Frame (`immediateFrame`)
 *   2. Recent Turn Window (`recentTurns`)
 *   3. Structured Session Memory (`facts`, `entities`, `preferences`, `openQuestions`, `correctionHistory`)
 *   4. Rolling Compression Summary (`rollingSummary` + backward-compatible `compactSummary`)
 *   5. Anaphora / Reference Resolver (`resolveReference`)
 */

import type {
  ActiveConversationThread,
  ContextSnapshot,
  ContextTurn,
  CorrectionRecord,
  EpistemicStatus,
  ImmediateTurnFrame,
  IntentName,
  MemoryFact,
  MemoryPreference,
  OpenQuestion,
  ReferenceResolution,
  RollingCompressionSummary,
  StructuredSessionMemory,
  TrackedEntity,
} from "../core/types.js";
import { computeTemporaryEventExpiryIso } from "./companionMemoryManager.js";
import { canonicalizeLabel, extractTurnMemorySignals } from "./factExtractor.js";
import { resolveSessionReference } from "./referenceResolver.js";
import { RepetitionTracker } from "./repetitionTracker.js";

const PII_EMAIL_RE = /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g;
const PII_PHONE_RE = /(?<!\d)(?:\+?\d[\s\-().]?){8,14}\d(?!\d)/g;

const MAX_FACTS = 16;
const MAX_ENTITIES = 16;
const MAX_PREFERENCES = 10;
const MAX_OPEN_QUESTIONS = 6;
const MAX_CORRECTIONS = 12;
const MAX_SUMMARY_TOPICS = 8;
const MAX_SUMMARY_HIGHLIGHTS = 8;

const TOPIC_KEYWORDS: ReadonlyArray<[string, readonly string[]]> = [
  ["academic_work", ["exam", "exams", "quiz", "midterm", "finals", "homework", "assignment", "lecture", "class", "classes", "study", "studying", "thesis", "semester", "course", "presentation"]],
  ["coding_work", ["code", "coding", "python", "rust", "typescript", "javascript", "bug", "debug", "git", "work", "project", "deadline", "meeting", "shader", "crash", "config", "loader", "branch", "segfault", "error", "merged"]],
  ["sleep_rest", ["sleep", "sleepy", "nap", "bed", "bedtime", "tired", "exhausted", "night", "rest"]],
  ["food_drink", ["tea", "coffee", "water", "snack", "lunch", "dinner", "breakfast", "hungry", "eat", "cookie", "cooking", "baking"]],
  ["music_media", ["music", "song", "movie", "show", "book", "game", "guitar", "playlist", "anime", "jazz", "lofi", "lo-fi", "classical", "podcast", "concert"]],
  ["daily_life", ["walk", "walked", "walking", "jog", "run", "gym", "workout", "exercise", "clean", "cleaning", "groceries", "shopping", "errands", "weekend", "park", "garden", "gardening", "hobby", "hobbies", "painting", "photography", "reading", "outside"]],
  ["feelings_support", ["sad", "stressed", "anxious", "nervous", "worried", "dreading", "lonely", "upset", "frustrated", "angry", "happy", "excited", "proud"]],
  ["companion_identity", ["you", "cutie", "gadhi", "octopus", "crochet", "yarn", "tentacle", "personality", "mood", "character"]],
];

export interface ContextManagerOptions {
  maxTurns?: number;
  maxRecentOutputs?: number;
  maxTopicHistory?: number;
}

export class ConversationContextManager {
  private readonly maxTurns: number;
  private readonly maxRecentOutputs: number;
  private readonly maxTopicHistory: number;

  // Layer 1 & 2
  private turns: ContextTurn[] = [];
  private immediateFrame: ImmediateTurnFrame | null = null;
  private recentOutputs: string[] = [];
  private topicHistory: string[] = [];
  private currentTopic = "general";
  private previousTopic: string | null = null;
  private lastTopicChanged = false;
  private interactionCount = 0;
  private lastCategory: string | null = null;
  private lastBuddyQuestion: string | null = null;
  private lastBuddyTopic: string | null = null;

  // Layer 3: Structured Session Memory (strictly bounded)
  private facts: MemoryFact[] = [];
  private entities: TrackedEntity[] = [];
  private preferences: MemoryPreference[] = [];
  private openQuestions: OpenQuestion[] = [];
  private correctionHistory: CorrectionRecord[] = [];
  private nextSeq = 1;

  // Layer 4 & 5: Rolling Summary & Last Reference Resolution
  private rollingSummary: RollingCompressionSummary = {
    evictedTurnCount: 0,
    topicTimeline: [],
    archivedFactHighlights: [],
    resolvedThreadCount: 0,
    unresolvedCarryover: [],
    summaryText: "",
  };
  private lastReferenceResolution: ReferenceResolution | null = null;
  private activeThread: ActiveConversationThread | null = null;
  private readonly repetitionTracker = new RepetitionTracker();

  constructor(options: ContextManagerOptions = {}) {
    this.maxTurns = Math.max(2, options.maxTurns ?? 12);
    this.maxRecentOutputs = Math.max(4, options.maxRecentOutputs ?? 24);
    this.maxTopicHistory = Math.max(4, options.maxTopicHistory ?? 10);
  }

  sanitizeForMemory(text: string): string {
    return text
      .replace(PII_EMAIL_RE, "[email]")
      .replace(PII_PHONE_RE, "[phone]")
      .trim()
      .slice(0, 320);
  }

  detectTopic(text: string, explicitHint: string | null = null): string {
    const lower = text.toLowerCase();
    if (explicitHint) {
      const hintLower = explicitHint.toLowerCase();
      for (const [topic, cues] of TOPIC_KEYWORDS) {
        if (cues.some((cue) => new RegExp(`\\b${escapeRegExp(cue)}\\b`, "i").test(hintLower))) {
          return topic;
        }
      }
    }
    for (const [topic, cues] of TOPIC_KEYWORDS) {
      if (cues.some((cue) => new RegExp(`\\b${escapeRegExp(cue)}\\b`, "i").test(lower))) {
        return topic;
      }
    }
    if (explicitHint) {
      return explicitHint;
    }
    return this.currentTopic || "general";
  }

  recordUserTurn(
    text: string,
    intent: IntentName,
    topicHint: string | null,
    timestampUtc: string,
    options: { secondaryIntents?: IntentName[]; temporarySituation?: string } = {},
  ): boolean {
    const sanitized = this.sanitizeForMemory(text);
    this.pruneExpiredFacts(timestampUtc);
    const detected = this.detectTopic(sanitized, topicHint);
    const topicChanged =
      intent === "topic_change" ||
      (this.turns.length > 0 && detected !== this.currentTopic && detected !== "general");

    if (topicChanged) {
      this.previousTopic = this.currentTopic;
      this.currentTopic = detected;
      this.pushTopicMilestone(detected);
    } else if (this.turns.length === 0 && detected !== "general") {
      this.currentTopic = detected;
      this.pushTopicMilestone(detected);
    }

    this.lastTopicChanged = topicChanged;
    this.interactionCount += 1;
    const turnNumber = this.interactionCount;

    // Resolve anaphora/historical references BEFORE appending current extractions (except recall & factual context)
    this.lastReferenceResolution = this.resolveReference(sanitized);

    // Extract structured facts, preferences, entities, and supersede corrections
    const signals = extractTurnMemorySignals(sanitized);
    if (signals.isThreadReset) {
      // Clear stale thread & active issue/sub-topic focus when user explicitly drops it ("leave it", "forget that")
      this.activeThread = null;
    }
    this.applyExtractionSignals(signals, turnNumber, timestampUtc);
    this.updateActiveThreadFromUser(sanitized, signals, detected, turnNumber);

    // Track open questions
    const isQuestion = intent === "question" || /\?\s*$/.test(sanitized);
    if (isQuestion) {
      this.openQuestions.push({
        id: `q_${this.nextSeq++}`,
        text: sanitized.slice(0, 140),
        topic: this.currentTopic,
        relatedEntities: signals.entities.map((e) => e.label),
        askedTurn: turnNumber,
        resolved: false,
      });
      this.trimOpenQuestions();
    }

    // Update Layer 1 Immediate Turn Frame
    this.immediateFrame = {
      turnNumber,
      userMessageSanitized: sanitized,
      primaryIntent: intent,
      secondaryIntents: options.secondaryIntents ? [...options.secondaryIntents] : [],
      isQuestion,
      hasUncertaintyMarker: signals.hasUncertaintyMarker,
      lastBuddyQuestion: this.lastBuddyQuestion,
      lastBuddyTopic: this.lastBuddyTopic,
      referencedEntitiesInTurn: signals.entities.map((e) => e.label),
      activeSubTopic: signals.activeSubTopic,
      temporarySituation: options.temporarySituation ?? "normal",
    };

    // Push into Layer 2 Recent Turn Window and compress evictions into Layer 4
    this.turns.push({
      speaker: "user",
      text: sanitized,
      turnNumber,
      intent,
      topic: this.currentTopic,
      timestampUtc,
    });
    this.trimTurnsWithCompression();

    this.refreshRollingSummaryText();
    return topicChanged;
  }

  recordBuddyTurn(
    text: string,
    category: string,
    timestampUtc: string,
    planMeta?: {
      primaryAct?: string;
      secondaryActs?: string[];
      suppressHumour?: boolean;
      strategy?: string;
      conceptId?: string | null;
      conceptLabel?: string | null;
    },
  ): void {
    const clean = this.sanitizeForMemory(text);
    this.lastCategory = category;
    this.lastBuddyTopic = this.currentTopic;
    this.lastBuddyQuestion = /\?\s*$/.test(clean) ? clean.slice(0, 140) : null;
    this.repetitionTracker.recordTurn(text.trim(), planMeta);
    if (planMeta?.conceptId && this.activeThread) {
      this.activeThread.lastConceptId = planMeta.conceptId;
      if (planMeta.conceptLabel) {
        this.activeThread.lastConceptLabel = planMeta.conceptLabel;
        this.activeThread.subTopic = planMeta.conceptLabel;
      }
      this.activeThread.updatedTurn = this.interactionCount;
    }
    if (this.activeThread) {
      this.activeThread.pendingQuestion = this.lastBuddyQuestion;
    }

    // Mark prior open question resolved if buddy gave a non-unknown grounded answer without only bouncing back
    if (category !== "unknown" && this.openQuestions.length > 0) {
      for (let i = this.openQuestions.length - 1; i >= 0; i -= 1) {
        const q = this.openQuestions[i]!;
        if (!q.resolved && q.askedTurn <= this.interactionCount) {
          q.resolved = true;
          q.resolvedTurn = this.interactionCount;
          this.rollingSummary.resolvedThreadCount += 1;
          break;
        }
      }
    }

    this.turns.push({
      speaker: "buddy",
      text: clean,
      turnNumber: this.interactionCount,
      topic: this.currentTopic,
      timestampUtc,
    });
    this.trimTurnsWithCompression();

    this.recentOutputs.push(text.trim());
    if (this.recentOutputs.length > this.maxRecentOutputs) {
      this.recentOutputs.shift();
    }
    this.refreshRollingSummaryText();
  }

  /**
   * Track direct or spontaneous interaction bubble text for repetition avoidance
   * without writing synthetic turns into factual conversation memory.
   */
  recordInteractionOutput(text: string, eventType: string): void {
    const clean = text.trim();
    if (!clean) return;
    this.lastCategory = eventType;
    this.repetitionTracker.recordTurn(clean, { primaryAct: eventType });
    this.recentOutputs.push(clean);
    if (this.recentOutputs.length > this.maxRecentOutputs) {
      this.recentOutputs.shift();
    }
  }

  resolveReference(queryText: string): ReferenceResolution {
    return resolveSessionReference({
      queryText,
      entities: this.entities,
      facts: this.facts,
      rollingSummary: this.rollingSummary,
      currentTurnNumber: this.interactionCount,
      activeThread: this.activeThread,
    });
  }

  private updateActiveThreadFromUser(
    sanitized: string,
    signals: ReturnType<typeof extractTurnMemorySignals>,
    detectedTopic: string,
    turnNumber: number,
  ): void {
    const techMatch = sanitized.match(/\b(typescript|javascript|python|react|css|html|rust|c\+\+|java|php|sql|git|algorithms?)\b/i);
    const chosenMatch = sanitized.match(/\b(?:trying out|picking|choosing|selected|prefer)\s+([A-Z][A-Za-z0-9_-]{1,24})/i);
    if (!this.activeThread) {
      this.activeThread = {
        topic: techMatch?.[1]?.toLowerCase() ?? (detectedTopic !== "general" ? detectedTopic : "general"),
        subTopic: signals.activeSubTopic,
        goal: signals.learningGoal ? `learning ${signals.learningGoal}` : null,
        lastConceptId: null,
        lastConceptLabel: null,
        offeredOptions: [...(signals.offeredOptions ?? [])].slice(0, 6),
        selectedOption: chosenMatch?.[1] ?? null,
        pendingQuestion: null,
        lastCorrection: null,
        updatedTurn: turnNumber,
      };
      return;
    }
    if (techMatch?.[1]) {
      this.activeThread.topic = techMatch[1].toLowerCase();
    } else if (detectedTopic !== "general" && !this.activeThread.topic) {
      this.activeThread.topic = detectedTopic;
    }
    if (signals.activeSubTopic) {
      this.activeThread.subTopic = signals.activeSubTopic;
    }
    if (signals.learningGoal) {
      this.activeThread.goal = `learning ${signals.learningGoal}`;
    }
    if (signals.offeredOptions?.length) {
      this.activeThread.offeredOptions = signals.offeredOptions.slice(0, 6);
    }
    if (chosenMatch?.[1]) {
      this.activeThread.selectedOption = chosenMatch[1];
    }
    if (this.lastReferenceResolution?.status === "resolved" && this.lastReferenceResolution.resolvedEntity && signals.isCorrectionTurn) {
      this.activeThread.lastCorrection = {
        from: this.activeThread.selectedOption ?? "previous",
        to: this.lastReferenceResolution.resolvedEntity.label,
        turn: turnNumber,
      };
      this.activeThread.selectedOption = this.lastReferenceResolution.resolvedEntity.label;
    }
    this.activeThread.updatedTurn = turnNumber;
  }

  seedExternalRecentOutputs(outputs: readonly string[] = []): void {
    for (const msg of outputs) {
      const clean = String(msg ?? "").trim();
      if (clean && !this.recentOutputs.includes(clean)) {
        this.recentOutputs.push(clean);
      }
    }
    if (this.recentOutputs.length > this.maxRecentOutputs) {
      this.recentOutputs = this.recentOutputs.slice(-this.maxRecentOutputs);
    }
  }

  getActiveFacts(statusFilter?: EpistemicStatus): MemoryFact[] {
    return this.facts
      .filter((f) => f.active && (!statusFilter || f.epistemicStatus === statusFilter))
      .map((f) => ({ ...f }));
  }

  getStructuredMemorySnapshot(): StructuredSessionMemory {
    return {
      facts: this.facts.map((f) => ({ ...f })),
      entities: this.entities.map((e) => ({ ...e })),
      preferences: this.preferences.map((p) => ({ ...p })),
      openQuestions: this.openQuestions.map((q) => ({ ...q, relatedEntities: [...q.relatedEntities] })),
      correctionHistory: this.correctionHistory.map((c) => ({ ...c })),
    };
  }

  getSnapshot(): ContextSnapshot {
    const legacyTopicLine =
      this.topicHistory.length > 1
        ? `Topics touched earlier: ${this.topicHistory.slice(-4).join(" -> ")}`
        : null;
    const summaryText = this.rollingSummary.summaryText
      ? legacyTopicLine
        ? `${legacyTopicLine} | ${this.rollingSummary.summaryText}`
        : this.rollingSummary.summaryText
      : legacyTopicLine;

    return {
      recentTurns: this.turns.map((t) => ({ ...t })),
      currentTopic: this.currentTopic,
      previousTopic: this.previousTopic,
      topicHistory: [...this.topicHistory],
      topicChanged: this.lastTopicChanged,
      interactionCount: this.interactionCount,
      lastCategory: this.lastCategory,
      recentOutputs: [...this.recentOutputs],
      compactSummary: summaryText ? summaryText.slice(0, 240) : null,
      immediateFrame: this.immediateFrame
        ? {
            ...this.immediateFrame,
            secondaryIntents: [...this.immediateFrame.secondaryIntents],
            referencedEntitiesInTurn: [...this.immediateFrame.referencedEntitiesInTurn],
          }
        : null,
      activeThread: this.activeThread
        ? {
            ...this.activeThread,
            offeredOptions: [...this.activeThread.offeredOptions],
            lastCorrection: this.activeThread.lastCorrection ? { ...this.activeThread.lastCorrection } : null,
          }
        : null,
      structuredMemory: this.getStructuredMemorySnapshot(),
      rollingSummary: {
        ...this.rollingSummary,
        topicTimeline: [...this.rollingSummary.topicTimeline],
        archivedFactHighlights: [...this.rollingSummary.archivedFactHighlights],
        unresolvedCarryover: [...this.rollingSummary.unresolvedCarryover],
      },
      lastReferenceResolution: this.lastReferenceResolution
        ? {
            ...this.lastReferenceResolution,
            resolvedEntity: this.lastReferenceResolution.resolvedEntity
              ? { ...this.lastReferenceResolution.resolvedEntity }
              : null,
            resolvedFact: this.lastReferenceResolution.resolvedFact
              ? { ...this.lastReferenceResolution.resolvedFact }
              : null,
            candidates: this.lastReferenceResolution.candidates.map((c) => ({ ...c })),
          }
        : null,
      repetition: this.repetitionTracker.getSnapshot(),
    };
  }

  reset(): void {
    this.turns = [];
    this.immediateFrame = null;
    this.recentOutputs = [];
    this.topicHistory = [];
    this.currentTopic = "general";
    this.previousTopic = null;
    this.lastTopicChanged = false;
    this.interactionCount = 0;
    this.lastCategory = null;
    this.lastBuddyQuestion = null;
    this.lastBuddyTopic = null;
    this.facts = [];
    this.entities = [];
    this.preferences = [];
    this.openQuestions = [];
    this.correctionHistory = [];
    this.rollingSummary = {
      evictedTurnCount: 0,
      topicTimeline: [],
      archivedFactHighlights: [],
      resolvedThreadCount: 0,
      unresolvedCarryover: [],
      summaryText: "",
    };
    this.lastReferenceResolution = null;
    this.activeThread = null;
    this.repetitionTracker.reset();
  }

  clearStructuredMemory(): void {
    this.facts = [];
    this.entities = [];
    this.preferences = [];
    this.openQuestions = [];
    this.correctionHistory = [];
    this.rollingSummary.archivedFactHighlights = [];
    this.rollingSummary.unresolvedCarryover = [];
    this.lastReferenceResolution = null;
    this.activeThread = null;
    this.refreshRollingSummaryText();
  }

  pruneExpiredFacts(nowIso?: string): number {
    const nowMs = nowIso ? Date.parse(nowIso) : Date.now();
    if (!Number.isFinite(nowMs)) return 0;
    const expiredFacts = this.facts.filter((f) => {
      if (!f.expiresAt) return false;
      const expMs = Date.parse(f.expiresAt);
      return Number.isFinite(expMs) && expMs <= nowMs;
    });
    if (expiredFacts.length === 0) return 0;
    const expiredIds = new Set(expiredFacts.map((f) => f.id));
    this.facts = this.facts.filter((f) => !expiredIds.has(f.id));
    for (const exp of expiredFacts) {
      const stillBacked = this.facts.some(
        (f) => f.active && f.canonicalValue === exp.canonicalValue && f.entityKind === exp.entityKind,
      );
      if (!stillBacked) {
        this.entities = this.entities.filter(
          (e) => !(e.canonicalLabel === exp.canonicalValue && e.kind === exp.entityKind),
        );
      }
    }
    this.refreshRollingSummaryText();
    return expiredFacts.length;
  }

  hydrateDurableMemory(
    data: { facts: MemoryFact[]; preferences: MemoryPreference[]; corrections: CorrectionRecord[] },
    nowIso?: string,
  ): void {
    this.facts = [];
    this.entities = [];
    this.preferences = [];
    this.correctionHistory = [];
    this.rollingSummary.archivedFactHighlights = [];
    this.lastReferenceResolution = null;

    let maxSeq = this.nextSeq - 1;
    const trackIdSeq = (id: string) => {
      const m = /(\d+)$/.exec(id);
      if (m) {
        const n = Number.parseInt(m[1]!, 10);
        if (Number.isFinite(n) && n > maxSeq) maxSeq = n;
      }
    };

    for (const f of data.facts) {
      trackIdSeq(f.id);
      this.facts.push({ ...f, sourceTurn: 0 });
      const existingEnt = this.entities.find(
        (e) => e.canonicalLabel === f.canonicalValue && e.kind === f.entityKind,
      );
      if (!existingEnt) {
        this.entities.push({
          id: `ent_${++maxSeq}`,
          label: f.value,
          canonicalLabel: f.canonicalValue,
          kind: f.entityKind,
          epistemicStatus: f.epistemicStatus,
          firstTurn: 0,
          lastTurn: 0,
          mentionCount: 1,
          active: f.active,
        });
      } else if (f.active) {
        existingEnt.active = true;
        existingEnt.label = f.value;
        existingEnt.epistemicStatus = f.epistemicStatus;
      }
    }

    for (const p of data.preferences) {
      trackIdSeq(p.id);
      this.preferences.push({ ...p, sourceTurn: 0 });
    }
    for (const c of data.corrections) {
      trackIdSeq(c.id);
      this.correctionHistory.push({ ...c, turn: 0 });
    }
    this.nextSeq = maxSeq + 1;
    this.pruneExpiredFacts(nowIso);
    this.refreshRollingSummaryText();
  }

  removeDurableItem(itemId: string, deletedCanonical?: string, deletedValue?: string): boolean {
    let removed = false;
    const cleanId = String(itemId ?? "").trim();
    if (!cleanId) return false;

    let targetCanonical = deletedCanonical?.toLowerCase();
    let targetValue = deletedValue?.toLowerCase();
    let targetKind: MemoryFact["entityKind"] | undefined;

    const factIdx = this.facts.findIndex((f) => f.id === cleanId);
    if (factIdx >= 0) {
      const [f] = this.facts.splice(factIdx, 1);
      targetCanonical = targetCanonical ?? f?.canonicalValue.toLowerCase();
      targetValue = targetValue ?? f?.value.toLowerCase();
      targetKind = f?.entityKind;
      removed = true;
    }

    const prefIdx = this.preferences.findIndex((p) => p.id === cleanId);
    if (prefIdx >= 0) {
      const [p] = this.preferences.splice(prefIdx, 1);
      targetCanonical = targetCanonical ?? p?.value.toLowerCase();
      targetValue = targetValue ?? p?.value.toLowerCase();
      removed = true;
    }

    if (targetCanonical) {
      const stillBacked = this.facts.some(
        (f) => f.active && f.canonicalValue.toLowerCase() === targetCanonical,
      );
      if (!stillBacked) {
        this.entities = this.entities.filter(
          (e) =>
            !(
              e.canonicalLabel.toLowerCase() === targetCanonical &&
              (!targetKind || e.kind === targetKind)
            ),
        );
      }
    }

    if (targetValue || targetCanonical) {
      this.rollingSummary.archivedFactHighlights = this.rollingSummary.archivedFactHighlights.filter((h) => {
        const hl = h.toLowerCase();
        if (targetValue && hl.includes(targetValue)) return false;
        if (targetCanonical && hl.includes(targetCanonical)) return false;
        return true;
      });
    }

    if (
      this.lastReferenceResolution &&
      (this.lastReferenceResolution.resolvedFact?.id === cleanId ||
        (targetCanonical &&
          this.lastReferenceResolution.resolvedEntity?.canonicalLabel.toLowerCase() === targetCanonical))
    ) {
      this.lastReferenceResolution = null;
    }
    this.refreshRollingSummaryText();
    return removed;
  }

  private pushTopicMilestone(topic: string): void {
    this.topicHistory.push(topic);
    if (this.topicHistory.length > this.maxTopicHistory) {
      this.topicHistory.shift();
    }
    const timeline = this.rollingSummary.topicTimeline;
    if (timeline[timeline.length - 1] !== topic) {
      timeline.push(topic);
      if (timeline.length > MAX_SUMMARY_TOPICS) {
        timeline.shift();
      }
    }
  }

  private applyExtractionSignals(
    signals: ReturnType<typeof extractTurnMemorySignals>,
    turnNumber: number,
    timestampUtc: string,
  ): void {
    // 1. Handle explicit supersede targets ("switched from Python to Rust", "dropped X")
    for (const oldTarget of signals.supersedeTargets) {
      this.supersedeMatchingFacts(oldTarget, undefined, undefined, turnNumber, timestampUtc);
    }

    // Handle "Actually I meant Y" or implicit "switched to Rust" correction when no "from X" was stated:
    // supersede the single most recent active confirmed/matching fact cleanly without destroying unrelated categories
    if (signals.correctsLatestValue && signals.supersedeTargets.length === 0) {
      const targetCan = canonicalizeLabel(signals.correctsLatestValue);
      const targetCategory = signals.facts[0]?.category;
      const latestActive = [...this.facts]
        .filter((f) => f.active && f.canonicalValue !== targetCan && (!targetCategory || f.category === targetCategory))
        .sort((a, b) => b.sourceTurn - a.sourceTurn)[0];
      if (latestActive) {
        this.markFactSuperseded(latestActive, undefined, signals.correctsLatestValue, turnNumber, timestampUtc);
      }
    }

    // 2. Apply preferences & handle conflicting polarity
    for (const pref of signals.preferences) {
      const existingOpposite = this.preferences.find(
        (p) => p.active && p.key === pref.key && p.polarity !== pref.polarity,
      );
      if (existingOpposite) {
        existingOpposite.active = false;
        this.supersedeMatchingFacts(canonicalizeLabel(pref.value), undefined, pref.value, turnNumber, timestampUtc);
      }
      const existingSame = this.preferences.find(
        (p) => p.active && p.key === pref.key && p.polarity === pref.polarity,
      );
      if (existingSame) {
        existingSame.sourceTurn = turnNumber;
        existingSame.updatedAt = timestampUtc;
        if (pref.epistemicStatus === "confirmed_fact") {
          existingSame.epistemicStatus = "confirmed_fact";
          existingSame.confidence = 0.85;
        }
      } else {
        this.preferences.push({
          id: `pref_${this.nextSeq++}`,
          key: pref.key,
          value: pref.value,
          polarity: pref.polarity,
          epistemicStatus: pref.epistemicStatus,
          sourceTurn: turnNumber,
          createdAt: timestampUtc,
          updatedAt: timestampUtc,
          confidence: pref.epistemicStatus === "confirmed_fact" ? 0.85 : 0.55,
          provenance: pref.epistemicStatus === "confirmed_fact" ? "user_preference" : "tentative_preference",
          active: true,
        });
      }
    }
    if (this.preferences.length > MAX_PREFERENCES) {
      // Drop oldest inactive first, then oldest overall
      this.preferences.sort((a, b) => Number(a.active) - Number(b.active) || a.sourceTurn - b.sourceTurn);
      this.preferences = this.preferences.slice(-MAX_PREFERENCES);
    }

    // 3. Apply extracted facts (handle exclusive slots & contradictory values cleanly)
    for (const cand of signals.facts) {
      const newId = `fact_${this.nextSeq++}`;

      if (cand.exclusiveSlot) {
        const conflicting = this.facts.filter(
          (f) => f.active && f.key === cand.key && f.canonicalValue !== cand.canonicalValue,
        );
        for (const oldFact of conflicting) {
          this.markFactSuperseded(oldFact, newId, cand.value, turnNumber, timestampUtc);
        }
      }

      // Link any correction targets whose new value was just asserted
      if (signals.supersedeTargets.length > 0 || signals.correctsLatestValue) {
        for (const corr of this.correctionHistory) {
          if (corr.turn === turnNumber && !corr.newFactId) {
            corr.newFactId = newId;
            corr.newValue = cand.value;
          }
        }
      }

      const duplicate = this.facts.find(
        (f) => f.active && f.key === cand.key && f.canonicalValue === cand.canonicalValue,
      );
      if (duplicate) {
        duplicate.sourceTurn = turnNumber;
        duplicate.updatedAt = timestampUtc;
        duplicate.lastReferencedAt = timestampUtc;
        // Confirmed assertion upgrades a previous tentative note on same fact cleanly
        if (cand.epistemicStatus === "confirmed_fact") {
          duplicate.epistemicStatus = "confirmed_fact";
          if (cand.confidence !== undefined) duplicate.confidence = cand.confidence;
        }
        if (cand.relativeTime) duplicate.relativeTime = cand.relativeTime;
        if (cand.category === "event" || cand.entityKind === "event") {
          duplicate.isTemporary = true;
          duplicate.expiresAt = computeTemporaryEventExpiryIso(cand.relativeTime ?? duplicate.relativeTime, duplicate.value, timestampUtc);
        }
      } else {
        const isTemporary = cand.category === "event" || cand.entityKind === "event";
        const expiresAt = isTemporary
          ? computeTemporaryEventExpiryIso(cand.relativeTime, cand.value, timestampUtc)
          : undefined;
        this.facts.push({
          id: newId,
          category: cand.category,
          key: cand.key,
          subject: cand.subject,
          value: cand.value,
          canonicalValue: cand.canonicalValue,
          entityKind: cand.entityKind,
          epistemicStatus: cand.epistemicStatus,
          sourceTurn: turnNumber,
          createdAt: timestampUtc,
          updatedAt: timestampUtc,
          lastReferencedAt: timestampUtc,
          active: true,
          confidence:
            cand.confidence ??
            (cand.epistemicStatus === "confirmed_fact" ? 0.85 : cand.epistemicStatus === "tentative" ? 0.55 : 0.45),
          provenance: cand.provenance ?? cand.epistemicStatus,
          relativeTime: cand.relativeTime,
          ...(isTemporary ? { isTemporary: true, expiresAt } : {}),
        });
      }
    }

    // 4. Update Tracked Entities
    for (const ent of signals.entities) {
      const existing = this.entities.find(
        (e) => e.canonicalLabel === ent.canonicalLabel && e.kind === ent.kind,
      );
      if (existing) {
        existing.lastTurn = turnNumber;
        existing.mentionCount += 1;
        existing.active = true;
        if (ent.epistemicStatus === "confirmed_fact") {
          existing.epistemicStatus = "confirmed_fact";
        }
      } else {
        this.entities.push({
          id: `ent_${this.nextSeq++}`,
          label: ent.label,
          canonicalLabel: ent.canonicalLabel,
          kind: ent.kind,
          epistemicStatus: ent.epistemicStatus,
          firstTurn: turnNumber,
          lastTurn: turnNumber,
          mentionCount: 1,
          active: true,
        });
      }
    }

    // Enforce bounded sizes on facts, entities, and corrections (evict superseded oldest first)
    this.trimStructuredCollections();
  }

  private supersedeMatchingFacts(
    canonicalOldTarget: string,
    newFactId: string | undefined,
    newValue: string | undefined,
    turnNumber: number,
    timestampUtc: string,
  ): void {
    if (!canonicalOldTarget) return;
    for (const fact of this.facts) {
      if (
        fact.active &&
        (fact.canonicalValue === canonicalOldTarget ||
          fact.canonicalValue.includes(canonicalOldTarget) ||
          canonicalOldTarget.includes(fact.canonicalValue))
      ) {
        this.markFactSuperseded(fact, newFactId, newValue ?? "(replaced)", turnNumber, timestampUtc);
      }
    }
    for (const ent of this.entities) {
      if (
        ent.active &&
        (ent.canonicalLabel === canonicalOldTarget ||
          ent.canonicalLabel.includes(canonicalOldTarget))
      ) {
        ent.active = false;
        ent.epistemicStatus = "superseded";
      }
    }
  }

  private markFactSuperseded(
    oldFact: MemoryFact,
    newFactId: string | undefined,
    newValue: string,
    turnNumber: number,
    timestampUtc: string,
  ): void {
    oldFact.active = false;
    oldFact.epistemicStatus = "superseded";
    oldFact.supersededById = newFactId;
    oldFact.updatedAt = timestampUtc;

    // Deactivate entity exclusively backing this old fact if no other active fact backs it
    const stillBacked = this.facts.some(
      (f) => f.active && f.id !== oldFact.id && f.canonicalValue === oldFact.canonicalValue,
    );
    if (!stillBacked) {
      for (const ent of this.entities) {
        if (ent.canonicalLabel === oldFact.canonicalValue && ent.kind === oldFact.entityKind) {
          ent.active = false;
          ent.epistemicStatus = "superseded";
        }
      }
    }

    this.correctionHistory.push({
      id: `corr_${this.nextSeq++}`,
      key: oldFact.key,
      previousFactId: oldFact.id,
      previousValue: oldFact.value,
      newFactId,
      newValue,
      turn: turnNumber,
      timestampUtc,
    });
    if (this.correctionHistory.length > MAX_CORRECTIONS) {
      this.correctionHistory = this.correctionHistory.slice(-MAX_CORRECTIONS);
    }
  }

  private trimStructuredCollections(): void {
    if (this.facts.length > MAX_FACTS) {
      // Retain active confirmed facts; archive evicted active fact highlight before dropping
      this.facts.sort((a, b) => Number(a.active) - Number(b.active) || a.sourceTurn - b.sourceTurn);
      while (this.facts.length > MAX_FACTS) {
        const evicted = this.facts.shift();
        if (evicted && evicted.active && evicted.epistemicStatus === "confirmed_fact") {
          this.pushArchivedHighlight(`${evicted.subject}: ${evicted.value}`);
        }
      }
    }
    if (this.entities.length > MAX_ENTITIES) {
      this.entities.sort((a, b) => Number(a.active) - Number(b.active) || a.lastTurn - b.lastTurn);
      this.entities = this.entities.slice(-MAX_ENTITIES);
    }
  }

  private trimOpenQuestions(): void {
    if (this.openQuestions.length > MAX_OPEN_QUESTIONS) {
      this.openQuestions.sort((a, b) => Number(b.resolved) - Number(a.resolved) || a.askedTurn - b.askedTurn);
      this.openQuestions = this.openQuestions.slice(-MAX_OPEN_QUESTIONS);
    }
  }

  private trimTurnsWithCompression(): void {
    while (this.turns.length > this.maxTurns) {
      const evicted = this.turns.shift();
      if (!evicted) break;
      this.rollingSummary.evictedTurnCount += 1;
      if (evicted.topic && evicted.topic !== "general") {
        const timeline = this.rollingSummary.topicTimeline;
        if (!timeline.includes(evicted.topic)) {
          timeline.push(evicted.topic);
          if (timeline.length > MAX_SUMMARY_TOPICS) {
            timeline.shift();
          }
        }
      }
      if (evicted.speaker === "user" && evicted.turnNumber !== undefined) {
        for (const fact of this.facts) {
          if (
            fact.active &&
            fact.sourceTurn === evicted.turnNumber &&
            fact.epistemicStatus === "confirmed_fact"
          ) {
            this.pushArchivedHighlight(`${fact.subject}: ${fact.value}`);
          }
        }
      }
    }
  }

  private pushArchivedHighlight(highlight: string): void {
    const clean = highlight.trim().slice(0, 72);
    if (!clean) return;
    const list = this.rollingSummary.archivedFactHighlights;
    if (!list.includes(clean)) {
      list.push(clean);
      if (list.length > MAX_SUMMARY_HIGHLIGHTS) {
        list.shift();
      }
    }
  }

  private refreshRollingSummaryText(): void {
    this.rollingSummary.unresolvedCarryover = this.openQuestions
      .filter((q) => !q.resolved)
      .slice(-3)
      .map((q) => q.text.slice(0, 64));

    const parts: string[] = [];
    if (this.rollingSummary.archivedFactHighlights.length > 0) {
      parts.push(`Key facts: ${this.rollingSummary.archivedFactHighlights.slice(-3).join("; ")}`);
    } else {
      const confirmed = this.facts.filter((f) => f.active && f.epistemicStatus === "confirmed_fact");
      if (confirmed.length > 0) {
        parts.push(`Known: ${confirmed.slice(-2).map((f) => f.value).join("; ")}`);
      }
    }
    if (this.rollingSummary.unresolvedCarryover.length > 0) {
      parts.push(`Open Qs: ${this.rollingSummary.unresolvedCarryover.length}`);
    }
    this.rollingSummary.summaryText = parts.join(" | ").slice(0, 180);
  }
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
