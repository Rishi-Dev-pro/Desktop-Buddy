/**
 * Privacy-safe durable companion memory store (`companion_memory.json`, P9-C / Phase 02).
 *
 * Persists ONLY bounded, structured, PII-scrubbed user facts, preferences,
 * communication style, and correction lineage partitioned strictly per validated
 * `character_id`. Never stores raw chat transcripts, open questions, turn logs,
 * character lore, or relationship metrics.
 */

import fs from "node:fs";
import path from "node:path";
import {
  normalizeCharacterId,
  type CharacterCompanionMemoryBucket,
  type CompanionMemoryItemSummary,
  type CompanionMemoryStoreSnapshot,
  type CorrectionRecord,
  type DurableCorrectionRecord,
  type DurableMemoryFact,
  type DurableMemoryPreference,
  type EntityKind,
  type EpistemicStatus,
  type FactCategory,
  type MemoryFact,
  type MemoryPreference,
  type StructuredSessionMemory,
} from "../core/types.js";
import type { DurableCommunicationStyle } from "./communicationStyleTracker.js";

export const COMPANION_MEMORY_SCHEMA_VERSION = 2;
const LEGACY_STANDALONE_KEY = "__standalone__";
const MAX_STATE_FILE_BYTES = 2 * 1024 * 1024;
const MAX_DURABLE_FACTS = 32;
const MAX_ACTIVE_FACTS = 16;
const MAX_DURABLE_PREFERENCES = 16;
const MAX_DURABLE_CORRECTIONS = 16;
const MAX_VALUE_CHARS = 160;

const PII_EMAIL_RE = /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g;
const PII_PHONE_RE = /(?<!\d)(?:\+?\d[\s\-().]?){8,14}\d(?!\d)/g;
const SECRET_TOKEN_RE = /\b(?:gsk_[A-Za-z0-9]{10,}|sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{12,}|AIza[0-9A-Za-z_-]{16,})\b/g;

const VALID_FACT_CATEGORIES = new Set<FactCategory>([
  "project",
  "activity",
  "learning",
  "preference",
  "problem_issue",
  "person_pet",
  "goal",
  "event",
]);

const VALID_ENTITY_KINDS = new Set<EntityKind>([
  "project",
  "technology",
  "issue",
  "person",
  "pet",
  "item",
  "topic",
  "event",
  "activity",
]);

const VALID_EPISTEMIC_STATUSES = new Set<EpistemicStatus>([
  "confirmed_fact",
  "tentative",
  "assumption",
  "superseded",
]);

const FORBIDDEN_TOP_LEVEL_KEYS = new Set([
  "turns",
  "recentTurns",
  "recentOutputs",
  "messages",
  "rawMessage",
  "openQuestions",
  "profiles",
  "characterIdentity",
]);

const WEEKDAYS: Record<string, number> = {
  sunday: 0,
  monday: 1,
  tuesday: 2,
  wednesday: 3,
  thursday: 4,
  friday: 5,
  saturday: 6,
};

function clampConfidence(value: number | undefined, status: EpistemicStatus): number {
  if (typeof value === "number" && Number.isFinite(value)) {
    return Number(Math.max(0, Math.min(1, value)).toFixed(3));
  }
  if (status === "confirmed_fact") return 0.88;
  if (status === "tentative") return 0.55;
  if (status === "superseded") return 0.2;
  return 0.45;
}

function parseIsoMs(value?: string): number | null {
  if (!value || typeof value !== "string") {
    return null;
  }
  const ms = Date.parse(value);
  return Number.isFinite(ms) ? ms : null;
}

export function scrubMemoryText(raw: string, maxLen = MAX_VALUE_CHARS): string {
  const cleaned = String(raw ?? "")
    .replace(/[\x00-\x1f\x7f]/g, " ")
    .replace(PII_EMAIL_RE, "[email]")
    .replace(PII_PHONE_RE, "[phone]")
    .replace(SECRET_TOKEN_RE, "[redacted]")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, maxLen)
    .trim();
  if (!cleaned || /^(?:\[email\]|\[phone\]|\[redacted\]|\s)+$/i.test(cleaned)) {
    return "";
  }
  return cleaned;
}

export function computeTemporaryEventExpiryIso(
  relativeTime: string | undefined,
  valueText: string,
  nowIso: string,
): string {
  const nowMs = parseIsoMs(nowIso) ?? Date.now();
  const hint = `${relativeTime ?? ""} ${valueText}`.toLowerCase();

  if (/\b(?:today|tonight|this evening)\b/.test(hint)) {
    return new Date(nowMs + 36 * 60 * 60 * 1000).toISOString();
  }
  if (/\btomorrow\b/.test(hint)) {
    return new Date(nowMs + 48 * 60 * 60 * 1000).toISOString();
  }
  if (/\bthis weekend\b/.test(hint)) {
    const day = new Date(nowMs).getUTCDay();
    const untilSunday = (7 - day) % 7;
    return new Date(nowMs + (untilSunday + 1) * 24 * 60 * 60 * 1000).toISOString();
  }
  if (/\bnext week\b/.test(hint)) {
    return new Date(nowMs + 10 * 24 * 60 * 60 * 1000).toISOString();
  }
  for (const [dayName, targetDay] of Object.entries(WEEKDAYS)) {
    if (new RegExp(`\\b${dayName}\\b`, "i").test(hint)) {
      const currentDay = new Date(nowMs).getUTCDay();
      let deltaDays = (targetDay - currentDay + 7) % 7;
      if (deltaDays === 0) deltaDays = 1;
      return new Date(nowMs + (deltaDays + 1) * 24 * 60 * 60 * 1000).toISOString();
    }
  }
  return new Date(nowMs + 7 * 24 * 60 * 60 * 1000).toISOString();
}

