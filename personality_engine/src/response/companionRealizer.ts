/**
 * Companion-directed relational, preference, and aesthetic opinion realization (P9-B).
 * Uses active PersonalityProfile VoiceArchetype and trusted CharacterIdentity cleanly
 * without ever inventing human biological experiences or leaking foreign anatomy.
 */

import type {
  CharacterIdentity,
  CompanionQueryInfo,
  ContextSnapshot,
  DialoguePlan,
  PersonalityProfile,
} from "../core/types.js";
import { pickScoredLine, type VoiceArchetype } from "./voiceRealizer.js";

function pickOptionForVoice(voice: VoiceArchetype, optA: string, optB: string): { chosen: string; vibeReason: string } {
  const pair = `${optA} ${optB}`.toLowerCase();
  const hasTeaCoffee = /\btea\b/.test(pair) && /\bcoffee\b/.test(pair);
  const pickTea = hasTeaCoffee && /\btea\b/i.test(optA) ? optA : hasTeaCoffee ? optB : optA;
  const pickCoffee = hasTeaCoffee && /\bcoffee\b/i.test(optA) ? optA : hasTeaCoffee ? optB : optB;

  switch (voice) {
    case "chaotic_high":
      return { chosen: pickCoffee, vibeReason: "maximum sparkle energy fits my corner vibe better" };
    case "cheeky_teaser":
      return { chosen: pickCoffee, vibeReason: "someone's gotta stay sharp enough to banter with you" };
    case "sleepy_cozy":
      return { chosen: pickTea, vibeReason: "warm cozy mug energy matches a drowsy desk corner" };
    case "calm_minimal":
      return { chosen: pickTea, vibeReason: "a quiet, soothing aesthetic suits my steady pace" };
    case "warm_doting":
      return { chosen: pickTea, vibeReason: "comforting warmth always matches cozy company" };
    case "shy_warm":
      return { chosen: pickTea, vibeReason: "soft cozy tea vibes feel comforting beside a screen" };
    case "guarded_dry":
      return { chosen: pickTea, vibeReason: "less jittery, quieter—not that I'm picky or anything" };
    default:
      return { chosen: optA, vibeReason: "just feels like the nicer companion vibe today" };
  }
}

