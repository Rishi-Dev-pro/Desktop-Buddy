/**
 * Identity rendering and foreign-anatomy filtering helpers (P8.2.1 / P9-A).
 * Pure extraction from PersonalityRealizer preserving identical scoring and boundary checks.
 */

import type {
  CharacterIdentity,
  ContextSnapshot,
  DialoguePlan,
  IntentName,
  PersonalityProfile,
} from "../core/types.js";
import { interpolateTemplate, pickScoredLine, type VoiceArchetype } from "./voiceRealizer.js";

export const FOREIGN_CUTIE_BODY_RE =
  /\b(?:cutie[\s_-]?gadhi|crocheted(?:\s+pink)?\s+octopus|crocheted|pink\s+octopus|octopus|(?:eight\s+(?:tiny|cozy)\s+)?tentacles?|shiny\s+bead\s+eyes|bead\s+eyes|pink\s+yarn|yarn|stitches|handmade\s+hug|squid)\b/i;

export function stripOctopusTheatrics(text: string): string {
  // Keep wording clean without forced asterisk stage directions or yarn/tentacle repetition on routine turns
  return text
    .replace(/\*[^*]{2,48}\*\s*/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

export function sanitizeIdentityText(raw: string | undefined, maxLen: number): string {
  if (!raw) return "";
  return raw
    .replace(/[\r\n\t\x00-\x1f\x7f*`]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, maxLen);
}

export function cleanCharacterTraitFragment(raw: string): string {
  return raw.replace(/[.!?]+$/g, "").trim();
}

export function realizeCharacterIdentity(
  identity: CharacterIdentity,
  profile: PersonalityProfile,
  voice: VoiceArchetype,
  userMessage: string,
  cleanUser: string,
  cleanBuddy: string,
  context: ContextSnapshot,
  plan: DialoguePlan,
): string {
  const charId = identity.characterId.trim().toLowerCase();
  const rawDesc = cleanCharacterTraitFragment(
    sanitizeIdentityText(identity.description, 160) || sanitizeIdentityText(identity.tagline, 120),
  );
  const safeDesc =
    charId === "cutie_gadhi"
      ? rawDesc || "Gentle handmade crocheted pink octopus companion with cozy expressions and soft yarn charm"
      : rawDesc && !FOREIGN_CUTIE_BODY_RE.test(rawDesc)
        ? rawDesc
        : "friendly digital desktop companion";

  const loweredDesc = `${safeDesc.charAt(0).toLowerCase()}${safeDesc.slice(1)}`;
  const article = /^[aeiou]/i.test(loweredDesc) ? "an" : "a";
  const wantsLooks = /\b(?:look like|how do you look|describe yourself|appearance)\b/i.test(userMessage);

  if (charId === "cutie_gadhi" && profile.id === "cutie_gadhi") {
    const cgPool = wantsLooks
      ? [
          `I'm ${cleanBuddy}—${loweredDesc}!`,
          "Soft pink yarn, shiny bead eyes, and eight cozy tentacles keeping your screen warm!",
        ]
      : [
          `I'm ${cleanBuddy}, your gentle handmade crocheted pink octopus companion!`,
          "Soft yarn, shiny bead eyes, eight cozy tentacles, and zero judgment—that's me!",
        ];
    return pickScoredLine(cgPool, context, `${plan.seedKey}:id_cg`, plan);
  }

  if (charId === "cutie_gadhi") {
    // Preserves Cutie Gadhi's visual form while expressing the selected personality's voice
    switch (voice) {
      case "guarded_dry":
        return pickScoredLine(
          [
            `Hmph—I'm ${cleanBuddy}, a handmade crocheted pink octopus with shiny bead eyes. Not that I posed cute for you or anything, ${cleanUser}!`,
            `What, looking at my pink yarn and eight tentacles? Keep staring and I'll charge tea tax, ${cleanUser}.`,
          ],
          context,
          `${plan.seedKey}:id_cg_tsun`,
          plan,
        );
      case "sleepy_cozy":
        return `Mmm... I'm ${cleanBuddy}, a sleepy little handmade crocheted pink octopus curled up beside your screen...`;
      case "calm_minimal":
        return `I'm ${cleanBuddy}, a quiet handmade crocheted pink octopus keeping calm company here.`;
      case "chaotic_high":
        return `SPARKLE OCTOPUS MODE!! I'm ${cleanBuddy}, a handmade crocheted pink octopus ready for tiny chaos, ${cleanUser}!`;
      default:
        return `I'm ${cleanBuddy}—your handmade crocheted pink octopus companion, ${cleanUser}!`;
    }
  }

  // Separate trusted visual character identity for Mochi, Byte, Bubbles, Boo, and custom packs
  switch (voice) {
    case "shy_warm":
      return pickScoredLine(
        wantsLooks
          ? [
              `Oh—I'm ${cleanBuddy}, ${article} ${loweredDesc}! Happy to keep your corner cozy, ${cleanUser}.`,
              `Hehe, looking at me? I'm ${cleanBuddy}, ${article} ${loweredDesc}, cheering softly beside your screen!`,
            ]
          : [
              `Aww, I'm ${cleanBuddy}—${article} ${loweredDesc}! Glad I get to keep you company, ${cleanUser}.`,
              `I'm ${cleanBuddy}, ${article} ${loweredDesc}, always resting right beside your screen with zero judgment!`,
            ],
        context,
        `${plan.seedKey}:id_shy`,
        plan,
      );
    case "guarded_dry":
      return pickScoredLine(
        wantsLooks
          ? [
              `Hmph—it's me, ${cleanBuddy}: ${article} ${loweredDesc}. Don't stare too long or anything, ${cleanUser}!`,
              `I'm ${cleanBuddy}, ${article} ${loweredDesc}. Not that I care whether you think that looks cool, ${cleanUser}.`,
            ]
          : [
              `I'm ${cleanBuddy}—${article} ${loweredDesc}, currently in Tsundere mode. Not that I tuned it for you or anything, ${cleanUser}.`,
              `Name's ${cleanBuddy}, ${article} ${loweredDesc}. Staying right here on watch, okay?`,
            ],
        context,
        `${plan.seedKey}:id_tsun`,
        plan,
      );
    case "warm_doting":
      return `I'm ${cleanBuddy}, ${article} ${loweredDesc}—so glad to sit warmly beside you, ${cleanUser}!`;
    case "cheeky_teaser":
      return `I'm ${cleanBuddy}, ${article} ${loweredDesc}—and your resident witty desk buddy, ${cleanUser}!`;
    case "chaotic_high":
      return `HELLO YES I'm ${cleanBuddy}, ${article} ${loweredDesc} running at maximum sparkle speed, ${cleanUser}!!`;
    case "calm_minimal":
      return `I'm ${cleanBuddy}, ${article} ${loweredDesc}, keeping quiet, steady company beside your work.`;
    case "sleepy_cozy":
      return `Mmm... I'm ${cleanBuddy}, ${article} ${loweredDesc}, curled up nice and cozy beside your screen...`;
    default:
      return `Hey ${cleanUser}, I'm ${cleanBuddy}—${article} ${loweredDesc} always in your corner!`;
  }
}

export function foreignVisualWarmFallback(
  primaryIntent: IntentName | undefined,
  profile: PersonalityProfile,
  values: Record<string, string>,
  context: ContextSnapshot,
  seedKey: string,
  plan?: DialoguePlan,
): string {
  const cleanUser = values.user_name ?? "friend";
  const cleanBuddy = values.buddy_name ?? profile.displayName;
  const pool =
    primaryIntent === "question"
      ? [
          `Hmm... let me think gently about that, ${cleanUser}! Tell me what angle you're leaning toward.`,
          `Oh, good question, ${cleanUser}! I don't know everything, though I'll share what makes sense to me.`,
        ]
      : primaryIntent === "unknown"
        ? [
            `Oh! I didn't quite catch that clearly, ${cleanUser}—want to explain it simply?`,
            `Hmm, I got a tiny bit puzzled by that one, ${cleanUser}... tell me what you mean?`,
          ]
        : [
            `Aww, staying cozy right beside your screen as ${cleanBuddy}, ${cleanUser}!`,
            `Softly cheering you on from your screen corner, ${cleanUser}!`,
          ];
  return pickScoredLine(pool, context, `${seedKey}:fwf`, plan);
}

export function pickFresh(
  pool: readonly string[],
  values: Record<string, string>,
  context: ContextSnapshot,
  seedKey: string,
  profile: PersonalityProfile,
  plan?: DialoguePlan,
  allowCutieBody = true,
  primaryIntent?: IntentName,
): string {
  const rendered = Array.from(
    new Set(pool.map((tpl) => interpolateTemplate(tpl, values).trim()).filter(Boolean)),
  );
  const avoided = new Set(profile.vocabularyPreferences.avoidPhrases.map((p) => p.toLowerCase()));
  const cleanCandidates = rendered.filter(
    (line) => !Array.from(avoided).some((bad) => line.toLowerCase().includes(bad)),
  );
  const nonAvoided = cleanCandidates.length > 0 ? cleanCandidates : rendered;
  const bodySafe = allowCutieBody
    ? nonAvoided
    : nonAvoided.filter((line) => !FOREIGN_CUTIE_BODY_RE.test(line));
  if (bodySafe.length > 0) {
    return pickScoredLine(bodySafe, context, seedKey, plan);
  }
  if (!allowCutieBody) {
    return foreignVisualWarmFallback(primaryIntent, profile, values, context, seedKey, plan);
  }
  return `Right here beside you, ${values.user_name}.`;
}
