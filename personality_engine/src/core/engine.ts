/**
 * Core PersonalityEngine facade uniting Context, Safety, Intent, Relationship,
 * Mood, Mixer, Response Composition, and the opt-in Groq Online Provider (Phase 13).
 */

import { CommunicationStyleTracker } from "../context/communicationStyleTracker.js";
import { CompanionMemoryManager } from "../context/companionMemoryManager.js";
import { ConversationContextManager } from "../context/contextManager.js";
import {
  normalizeCharacterId,
  type CharacterResponseMetadata,
  type CompanionMemoryItemSummary,
  type EngineReply,
  type GroundingValidationResult,
  type InteractionEventInput,
  type InteractionEventReply,
  type MixCompositionReport,
  type OnlineProviderConfig,
  type OnlineProviderInterface,
  type PersonalityProfile,
  type ProcessMessageInput,
  type RelationshipState,
  type TraitConflictWarning,
  type TraitWeights,
} from "../core/types.js";
import { validateResponseMetadata } from "../characterBehaviour/behaviourSchema.js";
import { normalizeInteractionEventType, realizeInteractionEvent } from "../characterBehaviour/interactionEventRealizer.js";
import { IntentAnalyzer } from "../intent/intentAnalyzer.js";
import { MoodEngine } from "../mood/moodEngine.js";
import { PersonalityMixer } from "../personality/personalityMixer.js";
import { PersonalityRegistry } from "../personality/personalityRegistry.js";
import { GroqOnlineProvider } from "../providers/groqProvider.js";
import { ONLINE_INTELLIGENCE_LOCKED } from "../providers/providerInterface.js";
import { RelationshipManager } from "../relationship/relationshipManager.js";
import { ResponseComposer } from "../response/responseComposer.js";
import { GroundingValidator } from "../safety/groundingValidator.js";
import { SafetyGuard } from "../safety/safetyGuard.js";

export interface PersonalityEngineOptions {
  defaultProfileId?: string;
  defaultCharacterId?: string | null;
  personalitiesDir?: string;
  customProfilesDir?: string;
  relationshipStatePath?: string | null;
  companionMemoryPath?: string | null;
  memoryEnabled?: boolean;
  maxHistoryTurns?: number;
  onlineProvider?: OnlineProviderInterface;
}

const STANDALONE_SCOPE_KEY = "__standalone__";

export class PersonalityEngine {
  readonly registry: PersonalityRegistry;
  readonly companionMemory: CompanionMemoryManager;
  readonly intentAnalyzer: IntentAnalyzer;
  readonly moodEngine: MoodEngine;
  readonly relationshipManager: RelationshipManager;
  readonly safetyGuard: SafetyGuard;
  readonly groundingValidator: GroundingValidator;
  readonly composer: ResponseComposer;
  readonly onlineProvider: OnlineProviderInterface;

  private readonly maxHistoryTurns: number;
  private readonly contextsByKey = new Map<string, ConversationContextManager>();
  private readonly stylesByKey = new Map<string, CommunicationStyleTracker>();
  private readonly hydratedKeys = new Set<string>();
  private readonly lastPausedByKey = new Map<string, boolean>();
  private activeCharacterId: string | null = null;
  private activeContextRef!: ConversationContextManager;
  private activeStyleRef!: CommunicationStyleTracker;
  private activeProfile: PersonalityProfile;
  private activeWarnings: TraitConflictWarning[] = [];
  private activeCompositionReport: MixCompositionReport | null = null;
  private memoryEnabled = true;

  constructor(options: PersonalityEngineOptions = {}) {
    this.registry = new PersonalityRegistry({
      personalitiesDir: options.personalitiesDir,
      customDir: options.customProfilesDir,
    });
    this.maxHistoryTurns = Math.max(2, options.maxHistoryTurns ?? 12);
    if (options.defaultCharacterId !== undefined && options.defaultCharacterId !== null && options.defaultCharacterId !== "") {
      const cleanDefault = normalizeCharacterId(options.defaultCharacterId);
      if (!cleanDefault) {
        throw new Error(`Invalid defaultCharacterId: ${String(options.defaultCharacterId)}`);
      }
      this.activeCharacterId = cleanDefault;
    }
    this.companionMemory = new CompanionMemoryManager({
      stateFilePath: options.companionMemoryPath ?? null,
      defaultCharacterId: this.activeCharacterId,
    });
    this.memoryEnabled = options.memoryEnabled !== undefined ? Boolean(options.memoryEnabled) : true;
    this.intentAnalyzer = new IntentAnalyzer();
    this.moodEngine = new MoodEngine();
    this.relationshipManager = new RelationshipManager({
      stateFilePath: options.relationshipStatePath ?? null,
    });
    this.safetyGuard = new SafetyGuard();
    this.groundingValidator = new GroundingValidator();
    this.composer = new ResponseComposer();
    // Offline by default: GroqOnlineProvider remains strictly disabled until explicitly enabled with user consent & API key
    this.onlineProvider = options.onlineProvider ?? new GroqOnlineProvider({ enabled: false, userConsentGranted: false });

    this.activeProfile = this.registry.getOrDefault(options.defaultProfileId ?? "cutie_gadhi");
    this.moodEngine.initializeFromProfile(this.activeProfile, undefined, this.activeCharacterId);
    const initKey = this.resolveScopeKey(this.activeCharacterId);
    this.activeContextRef = this.getOrCreateContextForKey(initKey);
    this.activeStyleRef = this.getOrCreateStyleForKey(initKey);
    this.hydrateContextFromDurableMemory(undefined, this.activeCharacterId);
  }

