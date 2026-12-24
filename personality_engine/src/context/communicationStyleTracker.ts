/**
 * Lightweight, privacy-safe communication style adaptation tracker (P9-C / P9-I).
 *
 * Gradually infers bounded conversational preferences (length, formality, humour appetite,
 * technical depth) without storing raw user text, mirroring typos, or locking onto one-off
 * emotional or frustrated turns. Explicit user instructions always take priority.
 */

import type {
  ConversationalMove,
  IntentName,
  SafetyAssessment,
} from "../core/types.js";

export type StyleLengthPref = "short" | "balanced" | "detailed";
export type StyleFormalityPref = "casual" | "balanced" | "formal";
export type EncouragementPref = "quiet" | "steady" | "warm_enthusiastic";

export interface ExplicitStyleInstructions {
  preferredLength: "short" | "detailed" | null;
  formality: "casual" | "formal" | null;
  seriousMode: boolean | null;
  avoidHumourStyles?: string[];
  encouragementPreference?: EncouragementPref | null;
  prefersExamples?: boolean | null;
  prefersFewerQuestions?: boolean | null;
  dislikeExcessiveEmojis?: boolean | null;
  dislikeGenericMotivation?: boolean | null;
}

export interface DurableCommunicationStyle {
  lengthScore: number;
  formalityScore: number;
  humourAppetite: number;
  technicalDepth: number;
  clarificationCount: number;
  observationCount: number;
  preferredTopicTags?: string[];
  explicitInstructions: ExplicitStyleInstructions;
  updatedAt: string;
}

export interface EffectiveCommunicationStyle {
  preferredLength: StyleLengthPref;
  turnLengthOverride: "short" | "explanatory" | null;
  formality: StyleFormalityPref;
  suppressHumourByStyle: boolean;
  avoidHumourStyles: string[];
  encouragementPreference: EncouragementPref;
  preferredTopicTags: string[];
  preferDirectTechnicalClarity: boolean;
  prefersExamples: boolean;
  prefersFewerQuestions: boolean;
  dislikeExcessiveEmojis: boolean;
  dislikeGenericMotivation: boolean;
  explicitInstructionActive: boolean;
  confidence: number;
}

const CONCISE_INSTRUCTION_RE =
  /\b(?:be brief|keep (?:it|replies|answers|responses) short|short answer|shorter replies|less wordy|tl;dr|tldr|concise please|just the short version)\b/i;
const PERSISTENT_CONCISE_RE =
  /\b(?:always|usually|from now on|prefer|like)\b.*\b(?:short|brief|concise)\b|\bkeep (?:replies|answers|responses) short\b/i;

const DETAILED_INSTRUCTION_RE =
  /\b(?:in detail|step[\s-]by[\s-]step|deep dive|walk me through|with examples?|more detail|longer explanation|elaborate more|explain fully)\b/i;
const PERSISTENT_DETAILED_RE =
  /\b(?:always|usually|from now on|prefer|like)\b.*\b(?:detailed|in detail|thorough|step[\s-]by[\s-]step)\b/i;

