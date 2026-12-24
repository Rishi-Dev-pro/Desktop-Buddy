/**
 * Trait weight normalization, conflict detection, composition diagnostics, and coherent personality blending.
 */

import {
  TRAIT_KEYS,
  type HumourStyle,
  type MixCompositionReport,
  type PersonalityProfile,
  type TraitConflictWarning,
  type TraitKey,
  type TraitWeights,
} from "../core/types.js";

export function clampUnit(value: unknown, fallback = 0.5): number {
  if (typeof value !== "number" || Number.isNaN(value) || !Number.isFinite(value)) {
    return fallback;
  }
  return Number(Math.max(0, Math.min(1, value)).toFixed(3));
}

export function normalizeTraits(partial: Partial<TraitWeights>, base?: TraitWeights): TraitWeights {
  const result = {} as TraitWeights;
  for (const key of TRAIT_KEYS) {
    const fallback = base ? base[key] : 0.5;
    result[key] = clampUnit(partial[key] ?? fallback, fallback);
  }
  return result;
}

export function validateTraitConflicts(traits: TraitWeights): TraitConflictWarning[] {
  const warnings: TraitConflictWarning[] = [];
  if (traits.affection >= 0.8 && traits.sarcasm >= 0.75) {
    warnings.push({
      code: "high_affection_and_sarcasm",
      message: "High affection paired with high sarcasm resolves into tsundere-style affectionate banter.",
    });
  }
  if (traits.shyness >= 0.8 && traits.energy >= 0.85) {
    warnings.push({
      code: "high_shyness_and_energy",
      message: "High shyness with high energy produces flustered excited cadence.",
    });
  }
  if (traits.warmth <= 0.25 && traits.affection >= 0.75) {
    warnings.push({
      code: "low_warmth_with_high_affection",
      message: "Low warmth with high affection leans guarded/cool care rather than overt softness.",
    });
  }
  if (traits.sarcasm >= 0.85 && traits.teasing <= 0.2) {
    warnings.push({
      code: "high_sarcasm_low_teasing",
      message: "High sarcasm without teasing warmth may sound overly dry; softening closings remain active.",
    });
  }
  if (traits.confidence >= 0.85 && traits.shyness >= 0.8) {
    warnings.push({
      code: "high_confidence_and_shyness",
      message: "High confidence with high shyness resolves into confident ideas delivered with flustered affection.",
    });
  }
  if (traits.empathy <= 0.25 && traits.teasing >= 0.8) {
    warnings.push({
      code: "low_empathy_high_teasing",
      message: "Low empathy with high teasing enforces extra distress safety suppression so teasing pauses on sad/frustrated cues.",
    });
  }
  return warnings;
}

function selectHumourStyle(
  base: PersonalityProfile,
  secondary: PersonalityProfile | undefined,
  blended: TraitWeights,
  ratio: number,
): HumourStyle {
  if (blended.sarcasm >= 0.68 && blended.shyness >= 0.65) {
    return "witty";
  }
  if (blended.sarcasm >= 0.7) {
    return "dry";
  }
  if (blended.energy >= 0.88 && blended.playfulness >= 0.85) {
    return "chaotic";
  }
  if (blended.energy <= 0.35 && blended.warmth >= 0.75) {
    return "gentle";
  }
  if (secondary && ratio >= 0.5) {
    return secondary.humourStyle;
  }
  return base.humourStyle;
}