export interface CompanionMemoryManagerOptions {
  stateFilePath?: string | null;
  defaultCharacterId?: string | null;
}

interface InternalMemoryBucket {
  updatedAt: string;
  facts: DurableMemoryFact[];
  preferences: DurableMemoryPreference[];
  correctionHistory: DurableCorrectionRecord[];
  communicationStyle?: DurableCommunicationStyle;
}

function createEmptyBucket(nowIso?: string): InternalMemoryBucket {
  return {
    updatedAt: nowIso ?? new Date().toISOString(),
    facts: [],
    preferences: [],
    correctionHistory: [],
    communicationStyle: undefined,
  };
}

function cloneBucket(bucket: InternalMemoryBucket): CharacterCompanionMemoryBucket {
  return {
    updatedAt: bucket.updatedAt,
    facts: bucket.facts.map((f) => ({ ...f })),
    preferences: bucket.preferences.map((p) => ({ ...p })),
    correctionHistory: bucket.correctionHistory.map((c) => ({ ...c })),
    ...(bucket.communicationStyle
      ? {
          communicationStyle: {
            ...bucket.communicationStyle,
            preferredTopicTags: [...(bucket.communicationStyle.preferredTopicTags ?? [])],
            explicitInstructions: {
              ...bucket.communicationStyle.explicitInstructions,
              avoidHumourStyles: [...(bucket.communicationStyle.explicitInstructions.avoidHumourStyles ?? [])],
            },
          },
        }
      : {}),
  };
}

export class CompanionMemoryManager {
  readonly stateFilePath: string | null;
  private buckets = new Map<string, InternalMemoryBucket>();
  private legacyGlobalMemory: (CharacterCompanionMemoryBucket & { archivedAt?: string }) | undefined = undefined;
  private activeCharacterId: string | null = null;
  private schemaVersion = 1;
  private updatedAt: string = new Date().toISOString();
  private lastLoadCorrupt = false;
  private writeSeq = 0;
  diskWrites = 0;

  constructor(options: CompanionMemoryManagerOptions = {}) {
    this.stateFilePath = options.stateFilePath ?? null;
    this.activeCharacterId = normalizeCharacterId(options.defaultCharacterId);
    if (this.activeCharacterId) {
      this.schemaVersion = COMPANION_MEMORY_SCHEMA_VERSION;
    }
    if (this.stateFilePath) {
      this.loadFromDisk();
    }
  }

  setActiveCharacter(characterId?: string | null): string | null {
    if (characterId === undefined || characterId === null || characterId === "") {
      this.activeCharacterId = null;
      return null;
    }
    const clean = normalizeCharacterId(characterId);
    if (!clean) {
      throw new Error(`Invalid characterId for companion memory: ${String(characterId)}`);
    }
    this.activeCharacterId = clean;
    this.schemaVersion = COMPANION_MEMORY_SCHEMA_VERSION;
    return clean;
  }

  private resolveBucketKey(characterId?: string | null): string {
    if (characterId !== undefined && characterId !== null && characterId !== "") {
      const clean = normalizeCharacterId(characterId);
      if (!clean) {
        throw new Error(`Invalid characterId: ${String(characterId)}`);
      }
      return clean;
    }
    return this.activeCharacterId ?? LEGACY_STANDALONE_KEY;
  }

  private getOrCreateBucket(key: string): InternalMemoryBucket {
    let bucket = this.buckets.get(key);
    if (!bucket) {
      bucket = createEmptyBucket(this.updatedAt);
      this.buckets.set(key, bucket);
    }
    return bucket;
  }

  hasCorruptLoad(): boolean {
    return this.lastLoadCorrupt;
  }

  listCharacterIds(): string[] {
    return [...this.buckets.keys()].filter((k) => k !== LEGACY_STANDALONE_KEY);
  }

  listFacts(options: { includeSuperseded?: boolean; nowIso?: string; characterId?: string | null } = {}): DurableMemoryFact[] {
    const key = this.resolveBucketKey(options.characterId);
    const bucket = this.buckets.get(key);
    if (!bucket) return [];
    this.pruneBucketExpired(bucket, options.nowIso);
    return bucket.facts
      .filter((f) => options.includeSuperseded || f.active)
      .map((f) => ({ ...f }));
  }

  listPreferences(characterId?: string | null): DurableMemoryPreference[] {
    const key = this.resolveBucketKey(characterId);
    const bucket = this.buckets.get(key);
    if (!bucket) return [];
    return bucket.preferences.filter((p) => p.active).map((p) => ({ ...p }));
  }

  listItems(options: { includeSuperseded?: boolean; nowIso?: string; characterId?: string | null } = {}): CompanionMemoryItemSummary[] {
    const key = this.resolveBucketKey(options.characterId);
    const bucket = this.buckets.get(key);
    if (!bucket) return [];
    this.pruneBucketExpired(bucket, options.nowIso);
    const items: CompanionMemoryItemSummary[] = [];
    for (const f of bucket.facts) {
      if (!options.includeSuperseded && !f.active) continue;
      items.push({
        id: f.id,
        itemType: "fact",
        category: f.category,
        subject: f.subject,
        value: f.value,
        epistemicStatus: f.epistemicStatus,
        confidence: f.confidence,
        provenance: f.provenance,
        updatedAt: f.updatedAt,
        expiresAt: f.expiresAt,
        isTemporary: f.isTemporary,
        active: f.active,
      });
    }
    for (const p of bucket.preferences) {
      if (!p.active) continue;
      items.push({
        id: p.id,
        itemType: "preference",
        category: "preference",
        subject: p.polarity === "prefer" ? "Likes" : "Dislikes",
        value: p.value,
        epistemicStatus: p.epistemicStatus,
        confidence: p.confidence,
        provenance: p.provenance,
        updatedAt: p.updatedAt,
        active: p.active,
      });
    }
    return items;
  }

