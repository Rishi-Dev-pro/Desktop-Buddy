/**
 * Phase 16B capability-gated motion dialogue realization for the 13 expansion characters.
 *
 * Original five companions never receive Demon Slayer motion traits. Unsupported capabilities
 * (such as fear_of_heights, centre_preference, dizzy_reaction, or attention_seeking) strictly
 * resolve to safe neutral/supported behaviour and cannot leak into character voice lines.
 */

import type {
  AnimationStateName,
  CharacterBehaviourConfig,
  CharacterIdentity,
  ContextSnapshot,
  EmotionalCategory,
  MotionDialogueContext,
  MoodState,
  PersonalityProfile,
  RelationshipState,
} from "../core/types.js";
import { scoreCandidateRepetition } from "../context/repetitionTracker.js";
import { sanitizeIdentityText } from "../response/identityRealizer.js";
import { hashPlanSeed } from "../response/responsePlanner.js";
import { interpolateTemplate } from "../response/voiceRealizer.js";

export interface RealizedMotionDialogue {
  text: string;
  emotion: EmotionalCategory;
  preferredAnimation: AnimationStateName;
  visualFeedback: string;
}

const MOTION_EVENT_SET = new Set<string>([
  "motion_pickup",
  "motion_gentle",
  "motion_fast",
  "motion_sudden_stop",
  "motion_repeated_drag",
  "motion_height_nervous",
  "motion_height_relief",
  "motion_position_preferred",
  "motion_position_uncomfortable",
  "motion_dizzy",
  "motion_recovery",
  "motion_attention_seek",
]);

export function isMotionDialogueEvent(eventType: string): boolean {
  return MOTION_EVENT_SET.has(eventType);
}

/** Strict capability matrix mirroring CharacterMotionProfile so dialogue never hallucinates unsupported traits. */
const TS_CAPABILITY_DEFAULTS: Readonly<
  Record<
    string,
    {
      fearOfHeights: boolean;
      attentionSeeking: boolean;
      centrePreference: boolean;
      cornerPreference: boolean;
      dizzyReaction: boolean;
      playfulMovement: boolean;
      embarrassmentResponse: boolean;
    }
  >
> = {
  shinobu: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: false,
    playfulMovement: false,
    embarrassmentResponse: false,
  },
  mitsuri: {
    fearOfHeights: false,
    attentionSeeking: true,
    centrePreference: true,
    cornerPreference: false,
    dizzyReaction: true,
    playfulMovement: true,
    embarrassmentResponse: false,
  },
  nezuko: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: false,
    playfulMovement: true,
    embarrassmentResponse: false,
  },
  giyu: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: true,
    dizzyReaction: false,
    playfulMovement: false,
    embarrassmentResponse: false,
  },
  tanjiro: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: false,
    playfulMovement: true,
    embarrassmentResponse: false,
  },
  obanai: {
    fearOfHeights: false,
    attentionSeeking: true,
    centrePreference: false,
    cornerPreference: true,
    dizzyReaction: false,
    playfulMovement: false,
    embarrassmentResponse: true,
  },
  yuki: {
    fearOfHeights: true,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: true,
    dizzyReaction: false,
    playfulMovement: false,
    embarrassmentResponse: true,
  },
  ginger: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: true,
    playfulMovement: true,
    embarrassmentResponse: false,
  },
  peppermint: {
    fearOfHeights: false,
    attentionSeeking: true,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: true,
    playfulMovement: true,
    embarrassmentResponse: false,
  },
  lumi: {
    fearOfHeights: true,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: true,
    dizzyReaction: false,
    playfulMovement: false,
    embarrassmentResponse: false,
  },
  holly: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: true,
    playfulMovement: true,
    embarrassmentResponse: false,
  },
  snowman: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: true,
    playfulMovement: true,
    embarrassmentResponse: false,
  },
  minecraft_steve: {
    fearOfHeights: false,
    attentionSeeking: false,
    centrePreference: false,
    cornerPreference: false,
    dizzyReaction: false,
    playfulMovement: false,
    embarrassmentResponse: false,
  },
};

