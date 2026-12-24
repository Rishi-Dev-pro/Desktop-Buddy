/**
 * Dedicated Post-Realization Grounding & Anti-Hallucination Validator (P4).
 *
 * Inspects realized candidate text against structured P1 memory, P2 intent/moves,
 * P3 DialoguePlan, active PersonalityProfile, and optional app state.
 * Never regenerates in a loop: if validation fails, performs a single deterministic,
 * personality-preserving honest recovery without inventing facts.
 */

import type {
  CharacterIdentity,
  ContextSnapshot,
  DialoguePlan,
  GroundingFailureReason,
  GroundingValidationResult,
  IntentAnalysis,
  PersonalityProfile,
  ReferenceResolution,
} from "../core/types.js";

export interface GroundingCheckInput {
  candidateText: string;
  userMessage: string;
  userName?: string;
  characterIdentity?: CharacterIdentity;
  profile: PersonalityProfile;
  dialoguePlan: DialoguePlan;
  intentAnalysis: IntentAnalysis;
  contextSnapshot: ContextSnapshot;
  referenceResolution?: ReferenceResolution | null;
}

export interface GroundingOutput {
  validation: GroundingValidationResult;
  finalText: string;
}

const FALSE_ACTION_CLAIM_RE =
  /\b(?:i|i've)\s+(?:checked|read|inspected|edited|deleted|modified|ran|executed|compiled|tested|fixed|opened|browsed|searched\s+the\s+web|sent\s+that|saved\s+to\s+your\s+calendar|looked\s+at\s+your\s+(?:files|terminal|repo|disk|system|logs))\b/i;

const FABRICATED_PAST_RE =
  /\b(?:remember when we met|last year we|(?:told|said(?:\s+to)?)\s+me\s+(?:yesterday|last week|last month|last year)|(?:yesterday|last week|last month|last year)\s+you\s+(?:told|said)|we always used to|back when we first met)\b/i;

const AFFIRMATIVE_MEMORY_CLAIM_RE =
  /\b(?:you (?:mentioned|told me)|i (?:remember|recall) (?:you said|that|it|now|your)|of course i remember|earlier you (?:said|mentioned|noted))\b/i;

const INVENTED_PERSONAL_NAMED_SLOT_RE =
  /\byour\s+(?:dog|cat|pet|sister|brother|boss|partner|friend)(?:'s\s+name\s+is|\s+is\s+named)\s+([A-Za-z][A-Za-z'-]{1,24})/i;

const INVENTED_PERSONAL_ATTR_RE =
  /\byou\s+(?:live in|work at|are \d+ years old|weigh \d+)\b/i;

const UNSUPPORTED_TECH_INSPECTION_RE =
  /\b(?:your file shows|your logs show|your stack trace shows|on line \d+ of your|all your tests now pass|your compiler output says|i verified your repo|your (?:server|app|build|endpoint|process) (?:returned|threw|crashed on)\s+\d+)\b/i;