  setCommunicationStyle(style: DurableCommunicationStyle | undefined, persist = false, characterId?: string | null): void {
    const key = this.resolveBucketKey(characterId);
    if (key !== LEGACY_STANDALONE_KEY) {
      this.schemaVersion = COMPANION_MEMORY_SCHEMA_VERSION;
    }
    if (!style && !this.buckets.has(key)) {
      return;
    }
    const bucket = this.getOrCreateBucket(key);
    bucket.communicationStyle = style
      ? {
          ...style,
          preferredTopicTags: [...(style.preferredTopicTags ?? [])],
          explicitInstructions: {
            ...style.explicitInstructions,
            avoidHumourStyles: [...(style.explicitInstructions.avoidHumourStyles ?? [])],
          },
        }
      : undefined;
    bucket.updatedAt = style?.updatedAt ?? new Date().toISOString();
    this.updatedAt = bucket.updatedAt;
    if (persist && this.stateFilePath) {
      this.saveToDisk();
    }
  }

  getCommunicationStyle(characterId?: string | null): DurableCommunicationStyle | undefined {
    const key = this.resolveBucketKey(characterId);
    const bucket = this.buckets.get(key);
    const style = bucket?.communicationStyle;
    return style
      ? {
          ...style,
          preferredTopicTags: [...(style.preferredTopicTags ?? [])],
          explicitInstructions: {
            ...style.explicitInstructions,
            avoidHumourStyles: [...(style.explicitInstructions.avoidHumourStyles ?? [])],
          },
        }
      : undefined;
  }

  exportSnapshot(nowIso?: string, characterId?: string | null): CompanionMemoryStoreSnapshot {
    const key = this.resolveBucketKey(characterId);
    const activeBucket = this.buckets.get(key);
    if (activeBucket) {
      this.pruneBucketExpired(activeBucket, nowIso);
    }

    const namedChars = this.listCharacterIds();
    if (this.schemaVersion >= 2 || namedChars.length > 0 || this.legacyGlobalMemory !== undefined) {
      const characters: Record<string, CharacterCompanionMemoryBucket> = {};
      for (const cid of namedChars) {
        const b = this.buckets.get(cid);
        if (!b) continue;
        this.pruneBucketExpired(b, nowIso);
        characters[cid] = cloneBucket(b);
      }
      const view = activeBucket ? cloneBucket(activeBucket) : createEmptyBucket(this.updatedAt);
      return {
        schemaVersion: COMPANION_MEMORY_SCHEMA_VERSION,
        updatedAt: this.updatedAt,
        characters,
        ...(this.legacyGlobalMemory ? { legacyGlobalMemory: this.legacyGlobalMemory } : {}),
        facts: view.facts,
        preferences: view.preferences,
        correctionHistory: view.correctionHistory,
        ...(view.communicationStyle ? { communicationStyle: view.communicationStyle } : {}),
      };
    }

    const standalone = activeBucket ? cloneBucket(activeBucket) : createEmptyBucket(this.updatedAt);
    return {
      schemaVersion: 1,
      updatedAt: this.updatedAt,
      facts: standalone.facts,
      preferences: standalone.preferences,
      correctionHistory: standalone.correctionHistory,
      ...(standalone.communicationStyle ? { communicationStyle: standalone.communicationStyle } : {}),
    };
  }

  private exportDiskPayload(nowIso?: string): Record<string, unknown> {
    const namedChars = this.listCharacterIds();
    if (this.schemaVersion >= 2 || namedChars.length > 0 || this.legacyGlobalMemory !== undefined) {
      const characters: Record<string, CharacterCompanionMemoryBucket> = {};
      for (const cid of namedChars) {
        const b = this.buckets.get(cid);
        if (!b) continue;
        this.pruneBucketExpired(b, nowIso);
        characters[cid] = cloneBucket(b);
      }
      return {
        schemaVersion: COMPANION_MEMORY_SCHEMA_VERSION,
        updatedAt: this.updatedAt,
        characters,
        ...(this.legacyGlobalMemory ? { legacyGlobalMemory: this.legacyGlobalMemory } : {}),
      };
    }
    const standalone = this.buckets.get(LEGACY_STANDALONE_KEY) ?? createEmptyBucket(this.updatedAt);
    this.pruneBucketExpired(standalone, nowIso);
    return {
      schemaVersion: 1,
      updatedAt: this.updatedAt,
      facts: standalone.facts.map((f) => ({ ...f })),
      preferences: standalone.preferences.map((p) => ({ ...p })),
      correctionHistory: standalone.correctionHistory.map((c) => ({ ...c })),
      ...(standalone.communicationStyle ? { communicationStyle: cloneBucket(standalone).communicationStyle } : {}),
    };
  }

  private pruneBucketExpired(bucket: InternalMemoryBucket, nowIso?: string): number {
    const nowMs = parseIsoMs(nowIso) ?? Date.now();
    const before = bucket.facts.length;
    bucket.facts = bucket.facts.filter((f) => {
      if (!f.expiresAt) return true;
      const expMs = parseIsoMs(f.expiresAt);
      return expMs !== null && expMs > nowMs;
    });
    const removed = before - bucket.facts.length;
    if (removed > 0) {
      bucket.updatedAt = new Date(nowMs).toISOString();
      this.updatedAt = bucket.updatedAt;
    }
    return removed;
  }