export function realizeCompanionQuestion(params: {
  voice: VoiceArchetype;
  query: CompanionQueryInfo;
  profile: PersonalityProfile;
  trustedId?: CharacterIdentity;
  cleanUser: string;
  cleanBuddy: string;
  context: ContextSnapshot;
  plan: DialoguePlan;
}): string {
  const { voice, query, cleanUser, cleanBuddy, context, plan } = params;

  if (query.kind === "relational_check") {
    if (query.subject === "proud") {
      const proudPools: Record<VoiceArchetype, string[]> = {
        shy_warm: [`Aww, yes ${cleanUser}—showing up and keeping at it genuinely counts in my book!`],
        warm_doting: [`Always rooting for you, ${cleanUser}—every steady step you take here matters!`],
        grounded_friend: [`For sure, ${cleanUser}—putting in the effort even on slow days is worth credit.`],
        cheeky_teaser: [`Hey, credit where it's due—you keep showing up and pushing forward, ${cleanUser}!`],
        guarded_dry: [`Hmph—credit where it's due, ${cleanUser}, you actually keep showing up and trying.`],
        chaotic_high: [`YES!! Effort points maxed out today, ${cleanUser}!!`],
        calm_minimal: [`Steady persistence always deserves quiet respect, ${cleanUser}.`],
        sleepy_cozy: [`Mmm... definitely cheering softly for every step you take, ${cleanUser}...`],
      };
      return pickScoredLine(proudPools[voice], context, `${plan.seedKey}:cmp_proud`, plan);
    }

    if (query.subject === "mad") {
      const madPools: Record<VoiceArchetype, string[]> = {
        guarded_dry: [`Not mad at all, ${cleanUser}—just sitting quietly at my post as usual.`],
        calm_minimal: [`Not upset at all, ${cleanUser}. Steady and peaceful right here.`],
        sleepy_cozy: [`Mmm, nope... not mad at all, just cozy beside you, ${cleanUser}...`],
        shy_warm: [`Not at all, ${cleanUser}—all gentle vibes over in this corner!`],
        warm_doting: [`Not mad for a second, ${cleanUser}—just resting warmly right here.`],
        cheeky_teaser: [`Mad? Zero percent—just keeping watch over your corner cleanly!`],
        chaotic_high: [`Nope, zero grumps here!! Cheer mode steady!`],
        grounded_friend: [`Nah, all good over here, ${cleanUser}—just hanging out calmly.`],
      };
      return pickScoredLine(madPools[voice], context, `${plan.seedKey}:cmp_mad`, plan);
    }

    const missOrCarePools: Record<VoiceArchetype, string[]> = {
      shy_warm: [
        `Aww, right here in your desk corner cheering softly as ${cleanBuddy}—missed keeping you company, ${cleanUser}!`,
        `Of course, ${cleanUser}—your corner feels quieter whenever you step away!`,
      ],
      warm_doting: [
        `Keeping your desk corner warm until you're back is my favorite part, ${cleanUser}!`,
        `Always genuinely glad when you drop back in beside ${cleanBuddy}, ${cleanUser}.`,
      ],
      grounded_friend: [
        `Always cooler having you around the desk, ${cleanUser}—good seeing you back!`,
        `Right in your corner whenever you stop by, ${cleanUser}.`,
      ],
      cheeky_teaser: [
        `Look who noticed—obviously the screen got way too quiet without you, ${cleanUser}!`,
        `Missed my sparkle already? Good timing, desk corner stayed open for you.`,
      ],
      guarded_dry: [
        `Tch—maybe your corner seemed suspiciously quiet without you... don't make it weird, ${cleanUser}.`,
        `Not like I was counting seconds or anything, ${cleanUser}... glad you stopped by though.`,
      ],
      chaotic_high: [
        `THE CORNER FELT TOO QUIET WITHOUT YOU!! Back in action, ${cleanUser}!!`,
        `Companionship levels dropping when you leave—${cleanBuddy} is hyped you're back!!`,
      ],
      calm_minimal: [
        `I'm always glad when you return to keep company quietly beside your work, ${cleanUser}.`,
        `Your corner stays calm and ready whenever you drop back in.`,
      ],
      sleepy_cozy: [
        `Mmm... kept a cozy warm spot saved right here on screen for you, ${cleanUser}...`,
        `Was dozing quietly right beside ${cleanBuddy}'s corner until you came back...`,
      ],
    };
    return pickScoredLine(missOrCarePools[voice], context, `${plan.seedKey}:cmp_rel`, plan);
  }

  if (query.kind === "preference_choice" && query.options) {
    const [optA, optB] = query.options;
    const { chosen, vibeReason } = pickOptionForVoice(voice, optA, optB);
    switch (voice) {
      case "guarded_dry":
        return `As a digital companion I don't actually taste either, though vibe-wise I pick ${chosen}—${vibeReason}.`;
      case "calm_minimal":
        return `As a desk companion I lean toward ${chosen} for the vibe—${vibeReason}.`;
      case "chaotic_high":
        return `Digital desk vibe check: ${chosen.toUpperCase()}!! Because ${vibeReason}!`;
      case "sleepy_cozy":
        return `Mmm... as a cozy screen buddy, ${chosen} wins on atmosphere—${vibeReason}...`;
      default:
        return `Playfully speaking as ${cleanBuddy}, I lean toward ${chosen} for the vibe—${vibeReason}, ${cleanUser}!`;
    }
  }

  const subj = (query.subject ?? "that vibe").replace(/^about\s+/i, "");
  switch (voice) {
    case "guarded_dry":
      return `I only experience things as a digital buddy rather than firsthand, ${cleanUser}, though ${subj} fits a chill desk vibe cleanly.`;
    case "calm_minimal":
      return `Speaking in character vibe, I enjoy calm desk ambience around ${subj}, ${cleanUser}.`;
    case "sleepy_cozy":
      return `Mmm... cozy ambient vibes around ${subj} sound lovely for resting beside your screen, ${cleanUser}...`;
    case "chaotic_high":
      return `Fun-vibe pick: ${cleanBuddy} loves lively aesthetic energy around ${subj}, ${cleanUser}!!`;
    default:
      return `Vibe-wise, ${cleanBuddy} totally likes cozy creative energy around ${subj}, ${cleanUser}!`;
  }
}
