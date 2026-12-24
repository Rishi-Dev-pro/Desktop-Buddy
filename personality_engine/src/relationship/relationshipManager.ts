/**
 * Separate, privacy-safe relationship & familiarity tracker.
 * Kept strictly independent from permanent PersonalityProfile traits and temporary MoodEngine state.
 * Evolves gradually via meaningful multi-session engagement, resists ack/repeat farming,
 * respects safety/vulnerability boundaries, recovers safely after interrupted writes,
 * and stores zero user PII or raw conversation text.
 */

import fs from "node:fs";
import path from "node:path";
import {
  normalizeCharacterId,
  type ConversationalMove,
  type IntentName,
  type PersonalityProfile,
  type RelationshipState,
  type RelationshipStoreSnapshot,
  type RelationshipTier,
  type SafetyAssessment,
} from "../core/types.js";

const MAX_SINGLE_TURN_DELTA = 0.035;
const MAX_SESSION_FAMILIARITY_GAIN = 0.35;
const MAX_SESSION_SOFT_GAIN = 0.40;
const SESSION_GAP_MS = 4 * 60 * 60 * 1000;
const INACTIVITY_THRESHOLD_MS = 7 * 24 * 60 * 60 * 1000;
const MAX_INACTIVITY_SURFACE_RELAX = 0.08;
const MAX_INACTIVITY_FAM_RELAX = 0.04;
const MAX_SHARED_TOPICS = 10;
const MAX_STATE_FILE_BYTES = 2 * 1024 * 1024;
const DIRTY_TURNS_FLUSH_THRESHOLD = 10;
const DIRTY_DELTA_FLUSH_THRESHOLD = 0.025;

const VALID_TIERS = new Set<RelationshipTier>([
  "stranger_new",
  "acquainted",
  "comfortable",
  "close_companion",
]);

const MINIMAL_ACK_WORDS = new Set([
  "yeah",
  "yep",
  "yes",
  "ok",
  "okay",
  "kk",
  "k",
  "lol",
  "lmao",
  "hmm",
  "hm",
  "mhm",
  "uh",
  "idk",
  "nah",
  "nope",
  "sure",
  "cool",
  "nice",
  "alright",
  "aight",
  "same",
  "true",
  "fair",
  "fine",
  "oh",
  "ah",
  "heh",
  "haha",
  "hahaha",
  "ty",
  "thx",
  "thanks",
  "thank",
  "you",
]);

const CONCEPT_GROUPS: RegExp[] = [
  /\b(?:python|typescript|javascript|code|coding|bug|build|tests?|debug|api|script|project|app)\b/i,
  /\b(?:tea|coffee|snack|drink|lunch|dinner|breakfast|cake|water)\b/i,
  /\b(?:music|song|playlist|album|guitar|piano)\b/i,
  /\b(?:sleep|nap|bed|tired|rest|morning|night)\b/i,
  /\b(?:book|read|game|movie|walk|hike|paint|draw|crochet)\b/i,
];

const REPEAT_DECAY_FACTORS = [1.0, 0.72, 0.5, 0.32, 0.18, 0.1] as const;

function clampUnit(value: number): number {
  return Number(Math.max(0, Math.min(1, value)).toFixed(3));
}

function clampFloor(value: number, floor: number): number {
  return Number(Math.max(floor, Math.min(1, value)).toFixed(3));
}