  pruneExpired(nowIso?: string, characterId?: string | null): number {
    const key = this.resolveBucketKey(characterId);
    const bucket = this.buckets.get(key);
    if (!bucket) return 0;
    return this.pruneBucketExpired(bucket, nowIso);
  }

  syncFromStructuredMemory(
    structured: StructuredSessionMemory,
    timestampUtc: string,
    characterId?: string | null,
  ): { changed: boolean; expiredRemoved: number } {
    const key = this.resolveBucketKey(characterId);
    if (key !== LEGACY_STANDALONE_KEY) {
      this.schemaVersion = COMPANION_MEMORY_SCHEMA_VERSION;
    }
    const bucket = this.getOrCreateBucket(key);
    const expiredRemoved = this.pruneBucketExpired(bucket, timestampUtc);
    let changed = expiredRemoved > 0;

    // 1. Reconcile facts strictly inside this character's bucket
    for (const sf of structured.facts) {
      const cleanVal = scrubMemoryText(sf.value);
      const cleanSubject = scrubMemoryText(sf.subject, 64);
      const cleanCanonical = scrubMemoryText(sf.canonicalValue, 120).toLowerCase();
      if (!cleanVal || !cleanSubject || !cleanCanonical) continue;

      const isTemp = sf.category === "event" || sf.entityKind === "event" || Boolean(sf.isTemporary);
      const expiresAt = isTemp
        ? sf.expiresAt && parseIsoMs(sf.expiresAt) !== null
          ? sf.expiresAt
          : computeTemporaryEventExpiryIso(sf.relativeTime, cleanVal, timestampUtc)
        : undefined;
      if (expiresAt) {
        const expMs = parseIsoMs(expiresAt);
        const nowMs = parseIsoMs(timestampUtc) ?? Date.now();
        if (expMs !== null && expMs <= nowMs) {
          continue;
        }
      }

      const confidence = clampConfidence(sf.confidence, sf.epistemicStatus);
      const provenance = scrubMemoryText(sf.provenance ?? sf.epistemicStatus, 48) || sf.epistemicStatus;

      let target = bucket.facts.find((f) => f.id === sf.id);
      if (!target) {
        target = bucket.facts.find(
          (f) => f.key === sf.key && f.canonicalValue === cleanCanonical && f.active === sf.active,
        );
      }

      if (target) {
        const dirty =
          target.value !== cleanVal ||
          target.epistemicStatus !== sf.epistemicStatus ||
          target.active !== sf.active ||
          target.supersededById !== sf.supersededById ||
          target.updatedAt !== sf.updatedAt ||
          target.confidence !== confidence ||
          target.expiresAt !== expiresAt;
        if (dirty) {
          target.value = cleanVal;
          target.subject = cleanSubject;
          target.canonicalValue = cleanCanonical;
          target.epistemicStatus = sf.epistemicStatus === "missing" ? "assumption" : sf.epistemicStatus;
          target.active = Boolean(sf.active);
          target.supersededById = sf.supersededById;
          target.confidence = confidence;
          target.provenance = provenance;
          target.updatedAt = parseIsoMs(sf.updatedAt) !== null ? sf.updatedAt : timestampUtc;
          target.lastReferencedAt = timestampUtc;
          if (sf.relativeTime) target.relativeTime = scrubMemoryText(sf.relativeTime, 48);
          if (isTemp) {
            target.isTemporary = true;
            target.expiresAt = expiresAt;
          }
          changed = true;
        }
      } else {
        const createdIso = parseIsoMs(sf.createdAt) !== null ? sf.createdAt! : parseIsoMs(sf.updatedAt) !== null ? sf.updatedAt : timestampUtc;
        bucket.facts.push({
          id: sf.id,
          category: VALID_FACT_CATEGORIES.has(sf.category) ? sf.category : "project",
          key: scrubMemoryText(sf.key, 64) || `fact:${cleanCanonical.slice(0, 32)}`,
          subject: cleanSubject,
          value: cleanVal,
          canonicalValue: cleanCanonical,
          entityKind: VALID_ENTITY_KINDS.has(sf.entityKind) ? sf.entityKind : "topic",
          epistemicStatus: sf.epistemicStatus === "missing" ? "assumption" : sf.epistemicStatus,
          confidence,
          provenance,
          createdAt: createdIso,
          updatedAt: parseIsoMs(sf.updatedAt) !== null ? sf.updatedAt : timestampUtc,
          lastReferencedAt: timestampUtc,
          active: Boolean(sf.active),
          ...(sf.supersededById ? { supersededById: sf.supersededById } : {}),
          ...(sf.relativeTime ? { relativeTime: scrubMemoryText(sf.relativeTime, 48) } : {}),
          ...(isTemp ? { isTemporary: true, expiresAt } : {}),
        });
        changed = true;
      }
    }

    // 2. Reconcile preferences
    for (const sp of structured.preferences) {
      const cleanVal = scrubMemoryText(sp.value, 96);
      if (!cleanVal) continue;
      const confidence = clampConfidence(sp.confidence, sp.epistemicStatus);
      const provenance = scrubMemoryText(sp.provenance ?? "user_preference", 48) || "user_preference";
      const existing =
        bucket.preferences.find((p) => p.id === sp.id) ??
        bucket.preferences.find((p) => p.key === sp.key && p.polarity === sp.polarity);
      if (existing) {
        if (
          existing.active !== sp.active ||
          existing.epistemicStatus !== sp.epistemicStatus ||
          existing.value !== cleanVal
        ) {
          existing.value = cleanVal;
          existing.active = Boolean(sp.active);
          existing.epistemicStatus = sp.epistemicStatus === "missing" ? "assumption" : sp.epistemicStatus;
          existing.confidence = confidence;
          existing.provenance = provenance;
          existing.updatedAt = timestampUtc;
          changed = true;
        }
      } else {
        bucket.preferences.push({
          id: sp.id,
          key: scrubMemoryText(sp.key, 64) || `pref:${cleanVal.toLowerCase().slice(0, 32)}`,
          value: cleanVal,
          polarity: sp.polarity === "avoid" ? "avoid" : "prefer",
          epistemicStatus: sp.epistemicStatus === "missing" ? "assumption" : sp.epistemicStatus,
          confidence,
          provenance,
          createdAt: sp.createdAt && parseIsoMs(sp.createdAt) !== null ? sp.createdAt : timestampUtc,
          updatedAt: timestampUtc,
          active: Boolean(sp.active),
        });
        changed = true;
      }
    }

    // 3. Reconcile correction lineage
    for (const sc of structured.correctionHistory) {
      const prevVal = scrubMemoryText(sc.previousValue, 96);
      const nextVal = scrubMemoryText(sc.newValue, 96);
      if (!prevVal || !nextVal) continue;
      const exists = bucket.correctionHistory.some(
        (c) => c.id === sc.id || (c.previousFactId === sc.previousFactId && c.newValue === nextVal),
      );
      if (!exists) {
        bucket.correctionHistory.push({
          id: sc.id,
          key: scrubMemoryText(sc.key, 64) || "fact",
          previousFactId: sc.previousFactId,
          previousValue: prevVal,
          ...(sc.newFactId ? { newFactId: sc.newFactId } : {}),
          newValue: nextVal,
          timestampUtc: parseIsoMs(sc.timestampUtc) !== null ? sc.timestampUtc : timestampUtc,
        });
        changed = true;
      }
    }

    this.trimBucketBounds(bucket);
    if (changed) {
      bucket.updatedAt = timestampUtc;
      this.updatedAt = timestampUtc;
      this.saveToDisk();
    }
    return { changed, expiredRemoved };
  }