const CHARACTER_MOTION_POOLS: Readonly<Record<string, Partial<Record<string, string[]>>>> = {
  shinobu: {
    motion_pickup: [
      "Oh? Where are we going, {user_name}?",
      "My, lifting me cleanly? I do appreciate a steady hand.",
      "Ara, relocating me for a better view?",
    ],
    motion_fast: [
      "My, how impatient. A little more gently, please.",
      "Ara ara... brisk winds today, {user_name}. Ease up a fraction.",
      "Careful now—grace tends to survive slower speeds better.",
    ],
    motion_sudden_stop: [
      "Well... that was abrupt.",
      "Oh? An unannounced halt, {user_name}?",
    ],
    motion_repeated_drag: [
      "Having fun rearranging the butterfly corner so many times?",
      "Testing my balance again, {user_name}? Steady now.",
    ],
    motion_gentle: [
      "Graceful, unhurried, and calm—that suits me.",
      "Such a pleasant, controlled glide.",
    ],
    motion_recovery: [
      "Much better.",
      "Poise restored. Now then, back to quiet company.",
    ],
  },
  mitsuri: {
    motion_pickup: [
      "EHHH?! Where are we going, {user_name}?!",
      "Waaah, picked up!! Keep holding steady!",
      "Yay—little field trip across the desktop?!",
    ],
    motion_gentle: [
      "Hehe, smooth sailing feels super nice!!",
      "Ooooh, floating around gently with you is so fun!",
    ],
    motion_fast: [
      "WAAAA!! Fast, fast!! Hang onto my ribbons!!",
      "Eek—super speedy!! Give me a second to catch my breath!",
    ],
    motion_dizzy: [
      "WAAAA! Slow down! My head is spinning!!",
      "Whoa-whoa-whoa, too fast—little dizzy stars over here!",
    ],
    motion_sudden_stop: [
      "Whoa!! Instant stop—nearly bounced right off my heels!",
      "Eep!! Brakes check!!",
    ],
    motion_repeated_drag: [
      "Hehe, zooming all over today, aren't we {user_name}?!",
      "You just wanted extra excuse to hold onto me, right~?",
    ],
    motion_position_preferred: [
      "Awww! I can see everything right here in the middle!",
      "Front-row center!! Best spot to cheer you on, {user_name}!",
    ],
    motion_position_uncomfortable: [
      "Aw... tucked way out in the corner? Don't forget I'm over here!",
      "So quiet out on the edge—visit me soon, okay?",
    ],
    motion_attention_seek: [
      "Heyyy! I want some attention too, {user_name}!",
      "Over here, over here~ just checking in for a quick hello!",
      "Been a quiet stretch—want a tiny cheer break together?",
    ],
    motion_recovery: [
      "Phew—world stopped spinning! Back to beaming right beside you!",
      "Okay, steady feet again! Ready whenever you are!",
    ],
  },
  nezuko: {
    motion_pickup: [
      "Mmph?! Where are we going, {user_name}?",
      "Hmm? Carrying me to a cozy new spot?",
    ],
    motion_gentle: [
      "Hmm~ Such a smooth, gentle float! Feels cozy!",
      "Mmph~ Swaying softly along beside you!",
    ],
    motion_fast: [
      "Mmph!! Whoa, so fast—careful of my sleeves!",
      "Hmm-mmm?! Breezy super-speed over here, {user_name}!",
    ],
    motion_sudden_stop: [
      "Mmph! Whew—that stop came out of nowhere!",
      "Hmm! Caught my balance with a tiny hop!",
    ],
    motion_repeated_drag: [
      "Hmm? Bouncing all around the desktop again, {user_name}?",
      "Mmph~ Playing desktop coaster right now?",
    ],
    motion_recovery: [
      "Mmph! All settled cleanly and feeling cozy again!",
      "Hmm~ Safe and snug right beside your desk!",
    ],
  },
  giyu: {
    motion_pickup: [
      "Where are we going?",
      "...Need me somewhere else?",
    ],
    motion_fast: [
      "Too fast.",
      "Please slow down.",
    ],
    motion_sudden_stop: [
      "Please be careful.",
      "...Abrupt.",
    ],
    motion_repeated_drag: [
      "Moving me repeatedly isn't necessary.",
      "Let's pick one quiet spot.",
    ],
    motion_position_preferred: [
      "...Quiet here. This corner works.",
      "Peaceful spot.",
    ],
    motion_position_uncomfortable: [
      "...Middle of the screen is rather exposed.",
      "Too bright right here.",
    ],
    motion_recovery: [
      "Settled.",
      "Calm again.",
    ],
  },
  tanjiro: {
    motion_pickup: [
      "Oh! Are we going somewhere, {user_name}?",
      "Up we go! Keeping steady balance here!",
    ],
    motion_gentle: [
      "Nice and smooth—great view from over here!",
      "Easy pace, {user_name}! Happy to check out another spot.",
    ],
    motion_fast: [
      "Whoa! A little slower, please!",
      "Steady there, {user_name}—sharp breeze at that speed!",
    ],
    motion_sudden_stop: [
      "Whoa—that surprised me!",
      "Steady feet! Caught myself just in time.",
    ],
    motion_repeated_drag: [
      "Exploring every pixel today, {user_name}?",
      "Haha, lots of scouting runs across the screen!",
    ],
    motion_recovery: [
      "This is a nice place.",
      "All balanced and ready right beside you!",
    ],
  },
  obanai: {
    motion_pickup: [
      "H-Hey! What are you doing?!",
      "Warn me before hoisting me around like that, {user_name}.",
    ],
    motion_fast: [
      "Careful! You're going too fast!",
      "Tch—stop flinging me across the desktop carelessly.",
    ],
    motion_sudden_stop: [
      "Hmph... clumsy stop.",
      "Don't jolt like that without warning.",
    ],
    motion_repeated_drag: [
      "You really have nothing better to do, {user_name}?",
      "Stop poking and dragging me every five seconds.",
    ],
    motion_position_preferred: [
      "Hmph. This spot is acceptable.",
      "Quiet out of the glare. Leave me here.",
    ],
    motion_position_uncomfortable: [
      "Why dump me dead-center where everything happens? Move me aside later.",
      "Tch. Far too conspicuous right here.",
    ],
    motion_attention_seek: [
      "I wasn't asking you to stay... idiot.",
      "Hmph. Don't act like I noticed you were quiet for a while.",
    ],
    motion_recovery: [
      "...Composed again. Mind your grip next time.",
      "Tch. Back to keeping calm watch.",
    ],
  },
  yuki: {
    motion_pickup: [
      "U-Um... where are we going, {user_name}?",
      "Oh—careful lifting me, please...",
    ],
    motion_gentle: [
      "Mmm... gentle movement feels like drifting snow.",
      "So soft and calm... thank you for moving gently.",
    ],
    motion_fast: [
      "W-Wait! Slow down please!",
      "Eep—too breezy, my fox tail can't keep up!",
    ],
    motion_height_nervous: [
      "That's... a little high up here...",
      "Ah... um, the top edge makes me nervous... could we go lower?",
    ],
    motion_height_relief: [
      "Phew... much calmer closer to the bottom.",
      "This is nice... thank you for setting me gently down.",
    ],
    motion_sudden_stop: [
      "Eep—little jolt!",
      "Ah... glad we stopped softly.",
    ],
    motion_repeated_drag: [
      "Um... feeling a bit tossed around right now...",
      "Could we rest in one cozy spot for a bit?",
    ],
    motion_position_preferred: [
      "Cozy down here... quiet like soft snow.",
      "This corner feels warm and safe.",
    ],
    motion_recovery: [
      "Settled peacefully again...",
      "This is nice...",
    ],
  },
  ginger: {
    motion_pickup: [
      "Wheeee! Where are we going, {user_name}?!",
      "Airborne cookie!! Let's roll!",
    ],
    motion_gentle: [
      "Cruise-control glide! Cozy cinnamon ride!",
      "Cruising nicely beside your apps!",
    ],
    motion_fast: [
      "HEY! I'm not a roller coaster!!",
      "Turbo sprinkles!! Watch the icing at those speeds!",
    ],
    motion_dizzy: [
      "WHOAAA—spinning like a merry-go-round cookie!!",
      "Everything's swirling like peppermint frosting!!",
    ],
    motion_sudden_stop: [
      "Whoa! Brakes!!",
      "Skid stop! Still in one crumbly piece!",
    ],
    motion_repeated_drag: [
      "Again?! Trying to shake off my sugar buttons?!",
      "Desktop sprint champion right here!",
    ],
    motion_recovery: [
      "New territory! Ready for action!",
      "Landed cleanly—crisp and cheerful!",
    ],
  },
  peppermint: {
    motion_pickup: [
      "Ooooh! A new adventure, {user_name}?",
      "Lift-off! Wings fluttering at full sparkle!",
    ],
    motion_gentle: [
      "Breezy smooth flight—love a scenic tour!",
      "Minty float mode activated!",
    ],
    motion_fast: [
      "MY WINGS! TOO FAST!",
      "Whoa-whoa—aerodynamics warning at max zoom!!",
    ],
    motion_dizzy: [
      "Swirling twintails! Total candy-cane spinout!!",
      "Dizzy sparkles everywhere—hit pause!!",
    ],
    motion_sudden_stop: [
      "Boop-halt! Wings folded right on cue!",
      "Snap stop! Nearly spun my ribbon off!",
    ],
    motion_repeated_drag: [
      "Touring EVERY corner of the monitor today, huh?!",
      "Zoom-zoom-zoom! Never sitting still!",
    ],
    motion_attention_seek: [
      "Psst! I have something neat to show you, {user_name}!",
      "Heyyy, tiny sparkle check-in over here!",
    ],
    motion_recovery: [
      "Perfect! New observation point!",
      "Twintails straightened—ready to watch the desk!",
    ],
  },
  lumi: {
    motion_pickup: [
      "Oh... are we moving, {user_name}?",
      "Softly drifting upward... I trust your pace.",
    ],
    motion_gentle: [
      "Gentle like evening snowfall... quite peaceful.",
      "Unrushed and weightless—thank you.",
    ],
    motion_fast: [
      "Please... a little more gently.",
      "Too brisk for soft wings... let us slow down.",
    ],
    motion_height_nervous: [
      "It's a little frightening up here...",
      "Quite high near the top... a lower spot would feel steadier.",
    ],
    motion_height_relief: [
      "Thank you. This is peaceful again.",
      "Lower and calmer—soft wings resting easy.",
    ],
    motion_sudden_stop: [
      "Ah... an unexpected stop.",
      "Letting my wings settle gently.",
    ],
    motion_repeated_drag: [
      "So much motion at once... may we rest soon?",
      "Let us find one serene corner together.",
    ],
    motion_position_preferred: [
      "Thank you. This is peaceful.",
      "A quiet lantern-lit corner—just right.",
    ],
    motion_position_uncomfortable: [
      "A touch busy right in the middle... quiet edges suit me nicely.",
      "I don't mind helping here, though calmer corners feel softer.",
    ],
    motion_recovery: [
      "Serene and balanced once more.",
      "Peaceful stillness beside you.",
    ],
  },
  holly: {
    motion_pickup: [
      "Adventure time, {user_name}!!",
      "Jingle-lift! Scouting the desktop frontier!",
    ],
    motion_gentle: [
      "Smooth trail ahead—loving the breeze!",
      "Trotting steadily along!",
    ],
    motion_fast: [
      "WHOA! My antlers!!",
      "Steady reins!! Too fast around that bend!",
    ],
    motion_dizzy: [
      "Bells ringing upside-down!! Head's spinning!",
      "Whoa—merry-go-round reindeer alert!!",
    ],
    motion_sudden_stop: [
      "Oops! *wobbles cleanly on landing*",
      "Whoa—hooves skidded right to a halt!",
    ],
    motion_repeated_drag: [
      "Haha, nonstop festive obstacle course!!",
      "What's over here? Now over there?!",
    ],
    motion_recovery: [
      "What's over here?",
      "Shook it off cleanly—bells still jingling!",
    ],
  },
  snowman: {
    motion_pickup: [
      "Wheee! Where are we going, {user_name}?",
      "Snowball flight!! Let's drift!",
    ],
    motion_gentle: [
      "Smooth snow-glide! Very jolly!",
      "Bouncing gently through crisp air!",
    ],
    motion_fast: [
      "WAAAA! My snowballs!!",
      "Too fast!! My carrot nose can't steer at this speed!",
    ],
    motion_dizzy: [
      "Blizzard spin!! Everything's snowy swirls!",
      "Wheee-oops—snowy spinout!!",
    ],
    motion_sudden_stop: [
      "Boing!!",
      "Plop! Caught myself in the snowdrift!",
    ],
    motion_repeated_drag: [
      "Haha! Rolling into an extra-big snowman!!",
      "Boing-boing across the whole screen!",
    ],
    motion_recovery: [
      "All stacked neatly again! Happy snow!",
      "Fluffed back up cleanly!",
    ],
  },
  minecraft_steve: {
    motion_pickup: [
      "New coordinates, {user_name}?",
      "Relocating base camp?",
    ],
    motion_gentle: [
      "Smooth transport. Coordinates steady.",
      "Clean travel pace—no blocks dropped.",
    ],
    motion_fast: [
      "Whoa! That's a bit too fast.",
      "High velocity detected—careful with the landing.",
    ],
    motion_sudden_stop: [
      "Movement terminated.",
      "Abrupt halt—holding steady position.",
    ],
    motion_repeated_drag: [
      "Lots of coordinate updates in a row.",
      "Pick a good spot and we can build from there.",
    ],
    motion_recovery: [
      "Good location.",
      "Grounded and oriented at new coordinates.",
    ],
  },
};