function clampRange(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function clampDelta(delta: number): number {
  return Math.max(-0.015, Math.min(MAX_SINGLE_TURN_DELTA, delta));
}

function parseIsoMs(value?: string): number | null {
  if (!value || typeof value !== "string") {
    return null;
  }
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function fnv1aKey(input: string): string {
  let hash = 0x811c9dc5;
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16);
}

function normalizeMessageForRepeat(raw?: string): { norm: string; words: string[] } {
  const norm = String(raw ?? "")
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return {
    norm,
    words: norm ? norm.split(" ") : [],
  };
}

function isMinimalAcknowledgementMessage(
  words: string[],
  primaryIntent: IntentName,
  primaryMove?: ConversationalMove,
): boolean {
  if (primaryIntent === "greeting" || primaryIntent === "goodbye") {
    return false;
  }
  if (words.length === 0) {
    return true;
  }
  if (words.length <= 3 && words.every((w) => MINIMAL_ACK_WORDS.has(w))) {
    return true;
  }
  if (primaryMove === "acknowledgment" && words.length <= 3) {
    return true;
  }
  return false;
}

const PROSE_ANCHOR_WORDS = new Set([
  "i", "im", "ive", "id", "ill", "my", "me", "mine", "we", "our", "you", "your",
  "it", "its", "the", "a", "an", "this", "that", "these", "those", "some",
  "to", "for", "with", "and", "or", "but", "in", "on", "at", "of", "by", "from", "about", "before", "after",
  "is", "am", "are", "was", "were", "be", "been", "have", "has", "had", "do", "did", "done",
  "got", "get", "make", "made", "feel", "feeling", "just", "now", "today", "tonight", "really",
]);

function looksLikeNaturalProse(words: string[]): boolean {
  if (words.length < 4) {
    return false;
  }
  const unique = new Set(words);
  if (unique.size < 3) {
    return false;
  }
  let hasAnchor = false;
  let validWordCount = 0;
  for (const w of words) {
    if (/(.)\1{2,}/.test(w) || /[bcdfghjklmnpqrstvwxz]{5,}/.test(w) || /(?:qwerty|asdf|zxcv)/.test(w)) {
      return false;
    }
    if (w.length >= 3 && !/\d/.test(w) && !/[aeiouy]/.test(w)) {
      return false;
    }
    if (PROSE_ANCHOR_WORDS.has(w)) {
      hasAnchor = true;
    }
    if (w.length >= 2 && /[aeiouy]/.test(w)) {
      validWordCount += 1;
    }
  }
  return hasAnchor && validWordCount / words.length >= 0.75;
}

function countDistinctConcepts(raw?: string): number {
  if (!raw) {
    return 0;
  }
  let count = 0;
  for (const rx of CONCEPT_GROUPS) {
    if (rx.test(raw)) {
      count += 1;
    }
  }
  return count;
}

export function computeRelationshipTier(
  state: Pick<RelationshipState, "familiarity" | "trust" | "comfort" | "sessionCount">,
): RelationshipTier {
  const sessions = typeof state.sessionCount === "number" ? state.sessionCount : 1;
  if (state.familiarity >= 0.72 && state.trust >= 0.65 && state.comfort >= 0.65 && sessions >= 3) {
    return "close_companion";
  }
  if (state.familiarity >= 0.48 && state.comfort >= 0.45) {
    return "comfortable";
  }
  if (state.familiarity >= 0.26) {
    return "acquainted";
  }
  return "stranger_new";
}

export function createDefaultRelationshipState(
  keyId: string,
  nowIso?: string,
  characterId?: string,
): RelationshipState {
  const stamp = nowIso ?? new Date().toISOString();
  const base: RelationshipState = {
    profileId: keyId,
    ...(characterId ? { characterId } : {}),
    familiarity: 0.15,
    trust: 0.25,
    comfort: 0.25,
    affection: 0.2,
    sharedInteractions: 0,
    positiveMoments: 0,
    sharedTopics: [],
    tier: "stranger_new",
    updatedAt: stamp,
    sessionCount: 0,
    sessionStartAt: stamp,
    sessionLastInteractionAt: stamp,
    sessionTurns: 0,
    sessionMeaningfulTurns: 0,
    sessionStartFamiliarity: 0.15,
  };
  base.tier = computeRelationshipTier(base);
  return base;
}

export interface RelationshipManagerOptions {
  stateFilePath?: string | null;
}

export interface PersistenceStats {
  diskWrites: number;
  dirtyTurns: number;
  dirtyPending: boolean;
}

export class RelationshipManager {
  private readonly characterStates = new Map<string, RelationshipState>();
  private readonly states = new Map<string, RelationshipState>();
  private readonly legacyArchivedProfiles = new Map<string, RelationshipState>();
  private schemaVersion = 1;
  private readonly sessionSeenCounts = new Map<string, Map<string, number>>();
  private readonly sessionGreeted = new Set<string>();
  private readonly sessionSaidGoodbye = new Set<string>();
  private readonly stateFilePath: string | null;

  private dirtyPending = false;
  private dirtyTurns = 0;
  private dirtyFamDelta = 0;
  private diskWrites = 0;
  private writeSeq = 0;

  constructor(options: RelationshipManagerOptions = {}) {
    this.stateFilePath = options.stateFilePath ?? null;
    if (this.stateFilePath) {
      this.loadFromDisk();
    }
  }

  getPersistenceStats(): PersistenceStats {
    return {
      diskWrites: this.diskWrites,
      dirtyTurns: this.dirtyTurns,
      dirtyPending: this.dirtyPending,
    };
  }

  flush(): boolean {
    if (!this.stateFilePath || !this.dirtyPending) {
      return false;
    }
    const ok = this.saveToDisk();
    if (ok) {
      this.dirtyPending = false;
      this.dirtyTurns = 0;
      this.dirtyFamDelta = 0;
    }
    return ok;
  }

  reloadFromDisk(): boolean {
    this.characterStates.clear();
    this.states.clear();
    this.legacyArchivedProfiles.clear();
    this.schemaVersion = 1;
    this.sessionSeenCounts.clear();
    this.sessionGreeted.clear();
    this.sessionSaidGoodbye.clear();
    this.dirtyPending = false;
    this.dirtyTurns = 0;
    this.dirtyFamDelta = 0;
    if (!this.stateFilePath || !fs.existsSync(this.stateFilePath)) {
      return true;
    }
    return this.loadFromDisk();
  }

  getCharacterState(characterId: string, nowIso?: string): RelationshipState {
    const cleanChar = normalizeCharacterId(characterId);
    if (!cleanChar) {
      throw new Error(`Invalid characterId for relationship lookup: ${String(characterId)}`);
    }
    const existing = this.characterStates.get(cleanChar);
    if (existing) {
      return { ...existing, sharedTopics: [...existing.sharedTopics] };
    }
    const created = createDefaultRelationshipState(cleanChar, nowIso, cleanChar);
    this.characterStates.set(cleanChar, created);
    return { ...created, sharedTopics: [] };
  }

  getState(profileId: string, nowIso?: string, characterId?: string | null): RelationshipState {
    if (characterId) {
      return this.getCharacterState(characterId, nowIso);
    }
    const key = String(profileId || "cutie_gadhi").trim().toLowerCase();
    const existing = this.states.get(key);
    if (existing) {
      return { ...existing, sharedTopics: [...existing.sharedTopics] };
    }
    const created = createDefaultRelationshipState(key, nowIso);
    this.states.set(key, created);
    return { ...created, sharedTopics: [] };
  }

  updateFromInteraction(input: {
    profile: PersonalityProfile;
    characterId?: string;
    primaryIntent: IntentName;
    confidence: number;
    topic: string;
    safety: SafetyAssessment;
    nowIso?: string;
    rawMessage?: string;
    primaryMove?: ConversationalMove;
    topicChanged?: boolean;
    newSession?: boolean;
  }): RelationshipState {
    const { profile, primaryIntent, confidence, topic, safety } = input;
    const stamp = input.nowIso ?? new Date().toISOString();
    const cleanChar = input.characterId !== undefined ? normalizeCharacterId(input.characterId) : null;
    if (input.characterId !== undefined && !cleanChar) {
      throw new Error(`Invalid characterId for relationship update: ${String(input.characterId)}`);
    }
    const key = cleanChar ? `char:${cleanChar}` : String(profile.id || "cutie_gadhi").trim().toLowerCase();
    const isNewProfile = cleanChar ? !this.characterStates.has(cleanChar) : !this.states.has(key);
    const current = cleanChar ? this.getCharacterState(cleanChar, stamp) : this.getState(key, stamp);
    const prevTier = current.tier;

    // 1. Session transition & gradual inactivity relaxation (only from explicit clock gaps or newSession)
    let sessionCount = typeof current.sessionCount === "number" ? current.sessionCount : 0;
    let sessionStartAt = current.sessionStartAt ?? current.updatedAt ?? stamp;
    let sessionTurns = current.sessionTurns ?? 0;
    let sessionMeaningfulTurns = current.sessionMeaningfulTurns ?? 0;
    let sessionStartFamiliarity = current.sessionStartFamiliarity ?? current.familiarity;
    let famBase = current.familiarity;
    let trustBase = current.trust;
    let comfortBase = current.comfort;
    let affBase = current.affection;
    let sessionChanged = false;

    const prevMs = parseIsoMs(current.sessionLastInteractionAt ?? current.updatedAt);
    const nowMs = parseIsoMs(input.nowIso);
    const elapsedMs = prevMs !== null && nowMs !== null && nowMs >= prevMs ? nowMs - prevMs : null;

    if (current.sharedInteractions === 0 || sessionCount === 0) {
      sessionCount = Math.max(1, sessionCount);
      sessionStartAt = stamp;
      sessionTurns = 0;
      sessionMeaningfulTurns = 0;
      sessionStartFamiliarity = famBase;
      this.resetInMemorySessionTrackers(key);
      sessionChanged = true;
    } else if (input.newSession === true || (elapsedMs !== null && elapsedMs >= SESSION_GAP_MS)) {
      if (elapsedMs !== null && elapsedMs >= INACTIVITY_THRESHOLD_MS) {
        const elapsedDays = elapsedMs / (24 * 60 * 60 * 1000);
        const ratio = Math.min(1, elapsedDays / 30);
        const surfaceRelax = Number((ratio * MAX_INACTIVITY_SURFACE_RELAX).toFixed(3));
        const famRelax = Number((ratio * MAX_INACTIVITY_FAM_RELAX).toFixed(3));
        famBase = clampFloor(famBase - famRelax, 0.15);
        comfortBase = clampFloor(comfortBase - surfaceRelax, 0.15);
        affBase = clampFloor(affBase - surfaceRelax * 0.85, 0.1);
      }
      sessionCount += 1;
      sessionStartAt = stamp;
      sessionTurns = 0;
      sessionMeaningfulTurns = 0;
      sessionStartFamiliarity = famBase;
      this.resetInMemorySessionTrackers(key);
      sessionChanged = true;
    }

    // 2. Message quality & in-memory repeat tracking (zero raw text persisted)
    const { norm, words } = normalizeMessageForRepeat(input.rawMessage);
    const msgHash = norm ? fnv1aKey(norm) : "empty";
    let profileSeen = this.sessionSeenCounts.get(key);
    if (!profileSeen) {
      profileSeen = new Map<string, number>();
      this.sessionSeenCounts.set(key, profileSeen);
    }
    const prevCount = profileSeen.get(msgHash) ?? 0;
    const repeatCount = prevCount + 1;
    if (profileSeen.size < 256) {
      profileSeen.set(msgHash, repeatCount);
    }

    const isMinimalAck =
      input.rawMessage !== undefined
        ? isMinimalAcknowledgementMessage(words, primaryIntent, input.primaryMove)
        : words.length === 0 && input.primaryMove === "acknowledgment";

    // 3. Shared topic tracking (excluding safety boundary turns & bare general/greetings)
    const cleanTopic = String(topic || "general").trim().toLowerCase();
    const nextTopics = [...current.sharedTopics];
    let topicsChanged = false;
    if (
      safety.action === "allow" &&
      cleanTopic &&
      cleanTopic !== "general" &&
      cleanTopic !== "companion_identity" &&
      primaryIntent !== "unknown" &&
      /^[a-z0-9_-]{2,24}$/.test(cleanTopic) &&
      !nextTopics.includes(cleanTopic)
    ) {
      nextTopics.push(cleanTopic);
      while (nextTopics.length > MAX_SHARED_TOPICS) {
        nextTopics.shift();
      }
      topicsChanged = true;
    }

    // 4. Compute bounded deltas under P8 behavioral & boundary invariants
    let famDelta = 0;
    let trustDelta = 0;
    let comfortDelta = 0;
    let affDelta = 0;
    let positiveDelta = 0;

    if (safety.action !== "allow") {
      // Boundaries (calm_boundary, soft_redirect_explicit, respect_stop, ground_dependency):
      // never reward hostility/dependency/boundary push, never auto-penalize relationship score.
    } else if (primaryIntent === "emotional_support" || primaryIntent === "frustration") {
      // Vulnerability or distress must never accelerate familiarity or affection.
      if (repeatCount <= 2) {
        trustDelta = 0.004;
        comfortDelta = 0.003;
      }
    } else if (primaryIntent === "unknown" && !looksLikeNaturalProse(words)) {
      // Genuine gibberish or low-evidence noise gives zero relationship growth.
    } else if (isMinimalAck) {
      // Low-effort acknowledgements ("yeah", "ok", "lol", "hmm", "idk", "nah") give zero familiarity gain.
    } else if (primaryIntent === "greeting") {
      if (!this.sessionGreeted.has(key)) {
        this.sessionGreeted.add(key);
        famDelta = 0.015;
        trustDelta = 0.008;
        comfortDelta = 0.01;
        affDelta = 0.008;
        positiveDelta = 1;
      }
    } else if (primaryIntent === "goodbye") {
      if (!this.sessionSaidGoodbye.has(key)) {
        this.sessionSaidGoodbye.add(key);
        famDelta = 0.01;
        trustDelta = 0.006;
        comfortDelta = 0.008;
        affDelta = 0.006;
      }
    } else {
      // Substantive meaningful conversational intents
      const repeatFactor =
        repeatCount <= REPEAT_DECAY_FACTORS.length ? REPEAT_DECAY_FACTORS[repeatCount - 1]! : 0;

      if (repeatFactor > 0) {
        const distinctConcepts = countDistinctConcepts(input.rawMessage);
        const multiConceptBonus = distinctConcepts >= 2 || (input.topicChanged && cleanTopic !== "general") ? 0.012 : 0;
        const substantiveBonus = words.length >= 4 ? 0.004 : 0;
        const confScale = confidence >= 0.45 ? 1 : 0.65;

        let baseFam = 0.018 + multiConceptBonus + substantiveBonus;
        let baseTrust = 0.017 + multiConceptBonus * 0.45;
        let baseComfort = 0.017 + multiConceptBonus * 0.45;
        let baseAff = 0.011;

        if (primaryIntent === "compliment_affection") {
          baseFam = 0.024;
          baseTrust = 0.018;
          baseComfort = 0.019;
          baseAff = 0.022;
          positiveDelta = 1;
        } else if (primaryIntent === "joke_teasing" || primaryIntent === "playful_suggestive_banter") {
          baseFam = 0.019;
          baseTrust = 0.015;
          baseComfort = 0.017;
          baseAff = 0.013;
          positiveDelta = 1;
        } else if (primaryIntent === "romantic_roleplay") {
          baseFam = 0.014;
          baseTrust = 0.011;
          baseComfort = 0.012;
          baseAff = 0.012;
        } else if (primaryIntent === "topic_change" || input.primaryMove === "correction" || input.primaryMove === "recall_question") {
          baseFam = 0.02 + (distinctConcepts >= 2 ? 0.008 : 0);
          baseTrust = 0.018;
          baseComfort = 0.017;
          baseAff = 0.011;
        }

        // Personality trait modulation (distinct warmth/shyness/empathy profiles without breaking bounds)
        const affRate = clampRange(
          0.74 + profile.traits.affection * 0.32 - profile.traits.shyness * 0.12 - profile.traits.sarcasm * 0.1,
          0.55,
          1.15,
        );
        const comfortRate = clampRange(
          0.85 + profile.traits.warmth * 0.18 + profile.traits.empathy * 0.08,
          0.75,
          1.15,
        );
        const trustRate = clampRange(
          0.88 + profile.traits.empathy * 0.1 + profile.traits.confidence * 0.08,
          0.85,
          1.15,
        );

        const nextMeaningful = sessionMeaningfulTurns + 1;
        const turnTaper = nextMeaningful <= 19 ? 1.0 : Math.max(0.05, 1 / (1 + (nextMeaningful - 19) * 0.22));
        const sessionGained = Math.max(0, famBase - sessionStartFamiliarity);
        const sessionCeiling = sessionCount <= 1 ? 0.5 : sessionCount === 2 ? 0.7 : 1.0;
        const effRemaining = Math.max(
          0,
          Math.min(MAX_SESSION_FAMILIARITY_GAIN - sessionGained, sessionCeiling - famBase),
        );
        const headroomScale = Math.min(1, effRemaining / 0.11);

        const rawFam = baseFam * confScale * repeatFactor;
        famDelta = Math.min(effRemaining, clampDelta(rawFam * headroomScale * turnTaper));

        const softTaper = turnTaper * Math.max(0.15, headroomScale);
        const softCapRoom = Math.max(0, MAX_SESSION_SOFT_GAIN - sessionGained);
        trustDelta = Math.min(softCapRoom, clampDelta(baseTrust * confScale * repeatFactor * trustRate * softTaper));
        comfortDelta = Math.min(softCapRoom, clampDelta(baseComfort * confScale * repeatFactor * comfortRate * softTaper));
        affDelta = Math.min(softCapRoom, clampDelta(baseAff * confScale * repeatFactor * affRate * softTaper));

        sessionMeaningfulTurns = nextMeaningful;
      }
    }

    const nextFam = clampUnit(famBase + famDelta);
    const nextTrust = clampUnit(trustBase + trustDelta);
    const nextComfort = clampUnit(comfortBase + comfortDelta);
    const nextAff = clampUnit(affBase + affDelta);

    const next: RelationshipState = {
      profileId: cleanChar ?? current.profileId,
      ...(cleanChar ? { characterId: cleanChar } : {}),
      familiarity: nextFam,
      trust: nextTrust,
      comfort: nextComfort,
      affection: nextAff,
      sharedInteractions: current.sharedInteractions + 1,
      positiveMoments: current.positiveMoments + positiveDelta,
      sharedTopics: nextTopics,
      tier: "stranger_new",
      updatedAt: stamp,
      sessionCount,
      sessionStartAt,
      sessionLastInteractionAt: stamp,
      sessionTurns: sessionTurns + 1,
      sessionMeaningfulTurns,
      sessionStartFamiliarity,
    };
    next.tier = computeRelationshipTier(next);

    if (cleanChar) {
      this.schemaVersion = 2;
      this.characterStates.set(cleanChar, next);
    } else {
      this.states.set(current.profileId, next);
    }

    if (this.stateFilePath) {
      this.dirtyPending = true;
      this.dirtyTurns += 1;
      this.dirtyFamDelta += Math.abs(next.familiarity - current.familiarity);
      const tierChanged = next.tier !== prevTier;
      const shouldFlushNow =
        isNewProfile ||
        tierChanged ||
        sessionChanged ||
        topicsChanged ||
        safety.action !== "allow" ||
        this.dirtyTurns >= DIRTY_TURNS_FLUSH_THRESHOLD ||
        this.dirtyFamDelta >= DIRTY_DELTA_FLUSH_THRESHOLD;
      if (shouldFlushNow) {
        this.flush();
      }
    }

    return { ...next, sharedTopics: [...next.sharedTopics] };
  }

  exportSnapshot(): RelationshipStoreSnapshot {
    const characters: Record<string, RelationshipState> = {};
    for (const [k, v] of this.characterStates.entries()) {
      characters[k] = { ...v, sharedTopics: [...v.sharedTopics] };
    }
    const profiles: Record<string, RelationshipState> = {};
    for (const [k, v] of this.states.entries()) {
      profiles[k] = { ...v, sharedTopics: [...v.sharedTopics] };
    }
    const legacyProfiles: Record<string, RelationshipState> = {};
    for (const [k, v] of this.legacyArchivedProfiles.entries()) {
      legacyProfiles[k] = { ...v, sharedTopics: [...v.sharedTopics] };
    }
    const useV2 = this.schemaVersion >= 2 || this.characterStates.size > 0 || this.legacyArchivedProfiles.size > 0;
    return {
      schemaVersion: useV2 ? 2 : 1,
      ...(useV2 ? { characters } : {}),
      profiles,
      ...(Object.keys(legacyProfiles).length > 0 ? { legacyProfiles } : {}),
      updatedAt: new Date().toISOString(),
    };
  }

  private coerceEntry(key: string, item: Partial<RelationshipState>, characterId?: string): RelationshipState {
    const cleanId = key.trim().toLowerCase();
    const base = createDefaultRelationshipState(cleanId, undefined, characterId);
    const fam =
      typeof item.familiarity === "number" && Number.isFinite(item.familiarity)
        ? clampUnit(item.familiarity)
        : base.familiarity;
    const trust =
      typeof item.trust === "number" && Number.isFinite(item.trust) ? clampUnit(item.trust) : base.trust;
    const comfort =
      typeof item.comfort === "number" && Number.isFinite(item.comfort) ? clampUnit(item.comfort) : base.comfort;
    const affection =
      typeof item.affection === "number" && Number.isFinite(item.affection)
        ? clampUnit(item.affection)
        : base.affection;
    const sharedInteractions =
      typeof item.sharedInteractions === "number" && Number.isFinite(item.sharedInteractions) && item.sharedInteractions >= 0
        ? Math.floor(item.sharedInteractions)
        : 0;
    const positiveMoments =
      typeof item.positiveMoments === "number" && Number.isFinite(item.positiveMoments) && item.positiveMoments >= 0
        ? Math.floor(item.positiveMoments)
        : 0;

    let sessionCount: number;
    if (
      typeof item.sessionCount === "number" &&
      Number.isFinite(item.sessionCount) &&
      item.sessionCount >= 0
    ) {
      sessionCount = Math.floor(item.sessionCount);
    } else if (fam >= 0.72) {
      sessionCount = 3;
    } else if (fam >= 0.48) {
      sessionCount = 2;
    } else {
      sessionCount = sharedInteractions > 0 ? 1 : 0;
    }

    const updatedAt =
      typeof item.updatedAt === "string" && parseIsoMs(item.updatedAt) !== null ? item.updatedAt : base.updatedAt;

    const parsed: RelationshipState = {
      profileId: cleanId,
      ...(characterId ? { characterId } : {}),
      familiarity: fam,
      trust,
      comfort,
      affection,
      sharedInteractions,
      positiveMoments,
      sharedTopics: Array.isArray(item.sharedTopics)
        ? item.sharedTopics
            .map((t) => String(t).trim().toLowerCase())
            .filter((t) => /^[a-z0-9_-]{2,24}$/.test(t))
            .slice(-MAX_SHARED_TOPICS)
        : [],
      tier: "stranger_new",
      updatedAt,
      sessionCount,
      sessionStartAt:
        typeof item.sessionStartAt === "string" && parseIsoMs(item.sessionStartAt) !== null
          ? item.sessionStartAt
          : updatedAt,
      sessionLastInteractionAt:
        typeof item.sessionLastInteractionAt === "string" && parseIsoMs(item.sessionLastInteractionAt) !== null
          ? item.sessionLastInteractionAt
          : updatedAt,
      sessionTurns:
        typeof item.sessionTurns === "number" && Number.isFinite(item.sessionTurns) && item.sessionTurns >= 0
          ? Math.floor(item.sessionTurns)
          : 0,
      sessionMeaningfulTurns:
        typeof item.sessionMeaningfulTurns === "number" &&
        Number.isFinite(item.sessionMeaningfulTurns) &&
        item.sessionMeaningfulTurns >= 0
          ? Math.floor(item.sessionMeaningfulTurns)
          : 0,
      sessionStartFamiliarity:
        typeof item.sessionStartFamiliarity === "number" && Number.isFinite(item.sessionStartFamiliarity)
          ? clampUnit(item.sessionStartFamiliarity)
          : fam,
    };
    const candidateTier = computeRelationshipTier(parsed);
    parsed.tier = VALID_TIERS.has(candidateTier) ? candidateTier : "stranger_new";
    return parsed;
  }

  importSnapshot(snapshot: unknown): boolean {
    if (!snapshot || typeof snapshot !== "object" || Array.isArray(snapshot)) {
      return false;
    }
    const raw = snapshot as Partial<RelationshipStoreSnapshot>;
    const hasCharacters = raw.characters && typeof raw.characters === "object" && !Array.isArray(raw.characters);
    const hasProfiles = raw.profiles && typeof raw.profiles === "object" && !Array.isArray(raw.profiles);
    if (!hasCharacters && !hasProfiles) {
      return false;
    }

    if (typeof raw.schemaVersion === "number" && raw.schemaVersion >= 2) {
      this.schemaVersion = 2;
    }

    if (hasCharacters) {
      for (const [key, item] of Object.entries(raw.characters!)) {
        if (!item || typeof item !== "object" || Array.isArray(item)) {
          continue;
        }
        const cleanChar = normalizeCharacterId(key);
        if (!cleanChar) {
          continue;
        }
        this.characterStates.set(cleanChar, this.coerceEntry(cleanChar, item, cleanChar));
      }
    }

    if (hasProfiles) {
      for (const [key, item] of Object.entries(raw.profiles!)) {
        if (!item || typeof item !== "object" || Array.isArray(item)) {
          continue;
        }
        const cleanId = String(key).trim().toLowerCase();
        if (!/^[a-z0-9_-]{1,48}$/.test(cleanId)) {
          continue;
        }
        const coerced = this.coerceEntry(cleanId, item);
        this.states.set(cleanId, coerced);
        if (raw.schemaVersion === 1 && coerced.sharedInteractions > 0) {
          // Archive legacy global profile bucket safely without assigning it to any character
          this.legacyArchivedProfiles.set(cleanId, coerced);
        }
      }
    }

    if (raw.legacyProfiles && typeof raw.legacyProfiles === "object" && !Array.isArray(raw.legacyProfiles)) {
      for (const [key, item] of Object.entries(raw.legacyProfiles)) {
        if (!item || typeof item !== "object" || Array.isArray(item)) {
          continue;
        }
        const cleanId = String(key).trim().toLowerCase();
        if (!/^[a-z0-9_-]{1,48}$/.test(cleanId)) {
          continue;
        }
        this.legacyArchivedProfiles.set(cleanId, this.coerceEntry(cleanId, item));
      }
    }
    return true;
  }

  resetCharacter(characterId: string): void {
    const cleanChar = normalizeCharacterId(characterId);
    if (!cleanChar) {
      throw new Error(`Invalid characterId for relationship reset: ${String(characterId)}`);
    }
    this.schemaVersion = 2;
    this.characterStates.set(cleanChar, createDefaultRelationshipState(cleanChar, undefined, cleanChar));
    this.resetInMemorySessionTrackers(`char:${cleanChar}`);
    this.dirtyPending = true;
    this.flush();
  }

  reset(targetId?: string, options: { scope?: "character" | "profile" | "all" } = {}): void {
    if (options.scope === "character" && targetId) {
      this.resetCharacter(targetId);
      return;
    }
    if (targetId && options.scope !== "all") {
      const key = targetId.trim().toLowerCase();
      if (options.scope === undefined && this.characterStates.has(key) && !this.states.has(key)) {
        this.resetCharacter(key);
        return;
      }
      this.states.set(key, createDefaultRelationshipState(key));
      this.resetInMemorySessionTrackers(key);
      if (this.characterStates.has(key) && options.scope === undefined) {
        this.characterStates.set(key, createDefaultRelationshipState(key, undefined, key));
        this.resetInMemorySessionTrackers(`char:${key}`);
      }
      this.dirtyPending = true;
      this.flush();
      return;
    }

    this.characterStates.clear();
    this.states.clear();
    this.legacyArchivedProfiles.clear();
    this.sessionSeenCounts.clear();
    this.sessionGreeted.clear();
    this.sessionSaidGoodbye.clear();
    this.dirtyPending = false;
    this.dirtyTurns = 0;
    this.dirtyFamDelta = 0;
    if (this.stateFilePath && fs.existsSync(this.stateFilePath)) {
      try {
        fs.unlinkSync(this.stateFilePath);
      } catch {
        this.dirtyPending = true;
        this.flush();
      }
    }
  }

  private resetInMemorySessionTrackers(profileKey: string): void {
    this.sessionSeenCounts.delete(profileKey);
    this.sessionGreeted.delete(profileKey);
    this.sessionSaidGoodbye.delete(profileKey);
  }

  private loadFromDisk(): boolean {
    if (!this.stateFilePath || !fs.existsSync(this.stateFilePath)) {
      return false;
    }
    try {
      const st = fs.statSync(this.stateFilePath);
      if (!st.isFile() || st.size > MAX_STATE_FILE_BYTES) {
        return false;
      }
      const raw = JSON.parse(fs.readFileSync(this.stateFilePath, "utf8")) as unknown;
      return this.importSnapshot(raw);
    } catch {
      // Corrupt or unreadable state recovers safely to clean defaults
      return false;
    }
  }

  private saveToDisk(): boolean {
    if (!this.stateFilePath) {
      return false;
    }
    this.writeSeq += 1;
    const tmp = `${this.stateFilePath}.${process.pid}.${this.writeSeq}.tmp`;
    try {
      const dir = path.dirname(this.stateFilePath);
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(tmp, `${JSON.stringify(this.exportSnapshot(), null, 2)}\n`, "utf8");
      fs.renameSync(tmp, this.stateFilePath);
      this.diskWrites += 1;
      return true;
    } catch {
      try {
        if (fs.existsSync(tmp)) {
          fs.unlinkSync(tmp);
        }
      } catch {
        // Ignore cleanup failure
      }
      return false;
    }
  }
}