export class PersonalityMixer {
  /**
   * Mix a base profile with trait overrides and/or a secondary profile (ratio in [0, 1]).
   * Computes normalized weights, updates behavioural preferences coherently, and returns full composition diagnostics.
   */
  static mix(
    baseProfile: PersonalityProfile,
    options: {
      traitOverrides?: Partial<TraitWeights>;
      secondaryProfile?: PersonalityProfile;
      blendRatio?: number;
      customId?: string;
      customName?: string;
      customDisplayName?: string;
    } = {},
  ): {
    profile: PersonalityProfile;
    warnings: TraitConflictWarning[];
    compositionReport: MixCompositionReport;
  } {
    const ratio = clampUnit(options.blendRatio ?? 0.4, 0.4);
    const blended = {} as TraitWeights;

    for (const key of TRAIT_KEYS) {
      const baseVal = baseProfile.traits[key];
      const secVal = options.secondaryProfile ? options.secondaryProfile.traits[key] : baseVal;
      const mixed = baseVal * (1 - ratio) + secVal * ratio;
      const overrideVal = options.traitOverrides?.[key];
      blended[key] = clampUnit(overrideVal ?? mixed, mixed);
    }

    const warnings = validateTraitConflicts(blended);
    const id = (options.customId ?? `${baseProfile.id}_mixed`).trim().toLowerCase().replace(/[^a-z0-9_-]+/g, "_");
    const responseLength =
      blended.energy >= 0.75 || blended.expressiveness >= 0.82
        ? "expressive"
        : blended.energy <= 0.35 && blended.expressiveness <= 0.45
          ? "short"
          : baseProfile.responseLength;

    const mergedOpeners = Array.from(
      new Set([
        ...baseProfile.vocabularyPreferences.openers,
        ...(options.secondaryProfile?.vocabularyPreferences.openers.slice(0, 3) ?? []),
      ]),
    );

    const secInit = options.secondaryProfile?.conversationalInitiative ?? baseProfile.conversationalInitiative;
    const blendedInitiative = clampUnit(
      baseProfile.conversationalInitiative * (1 - ratio) + secInit * ratio * 0.8 + blended.curiosity * 0.2,
      baseProfile.conversationalInitiative,
    );

    const secResp = options.secondaryProfile?.emotionalResponsiveness ?? baseProfile.emotionalResponsiveness;
    const blendedResponsiveness = clampUnit(
      baseProfile.emotionalResponsiveness * (1 - ratio) + secResp * ratio * 0.75 + blended.empathy * 0.25,
      baseProfile.emotionalResponsiveness,
    );

    const humourStyleSelected = selectHumourStyle(baseProfile, options.secondaryProfile, blended, ratio);

    // If low empathy + high teasing conflict is present, lock distress safety flags on automatically
    const hasLowEmpathyHighTeasing = warnings.some((w) => w.code === "low_empathy_high_teasing");
    const behaviouralPreferences = {
      prioritizeEmpathyOnDistress:
        hasLowEmpathyHighTeasing ||
        baseProfile.behaviouralPreferences.prioritizeEmpathyOnDistress ||
        Boolean(options.secondaryProfile?.behaviouralPreferences.prioritizeEmpathyOnDistress),
      avoidTeasingWhenFrustrated:
        hasLowEmpathyHighTeasing ||
        baseProfile.behaviouralPreferences.avoidTeasingWhenFrustrated ||
        Boolean(options.secondaryProfile?.behaviouralPreferences.avoidTeasingWhenFrustrated),
      allowPlayfulBanter: baseProfile.behaviouralPreferences.allowPlayfulBanter,
      adaptToFamiliarity: baseProfile.behaviouralPreferences.adaptToFamiliarity,
      preferConciseRepliesWhenBusy: baseProfile.behaviouralPreferences.preferConciseRepliesWhenBusy,
    };

    const mixedProfile: PersonalityProfile = {
      ...baseProfile,
      schemaVersion: 2,
      id,
      name: options.customName ?? baseProfile.name,
      displayName: options.customDisplayName ?? baseProfile.displayName,
      traits: blended,
      conversationalInitiative: blendedInitiative,
      humourStyle: humourStyleSelected,
      emotionalResponsiveness: blendedResponsiveness,
      responseLength,
      vocabularyPreferences: {
        ...baseProfile.vocabularyPreferences,
        openers: mergedOpeners,
      },
      dialoguePatterns: {
        ...baseProfile.dialoguePatterns,
        questionProbability: clampUnit(
          baseProfile.dialoguePatterns.questionProbability * 0.65 + blended.curiosity * 0.3,
          0.35,
        ),
      },
      behaviouralPreferences,
      custom: true,
    };

    const dominantTraits = PersonalityMixer.summarizeDominantTraits(blended);
    const compatibilityScore = clampUnit(Math.max(0.35, 1 - warnings.length * 0.14), 0.85);
    const appliedOverrides = options.traitOverrides ? { ...options.traitOverrides } : {};
    const summaryParts = [
      `Base '${baseProfile.id}'`,
      options.secondaryProfile ? `+ '${options.secondaryProfile.id}' (${Math.round(ratio * 100)}%)` : null,
      Object.keys(appliedOverrides).length > 0
        ? `+ overrides(${Object.keys(appliedOverrides).join(",")})`
        : null,
      `-> dominant=[${dominantTraits.join(",")}], humour=${humourStyleSelected}, warnings=${warnings.length}`,
    ].filter(Boolean);

    const compositionReport: MixCompositionReport = {
      baseProfileId: baseProfile.id,
      secondaryProfileId: options.secondaryProfile?.id ?? null,
      blendRatio: ratio,
      dominantTraits,
      appliedOverrides,
      humourStyleSelected,
      compatibilityScore,
      warnings,
      summary: summaryParts.join(" "),
    };

    return { profile: mixedProfile, warnings, compositionReport };
  }

  static summarizeDominantTraits(traits: TraitWeights): TraitKey[] {
    return [...TRAIT_KEYS].sort((a, b) => traits[b] - traits[a]).slice(0, 3);
  }
}