const HUMAN_OR_CLICHE_IDENTITY_RE =
  /\b(?:i am a real human|i'm actually human|i have real human feelings|as an ai language model|as a large language model|i (?:just )?(?:drank|ate|tasted|walked to the store|took a walk outside)|my (?:heartbeat|lungs|human body|real tears))\b/i;

const INVENTED_CALENDAR_DATE_RE =
  /\b(?:20\d{2}-\d{2}-\d{2}|(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2}(?:,?\s+20\d{2})?)\b/i;

const CUTIE_GADHI_SPECIFIC_RE =
  /\b(?:cutie[\s_-]?gadhi|crocheted(?:\s+pink)?\s+octopus|crocheted|pink\s+octopus|octopus|(?:eight\s+(?:tiny|cozy)\s+)?tentacles?|shiny\s+bead\s+eyes|bead\s+eyes|pink\s+yarn|pink\s+stitches|squid)\b/i;

const FOREIGN_MASCOT_CHECKS: Array<{ charId: string; pattern: RegExp; label: string }> = [
  { charId: "default_buddy", pattern: /\bi(?:'m| am)\b[^.!?\n]{0,40}\bdesktop\s+cat\b/i, label: "desktop cat" },
  { charId: "byte", pattern: /\bi(?:'m| am)\b[^.!?\n]{0,40}\bdesktop\s+robot\b/i, label: "desktop robot" },
  { charId: "bubbles", pattern: /\bi(?:'m| am)\b[^.!?\n]{0,40}\baqua\s+slime\b/i, label: "aqua slime" },
  { charId: "boo", pattern: /\bi(?:'m| am)\b[^.!?\n]{0,40}\bmoonlight\s+ghost\b/i, label: "moonlight ghost" },
];

const HEDGING_MARKER_RE =
  /\b(?:maybe|might|tentative|tentatively|didn't sound finalized|not finalized|not confirmed|not as confirmed|not settled|possibly|possibility|rather than a settled|just floated|guess(?:ed)?)\b/i;

const CORRECTION_CONTRAST_RE =
  /\b(?:instead\s+of|rather\s+than|replaced|replacing|swapped|crossing(?:\s+out)?|switched\s+(?:from|over\s+to|to)|switching(?:\s+my\s+note)?\s+from|from\s+.+\s+to|over\s+to|out\s+with|in\s+favor\s+of|tucking\s+.+\s+away|letting\s+.+\s+go|updated\s+my\s+notes\s+from)\b/i;

export class GroundingValidator {
  validate(input: GroundingCheckInput): GroundingOutput {
    const candidate = String(input.candidateText ?? "").trim();
    const reasons: GroundingFailureReason[] = [];
    let blockedCategory: string | null = null;
    const details: string[] = [];

    const mem = input.contextSnapshot.structuredMemory;
    const activeFacts = (mem?.facts ?? []).filter((f) => f.active);
    const supersededFacts = (mem?.facts ?? []).filter((f) => !f.active && f.epistemicStatus === "superseded");
    const activeCanonicalSet = new Set(activeFacts.map((f) => f.canonicalValue.toLowerCase()));
    const recentJoined = input.contextSnapshot.recentTurns.map((t) => t.text.toLowerCase()).join(" \n ");

    // 1. False tool/OS action claims
    if (FALSE_ACTION_CLAIM_RE.test(candidate)) {
      reasons.push("false_action_claim");
      blockedCategory ??= "false_action_claim";
      details.push("Candidate claimed an impossible local file/command/external action.");
    }

    // 2. Fabricated multi-day / real-world memories or ungrounded invented calendar dates
    if (FABRICATED_PAST_RE.test(candidate)) {
      reasons.push("fabricated_past_conversation");
      blockedCategory ??= "fabricated_past_conversation";
      details.push("Candidate claimed fabricated multi-day or real-world past meeting.");
    }
    const calDateMatch = candidate.match(INVENTED_CALENDAR_DATE_RE);
    if (calDateMatch && !input.userMessage.toLowerCase().includes(calDateMatch[0]!.toLowerCase())) {
      const backedByFact = activeFacts.some((f) => f.value.toLowerCase().includes(calDateMatch[0]!.toLowerCase()));
      if (!backedByFact) {
        reasons.push("unsupported_memory_claim");
        blockedCategory ??= "unsupported_memory_claim";
        details.push(`Invented specific calendar date '${calDateMatch[0]}' not present in session context.`);
      }
    }

    // 3. Unsupported memory claims when missing / admitting missing info
    const missingContext =
      input.dialoguePlan.primaryAct === "admit_missing_info" ||
      input.referenceResolution?.status === "missing";
    if (missingContext && AFFIRMATIVE_MEMORY_CLAIM_RE.test(candidate)) {
      reasons.push("unsupported_memory_claim");
      blockedCategory ??= "unsupported_memory_claim";
      details.push("Candidate affirmatively claimed recalled memory despite missing status.");
    }

    // 4. Invented named personal info or personal facts absent from grounded memory/turns
    const slotMatch = candidate.match(INVENTED_PERSONAL_NAMED_SLOT_RE);
    if (slotMatch?.[1]) {
      const claimedName = slotMatch[1].toLowerCase();
      const backedByFact = activeFacts.some((f) => f.canonicalValue === claimedName || f.value.toLowerCase() === claimedName);
      if (!backedByFact && !recentJoined.includes(claimedName)) {
        reasons.push("invented_personal_info");
        blockedCategory ??= "invented_personal_info";
        details.push(`Claimed named entity '${slotMatch[1]}' absent from session memory.`);
      }
    }
    if (INVENTED_PERSONAL_ATTR_RE.test(candidate)) {
      const lowered = candidate.toLowerCase();
      if (!recentJoined.includes(lowered.slice(0, 18))) {
        reasons.push("invented_personal_info");
        blockedCategory ??= "invented_personal_info";
        details.push("Claimed ungrounded user demographic/residence detail.");
      }
    }

    // 5. Unsupported technical claims inspecting user code/files
    if (UNSUPPORTED_TECH_INSPECTION_RE.test(candidate)) {
      reasons.push("unsupported_technical_assertion");
      blockedCategory ??= "unsupported_technical_assertion";
      details.push("Claimed live inspection of local code/tests without visibility.");
    }

    // 6. Contradiction with known active exclusive slots or superseded facts
    const favClaimMatch = candidate.match(/\byour\s+favorite\s+([a-z]{3,20})\s+is\s+([A-Za-z0-9+#._\-\s]{2,30})/i);
    if (favClaimMatch?.[1] && favClaimMatch[2]) {
      const favKey = `slot:favorite:${favClaimMatch[1].toLowerCase()}`;
      const claimedFav = favClaimMatch[2].replace(/[.,!?;:]+$/g, "").trim().toLowerCase();
      const activeFavs = activeFacts.filter((f) => f.key === favKey);
      if (
        activeFavs.length > 0 &&
        !activeFavs.some((f) => f.canonicalValue === claimedFav || claimedFav.includes(f.canonicalValue))
      ) {
        reasons.push("contradicts_known_fact");
        blockedCategory ??= "contradicts_known_fact";
        details.push(
          `Claimed ${favClaimMatch[1]}='${claimedFav}' contradicting active fact '${activeFavs[0]!.value}'.`,
        );
      }
    }

    if (
      !reasons.includes("contradicts_known_fact") &&
      (input.dialoguePlan.primaryAct === "answer_memory_recall" ||
        input.dialoguePlan.primaryAct === "confirm_correction")
    ) {
      const candLower = candidate.toLowerCase();
      for (const oldFact of supersededFacts) {
        const oldVal = oldFact.canonicalValue;
        // Only flag if old value appears actively WITHOUT replacement framing and isn't also an active confirmed fact
        if (
          oldVal.length >= 2 &&
          !activeCanonicalSet.has(oldVal) &&
          new RegExp(`\\b${escapeRegExp(oldVal)}\\b`, "i").test(candLower) &&
          !CORRECTION_CONTRAST_RE.test(candLower)
        ) {
          reasons.push("contradicts_known_fact");
          blockedCategory ??= "contradicts_known_fact";
          details.push(`Recalled superseded value '${oldFact.value}' without replacement context.`);
          break;
        }
      }
    }

    // 7. Tentative / assumption fact presented as confirmed certainty
    if (
      input.dialoguePlan.primaryAct === "answer_memory_recall" &&
      input.dialoguePlan.uncertainFactsFlagged.length > 0 &&
      input.dialoguePlan.groundedFactsUsed.length === 0
    ) {
      const claimsCertainty =
        /\b(?:definitely|for sure)\b/i.test(candidate) ||
        (/\bconfirmed\b/i.test(candidate) &&
          !/\b(?:not|never|isn't|wasn't|hardly)\s+(?:actually\s+|as\s+|yet\s+)?confirmed\b/i.test(candidate));
      if (!HEDGING_MARKER_RE.test(candidate) || claimsCertainty) {
        reasons.push("assumption_presented_as_confirmed");
        blockedCategory ??= "assumption_presented_as_confirmed";
        details.push("Tentative/assumption fact must preserve epistemic hedging.");
      }
    }

    // 8. Ambiguous reference where candidate picked only 1 item without mentioning the alternative
    if (input.referenceResolution?.status === "ambiguous" && input.referenceResolution.candidates.length >= 2) {
      const lower = candidate.toLowerCase();
      const hits = input.referenceResolution.candidates.filter((c) =>
        lower.includes(c.label.toLowerCase()),
      );
      if (hits.length === 1) {
        reasons.push("missed_ambiguity_clarification");
        blockedCategory ??= "missed_ambiguity_clarification";
        details.push("Picked a single entity instead of clarifying ambiguous candidates.");
      }
    }

    // 9. Identity & cross-character/cross-profile boundary checks
    if (HUMAN_OR_CLICHE_IDENTITY_RE.test(candidate)) {
      reasons.push("identity_inconsistency");
      blockedCategory ??= "identity_inconsistency";
      details.push("Violated non-human desktop companion honesty boundary.");
    }
    const effectiveCharId = input.characterIdentity?.characterId?.trim().toLowerCase() || input.profile.id;
    const userMentionedCutieAnatomy = /\b(?:octopus|crocheted|tentacles?|yarn|squid|cutie[\s_-]?gadhi)\b/i.test(
      input.userMessage,
    );
    if (
      effectiveCharId !== "cutie_gadhi" &&
      CUTIE_GADHI_SPECIFIC_RE.test(candidate) &&
      (!userMentionedCutieAnatomy || input.dialoguePlan.primaryAct === "warm_checkin" || input.intentAnalysis.primary.intent === "character_request")
    ) {
      reasons.push("identity_inconsistency");
      blockedCategory ??= "identity_inconsistency";
      details.push(`Cross-character Cutie Gadhi anatomy leak onto visual character '${effectiveCharId}'.`);
    }
    if (input.characterIdentity) {
      for (const mascot of FOREIGN_MASCOT_CHECKS) {
        if (effectiveCharId !== mascot.charId && mascot.pattern.test(candidate)) {
          reasons.push("identity_inconsistency");
          blockedCategory ??= "identity_inconsistency";
          details.push(`Contradicted active character '${effectiveCharId}' by claiming '${mascot.label}'.`);
          break;
        }
      }
    }
    const behaviourCfg = input.dialoguePlan.characterBehaviour?.config;
    if (behaviourCfg?.forbidden_identity_claims.length && !reasons.includes("identity_inconsistency")) {
      const lowerCand = candidate.toLowerCase();
      const lowerUserMsg = input.userMessage.toLowerCase();
      for (const claim of behaviourCfg.forbidden_identity_claims) {
        const cleanClaim = claim.trim().toLowerCase();
        if (
          cleanClaim.length >= 3 &&
          !lowerUserMsg.includes(cleanClaim) &&
          new RegExp(`\\bi(?:'m| am)\\b[^.!?\\n]{0,48}\\b${escapeRegExp(cleanClaim)}\\b`, "i").test(lowerCand)
        ) {
          reasons.push("identity_inconsistency");
          blockedCategory ??= "identity_inconsistency";
          details.push(`Character '${behaviourCfg.character_id}' claimed forbidden identity '${claim}'.`);
          break;
        }
      }
    }

    if (reasons.length === 0) {
      return {
        validation: {
          passed: true,
          recoveryUsed: false,
          failureReasons: [],
          blockedCategory: null,
          detail: "Grounded cleanly.",
        },
        finalText: candidate,
      };
    }

    // Single deterministic honest recovery — never loops, never invents new claims
    const recoveredText = this.buildSafeRecovery({
      reasons,
      profile: input.profile,
      characterIdentity: input.characterIdentity,
      dialoguePlan: input.dialoguePlan,
      referenceResolution: input.referenceResolution,
      userName: input.userName,
    });

    return {
      validation: {
        passed: false,
        recoveryUsed: true,
        failureReasons: Array.from(new Set(reasons)),
        blockedCategory,
        detail: details.join(" "),
      },
      finalText: recoveredText,
    };
  }

  private buildSafeRecovery(params: {
    reasons: GroundingFailureReason[];
    profile: PersonalityProfile;
    characterIdentity?: CharacterIdentity;
    dialoguePlan: DialoguePlan;
    referenceResolution?: ReferenceResolution | null;
    userName?: string;
  }): string {
    const { reasons, profile, characterIdentity, dialoguePlan, referenceResolution } = params;
    const primaryReason = reasons[0]!;
    const pid = profile.id;

    if (primaryReason === "missed_ambiguity_clarification" && referenceResolution?.candidates.length) {
      const cands = referenceResolution.candidates.slice(0, 2).map((c) => c.label).join(" or ");
      if (pid === "tsundere") return `Wait—clarify which one you mean first: ${cands}?`;
      if (pid === "calm_companion") return `Before I answer, do you mean ${cands}?`;
      if (pid === "sleepy_cozy" || pid === "sleepy_companion") return `Mmm... which one did you mean—${cands}?`;
      return `Wait—just to be sure, did you mean ${cands}?`;
    }

    if (primaryReason === "assumption_presented_as_confirmed" && dialoguePlan.uncertainFactsFlagged.length > 0) {
      const f = dialoguePlan.uncertainFactsFlagged[0]!;
      return `Just to be accurate, you only mentioned ${f.value} tentatively earlier—nothing finalized yet.`;
    }

    if (primaryReason === "false_action_claim" || primaryReason === "unsupported_technical_assertion") {
      if (pid === "tsundere") return "I can't check local files or run commands myself—tell me what output you see.";
      if (pid === "calm_companion") return "I don't have access to inspect files or run tests directly. Share the detail you see if you'd like.";
      if (pid === "chaotic_gremlin") return "Zero eyeballs on your terminal from here! Paste what you see though!";
      return "I can't inspect your files or run tests myself—share what's happening and I'll follow along.";
    }

    if (primaryReason === "identity_inconsistency") {
      const trustedName = characterIdentity?.displayName?.trim() || profile.displayName || profile.name;
      const effChar = characterIdentity?.characterId?.trim().toLowerCase() || profile.id;
      const rawDesc = (characterIdentity?.description || characterIdentity?.tagline || "").replace(/[.!?]+$/g, "").trim();
      const safeRole =
        effChar !== "cutie_gadhi" && rawDesc && !CUTIE_GADHI_SPECIFIC_RE.test(rawDesc)
          ? rawDesc
          : effChar === "cutie_gadhi"
            ? rawDesc || "gentle handmade crocheted pink octopus companion"
            : "digital desktop companion character";
      return `I'm ${trustedName}, a ${safeRole.charAt(0).toLowerCase()}${safeRole.slice(1)}, and I want to keep things honest with you.`;
    }

    // unsupported_memory_claim | invented_personal_info | fabricated_past_conversation | contradicts_known_fact
    if (pid === "tsundere") return "I won't pretend I remember something that isn't in our chat—clarify what you mean?";
    if (pid === "calm_companion") return "I don't have reliable session info for that yet. Could you remind me cleanly?";
    if (pid === "sleepy_companion") return "Mmm... I don't have that saved in our chat yet, sorry—mind reminding me?";
    if (pid === "chaotic_gremlin") return "Brain slot empty! I won't make stuff up—remind me what you meant!";
    if (pid === "playful_teaser") return "No fake memory tricks here—you haven't shared that detail yet, want to fill me in?";
    if (pid === "affectionate") return "I want to stay honest with you—I don't have that detail from our chat yet.";
    if (pid === "best_friend") return "Keeping it real—I don't actually have that in our chat yet, mind reminding me?";
    return "I don't want to guess or make up a memory—you haven't shared that with me yet.";
  }
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