  private resolveScopeKey(characterId?: string | null): string {
    if (characterId !== undefined && characterId !== null && characterId !== "") {
      const clean = normalizeCharacterId(characterId);
      if (!clean) {
        throw new Error(`Invalid characterId: ${String(characterId)}`);
      }
      return clean;
    }
    return this.activeCharacterId ?? STANDALONE_SCOPE_KEY;
  }

  private getOrCreateContextForKey(key: string): ConversationContextManager {
    let ctx = this.contextsByKey.get(key);
    if (!ctx) {
      ctx = new ConversationContextManager({ maxTurns: this.maxHistoryTurns });
      this.contextsByKey.set(key, ctx);
    }
    if (!this.hydratedKeys.has(key)) {
      this.hydratedKeys.add(key);
      const charArg = key === STANDALONE_SCOPE_KEY ? undefined : key;
      const hydration = this.companionMemory.toContextHydrationData(undefined, charArg);
      ctx.hydrateDurableMemory(hydration);
      const st = this.getOrCreateStyleForKey(key);
      const savedStyle = this.companionMemory.getCommunicationStyle(charArg);
      if (savedStyle) {
        st.importState(savedStyle);
      }
    }
    return ctx;
  }

  private getOrCreateStyleForKey(key: string): CommunicationStyleTracker {
    let st = this.stylesByKey.get(key);
    if (!st) {
      st = new CommunicationStyleTracker();
      this.stylesByKey.set(key, st);
    }
    return st;
  }

  get contextManager(): ConversationContextManager {
    return this.activeContextRef;
  }

  get styleTracker(): CommunicationStyleTracker {
    return this.activeStyleRef;
  }

  getActiveCharacterId(): string | null {
    return this.activeCharacterId;
  }

  private hydrateContextFromDurableMemory(nowIso?: string, characterId?: string | null): void {
    const key = this.resolveScopeKey(characterId);
    const charArg = key === STANDALONE_SCOPE_KEY ? undefined : key;
    this.hydratedKeys.add(key);
    const ctx = this.getOrCreateContextForKey(key);
    const hydration = this.companionMemory.toContextHydrationData(nowIso, charArg);
    ctx.hydrateDurableMemory(hydration, nowIso);
    const st = this.getOrCreateStyleForKey(key);
    const savedStyle = this.companionMemory.getCommunicationStyle(charArg);
    if (savedStyle) {
      st.importState(savedStyle);
    } else {
      st.reset(nowIso);
    }
  }

  getActiveProfile(): PersonalityProfile {
    return this.activeProfile;
  }

  getCompositionReport(): MixCompositionReport | null {
    return this.activeCompositionReport;
  }

  getCharacterRelationshipState(characterId: string): RelationshipState {
    return this.relationshipManager.getCharacterState(characterId);
  }

  getRelationshipState(idOrProfile?: string, characterId?: string | null): RelationshipState {
    const resolvedChar =
      characterId !== undefined && characterId !== null && characterId !== ""
        ? normalizeCharacterId(characterId)
        : this.activeCharacterId && idOrProfile === undefined
          ? this.activeCharacterId
          : null;
    if (resolvedChar) {
      return this.relationshipManager.getCharacterState(resolvedChar);
    }
    if (idOrProfile && !this.registry.get(idOrProfile) && normalizeCharacterId(idOrProfile)) {
      return this.relationshipManager.getCharacterState(idOrProfile);
    }
    return this.relationshipManager.getState(idOrProfile ?? this.activeProfile.id);
  }

  listProfiles(): PersonalityProfile[] {
    return this.registry.list();
  }

  configureOnlineProvider(
    updates: Partial<OnlineProviderConfig> & { apiKey?: string | null; clearApiKey?: boolean },
  ): {
    enabled: boolean;
    available: boolean;
    model: string;
    hasApiKey: boolean;
  } {
    if (this.onlineProvider instanceof GroqOnlineProvider) {
      if (ONLINE_INTELLIGENCE_LOCKED) {
        this.onlineProvider.configure({
          ...updates,
          enabled: false,
          userConsentGranted: false,
          allowHistoryTransmission: false,
          clearApiKey: true,
        });
      } else {
        this.onlineProvider.configure(updates);
      }
    }
    return this.getOnlineProviderStatus();
  }