function resolveCapabilityGate(
  eventType: string,
  characterId: string,
  ctx?: MotionDialogueContext,
): string {
  const defaults = TS_CAPABILITY_DEFAULTS[characterId];
  if (!defaults) {
    // Original 5 companions or custom packs NEVER inherit Demon Slayer motion traits.
    return "click";
  }
  const caps = {
    fearOfHeights: ctx?.capabilities?.fearOfHeights ?? defaults.fearOfHeights,
    attentionSeeking: ctx?.capabilities?.attentionSeeking ?? defaults.attentionSeeking,
    centrePreference: ctx?.capabilities?.centrePreference ?? defaults.centrePreference,
    cornerPreference: ctx?.capabilities?.cornerPreference ?? defaults.cornerPreference,
    dizzyReaction: ctx?.capabilities?.dizzyReaction ?? defaults.dizzyReaction,
    preferredScreenPosition: ctx?.capabilities?.preferredScreenPosition ?? "no_preference",
  };

  if ((eventType === "motion_height_nervous" || eventType === "motion_height_relief") && !caps.fearOfHeights) {
    return "motion_recovery";
  }
  if (eventType === "motion_dizzy" && !caps.dizzyReaction) {
    return "motion_fast";
  }
  if (eventType === "motion_attention_seek" && !caps.attentionSeeking) {
    return "spontaneous_curious";
  }
  if (
    (eventType === "motion_position_preferred" || eventType === "motion_position_uncomfortable") &&
    !caps.centrePreference &&
    !caps.cornerPreference &&
    caps.preferredScreenPosition === "no_preference"
  ) {
    return "motion_recovery";
  }
  return eventType;
}