  deleteItem(itemId: string, characterId?: string | null): { deleted: boolean; deletedValue?: string; deletedCanonical?: string } {
    const cleanId = String(itemId ?? "").trim();
    if (!cleanId) return { deleted: false };
    const key = this.resolveBucketKey(characterId);
    const bucket = this.buckets.get(key);
    if (!bucket) return { deleted: false };

    const factIdx = bucket.facts.findIndex((f) => f.id === cleanId);
    if (factIdx >= 0) {
      const [removed] = bucket.facts.splice(factIdx, 1);
      bucket.updatedAt = new Date().toISOString();
      this.updatedAt = bucket.updatedAt;
      this.saveToDisk();
      return {
        deleted: true,
        deletedValue: removed?.value,
        deletedCanonical: removed?.canonicalValue,
      };
    }

    const prefIdx = bucket.preferences.findIndex((p) => p.id === cleanId);
    if (prefIdx >= 0) {
      const [removed] = bucket.preferences.splice(prefIdx, 1);
      bucket.updatedAt = new Date().toISOString();
      this.updatedAt = bucket.updatedAt;
      this.saveToDisk();
      return {
        deleted: true,
        deletedValue: removed?.value,
        deletedCanonical: removed?.value.toLowerCase(),
      };
    }
    return { deleted: false };
  }

  clearCharacter(characterId: string): void {
    const clean = normalizeCharacterId(characterId);
    if (!clean) {
      throw new Error(`Invalid characterId for memory clear: ${String(characterId)}`);
    }
    this.buckets.delete(clean);
    this.updatedAt = new Date().toISOString();
    this.lastLoadCorrupt = false;
    if (this.buckets.size === 0 && !this.legacyGlobalMemory) {
      if (this.stateFilePath && fs.existsSync(this.stateFilePath)) {
        try {
          fs.unlinkSync(this.stateFilePath);
        } catch {
          this.saveToDisk();
        }
      }
      return;
    }
    this.saveToDisk();
  }

  clearAll(): void {
    this.buckets.clear();
    this.legacyGlobalMemory = undefined;
    this.updatedAt = new Date().toISOString();
    this.lastLoadCorrupt = false;
    if (this.stateFilePath && fs.existsSync(this.stateFilePath)) {
      try {
        fs.unlinkSync(this.stateFilePath);
      } catch {
        this.saveToDisk();
      }
    }
  }

  reloadFromDisk(nowIso?: string): boolean {
    this.buckets.clear();
    this.legacyGlobalMemory = undefined;
    this.lastLoadCorrupt = false;
    return this.loadFromDisk(nowIso);
  }

