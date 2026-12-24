/**
 * Temporary dynamic mood engine kept distinct from permanent personality traits (Phase 12).
 * Supports gradual transitions, emotional safety responsiveness, and deterministic baseline decay.
 */

import type {
  IntentName,
  MoodName,
  MoodState,
  PersonalityProfile,
  SafetyAssessment,
} from "../core/types.js";

const POSITIVE_MOODS = new Set<MoodName>(["happy", "excited", "playful", "curious", "shy"]);
const LOW_ENERGY_MOODS = new Set<MoodName>(["sleepy", "bored", "sad", "concerned", "frustrated"]);
const HIGH_AROUSAL_POSITIVE = new Set<MoodName>(["excited", "playful"]);
const NEGATIVE_MOODS = new Set<MoodName>(["sad", "frustrated", "concerned"]);

interface StoredMoodBucket {
  mood: MoodName;
  intensity: number;
  reason: string;
  source: string;
  updatedAt: string;
  fallbackMood: MoodName;
  decayedFrom: MoodName | null;
  consecutiveDistressTurns: number;
  recentMoods: MoodName[];
}

export class MoodEngine {
  private currentMood: MoodName = "calm";
  private intensity = 0.55;
  private reason = "baseline";
  private source = "profile_default";
  private updatedAt: string = new Date().toISOString();
  private fallbackMood: MoodName = "calm";
  private decayedFrom: MoodName | null = null;
  private consecutiveDistressTurns = 0;
  private recentMoods: MoodName[] = ["calm"];
  private activeProfileId = "default";
  private activeBucketKey = "profile:default";
  private activeCharacterId: string | null = null;
  private readonly profileStates = new Map<string, StoredMoodBucket>();

  private saveActiveBucket(): void {
    if (!this.activeBucketKey) return;
    this.profileStates.set(this.activeBucketKey, {
      mood: this.currentMood,
      intensity: this.intensity,
      reason: this.reason,
      source: this.source,
      updatedAt: this.updatedAt,
      fallbackMood: this.fallbackMood,
      decayedFrom: this.decayedFrom,
      consecutiveDistressTurns: this.consecutiveDistressTurns,
      recentMoods: [...this.recentMoods],
    });
  }

  private loadBucket(bucket: StoredMoodBucket): void {
    this.currentMood = bucket.mood;
    this.intensity = bucket.intensity;
    this.reason = bucket.reason;
    this.source = bucket.source;
    this.updatedAt = bucket.updatedAt;
    this.fallbackMood = bucket.fallbackMood;
    this.decayedFrom = bucket.decayedFrom;
    this.consecutiveDistressTurns = bucket.consecutiveDistressTurns;
    this.recentMoods = [...bucket.recentMoods];
  }

  initializeFromProfile(profile: PersonalityProfile, nowIso?: string, characterId?: string | null): MoodState {
    const cleanChar = typeof characterId === "string" && characterId.trim() ? characterId.trim().toLowerCase() : null;
    this.activeCharacterId = cleanChar;
    this.activeProfileId = profile.id;
    this.activeBucketKey = cleanChar ? `char:${cleanChar}` : `profile:${profile.id}`;
    this.fallbackMood = profile.moodTendency.fallbackMood || "calm";
    this.currentMood = profile.moodTendency.baselineMood || this.fallbackMood;
    this.intensity = 0.6;
    this.reason = `baseline:${cleanChar ?? profile.id}`;
    this.source = "profile_init";
    this.updatedAt = nowIso ?? new Date().toISOString();
    this.decayedFrom = null;
    this.consecutiveDistressTurns = 0;
    this.recentMoods = [this.currentMood];
    this.saveActiveBucket();
    return this.getState();
  }

  /**
   * Switch active mood bucket strictly to the validated character ID (isolated across characters sharing one profile).
   */
  switchCharacterMood(characterId: string, profile: PersonalityProfile, nowIso?: string): MoodState {
    this.saveActiveBucket();
    const cleanChar = characterId.trim().toLowerCase();
    this.activeCharacterId = cleanChar;
    this.activeProfileId = profile.id;
    this.activeBucketKey = `char:${cleanChar}`;
    this.fallbackMood = profile.moodTendency.fallbackMood || "calm";
    const existing = this.profileStates.get(this.activeBucketKey);
    if (existing) {
      this.loadBucket(existing);
      if (nowIso) {
        const prevMs = Date.parse(this.updatedAt);
        const currMs = Date.parse(nowIso);
        if (Number.isFinite(prevMs) && Number.isFinite(currMs) && currMs > prevMs) {
          this.applyDecay((currMs - prevMs) / 60_000, profile, nowIso);
        }
      }
      return this.getState();
    }
    return this.initializeFromProfile(profile, nowIso, cleanChar);
  }

