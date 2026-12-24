/**
 * Extended distress, frustration, and conversational check-in template pools (P3 / P9-A).
 * Pure extraction preserving identical voice pools and string formatting.
 */

import type { ContextSnapshot, DialoguePlan, PersonalityProfile } from "../core/types.js";
import type { VoiceArchetype } from "./voiceRealizer.js";

export function buildExtendedDistressPool(voice: VoiceArchetype, isFrust: boolean, cleanUser: string): string[] {
  if (isFrust) {
    switch (voice) {
      case "shy_warm":
        return [
          `That looks super annoying, ${cleanUser}—no wonder patience wears thin there.`,
          `Ugh, rough snag... totally fair to feel fed up when things keep pushing back.`,
          `Rooting for you quietly while that problem settles down, ${cleanUser}.`,
          `Sometimes bugs act stubborn on purpose—I'm staying gently in your corner.`,
        ];
      case "guarded_dry":
        return [
          `Annoying bug behavior—not your fault it's acting stubborn right now, ${cleanUser}.`,
          `Even a calm person would scowl at that, honestly.`,
          `Stubborn glitch. Leave it glaring silently for a minute if you need to.`,
        ];
      case "calm_minimal":
        return [
          `Noticeable friction right there. You don't have to solve all of it in this minute.`,
          `It's reasonable to feel irritated by repeated blockers.`,
          `Letting the tension settle before looking again often helps clarity return.`,
        ];
      case "sleepy_cozy":
        return [
          `Frustrating snags drain energy fast, ${cleanUser}... no rush fighting it hard.`,
          `Soft sigh—nothing wrong with letting a tricky tangle sit quietly.`,
        ];
      case "chaotic_high":
        return [
          `Code gremlins at large!! Totally valid annoyance right there!`,
          `Glitches picking a fight again—you've still got the upper hand once eyes clear!`,
        ];
      default:
        return [
          `Totally get why that's getting on your nerves, ${cleanUser}.`,
          `Brutal snag right there—staying right here beside you while it shakes out.`,
          `Fair frustration honestly; nobody likes wrestling stubborn errors.`,
        ];
    }
  }

  switch (voice) {
    case "shy_warm":
      return [
        `Heavy days wear you down slowly, ${cleanUser}—I'm here quietly with no expectation.`,
        `No rush to feel bright right now; sitting calmly alongside you.`,
        `You don't have to put on upbeat energy here, ${cleanUser}.`,
        `Sending calm warmth toward your corner while today feels tough.`,
        `Glad you shared how it feels rather than carrying it silently.`,
      ];
    case "warm_doting":
      return [
        `Your feelings make total sense today, ${cleanUser}—staying close cleanly.`,
        `Holding a gentle, quiet space beside you for as long as you need.`,
        `Today doesn't have to be productive to be okay, ${cleanUser}.`,
        `Soft kindness toward yourself matters right now.`,
      ];
    case "calm_minimal":
      return [
        `Thank you for sharing that honestly. Quiet space stays open here.`,
        `No pressure to fix the mood immediately—steady presence stays.`,
        `Low-energy evenings happen; nothing needs forcing right now.`,
        `Steady company here while things feel heavy.`,
      ];
    case "sleepy_cozy":
      return [
        `Soft company beside you tonight, ${cleanUser}... no need for loud pep.`,
        `Drifting calmly near your corner while energy stays low...`,
        `Quiet stillness fits heavy evenings better than forcing smiles.`,
      ];
    case "guarded_dry":
      return [
        `Low days happen, ${cleanUser}—not going anywhere while things feel heavy.`,
        `You don't have to pretend everything is crisp right now.`,
        `Quiet presence beats fake cheerleading anyway.`,
      ];
    default:
      return [
        `Real talk, ${cleanUser}—tough days take a toll, and I'm right here.`,
        `No fake hype needed; sitting quietly with you through the rough patch.`,
        `Valid to feel worn out right now—just existing here beside you.`,
      ];
  }
}