  private coerceBucket(raw: Record<string, unknown>, nowIso?: string): InternalMemoryBucket | null {
    for (const key of Object.keys(raw)) {
      if (FORBIDDEN_TOP_LEVEL_KEYS.has(key)) {
        return null;
      }
    }
    if (!Array.isArray(raw.facts) || !Array.isArray(raw.preferences)) {
      return null;
    }

    const loadedFacts: DurableMemoryFact[] = [];
    for (const item of raw.facts) {
      if (!item || typeof item !== "object" || Array.isArray(item)) return null;
      const obj = item as Record<string, unknown>;
      if ("turns" in obj || "rawMessage" in obj || "messages" in obj) return null;
      const id = String(obj.id ?? "").trim();
      const cat = String(obj.category ?? "") as FactCategory;
      const kind = String(obj.entityKind ?? "") as EntityKind;
      const status = String(obj.epistemicStatus ?? "") as EpistemicStatus;
      const cleanVal = scrubMemoryText(String(obj.value ?? ""));
      const cleanSubj = scrubMemoryText(String(obj.subject ?? ""), 64);
      const cleanCan = scrubMemoryText(String(obj.canonicalValue ?? ""), 120).toLowerCase();
      const key = scrubMemoryText(String(obj.key ?? ""), 64);
      if (
        !id ||
        !key ||
        !cleanVal ||
        !cleanSubj ||
        !cleanCan ||
        !VALID_FACT_CATEGORIES.has(cat) ||
        !VALID_ENTITY_KINDS.has(kind) ||
        !VALID_EPISTEMIC_STATUSES.has(status) ||
        parseIsoMs(typeof obj.createdAt === "string" ? obj.createdAt : undefined) === null ||
        parseIsoMs(typeof obj.updatedAt === "string" ? obj.updatedAt : undefined) === null
      ) {
        return null;
      }
      const expiresAt = typeof obj.expiresAt === "string" ? obj.expiresAt : undefined;
      if (expiresAt !== undefined && parseIsoMs(expiresAt) === null) {
        return null;
      }
      loadedFacts.push({
        id,
        category: cat,
        key,
        subject: cleanSubj,
        value: cleanVal,
        canonicalValue: cleanCan,
        entityKind: kind,
        epistemicStatus: status,
        confidence: clampConfidence(typeof obj.confidence === "number" ? obj.confidence : undefined, status),
        provenance: scrubMemoryText(String(obj.provenance ?? status), 48) || status,
        createdAt: String(obj.createdAt),
        updatedAt: String(obj.updatedAt),
        lastReferencedAt:
          typeof obj.lastReferencedAt === "string" && parseIsoMs(obj.lastReferencedAt) !== null
            ? obj.lastReferencedAt
            : String(obj.updatedAt),
        active: Boolean(obj.active),
        ...(typeof obj.supersededById === "string" && obj.supersededById ? { supersededById: obj.supersededById } : {}),
        ...(typeof obj.relativeTime === "string" && obj.relativeTime
          ? { relativeTime: scrubMemoryText(obj.relativeTime, 48) }
          : {}),
        ...(obj.isTemporary !== undefined ? { isTemporary: Boolean(obj.isTemporary) } : {}),
        ...(expiresAt ? { expiresAt } : {}),
      });
    }

    const loadedPrefs: DurableMemoryPreference[] = [];
    for (const item of raw.preferences) {
      if (!item || typeof item !== "object" || Array.isArray(item)) return null;
      const obj = item as Record<string, unknown>;
      const id = String(obj.id ?? "").trim();
      const key = scrubMemoryText(String(obj.key ?? ""), 64);
      const val = scrubMemoryText(String(obj.value ?? ""), 96);
      const polarity = obj.polarity === "prefer" || obj.polarity === "avoid" ? obj.polarity : null;
      const status = String(obj.epistemicStatus ?? "confirmed_fact") as EpistemicStatus;
      if (!id || !key || !val || !polarity || !VALID_EPISTEMIC_STATUSES.has(status)) {
        return null;
      }
      const createdAt =
        typeof obj.createdAt === "string" && parseIsoMs(obj.createdAt) !== null
          ? obj.createdAt
          : new Date().toISOString();
      const updatedAt =
        typeof obj.updatedAt === "string" && parseIsoMs(obj.updatedAt) !== null ? obj.updatedAt : createdAt;
      loadedPrefs.push({
        id,
        key,
        value: val,
        polarity,
        epistemicStatus: status,
        confidence: clampConfidence(typeof obj.confidence === "number" ? obj.confidence : undefined, status),
        provenance: scrubMemoryText(String(obj.provenance ?? "user_preference"), 48) || "user_preference",
        createdAt,
        updatedAt,
        active: Boolean(obj.active),
      });
    }

    const loadedCorr: DurableCorrectionRecord[] = [];
    if (Array.isArray(raw.correctionHistory)) {
      for (const item of raw.correctionHistory) {
        if (!item || typeof item !== "object" || Array.isArray(item)) return null;
        const obj = item as Record<string, unknown>;
        const id = String(obj.id ?? "").trim();
        const key = scrubMemoryText(String(obj.key ?? ""), 64);
        const prevId = String(obj.previousFactId ?? "").trim();
        const prevVal = scrubMemoryText(String(obj.previousValue ?? ""), 96);
        const newVal = scrubMemoryText(String(obj.newValue ?? ""), 96);
        const ts = typeof obj.timestampUtc === "string" ? obj.timestampUtc : "";
        if (!id || !key || !prevId || !prevVal || !newVal || parseIsoMs(ts) === null) {
          return null;
        }
        loadedCorr.push({
          id,
          key,
          previousFactId: prevId,
          previousValue: prevVal,
          ...(typeof obj.newFactId === "string" && obj.newFactId ? { newFactId: obj.newFactId } : {}),
          newValue: newVal,
          timestampUtc: ts,
        });
      }
    }

    let style: DurableCommunicationStyle | undefined = undefined;
    if (raw.communicationStyle && typeof raw.communicationStyle === "object" && !Array.isArray(raw.communicationStyle)) {
      const cs = raw.communicationStyle as Record<string, unknown>;
      const rawInstr =
        cs.explicitInstructions && typeof cs.explicitInstructions === "object" && !Array.isArray(cs.explicitInstructions)
          ? (cs.explicitInstructions as Record<string, unknown>)
          : {};
      style = {
        lengthScore:
          typeof cs.lengthScore === "number" && Number.isFinite(cs.lengthScore)
            ? Math.max(0, Math.min(1, cs.lengthScore))
            : 0.5,
        formalityScore:
          typeof cs.formalityScore === "number" && Number.isFinite(cs.formalityScore)
            ? Math.max(0, Math.min(1, cs.formalityScore))
            : 0.45,
        humourAppetite:
          typeof cs.humourAppetite === "number" && Number.isFinite(cs.humourAppetite)
            ? Math.max(0, Math.min(1, cs.humourAppetite))
            : 0.55,
        technicalDepth:
          typeof cs.technicalDepth === "number" && Number.isFinite(cs.technicalDepth)
            ? Math.max(0, Math.min(1, cs.technicalDepth))
            : 0.4,
        clarificationCount:
          typeof cs.clarificationCount === "number" && Number.isFinite(cs.clarificationCount)
            ? Math.max(0, Math.floor(cs.clarificationCount))
            : 0,
        observationCount:
          typeof cs.observationCount === "number" && Number.isFinite(cs.observationCount)
            ? Math.max(0, Math.floor(cs.observationCount))
            : 0,
        preferredTopicTags: Array.isArray(cs.preferredTopicTags)
          ? cs.preferredTopicTags.filter((v): v is string => typeof v === "string" && v.length <= 32).slice(0, 8)
          : [],
        explicitInstructions: {
          preferredLength:
            rawInstr.preferredLength === "short" || rawInstr.preferredLength === "detailed"
              ? rawInstr.preferredLength
              : null,
          formality: rawInstr.formality === "casual" || rawInstr.formality === "formal" ? rawInstr.formality : null,
          seriousMode: typeof rawInstr.seriousMode === "boolean" ? rawInstr.seriousMode : null,
          avoidHumourStyles: Array.isArray(rawInstr.avoidHumourStyles)
            ? rawInstr.avoidHumourStyles.filter((v): v is string => typeof v === "string" && v.length <= 32).slice(0, 6)
            : [],
          encouragementPreference:
            rawInstr.encouragementPreference === "quiet" ||
            rawInstr.encouragementPreference === "steady" ||
            rawInstr.encouragementPreference === "warm_enthusiastic"
              ? rawInstr.encouragementPreference
              : null,
          prefersExamples: typeof rawInstr.prefersExamples === "boolean" ? rawInstr.prefersExamples : null,
          prefersFewerQuestions:
            typeof rawInstr.prefersFewerQuestions === "boolean" ? rawInstr.prefersFewerQuestions : null,
          dislikeExcessiveEmojis:
            typeof rawInstr.dislikeExcessiveEmojis === "boolean" ? rawInstr.dislikeExcessiveEmojis : null,
          dislikeGenericMotivation:
            typeof rawInstr.dislikeGenericMotivation === "boolean" ? rawInstr.dislikeGenericMotivation : null,
        },
        updatedAt:
          typeof cs.updatedAt === "string" && parseIsoMs(cs.updatedAt) !== null ? cs.updatedAt : new Date().toISOString(),
      };
    }

    const bucket: InternalMemoryBucket = {
      updatedAt:
        typeof raw.updatedAt === "string" && parseIsoMs(raw.updatedAt) !== null
          ? raw.updatedAt
          : new Date().toISOString(),
      facts: loadedFacts,
      preferences: loadedPrefs,
      correctionHistory: loadedCorr,
      communicationStyle: style,
    };
    this.pruneBucketExpired(bucket, nowIso);
    this.trimBucketBounds(bucket);
    return bucket;
  }