const SERIOUS_INSTRUCTION_RE =
  /\b(?:be serious|no jokes|stop joking|serious answer|drop the teasing|don't joke right now)\b/i;
const DISLIKE_HUMOUR_STYLE_RE =
  /\b(?:don'?t|do not|didn'?t|dislike|hate|stop|quit|drop|skip|no more|not into|not a fan of|tired of)\b[^.!?\n]{0,36}\b(?:that\s+kind\s+of\s+)?(?:joke|jokes|humor|humour|pun|puns|teasing|sarcasm|roast(?:ing)?)\b/i;
const ENCOURAGEMENT_QUIET_RE =
  /\b(?:don'?t overhype|quiet encouragement|just listen|less hype|keep it calm|gentle encouragement)\b/i;
const ENCOURAGEMENT_WARM_RE =
  /\b(?:cheer me on|hyped|hype me up|extra encouragement|pep talk)\b/i;
const EXAMPLES_PREF_RE = /\b(?:give (?:me )?(?:a )?(?:small |short |practical )?examples?|with examples?|prefer practical examples?)\b/i;
const FEWER_QUESTIONS_RE = /\b(?:don'?t ask questions|stop asking|no questions|fewer questions|quit asking)\b/i;
const DISLIKE_EMOJI_RE = /\b(?:less emoji|no emojis?|stop (?:using )?emojis?|too many emojis?)\b/i;
const DISLIKE_GENERIC_MOTIVATION_RE = /\b(?:stop (?:pep|motivational)|no motivational|drop the pep talk|don'?t preach)\b/i;
const RELAX_SERIOUS_RE =
  /\b(?:you can joke|be playful again|lighten up|back to normal humour)\b/i;

const FORMAL_INSTRUCTION_RE =
  /\b(?:be (?:more )?formal|speak formally|professional tone|polite tone)\b/i;
const CASUAL_INSTRUCTION_RE =
  /\b(?:be (?:more )?casual|talk casually|don't be so formal|chill tone)\b/i;
const RESET_STYLE_RE = /\b(?:reset (?:communication )?style|default style)\b/i;

const CASUAL_MARKER_RE = /\b(?:yo|hey|lol|lmao|haha|gonna|wanna|kinda|sorta|tbh|idk|bruh|nah|yep|nope|cool|awesome)\b/i;
const FORMAL_MARKER_RE = /\b(?:could you kindly|would you please|furthermore|therefore|regarding|concerning|however|nevertheless|appreciate your help)\b/i;

function clamp01(value: unknown, fallback = 0.5): number {
  if (typeof value !== "number" || !Number.isFinite(value)) return fallback;
  return Number(Math.max(0, Math.min(1, value)).toFixed(3));
}

function defaultStyleState(nowIso?: string): DurableCommunicationStyle {
  return {
    lengthScore: 0.5,
    formalityScore: 0.45,
    humourAppetite: 0.55,
    technicalDepth: 0.4,
    clarificationCount: 0,
    observationCount: 0,
    preferredTopicTags: [],
    explicitInstructions: {
      preferredLength: null,
      formality: null,
      seriousMode: null,
      avoidHumourStyles: [],
      encouragementPreference: null,
      prefersExamples: null,
      prefersFewerQuestions: null,
      dislikeExcessiveEmojis: null,
      dislikeGenericMotivation: null,
    },
    updatedAt: nowIso ?? new Date().toISOString(),
  };
}

export class CommunicationStyleTracker {
  private state: DurableCommunicationStyle = defaultStyleState();

  reset(nowIso?: string): void {
    this.state = defaultStyleState(nowIso);
  }

  exportState(): DurableCommunicationStyle {
    return {
      ...this.state,
      preferredTopicTags: [...(this.state.preferredTopicTags ?? [])],
      explicitInstructions: {
        ...this.state.explicitInstructions,
        avoidHumourStyles: [...(this.state.explicitInstructions.avoidHumourStyles ?? [])],
      },
    };
  }

  importState(raw: unknown): boolean {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      return false;
    }
    const obj = raw as Record<string, unknown>;
    const rawInstr =
      obj.explicitInstructions && typeof obj.explicitInstructions === "object" && !Array.isArray(obj.explicitInstructions)
        ? (obj.explicitInstructions as Record<string, unknown>)
        : {};
    const prefLen =
      rawInstr.preferredLength === "short" || rawInstr.preferredLength === "detailed"
        ? rawInstr.preferredLength
        : null;
    const formality =
      rawInstr.formality === "casual" || rawInstr.formality === "formal"
        ? rawInstr.formality
        : null;
    const seriousMode = typeof rawInstr.seriousMode === "boolean" ? rawInstr.seriousMode : null;
    const avoidHumourStyles = Array.isArray(rawInstr.avoidHumourStyles)
      ? rawInstr.avoidHumourStyles.filter((v): v is string => typeof v === "string" && v.length <= 32).slice(0, 6)
      : [];
    const encouragementPreference =
      rawInstr.encouragementPreference === "quiet" ||
      rawInstr.encouragementPreference === "steady" ||
      rawInstr.encouragementPreference === "warm_enthusiastic"
        ? rawInstr.encouragementPreference
        : null;
    const prefersExamples = typeof rawInstr.prefersExamples === "boolean" ? rawInstr.prefersExamples : null;
    const prefersFewerQuestions =
      typeof rawInstr.prefersFewerQuestions === "boolean" ? rawInstr.prefersFewerQuestions : null;
    const dislikeExcessiveEmojis =
      typeof rawInstr.dislikeExcessiveEmojis === "boolean" ? rawInstr.dislikeExcessiveEmojis : null;
    const dislikeGenericMotivation =
      typeof rawInstr.dislikeGenericMotivation === "boolean" ? rawInstr.dislikeGenericMotivation : null;
    const preferredTopicTags = Array.isArray(obj.preferredTopicTags)
      ? obj.preferredTopicTags.filter((v): v is string => typeof v === "string" && v.length <= 32).slice(0, 8)
      : [];
    const obsCount =
      typeof obj.observationCount === "number" && Number.isFinite(obj.observationCount) && obj.observationCount >= 0
        ? Math.min(1000, Math.floor(obj.observationCount))
        : 0;
    const clarCount =
      typeof obj.clarificationCount === "number" && Number.isFinite(obj.clarificationCount) && obj.clarificationCount >= 0
        ? Math.min(20, Math.floor(obj.clarificationCount))
        : 0;
    const updatedAt =
      typeof obj.updatedAt === "string" && Number.isFinite(Date.parse(obj.updatedAt))
        ? obj.updatedAt
        : new Date().toISOString();

    this.state = {
      lengthScore: clamp01(obj.lengthScore, 0.5),
      formalityScore: clamp01(obj.formalityScore, 0.45),
      humourAppetite: clamp01(obj.humourAppetite, 0.55),
      technicalDepth: clamp01(obj.technicalDepth, 0.4),
      clarificationCount: clarCount,
      observationCount: obsCount,
      preferredTopicTags,
      explicitInstructions: {
        preferredLength: prefLen,
        formality,
        seriousMode,
        avoidHumourStyles,
        encouragementPreference,
        prefersExamples,
        prefersFewerQuestions,
        dislikeExcessiveEmojis,
        dislikeGenericMotivation,
      },
      updatedAt,
    };
    return true;
  }

  observeTurn(input: {
    text: string;
    intent: IntentName;
    move: ConversationalMove;
    safetyAction: SafetyAssessment["action"];
    isTechnical: boolean;
    nowIso: string;
  }): {
    turnLengthOverride: "short" | "explanatory" | null;
    turnSeriousOverride: boolean;
    explicitUpdated: boolean;
  } {
    const text = String(input.text ?? "").trim();
    const isConciseCmd = CONCISE_INSTRUCTION_RE.test(text);
    const isDetailedCmd = DETAILED_INSTRUCTION_RE.test(text);
    const isSeriousCmd = SERIOUS_INSTRUCTION_RE.test(text);
    const isDislikeHumour = DISLIKE_HUMOUR_STYLE_RE.test(text);
    const isQuietEnc = ENCOURAGEMENT_QUIET_RE.test(text);
    const isWarmEnc = ENCOURAGEMENT_WARM_RE.test(text);
    const isRelaxSerious = RELAX_SERIOUS_RE.test(text);
    let explicitUpdated = false;

    if (RESET_STYLE_RE.test(text)) {
      this.state.explicitInstructions = {
        preferredLength: null,
        formality: null,
        seriousMode: null,
        avoidHumourStyles: [],
        encouragementPreference: null,
        prefersExamples: null,
        prefersFewerQuestions: null,
        dislikeExcessiveEmojis: null,
        dislikeGenericMotivation: null,
      };
      explicitUpdated = true;
    }

    if (isConciseCmd && !isDetailedCmd) {
      if (PERSISTENT_CONCISE_RE.test(text) || text.split(/\s+/).length <= 6) {
        this.state.explicitInstructions.preferredLength = "short";
        this.state.lengthScore = clamp01(this.state.lengthScore * 0.5 + 0.15);
        explicitUpdated = true;
      }
    } else if (isDetailedCmd) {
      if (PERSISTENT_DETAILED_RE.test(text)) {
        this.state.explicitInstructions.preferredLength = "detailed";
        this.state.lengthScore = clamp01(this.state.lengthScore * 0.5 + 0.9);
        explicitUpdated = true;
      }
    }

    if (isSeriousCmd) {
      this.state.explicitInstructions.seriousMode = true;
      explicitUpdated = true;
    } else if (isRelaxSerious) {
      this.state.explicitInstructions.seriousMode = false;
      this.state.explicitInstructions.avoidHumourStyles = [];
      explicitUpdated = true;
    }

    if (isDislikeHumour) {
      const avoided = new Set(this.state.explicitInstructions.avoidHumourStyles ?? []);
      if (/\bsarcasm|roast/i.test(text)) avoided.add("sarcastic_teasing");
      else if (/\bteas/i.test(text)) avoided.add("teasing");
      else if (/\bpun/i.test(text)) avoided.add("puns");
      else avoided.add("general_jokes");
      this.state.explicitInstructions.avoidHumourStyles = Array.from(avoided).slice(0, 6);
      this.state.humourAppetite = clamp01(Math.min(this.state.humourAppetite, 0.25));
      explicitUpdated = true;
    }

    if (isQuietEnc) {
      this.state.explicitInstructions.encouragementPreference = "quiet";
      explicitUpdated = true;
    } else if (isWarmEnc) {
      this.state.explicitInstructions.encouragementPreference = "warm_enthusiastic";
      explicitUpdated = true;
    }
    if (EXAMPLES_PREF_RE.test(text) && /\b(?:prefer|always|like)\b/i.test(text)) {
      this.state.explicitInstructions.prefersExamples = true;
      explicitUpdated = true;
    }
    if (FEWER_QUESTIONS_RE.test(text)) {
      this.state.explicitInstructions.prefersFewerQuestions = true;
      explicitUpdated = true;
    }
    if (DISLIKE_EMOJI_RE.test(text)) {
      this.state.explicitInstructions.dislikeExcessiveEmojis = true;
      explicitUpdated = true;
    }
    if (DISLIKE_GENERIC_MOTIVATION_RE.test(text)) {
      this.state.explicitInstructions.dislikeGenericMotivation = true;
      explicitUpdated = true;
    }

    if (FORMAL_INSTRUCTION_RE.test(text)) {
      this.state.explicitInstructions.formality = "formal";
      this.state.formalityScore = clamp01(0.8);
      explicitUpdated = true;
    } else if (CASUAL_INSTRUCTION_RE.test(text)) {
      this.state.explicitInstructions.formality = "casual";
      this.state.formalityScore = clamp01(0.2);
      explicitUpdated = true;
    }

    // Never treat distress, frustration, or safety boundary turns as permanent style preference data
    const emotionalOrBoundary =
      input.safetyAction !== "allow" ||
      input.intent === "emotional_support" ||
      input.intent === "frustration";

    if (!emotionalOrBoundary && text.length > 0 && input.move !== "acknowledgment") {
      const words = text.split(/\s+/).filter(Boolean);
      const wordCount = words.length;
      const alpha = 0.14;

      // Length EMA (one-off detail requests satisfy that turn without erasing an established concise habit)
      const isPersistentDetailed = PERSISTENT_DETAILED_RE.test(text);
      const lenSignal = isConciseCmd
        ? 0.15
        : wordCount <= 3
          ? 0.2
          : wordCount >= 15 || isPersistentDetailed
            ? 0.85
            : isDetailedCmd
              ? this.state.lengthScore
              : 0.5;
      const lenAlpha = wordCount <= 3 || isConciseCmd ? 0.18 : alpha;
      this.state.lengthScore = clamp01(this.state.lengthScore * (1 - lenAlpha) + lenSignal * lenAlpha);

      // Formality EMA (never mirrors typos/misspellings)
      const formalSignal = FORMAL_MARKER_RE.test(text) ? 0.8 : CASUAL_MARKER_RE.test(text) ? 0.22 : 0.48;
      this.state.formalityScore = clamp01(this.state.formalityScore * (1 - alpha) + formalSignal * alpha);

      // Humour appetite EMA
      if (input.intent === "joke_teasing" || input.intent === "playful_suggestive_banter") {
        this.state.humourAppetite = clamp01(this.state.humourAppetite * 0.85 + 0.85 * 0.15);
      } else if (input.isTechnical || isSeriousCmd) {
        this.state.humourAppetite = clamp01(this.state.humourAppetite * 0.88 + 0.28 * 0.12);
      }

      // Technical depth EMA
      if (input.isTechnical) {
        this.state.technicalDepth = clamp01(this.state.technicalDepth * 0.82 + 0.9 * 0.18);
      } else if (input.intent === "casual_conversation") {
        this.state.technicalDepth = clamp01(this.state.technicalDepth * 0.96 + 0.35 * 0.04);
      }

      if (input.move === "clarification_request") {
        this.state.clarificationCount = Math.min(20, this.state.clarificationCount + 1);
      }

      this.state.observationCount = Math.min(1000, this.state.observationCount + 1);
      this.state.updatedAt = input.nowIso;
    } else if (explicitUpdated) {
      this.state.updatedAt = input.nowIso;
    }

    return {
      turnLengthOverride: isDetailedCmd ? "explanatory" : isConciseCmd ? "short" : null,
      turnSeriousOverride: isSeriousCmd || isConciseCmd && input.isTechnical,
      explicitUpdated,
    };
  }

  getEffectiveStyle(options: {
    isDistress: boolean;
    isTechnical: boolean;
    turnLengthOverride?: "short" | "explanatory" | null;
    turnSeriousOverride?: boolean;
  }): EffectiveCommunicationStyle {
    const instr = this.state.explicitInstructions;
    const stableEnough = this.state.observationCount >= 3;

    let preferredLength: StyleLengthPref = "balanced";
    if (instr.preferredLength) {
      preferredLength = instr.preferredLength;
    } else if (stableEnough) {
      if (this.state.lengthScore <= 0.36) preferredLength = "short";
      else if (this.state.lengthScore >= 0.65 || this.state.clarificationCount >= 3) preferredLength = "detailed";
    }

    let formality: StyleFormalityPref = "balanced";
    if (instr.formality) {
      formality = instr.formality;
    } else if (stableEnough) {
      if (this.state.formalityScore <= 0.34) formality = "casual";
      else if (this.state.formalityScore >= 0.64) formality = "formal";
    }

    // Current-turn explicit request overrides persistent preference (e.g. "explain step by step" beats "short")
    const effectiveTurnOverride = options.turnLengthOverride ?? null;
    const avoidHumourStyles = [...(instr.avoidHumourStyles ?? [])];
    const suppressHumourByStyle =
      options.isDistress ||
      Boolean(options.turnSeriousOverride) ||
      instr.seriousMode === true ||
      avoidHumourStyles.length > 0 ||
      (stableEnough && this.state.humourAppetite <= 0.3 && options.isTechnical);

    return {
      preferredLength,
      turnLengthOverride: effectiveTurnOverride,
      formality,
      suppressHumourByStyle,
      avoidHumourStyles,
      encouragementPreference: instr.encouragementPreference ?? "steady",
      preferredTopicTags: [...(this.state.preferredTopicTags ?? [])],
      preferDirectTechnicalClarity: options.isTechnical && (this.state.technicalDepth >= 0.6 || preferredLength === "short"),
      prefersExamples: instr.prefersExamples === true || EXAMPLES_PREF_RE.test(String(options.turnLengthOverride ?? "")),
      prefersFewerQuestions: instr.prefersFewerQuestions === true,
      dislikeExcessiveEmojis: instr.dislikeExcessiveEmojis === true,
      dislikeGenericMotivation: instr.dislikeGenericMotivation === true,
      explicitInstructionActive: Boolean(
        instr.preferredLength ||
          instr.formality ||
          instr.seriousMode !== null ||
          avoidHumourStyles.length > 0 ||
          instr.encouragementPreference ||
          instr.prefersFewerQuestions ||
          instr.dislikeExcessiveEmojis ||
          instr.dislikeGenericMotivation ||
          effectiveTurnOverride,
      ),
      confidence: Number(Math.min(1, this.state.observationCount / 8).toFixed(2)),
    };
  }
}