  getOnlineProviderStatus(): {
    enabled: boolean;
    available: boolean;
    model: string;
    hasApiKey: boolean;
    usageStats?: ReturnType<GroqOnlineProvider["getUsageStats"]>;
  } {
    if (this.onlineProvider instanceof GroqOnlineProvider) {
      return {
        enabled: this.onlineProvider.config.enabled,
        available: this.onlineProvider.isAvailable(),
        model: this.onlineProvider.config.model ?? "llama-3.1-8b-instant",
        hasApiKey: this.onlineProvider.hasApiKey(),
        usageStats: this.onlineProvider.getUsageStats(),
      };
    }
    return {
      enabled: this.onlineProvider.config.enabled,
      available: this.onlineProvider.isAvailable(),
      model: this.onlineProvider.config.model ?? "none",
      hasApiKey: false,
    };
  }

  /**
   * Switch active visual character while restoring that character's own isolated context,
   * mood, communication style, durable memory, and relationship state.
   */
  switchCharacter(
    characterId: string,
    profileId?: string,
    nowIso?: string,
  ): { characterId: string; profile: PersonalityProfile; mood: ReturnType<MoodEngine["getState"]>; relationship: RelationshipState } {
    const cleanChar = normalizeCharacterId(characterId);
    if (!cleanChar) {
      throw new Error(`Invalid characterId: ${String(characterId)}`);
    }
    let nextProfile = this.activeProfile;
    if (profileId) {
      const candidate = this.registry.get(profileId);
      if (candidate) {
        nextProfile = candidate;
      }
    }
    this.activeCharacterId = cleanChar;
    this.activeProfile = nextProfile;
    this.activeWarnings = [];
    this.activeCompositionReport = null;
    this.companionMemory.setActiveCharacter(cleanChar);
    const mood = this.moodEngine.switchCharacterMood(cleanChar, nextProfile, nowIso);
    const ctx = this.getOrCreateContextForKey(cleanChar);
    this.activeContextRef = ctx;
    this.activeStyleRef = this.getOrCreateStyleForKey(cleanChar);
    const relationship = this.relationshipManager.getCharacterState(cleanChar, nowIso);
    return { characterId: cleanChar, profile: nextProfile, mood, relationship };
  }

  /**
   * Switch active personality deterministically WITHOUT corrupting active character context or wiping relationship state.
   */
  switchProfile(profileId: string): { profile: PersonalityProfile; warnings: TraitConflictWarning[] } {
    const next = this.registry.get(profileId);
    if (!next) {
      throw new Error(`Unknown personality profile: ${profileId}`);
    }
    this.activeProfile = next;
    this.activeWarnings = [];
    this.activeCompositionReport = null;
    this.moodEngine.switchProfile(next);
    return { profile: next, warnings: [] };
  }

  mixTraits(options: {
    baseProfileId?: string;
    secondaryProfileId?: string;
    traitOverrides?: Partial<TraitWeights>;
    blendRatio?: number;
    customId?: string;
    customName?: string;
    customDisplayName?: string;
    saveCustom?: boolean;
  }): {
    profile: PersonalityProfile;
    warnings: TraitConflictWarning[];
    compositionReport: MixCompositionReport;
  } {
    const base = options.baseProfileId ? this.registry.getOrDefault(options.baseProfileId) : this.activeProfile;
    const secondary = options.secondaryProfileId ? this.registry.get(options.secondaryProfileId) : undefined;

    const mixed = PersonalityMixer.mix(base, {
      secondaryProfile: secondary,
      traitOverrides: options.traitOverrides,
      blendRatio: options.blendRatio,
      customId: options.customId,
      customName: options.customName,
      customDisplayName: options.customDisplayName,
    });

    if (options.saveCustom) {
      this.registry.registerCustomProfile(mixed.profile, { persist: false });
    }
    this.activeProfile = mixed.profile;
    this.activeWarnings = mixed.warnings;
    this.activeCompositionReport = mixed.compositionReport;
    this.moodEngine.initializeFromProfile(this.activeProfile);
    return mixed;
  }

  registerCustomProfile(
    profile: unknown,
    options: { activate?: boolean; persist?: boolean } = {},
  ): { profile: PersonalityProfile; warnings: TraitConflictWarning[] } {
    const res = this.registry.registerCustomProfile(profile, { persist: options.persist });
    if (options.activate) {
      this.activeProfile = res.profile;
      this.activeWarnings = res.warnings;
      this.activeCompositionReport = null;
      this.moodEngine.initializeFromProfile(res.profile);
    }
    return res;
  }