  importSnapshot(snapshot: unknown, nowIso?: string): boolean {
    if (!snapshot || typeof snapshot !== "object" || Array.isArray(snapshot)) {
      return false;
    }
    const raw = snapshot as Record<string, unknown>;
    for (const key of Object.keys(raw)) {
      if (FORBIDDEN_TOP_LEVEL_KEYS.has(key)) {
        return false;
      }
    }

    if (raw.schemaVersion === 1) {
      const bucket = this.coerceBucket(raw, nowIso);
      if (!bucket) return false;
      this.buckets.clear();
      this.buckets.set(LEGACY_STANDALONE_KEY, bucket);
      if (bucket.facts.length > 0 || bucket.preferences.length > 0 || bucket.communicationStyle) {
        this.legacyGlobalMemory = {
          ...cloneBucket(bucket),
          archivedAt: bucket.updatedAt,
        };
      }
      this.updatedAt = bucket.updatedAt;
      this.lastLoadCorrupt = false;
      return true;
    }

    if (raw.schemaVersion !== 2) {
      return false;
    }
    if (!raw.characters || typeof raw.characters !== "object" || Array.isArray(raw.characters)) {
      return false;
    }

    const nextBuckets = new Map<string, InternalMemoryBucket>();
    for (const [charKey, rawBucket] of Object.entries(raw.characters as Record<string, unknown>)) {
      const cleanChar = normalizeCharacterId(charKey);
      if (!cleanChar || !rawBucket || typeof rawBucket !== "object" || Array.isArray(rawBucket)) {
        return false;
      }
      const parsedBucket = this.coerceBucket(rawBucket as Record<string, unknown>, nowIso);
      if (!parsedBucket) return false;
      nextBuckets.set(cleanChar, parsedBucket);
    }

    let nextLegacy: (CharacterCompanionMemoryBucket & { archivedAt?: string }) | undefined = undefined;
    if (raw.legacyGlobalMemory && typeof raw.legacyGlobalMemory === "object" && !Array.isArray(raw.legacyGlobalMemory)) {
      const parsedLegacy = this.coerceBucket(raw.legacyGlobalMemory as Record<string, unknown>, nowIso);
      if (!parsedLegacy) return false;
      const arch = (raw.legacyGlobalMemory as Record<string, unknown>).archivedAt;
      nextLegacy = {
        ...cloneBucket(parsedLegacy),
        ...(typeof arch === "string" && parseIsoMs(arch) !== null ? { archivedAt: arch } : {}),
      };
    }

    this.schemaVersion = 2;
    this.buckets = nextBuckets;
    this.legacyGlobalMemory = nextLegacy;
    this.updatedAt =
      typeof raw.updatedAt === "string" && parseIsoMs(raw.updatedAt) !== null
        ? raw.updatedAt
        : new Date().toISOString();
    this.lastLoadCorrupt = false;
    return true;
  }