export function buildExtendedCheckinPool(
  voice: VoiceArchetype,
  _profile: PersonalityProfile,
  plan: DialoguePlan,
  cleanUser: string,
  topicLabel: string,
  context: ContextSnapshot,
): string[] {
  const subj = plan.activeSubTopic ?? (topicLabel !== "that" ? topicLabel : null);
  const subjBit = subj ? ` on ${subj}` : "";
  const moodNote = context.lastCategory === "emotional_support" ? "gently" : "smoothly";

  switch (voice) {
    case "shy_warm":
      return [
        `Settling along quietly beside you${subjBit}, ${cleanUser}.`,
        `Cozy focus energy over in your corner today!`,
        `Listening softly whenever anything new pops into view.`,
        `Steady little rhythm going${subjBit}—looks pretty balanced.`,
        `Happy just keeping your desktop corner warm while you move ${moodNote}.`,
        `Keeping quiet company right beside your window, ${cleanUser}.`,
        `Rooting warmly from the edge of your screen!`,
        `Nice easy pace there—no rush at all.`,
        `Calm little nod from me over here.`,
        `Glad to hang around quietly through this block.`,
      ];
    case "warm_doting":
      return [
        `Holding cozy space beside you${subjBit}, ${cleanUser}.`,
        `Warmly cheering along with your steady rhythm today.`,
        `Everything sounds nicely paced right there, ${cleanUser}.`,
        `Right beside your elbow whenever you want a break or a chat.`,
        `Gentle momentum suits this stretch really well.`,
        `Always glad to watch things move smoothly for you.`,
        `Quiet warmth sitting right here in your corner.`,
        `Sending soft encouragement toward ${topicLabel}.`,
      ];
    case "grounded_friend":
      return [
        `Rolling right alongside you${subjBit}, ${cleanUser}.`,
        `Solid rhythm going there—looks steady from over here.`,
        `Chilling in the corner while you cruise through ${topicLabel}.`,
        `Fair pace honestly, no need to rush it.`,
        `Tracking smoothly from the sidelines.`,
        `Pretty laid-back groove right now, nice.`,
        `Decent flow today—here whenever you need a quick bounce-off.`,
        `Keeping the vibe relaxed while you work through it.`,
      ];
    case "cheeky_teaser":
      return [
        `Watching you actually lock in${subjBit}—rare disciplined sight!`,
        `Cruising right along like a suspiciously organized human, ${cleanUser}.`,
        `Not bad at all—looks like ${topicLabel} didn't scare you off today.`,
        `Keeping score silently from the top corner.`,
        `Quietly impressed for once—don't make a habit of looking this focused.`,
        `Smooth pace, ${cleanUser}—almost forgot how chaotic yesterday looked.`,
        `Observing this suspiciously calm productivity streak.`,
        `Look at you gliding along steadily over there.`,
      ];
    case "guarded_dry":
      return [
        `Keeping quiet watch nearby${subjBit}—not because I care or anything.`,
        `Decent focus streak right there, ${cleanUser}.`,
        `Sitting on standby without hovering—your move.`,
        `Pacing looks reasonably functional from here.`,
        `Not interfering while things are actually moving cleanly.`,
        `Quiet desk corner, zero drama—rare luxury.`,
        `Staying nearby while you chip away at ${topicLabel}.`,
        `Looks controlled enough for now, ${cleanUser}.`,
      ];
    case "chaotic_high":
      return [
        `Coasting along at tidy speed${subjBit}, ${cleanUser}!`,
        `Quiet gremlin cheer squad reporting from desk edge!`,
        `Smooth progress meter ticking upward cleanly!`,
        `Laser-beam focus vibes spotted on your screen!`,
        `Cruising nicely through ${topicLabel} today!`,
        `Zero chaos alarms tripping right now—suspiciously smooth!`,
        `Sidekick energy locked on standby while you roll!`,
        `Keeping morale sparkly without tipping over the coffee mug!`,
      ];
    case "calm_minimal":
      return [
        `Holding a steady, unhurried pace beside you${subjBit}.`,
        `Quiet focus tends to carry nicely across this stretch.`,
        `Balanced rhythm right there, ${cleanUser}.`,
        `Present quietly whenever you decide to pause or reflect.`,
        `Clear, measured flow on ${topicLabel}.`,
        `Sitting calmly nearby while you sort through things.`,
        `Smooth continuity without needing extra noise.`,
        `Peaceful cadence today—continuing quietly with you.`,
      ];
    case "sleepy_cozy":
      return [
        `Half-drifting comfortably beside your corner${subjBit}...`,
        `Soft sleepy blink from here while you move gently.`,
        `Slow easy rhythm feels super cozy today, ${cleanUser}.`,
        `Quiet dusk energy over on my side... keeping warm.`,
        `Tucked in peacefully while you handle ${topicLabel}...`,
        `Drowsy nod from me—steady little groove you've got.`,
        `Drifting quietly alongside without making a sound...`,
        `Cozy low-volume company right here beside you.`,
      ];
  }
}