  async processMessage(input: ProcessMessageInput): Promise<EngineReply> {
    const startedNs = process.hrtime.bigint();
    const stamp = input.nowIso ?? new Date().toISOString();
    const persistThisTurn = input.persistMemory !== undefined ? Boolean(input.persistMemory) : this.memoryEnabled;

    const explicitCharRaw = input.characterId ?? input.characterIdentity?.characterId;
    if (explicitCharRaw !== undefined && explicitCharRaw !== "") {
      const normalized = normalizeCharacterId(explicitCharRaw);
      if (!normalized) {
        throw new Error(`Invalid characterId: ${String(explicitCharRaw)}`);
      }
      if (normalized !== this.activeCharacterId) {
        this.switchCharacter(normalized, input.profileId, stamp);
      } else if (input.profileId && input.profileId !== this.activeProfile.id && this.registry.get(input.profileId)) {
        this.switchProfile(input.profileId);
      }
    } else if (input.profileId && input.profileId !== this.activeProfile.id && this.registry.get(input.profileId)) {
      this.switchProfile(input.profileId);
    }

    const scopeKey = this.resolveScopeKey();
    const scopedCharId = scopeKey === STANDALONE_SCOPE_KEY ? undefined : scopeKey;
    const wasPaused = this.lastPausedByKey.get(scopeKey) ?? !this.memoryEnabled;
    if (wasPaused && persistThisTurn) {
      // Reconcile strictly from durable memory for this character on resume so paused-turn facts never backfill.
      this.hydrateContextFromDurableMemory(stamp, scopedCharId);
    }
    this.lastPausedByKey.set(scopeKey, !persistThisTurn);

    const ctx = this.activeContextRef;
    const st = this.activeStyleRef;

    if (input.recentMessages?.length) {
      ctx.seedExternalRecentOutputs(input.recentMessages);
    }

    const profile = this.activeProfile;
    const userMessage = String(input.userMessage ?? "");

    // 1. Authoritative local input safety assessment
    const safety = this.safetyGuard.assessInput(userMessage, profile.boundaries);

    // 2. Prune expired temporary events & resolve references cleanly before intent updates
    ctx.pruneExpiredFacts(stamp);
    const preTurnContextSnap = ctx.getSnapshot();
    const preTurnRef = ctx.resolveReference(userMessage);

    // 3. Multi-label, negation-aware, context-linked intent analysis
    const intentAnalysis = this.intentAnalyzer.analyze(userMessage, {
      contextSnapshot: preTurnContextSnap,
      referenceResolution: preTurnRef,
    });

    const isTechnicalQuery =
      /\b(?:rust|macro|closure|async|await|promise|generator|yield|iterator|coroutine|typescript|javascript|python|sql|index|indexes|database|http|rest|api|git|merge|rebase|recursion|iteration|stack|heap|thread|process|ownership|lifetime|pointer|mutex|compiler|explain|how (?:do|does)|why (?:do|does)|difference between)\b/i.test(
        userMessage,
      ) || preTurnRef.resolvedEntity?.kind === "technology";
    const styleObs = persistThisTurn
      ? st.observeTurn({
          text: userMessage,
          intent: intentAnalysis.primary.intent,
          move: intentAnalysis.primaryMove,
          safetyAction: safety.action,
          isTechnical: isTechnicalQuery,
          nowIso: stamp,
        })
      : {
          turnLengthOverride: /\b(?:be brief|keep it short|short answer|tl;dr|tldr)\b/i.test(userMessage)
            ? ("short" as const)
            : /\b(?:in detail|step[\s-]by[\s-]step|walk me through)\b/i.test(userMessage)
              ? ("explanatory" as const)
              : null,
          turnSeriousOverride: /\b(?:be serious|no jokes|stop joking)\b/i.test(userMessage),
          explicitUpdated: false,
        };

    // 4. Record turn once in character-isolated bounded context manager and update Relationship & Mood ONCE
    const temporarySituation = safety.suppressHumorForSafety
      ? "boundary"
      : intentAnalysis.primary.intent === "emotional_support" || intentAnalysis.primary.intent === "frustration"
        ? "distressed"
        : input.isBusy
          ? "focused_busy"
          : "normal";
    const topicChanged = ctx.recordUserTurn(
      userMessage,
      intentAnalysis.primary.intent,
      intentAnalysis.topicHint,
      stamp,
      {
        secondaryIntents: intentAnalysis.secondary.map((s) => s.intent),
        temporarySituation,
      },
    );
    const contextSnap = ctx.getSnapshot();
    contextSnap.communicationStyle = st.getEffectiveStyle({
      isDistress: temporarySituation === "distressed" || temporarySituation === "boundary",
      isTechnical: isTechnicalQuery,
      turnLengthOverride: styleObs.turnLengthOverride,
      turnSeriousOverride: styleObs.turnSeriousOverride,
    });

    const relationshipState = this.relationshipManager.updateFromInteraction({
      profile,
      characterId: scopedCharId,
      primaryIntent: intentAnalysis.primary.intent,
      confidence: intentAnalysis.primary.confidence,
      topic: contextSnap.currentTopic,
      safety,
      nowIso: stamp,
      rawMessage: input.userMessage,
      primaryMove: intentAnalysis.primaryMove,
      topicChanged: contextSnap.topicChanged,
      newSession: input.newSession,
    });

    const isCelebration = /\b(?:yay|woohoo|passed|won|finished|celebrate|victory|recital|got the job)\b/i.test(
      userMessage,
    );

    const moodState = this.moodEngine.updateFromTurn({
      profile,
      primaryIntent: intentAnalysis.primary.intent,
      confidence: intentAnalysis.primary.confidence,
      safety,
      isBusy: input.isBusy,
      isCelebration,
      isSeriousOrTechnical: isTechnicalQuery || styleObs.turnSeriousOverride,
      nowIso: stamp,
      elapsedMinutesSinceLastTurn: input.elapsedMinutesSinceLastTurn,
    });

    // 5. Mode selection: Offline only while ONLINE_INTELLIGENCE_LOCKED is active
    const callerRequestedOnline = input.conversationMode === "online";
    const modeWantedOnline =
      !ONLINE_INTELLIGENCE_LOCKED &&
      (callerRequestedOnline || (input.conversationMode === undefined && this.onlineProvider.config.enabled));

    let onlineProviderUsed = false;
    let offlineFallbackUsed = false;
    let fallbackReason: string | null = null;
    if (ONLINE_INTELLIGENCE_LOCKED && callerRequestedOnline) {
      offlineFallbackUsed = true;
      fallbackReason = "online_mode_locked";
    }
    let apiUsage: EngineReply["apiUsage"] = { used: false };
    let draftText: string | null = null;
    let preferredAnimation: EngineReply["preferredAnimation"] = "talking";
    let visualFeedback = "";
    const extraSafetyFlags: string[] = [];

    if (modeWantedOnline && safety.action === "allow") {
      if (!this.onlineProvider.isAvailable()) {
        offlineFallbackUsed = true;
        fallbackReason = this.onlineProvider instanceof GroqOnlineProvider && !this.onlineProvider.hasApiKey()
          ? "missing_api_key"
          : "online_provider_disabled_or_unconsented";
      } else {
        const remote = await this.onlineProvider.generate({
          userMessage,
          profile,
          mood: moodState,
          context: { ...preTurnContextSnap, currentTopic: contextSnap.currentTopic, previousTopic: contextSnap.previousTopic, topicChanged },
          relationship: relationshipState,
          intentAnalysis,
          userName: input.userName,
          buddyDisplayName: input.buddyDisplayName,
        });

        if (remote.used && remote.text) {
          const onlineSafety = this.safetyGuard.validateOutgoingText(remote.text, {
            profile,
            checkOnlineConsistency: true,
          });
          if (onlineSafety.safe) {
            onlineProviderUsed = true;
            draftText = remote.text;
            apiUsage = {
              used: true,
              model: remote.model,
              totalTokens: remote.totalTokens,
              latencyMs: remote.latencyMs,
            };
            const animInfo = this.composer.resolveAnimation(
              intentAnalysis.primary.intent,
              userMessage,
              moodState,
            );
            preferredAnimation = animInfo.anim;
            visualFeedback = animInfo.visual;
          } else {
            offlineFallbackUsed = true;
            fallbackReason = "unsafe_or_inconsistent_online_reply";
            extraSafetyFlags.push(...onlineSafety.blockedReasons);
          }
        } else {
          offlineFallbackUsed = true;
          fallbackReason = remote.reason || "online_provider_error";
        }
      }
    }

    // 6. Local offline composition, P4 grounding validation & outgoing safety check
    let finalText = draftText;
    let planSummary: EngineReply["dialoguePlanSummary"];
    let groundingResult: GroundingValidationResult | undefined;
    let responseMetadata: CharacterResponseMetadata | undefined;
    let characterBehaviourId: string | undefined;
    let resolvedConceptId: string | null = null;
    let resolvedConceptLabel: string | null = null;
    let composedStrategy: string | undefined;
    if (!finalText) {
      const composed = this.composer.compose({
        userMessage,
        userName: input.userName,
        buddyDisplayName: input.buddyDisplayName,
        characterId: scopedCharId,
        characterIdentity: input.characterIdentity,
        profile,
        intentAnalysis,
        mood: moodState,
        relationship: relationshipState,
        context: contextSnap,
        safety,
        referenceResolution: preTurnRef,
        hadUnanswered: input.hadUnanswered,
        isBusy: input.isBusy,
        seed: input.seed,
      });
      responseMetadata = composed.responseMetadata;
      characterBehaviourId = composed.plan.characterBehaviour?.config.character_id;
      resolvedConceptId = composed.plan.resolvedConceptId ?? null;
      resolvedConceptLabel = composed.plan.activeSubTopic ?? null;
      composedStrategy = composed.plan.structuralOrder ?? composed.plan.dialogueStrategy;
      planSummary = {
        primaryAct: composed.plan.primaryAct,
        secondaryActs: composed.plan.secondaryActs,
        targetLength: composed.plan.targetLength,
        emotionalStance: composed.plan.emotionalStance,
        suppressHumour: composed.plan.suppressHumour,
        shouldAskFollowUpQuestion: composed.plan.shouldAskFollowUpQuestion,
      };
      preferredAnimation = composed.preferredAnimation;
      visualFeedback = composed.visualFeedback;

      const grounded = this.groundingValidator.validate({
        candidateText: composed.text,
        userMessage,
        userName: input.userName,
        characterIdentity: input.characterIdentity,
        profile,
        dialoguePlan: composed.plan,
        intentAnalysis,
        contextSnapshot: contextSnap,
        referenceResolution: preTurnRef,
      });
      groundingResult = grounded.validation;

      const outCheck = this.safetyGuard.validateOutgoingText(grounded.finalText, { profile });
      finalText = outCheck.sanitizedText;
      extraSafetyFlags.push(...outCheck.blockedReasons);
      if (!outCheck.safe) {
        groundingResult = {
          passed: false,
          recoveryUsed: true,
          failureReasons: [...groundingResult.failureReasons, "safety_guard_violation"],
          blockedCategory: groundingResult.blockedCategory ?? "safety_guard_violation",
          detail: `${groundingResult.detail} SafetyGuard triggered.`,
        };
      }
    }

    const allSafetyFlags = [...safety.flags, ...extraSafetyFlags];
    ctx.recordBuddyTurn(finalText, intentAnalysis.primary.intent, stamp, {
      ...planSummary,
      strategy: composedStrategy,
      conceptId: resolvedConceptId,
      conceptLabel: resolvedConceptLabel,
    });

    if (persistThisTurn) {
      this.companionMemory.setCommunicationStyle(st.exportState(), false, scopedCharId);
      const syncRes = this.companionMemory.syncFromStructuredMemory(
        ctx.getStructuredMemorySnapshot(),
        stamp,
        scopedCharId,
      );
      if (!syncRes.changed && (styleObs.explicitUpdated || this.companionMemory.stateFilePath)) {
        // Persist style EMA updates cleanly when structured facts didn't change on this turn
        if (this.companionMemory.stateFilePath && (styleObs.explicitUpdated || st.exportState().observationCount >= 3)) {
          this.companionMemory.saveToDisk();
        }
      }
    }

    const elapsedMs = Number((Number(process.hrtime.bigint() - startedNs) / 1_000_000).toFixed(3));
    return {
      text: finalText,
      profileId: profile.id,
      ...(scopedCharId ? { characterId: scopedCharId } : {}),
      ...(characterBehaviourId ? { characterBehaviourId } : {}),
      displayName: (input.buddyDisplayName ?? "").trim() || profile.displayName,
      primaryIntent: intentAnalysis.primary.intent,
      secondaryIntents: intentAnalysis.secondary,
      confidence: intentAnalysis.primary.confidence,
      conversationalMoves: intentAnalysis.conversationalMoves,
      primaryMove: intentAnalysis.primaryMove,
      isAmbiguousIntent: intentAnalysis.isAmbiguous,
      dialoguePlanSummary: planSummary,
      ...(responseMetadata ? { responseMetadata } : {}),
      grounding: groundingResult,
      mood: moodState.mood,
      moodIntensity: moodState.intensity,
      preferredAnimation,
      visualFeedback,
      topic: contextSnap.currentTopic,
      topicChanged,
      safetyAction: safety.action,
      safetyFlags: allSafetyFlags,
      relationship: {
        familiarity: relationshipState.familiarity,
        trust: relationshipState.trust,
        comfort: relationshipState.comfort,
        affection: relationshipState.affection,
        tier: relationshipState.tier,
        sharedInteractions: relationshipState.sharedInteractions,
      },
      onlineProviderUsed,
      offlineFallbackUsed,
      replySource: onlineProviderUsed ? "groq_online" : "offline_engine",
      fallbackReason,
      apiUsage,
      traitWarnings: this.activeWarnings,
      compositionSummary: this.activeCompositionReport?.summary,
      latencyMs: elapsedMs,
    };
  }