  /**
   * Switch active personality while keeping character mood isolated when character-scoped,
   * or isolated per profile in standalone profile-only usage.
   */
  switchProfile(profile: PersonalityProfile, nowIso?: string): MoodState {
    this.saveActiveBucket();
    this.activeProfileId = profile.id;
    if (this.activeCharacterId) {
      // Preserve the active character's mood bucket without leaking into other characters on this profile
      this.fallbackMood = profile.moodTendency.fallbackMood || "calm";
      this.activeBucketKey = `char:${this.activeCharacterId}`;
      const existingChar = this.profileStates.get(this.activeBucketKey);
      if (existingChar) {
        this.loadBucket(existingChar);
        return this.getState();
      }
      return this.initializeFromProfile(profile, nowIso, this.activeCharacterId);
    }
    this.activeBucketKey = `profile:${profile.id}`;
    const existing = this.profileStates.get(this.activeBucketKey);
    if (existing) {
      this.loadBucket(existing);
      if (nowIso) {
        const prevMs = Date.parse(this.updatedAt);
        const currMs = Date.parse(nowIso);
        if (Number.isFinite(prevMs) && Number.isFinite(currMs) && currMs > prevMs) {
          this.applyDecay((currMs - prevMs) / 60_000, profile, nowIso);
        }
      }
      return this.getState();
    }
    return this.initializeFromProfile(profile, nowIso);
  }

  clearCharacter(characterId: string): void {
    const cleanChar = characterId.trim().toLowerCase();
    const key = `char:${cleanChar}`;
    this.profileStates.delete(key);
    if (this.activeCharacterId === cleanChar) {
      this.activeCharacterId = cleanChar;
      this.currentMood = this.fallbackMood || "calm";
      this.intensity = 0.6;
      this.reason = `reset:${cleanChar}`;
      this.source = "profile_init";
      this.updatedAt = new Date().toISOString();
      this.decayedFrom = null;
      this.consecutiveDistressTurns = 0;
      this.recentMoods = [this.currentMood];
    }
  }

  clearAllProfiles(): void {
    this.profileStates.clear();
  }

  /**
   * Deterministically decay active extreme moods back toward calm / profile baseline over elapsed minutes.
   */
  applyDecay(elapsedMinutes: number, profile: PersonalityProfile, nowIso?: string): MoodState {
    if (!Number.isFinite(elapsedMinutes) || elapsedMinutes <= 0.5) {
      return this.getState();
    }
    const baseline = profile.moodTendency.baselineMood || this.fallbackMood || "calm";
    const stamp = nowIso ?? new Date().toISOString();
    const decayFactor = Math.min(0.85, elapsedMinutes / 45);
    const prevMood = this.currentMood;
    const prevIntensity = this.intensity;
    const targetBaselineIntensity = 0.52;

    this.intensity = Number(
      Math.max(0.25, Math.min(0.95, prevIntensity + (targetBaselineIntensity - prevIntensity) * decayFactor)).toFixed(3),
    );
    this.decayedFrom = null;

    if (elapsedMinutes >= 15 && this.currentMood !== baseline && this.currentMood !== "calm") {
      this.decayedFrom = prevMood;
      // Intense negative/high-arousal states pass through "calm" first before returning to playful/excited baseline
      if ((prevMood === "sad" || prevMood === "frustrated" || prevMood === "concerned") && elapsedMinutes < 35) {
        this.currentMood = "calm";
      } else if (elapsedMinutes >= 30) {
        this.currentMood = baseline;
      } else if (prevMood === "excited" || prevMood === "shy") {
        this.currentMood = baseline === "excited" ? "happy" : "calm";
      }
      this.reason = `time_decay:${Math.round(elapsedMinutes)}m`;
      this.source = "mood_decay";
      this.updatedAt = stamp;
      this.consecutiveDistressTurns = 0;
    }

    this.saveActiveBucket();
    return this.getState();
  }