function resolveMotionAnimation(eventType: string): { emotion: EmotionalCategory; anim: AnimationStateName; visual: string } {
  switch (eventType) {
    case "motion_pickup":
      return { emotion: "surprised", anim: "happy", visual: "perk_up" };
    case "motion_fast":
    case "motion_dizzy":
      return { emotion: "surprised", anim: "excited", visual: "playful_hop" };
    case "motion_sudden_stop":
      return { emotion: "surprised", anim: "idle", visual: "" };
    case "motion_height_nervous":
      return { emotion: "concerned", anim: "sad", visual: "" };
    case "motion_height_relief":
    case "motion_position_preferred":
    case "motion_gentle":
      return { emotion: "happy", anim: "happy", visual: "warm_wave" };
    case "motion_position_uncomfortable":
    case "motion_repeated_drag":
      return { emotion: "shy", anim: "idle", visual: "" };
    case "motion_attention_seek":
      return { emotion: "playful", anim: "talking", visual: "warm_wave" };
    case "motion_recovery":
    default:
      return { emotion: "calm", anim: "idle", visual: "" };
  }
}

export function realizeMotionDialogueEvent(input: {
  eventType: string;
  behaviour: CharacterBehaviourConfig;
  profile: PersonalityProfile;
  characterIdentity?: CharacterIdentity;
  mood: MoodState;
  relationship: RelationshipState;
  context: ContextSnapshot;
  motionContext?: MotionDialogueContext;
  userName?: string;
  buddyDisplayName?: string;
  seed?: string | number;
}): RealizedMotionDialogue {
  const charId = input.behaviour.character_id;
  const effectiveType = resolveCapabilityGate(input.eventType, charId, input.motionContext);
  const cleanUser = sanitizeIdentityText(input.userName, 48) || "friend";
  const cleanBuddy =
    sanitizeIdentityText(input.characterIdentity?.displayName, 48) ||
    sanitizeIdentityText(input.buddyDisplayName, 48) ||
    input.behaviour.dialogue_identity.characterName;

  const values: Record<string, string> = {
    user_name: cleanUser,
    user_or_friend: cleanUser,
    buddy_name: cleanBuddy,
    mood: input.mood.mood,
  };

  const charPools = CHARACTER_MOTION_POOLS[charId] ?? {};
  const candidates =
    charPools[effectiveType] ??
    charPools.motion_recovery ??
    charPools.motion_pickup ?? [
      `Right beside you, ${cleanUser}.`,
    ];

  const avoidTokens = [
    ...input.behaviour.vocabulary_preferences.avoidPhrases,
    ...input.behaviour.forbidden_identity_claims,
  ]
    .map((p) => p.trim().toLowerCase())
    .filter((p) => p.length >= 2);

  const pool = Array.from(
    new Set(candidates.map((tpl) => interpolateTemplate(tpl, values).trim()).filter(Boolean)),
  ).filter((line) => {
    const low = line.toLowerCase();
    return !avoidTokens.some((tok) => low.includes(tok));
  });

  const safePool = pool.length > 0 ? pool : [`Keeping steady beside you, ${cleanUser}.`];
  let chosen = safePool[0]!;
  if (safePool.length > 1) {
    let bestScore = Number.POSITIVE_INFINITY;
    const tied: string[] = [];
    for (const cand of safePool) {
      const sc = scoreCandidateRepetition(cand, input.context.recentOutputs, input.context.repetition, null, false);
      if (sc < bestScore) {
        bestScore = sc;
        tied.length = 0;
        tied.push(cand);
      } else if (sc === bestScore) {
        tied.push(cand);
      }
    }
    const finalPool = tied.length > 0 ? tied : safePool;
    const seedKey = `motion:${charId}:${effectiveType}:${input.context.recentOutputs.length}:${input.seed ?? ""}`;
    chosen = finalPool[hashPlanSeed(seedKey, finalPool.length)]!;
  }

  const animInfo = resolveMotionAnimation(effectiveType);
  return {
    text: chosen.replace(/\s+/g, " ").trim(),
    emotion: animInfo.emotion,
    preferredAnimation: animInfo.anim,
    visualFeedback: animInfo.visual,
  };
}