  async processInteractionEvent(input: InteractionEventInput): Promise<InteractionEventReply> {
    const startedNs = process.hrtime.bigint();
    const stamp = input.nowIso ?? new Date().toISOString();
    const eventType = normalizeInteractionEventType(input.eventType);

    const explicitCharRaw = input.characterId ?? input.characterIdentity?.characterId;
    if (explicitCharRaw !== undefined && explicitCharRaw !== "") {
      const normalized = normalizeCharacterId(explicitCharRaw);
      if (!normalized) {
        throw new Error(`Invalid characterId: ${String(explicitCharRaw)}`);
      }
      if (normalized !== this.activeCharacterId) {
        this.switchCharacter(normalized, input.profileId, stamp);
      } else if (input.profileId && input.profileId !== this.activeProfile.id && this.registry.get(input.profileId)) {
        this.switchProfile(input.profileId);
      }
    } else if (input.profileId && input.profileId !== this.activeProfile.id && this.registry.get(input.profileId)) {
      this.switchProfile(input.profileId);
    }

    const scopeKey = this.resolveScopeKey();
    const scopedCharId = scopeKey === STANDALONE_SCOPE_KEY ? undefined : scopeKey;
    const ctx = this.activeContextRef;
    if (input.recentMessages?.length) {
      ctx.seedExternalRecentOutputs(input.recentMessages);
    }
    const profile = this.activeProfile;
    const resolvedBehaviour = this.composer.behaviourResolver.resolve({
      characterId: scopedCharId,
      characterIdentity: input.characterIdentity,
      profile,
    });
    const behaviour = resolvedBehaviour.config;

    const relationshipBefore = scopedCharId
      ? this.relationshipManager.getCharacterState(scopedCharId, stamp)
      : this.relationshipManager.getState(profile.id, stamp);

    const affectionIntentMap: Readonly<Record<string, "compliment_affection" | "joke_teasing">> = {
      pet_gentle: "compliment_affection",
      pet_long: "compliment_affection",
      hug: "compliment_affection",
      play: "joke_teasing",
    };
    const mappedAffectionIntent = affectionIntentMap[eventType];
    const relationshipState = mappedAffectionIntent
      ? this.relationshipManager.updateFromInteraction({
          profile,
          characterId: scopedCharId,
          primaryIntent: mappedAffectionIntent,
          confidence: 0.72,
          topic: "general",
          safety: { allowed: true, action: "allow", flags: [], boundaryNote: null },
          nowIso: stamp,
          rawMessage: eventType,
          primaryMove: "statement",
          topicChanged: false,
          newSession: false,
        })
      : relationshipBefore;

    const moodIntent =
      eventType === "click_cool_off" || eventType === "repeated_click"
        ? "casual_conversation"
        : eventType === "pet_paused" || eventType === "pet_ended"
          ? "casual_conversation"
          : mappedAffectionIntent ?? "greeting";
    const moodState = this.moodEngine.updateFromTurn({
      profile,
      primaryIntent: moodIntent,
      confidence: 0.65,
      safety: { allowed: true, action: "allow", flags: [], boundaryNote: null },
      isBusy: Boolean(input.isBusy),
      isCelebration: eventType === "play",
      isSeriousOrTechnical: false,
      nowIso: stamp,
    });

    const realized = realizeInteractionEvent({
      eventType,
      behaviour,
      profile,
      characterIdentity: input.characterIdentity,
      mood: moodState,
      relationship: relationshipState,
      context: ctx.getSnapshot(),
      motionContext: input.motionContext,
      userName: input.userName,
      buddyDisplayName: input.buddyDisplayName,
      isBusy: Boolean(input.isBusy),
      isQuietPreference: Boolean(input.isQuietPreference),
      seed: input.seed,
    });

    const outCheck = this.safetyGuard.validateOutgoingText(realized.text, { profile });
    const finalText = outCheck.sanitizedText;
    const emotionEntry = behaviour.emotional_expression[realized.emotion] ?? behaviour.emotional_expression.calm;
    const responseMetadata = validateResponseMetadata({
      characterId: behaviour.character_id,
      emotion: realized.emotion,
      expression: emotionEntry.expression,
      intensity: Math.max(0.15, Math.min(1.0, Number(((moodState.intensity + emotionEntry.intensityScale) / 2).toFixed(3)))),
      reaction: emotionEntry.reaction,
      reactionTag: eventType,
    });

    // Track phrasing diversity without contaminating user factual/session memory.
    ctx.recordInteractionOutput(finalText, eventType);

    const elapsedMs = Number((Number(process.hrtime.bigint() - startedNs) / 1_000_000).toFixed(3));
    return {
      text: finalText,
      eventType,
      profileId: profile.id,
      ...(scopedCharId ? { characterId: scopedCharId } : {}),
      characterBehaviourId: behaviour.character_id,
      displayName: (input.buddyDisplayName ?? "").trim() || profile.displayName,
      mood: moodState.mood,
      moodIntensity: moodState.intensity,
      preferredAnimation: realized.preferredAnimation,
      visualFeedback: realized.visualFeedback,
      responseMetadata,
      relationship: {
        familiarity: relationshipState.familiarity,
        trust: relationshipState.trust,
        comfort: relationshipState.comfort,
        affection: relationshipState.affection,
        tier: relationshipState.tier,
        sharedInteractions: relationshipState.sharedInteractions,
      },
      groundingPassed: outCheck.safe,
      safetyAction: outCheck.safe ? "allow" : "calm_boundary",
      onlineProviderUsed: false,
      offlineFallbackUsed: false,
      replySource: "offline_engine",
      latencyMs: elapsedMs,
    };
  }