  updateFromTurn(input: {
    profile: PersonalityProfile;
    primaryIntent: IntentName;
    confidence: number;
    safety: SafetyAssessment;
    isBusy?: boolean;
    isCelebration?: boolean;
    isSeriousOrTechnical?: boolean;
    nowIso?: string;
    elapsedMinutesSinceLastTurn?: number;
  }): MoodState {
    const {
      profile,
      primaryIntent,
      safety,
      isBusy = false,
      isCelebration = false,
      isSeriousOrTechnical = false,
    } = input;
    this.activeProfileId = profile.id;
    const tendency = profile.moodTendency;
    this.fallbackMood = tendency.fallbackMood || "calm";
    const stamp = input.nowIso ?? new Date().toISOString();

    // Auto-calculate elapsed decay if provided or derivable from ISO timestamps
    let elapsedMins = input.elapsedMinutesSinceLastTurn;
    if (elapsedMins === undefined && input.nowIso && this.updatedAt) {
      const prevMs = Date.parse(this.updatedAt);
      const currMs = Date.parse(input.nowIso);
      if (Number.isFinite(prevMs) && Number.isFinite(currMs) && currMs > prevMs) {
        elapsedMins = (currMs - prevMs) / 60_000;
      }
    }
    if (elapsedMins && elapsedMins >= 5) {
      this.applyDecay(elapsedMins, profile, stamp);
    }

    if (
      isBusy ||
      safety.action === "respect_stop" ||
      safety.action === "soft_redirect_explicit" ||
      safety.action === "calm_boundary" ||
      safety.action === "honest_identity"
    ) {
      this.consecutiveDistressTurns = 0;
      return this.transition("calm", 0.48, isBusy ? "busy_mode" : safety.action, "boundary_step", stamp);
    }

    if (safety.action === "ground_dependency") {
      this.consecutiveDistressTurns += 1;
      return this.transition("concerned", 0.56, "ground_dependency", "boundary_step", stamp);
    }

    let targetMood: MoodName = this.currentMood;
    let targetIntensity = 0.6;
    let reason = `intent:${primaryIntent}`;

    if (primaryIntent === "emotional_support" || primaryIntent === "frustration") {
      this.consecutiveDistressTurns += 1;
    } else {
      this.consecutiveDistressTurns = 0;
    }

    switch (primaryIntent) {
      case "emotional_support":
        if (this.consecutiveDistressTurns >= 2 && profile.traits.empathy >= 0.65) {
          targetMood = "concerned";
          targetIntensity = 0.64;
        } else {
          targetMood = POSITIVE_MOODS.has(this.currentMood) ? "calm" : "sad";
          targetIntensity = 0.58;
        }
        break;
      case "frustration":
        if (
          this.consecutiveDistressTurns >= 2 &&
          profile.emotionalResponsiveness >= 0.68 &&
          profile.traits.energy >= 0.7 &&
          profile.traits.sarcasm >= 0.3
        ) {
          targetMood = "frustrated";
          targetIntensity = 0.56;
        } else if (profile.traits.empathy >= 0.8 && this.currentMood === "calm") {
          targetMood = "concerned";
          targetIntensity = 0.58;
        } else {
          targetMood = "calm";
          targetIntensity = 0.52;
        }
        break;
      case "compliment_affection":
        if (this.currentMood === "sad" || this.currentMood === "frustrated" || this.currentMood === "concerned") {
          // Smooth upward step: recover toward calm/happy rather than extreme shy/excited jump
          targetMood = "happy";
          targetIntensity = 0.6;
        } else {
          targetMood = tendency.shyOnCompliment || profile.traits.shyness >= 0.55 ? "shy" : tendency.affectionMood;
          targetIntensity = 0.76;
        }
        break;
      case "romantic_roleplay":
      case "playful_suggestive_banter":
        if (this.currentMood === "sad" || this.currentMood === "frustrated") {
          targetMood = "calm";
          targetIntensity = 0.55;
        } else {
          targetMood = profile.traits.shyness >= 0.5 ? "shy" : tendency.playMood;
          targetIntensity = 0.72;
        }
        break;
      case "joke_teasing":
        if (this.currentMood === "sad" || this.currentMood === "frustrated" || this.currentMood === "concerned") {
          targetMood = "calm";
          targetIntensity = 0.55;
        } else {
          targetMood = tendency.playMood;
          targetIntensity = 0.74;
        }
        break;
      case "greeting":
        targetMood = this.currentMood === "sleepy" ? "calm" : tendency.baselineMood;
        targetIntensity = 0.66;
        break;
      case "goodbye":
        targetMood = "sleepy";
        targetIntensity = 0.55;
        break;
      case "question":
      case "topic_change":
        if (isSeriousOrTechnical) {
          targetMood = NEGATIVE_MOODS.has(this.currentMood) ? "calm" : "curious";
          targetIntensity = 0.6;
        } else {
          targetMood = this.currentMood === "concerned" ? "calm" : "curious";
          targetIntensity = 0.62;
        }
        break;
      case "character_request":
        targetMood = tendency.baselineMood === "sleepy" ? "calm" : "happy";
        targetIntensity = 0.66;
        break;
      case "casual_conversation":
        if (isSeriousOrTechnical) {
          targetMood = NEGATIVE_MOODS.has(this.currentMood) ? "calm" : "curious";
          targetIntensity = 0.56;
          reason = "attentive_serious";
        } else if (isCelebration) {
          targetMood =
            this.currentMood === "sad" || this.currentMood === "frustrated" || this.currentMood === "concerned"
              ? "happy"
              : "excited";
          targetIntensity = 0.84;
          reason = "celebration_share";
        } else if (LOW_ENERGY_MOODS.has(this.currentMood) && this.currentMood !== "sleepy") {
          targetMood = "calm";
          targetIntensity = 0.58;
        } else {
          targetMood = tendency.baselineMood;
          targetIntensity = 0.58;
        }
        break;
      case "unknown":
      default:
        targetMood =
          this.currentMood === "sad" || this.currentMood === "frustrated" || this.currentMood === "concerned"
            ? "calm"
            : "curious";
        targetIntensity = 0.5;
        reason = "fallback_gentle_curiosity";
        break;
    }

    // Dampen extreme single-turn jumps and oscillation unless safety/distress streak mandates it
    let smoothTarget = targetMood;
    if (HIGH_AROUSAL_POSITIVE.has(this.currentMood) && (smoothTarget === "sad" || smoothTarget === "frustrated") && this.consecutiveDistressTurns < 2) {
      smoothTarget = "concerned";
    } else if (
      (this.currentMood === "sad" || this.currentMood === "frustrated") &&
      HIGH_AROUSAL_POSITIVE.has(smoothTarget) &&
      !isCelebration
    ) {
      smoothTarget = "calm";
    } else if (
      this.recentMoods.length >= 2 &&
      this.recentMoods[this.recentMoods.length - 2] === smoothTarget &&
      smoothTarget !== this.currentMood &&
      input.confidence < 0.72 &&
      !isCelebration &&
      primaryIntent === "casual_conversation"
    ) {
      // Hold steady instead of A->B->A ping-pong on borderline casual messages
      smoothTarget = this.currentMood;
    }

    return this.transition(smoothTarget, targetIntensity, reason, "conversation", stamp);
  }

  private transition(
    targetMood: MoodName,
    targetIntensity: number,
    reason: string,
    source: string,
    stamp: string,
  ): MoodState {
    const resolvedMood = targetMood || this.fallbackMood;
    const rawBlended = this.intensity * 0.48 + targetIntensity * 0.52;
    // Cap single-turn intensity shift so mood never jerks erratically in one turn
    const delta = Math.max(-0.18, Math.min(0.18, rawBlended - this.intensity));
    this.currentMood = resolvedMood;
    this.intensity = Number(Math.max(0.15, Math.min(0.95, this.intensity + delta)).toFixed(3));
    this.reason = reason;
    this.source = source;
    this.updatedAt = stamp;
    this.decayedFrom = null;
    this.recentMoods.push(resolvedMood);
    if (this.recentMoods.length > 6) {
      this.recentMoods.shift();
    }
    this.saveActiveBucket();
    return this.getState();
  }

  getState(): MoodState {
    return {
      mood: this.currentMood,
      intensity: this.intensity,
      reason: this.reason,
      source: this.source,
      updatedAt: this.updatedAt,
      decayedFrom: this.decayedFrom,
    };
  }
}