  toContextHydrationData(nowIso?: string, characterId?: string | null): {
    facts: MemoryFact[];
    preferences: MemoryPreference[];
    corrections: CorrectionRecord[];
  } {
    const key = this.resolveBucketKey(characterId);
    const bucket = this.buckets.get(key);
    if (!bucket) {
      return { facts: [], preferences: [], corrections: [] };
    }
    this.pruneBucketExpired(bucket, nowIso);
    const facts: MemoryFact[] = bucket.facts.map((f) => ({
      id: f.id,
      category: f.category,
      key: f.key,
      subject: f.subject,
      value: f.value,
      canonicalValue: f.canonicalValue,
      entityKind: f.entityKind,
      epistemicStatus: f.epistemicStatus,
      sourceTurn: 0,
      createdAt: f.createdAt,
      updatedAt: f.updatedAt,
      lastReferencedAt: f.lastReferencedAt,
      active: f.active,
      ...(f.supersededById ? { supersededById: f.supersededById } : {}),
      confidence: f.confidence,
      provenance: f.provenance,
      ...(f.relativeTime ? { relativeTime: f.relativeTime } : {}),
      ...(f.isTemporary !== undefined ? { isTemporary: f.isTemporary } : {}),
      ...(f.expiresAt ? { expiresAt: f.expiresAt } : {}),
    }));
    const preferences: MemoryPreference[] = bucket.preferences.map((p) => ({
      id: p.id,
      key: p.key,
      value: p.value,
      polarity: p.polarity,
      epistemicStatus: p.epistemicStatus,
      sourceTurn: 0,
      createdAt: p.createdAt,
      updatedAt: p.updatedAt,
      confidence: p.confidence,
      provenance: p.provenance,
      active: p.active,
    }));
    const corrections: CorrectionRecord[] = bucket.correctionHistory.map((c) => ({
      id: c.id,
      key: c.key,
      previousFactId: c.previousFactId,
      previousValue: c.previousValue,
      ...(c.newFactId ? { newFactId: c.newFactId } : {}),
      newValue: c.newValue,
      turn: 0,
      timestampUtc: c.timestampUtc,
    }));
    return { facts, preferences, corrections };
  }

  private trimBucketBounds(bucket: InternalMemoryBucket): void {
    const activeFacts = bucket.facts.filter((f) => f.active);
    if (activeFacts.length > MAX_ACTIVE_FACTS) {
      activeFacts.sort((a, b) => a.updatedAt.localeCompare(b.updatedAt));
      const dropIds = new Set(activeFacts.slice(0, activeFacts.length - MAX_ACTIVE_FACTS).map((f) => f.id));
      bucket.facts = bucket.facts.filter((f) => !dropIds.has(f.id));
    }
    if (bucket.facts.length > MAX_DURABLE_FACTS) {
      bucket.facts.sort((a, b) => Number(a.active) - Number(b.active) || a.updatedAt.localeCompare(b.updatedAt));
      bucket.facts = bucket.facts.slice(-MAX_DURABLE_FACTS);
    }
    if (bucket.preferences.length > MAX_DURABLE_PREFERENCES) {
      bucket.preferences.sort((a, b) => Number(a.active) - Number(b.active) || a.updatedAt.localeCompare(b.updatedAt));
      bucket.preferences = bucket.preferences.slice(-MAX_DURABLE_PREFERENCES);
    }
    if (bucket.correctionHistory.length > MAX_DURABLE_CORRECTIONS) {
      bucket.correctionHistory = bucket.correctionHistory.slice(-MAX_DURABLE_CORRECTIONS);
    }
  }

  private loadFromDisk(nowIso?: string): boolean {
    if (!this.stateFilePath || !fs.existsSync(this.stateFilePath)) {
      return false;
    }
    try {
      const st = fs.statSync(this.stateFilePath);
      if (!st.isFile() || st.size > MAX_STATE_FILE_BYTES) {
        this.lastLoadCorrupt = true;
        return false;
      }
      const raw = JSON.parse(fs.readFileSync(this.stateFilePath, "utf8")) as unknown;
      const ok = this.importSnapshot(raw, nowIso);
      this.lastLoadCorrupt = !ok;
      return ok;
    } catch {
      this.lastLoadCorrupt = true;
      return false;
    }
  }

  saveToDisk(): boolean {
    if (!this.stateFilePath) {
      return false;
    }
    this.writeSeq += 1;
    const tmp = `${this.stateFilePath}.${process.pid}.${this.writeSeq}.tmp`;
    try {
      const dir = path.dirname(this.stateFilePath);
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(tmp, `${JSON.stringify(this.exportDiskPayload(), null, 2)}\n`, "utf8");
      fs.renameSync(tmp, this.stateFilePath);
      this.diskWrites += 1;
      this.lastLoadCorrupt = false;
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