  clearContext(options: { preserveDurableMemory?: boolean; characterId?: string | null } = {}): void {
    const cleanTarget = options.characterId ? normalizeCharacterId(options.characterId) : null;
    if (options.characterId && !cleanTarget) {
      throw new Error(`Invalid characterId for clearContext: ${String(options.characterId)}`);
    }
    if (cleanTarget) {
      this.getOrCreateContextForKey(cleanTarget).reset();
      this.moodEngine.clearCharacter(cleanTarget);
      if (!options.preserveDurableMemory) {
        this.stylesByKey.get(cleanTarget)?.reset();
      } else {
        this.hydrateContextFromDurableMemory(undefined, cleanTarget);
      }
      return;
    }

    if (!options.preserveDurableMemory) {
      this.contextManager.reset();
      for (const ctx of this.contextsByKey.values()) {
        ctx.reset();
      }
      for (const st of this.stylesByKey.values()) {
        st.reset();
      }
      this.hydratedKeys.clear();
      this.moodEngine.clearAllProfiles();
      if (this.activeCharacterId) {
        this.moodEngine.switchCharacterMood(this.activeCharacterId, this.activeProfile);
      } else {
        this.moodEngine.initializeFromProfile(this.activeProfile);
      }
      return;
    }

    if (this.activeCharacterId) {
      const cid = this.activeCharacterId;
      this.getOrCreateContextForKey(cid).reset();
      this.moodEngine.clearCharacter(cid);
      this.moodEngine.switchCharacterMood(cid, this.activeProfile);
      this.hydrateContextFromDurableMemory(undefined, cid);
      return;
    }

    this.contextManager.reset();
    this.moodEngine.clearAllProfiles();
    this.moodEngine.initializeFromProfile(this.activeProfile);
    this.hydrateContextFromDurableMemory();
  }

  setMemoryPolicy(enabled: boolean): { memoryEnabled: boolean } {
    const nextEnabled = Boolean(enabled);
    const scopeKey = this.resolveScopeKey();
    const scopedChar = scopeKey === STANDALONE_SCOPE_KEY ? undefined : scopeKey;
    const wasPaused = !this.memoryEnabled || (this.lastPausedByKey.get(scopeKey) ?? false);
    this.memoryEnabled = nextEnabled;
    if (!nextEnabled) {
      for (const k of this.contextsByKey.keys()) {
        this.lastPausedByKey.set(k, true);
      }
      this.lastPausedByKey.set(scopeKey, true);
    } else if (wasPaused) {
      // Clear any transient paused-turn extractions and restore strictly from durable memory for all tracked contexts
      for (const k of this.contextsByKey.keys()) {
        this.hydrateContextFromDurableMemory(undefined, k === STANDALONE_SCOPE_KEY ? undefined : k);
        this.lastPausedByKey.set(k, false);
      }
      this.hydrateContextFromDurableMemory(undefined, scopedChar);
      this.lastPausedByKey.set(scopeKey, false);
    }
    return { memoryEnabled: this.memoryEnabled };
  }

  isMemoryEnabled(): boolean {
    return this.memoryEnabled;
  }

  getMemoryItems(includeSuperseded = false, nowIso?: string, characterId?: string | null): CompanionMemoryItemSummary[] {
    return this.companionMemory.listItems({ includeSuperseded, nowIso, characterId });
  }

  deleteMemoryItem(itemId: string, characterId?: string | null): boolean {
    const res = this.companionMemory.deleteItem(itemId, characterId);
    if (res.deleted) {
      const key = this.resolveScopeKey(characterId);
      this.getOrCreateContextForKey(key).removeDurableItem(itemId, res.deletedCanonical, res.deletedValue);
    }
    return res.deleted;
  }

  clearCompanionMemory(characterId?: string | null): void {
    if (characterId !== undefined && characterId !== null && characterId !== "") {
      const clean = normalizeCharacterId(characterId);
      if (!clean) {
        throw new Error(`Invalid characterId for clearCompanionMemory: ${String(characterId)}`);
      }
      this.companionMemory.clearCharacter(clean);
      const ctx = this.contextsByKey.get(clean);
      ctx?.clearStructuredMemory();
      this.stylesByKey.get(clean)?.reset();
      return;
    }

    this.companionMemory.clearAll();
    this.hydratedKeys.clear();
    for (const ctx of this.contextsByKey.values()) {
      ctx.clearStructuredMemory();
    }
    for (const st of this.stylesByKey.values()) {
      st.reset();
    }
  }

  reloadCompanionMemory(nowIso?: string): boolean {
    const ok = this.companionMemory.reloadFromDisk(nowIso);
    this.hydratedKeys.clear();
    for (const k of this.contextsByKey.keys()) {
      this.hydrateContextFromDurableMemory(nowIso, k === STANDALONE_SCOPE_KEY ? undefined : k);
    }
    return ok;
  }

  resetRelationship(targetId?: string, options?: { scope?: "character" | "profile" | "all" }): void {
    if (options?.scope === "character" && targetId) {
      this.relationshipManager.resetCharacter(targetId);
      return;
    }
    this.relationshipManager.reset(targetId, options);
  }

  flushRelationship(): boolean {
    return this.relationshipManager.flush();
  }

  reloadRelationship(): boolean {
    return this.relationshipManager.reloadFromDisk();
  }
}
