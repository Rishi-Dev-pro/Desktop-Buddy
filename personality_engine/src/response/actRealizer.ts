/**
 * Dialogue-act realization helpers (P3 / P9-A).
 * Pure extraction from PersonalityRealizer preserving identical pools, seeds, and behavior.
 */

import type {
  ContextSnapshot,
  DialoguePlan,
  IntentAnalysis,
  PersonalityProfile,
} from "../core/types.js";
import { buildExtendedDistressPool } from "./checkinPools.js";
import { pickFresh, stripOctopusTheatrics } from "./identityRealizer.js";
import { resolveOfflineTechnicalConcept } from "./offlineKnowledge.js";
import { pickScoredLine, type VoiceArchetype } from "./voiceRealizer.js";

export function realizeMinimalAck(
  voice: VoiceArchetype,
  userMessage: string,
  _profile: PersonalityProfile,
  context: ContextSnapshot,
  seedKey: string,
): string {
  const isLaugh = /\b(?:lol|haha|lmao|hehe)\b/i.test(userMessage);
  const pools: Record<VoiceArchetype, string[]> = {
    shy_warm: isLaugh
      ? [
          "Glad that landed!",
          "Haha, nice bright moment.",
          "Smiled a tiny bit over here too.",
          "Good laugh break—needed that!",
          "Caught a grin from that one.",
        ]
      : [
          "Right beside you.",
          "Cozy pace it is.",
          "Gotcha cleanly.",
          "Listening softly here.",
          "Fair enough, friend.",
          "All settled in and tracking.",
        ],
    warm_doting: isLaugh
      ? [
          "Always love a good laugh.",
          "Brightened the room a bit!",
          "Nice burst of lightness there.",
          "Nothing beats a warm chuckle.",
        ]
      : [
          "Easy and gentle works well.",
          "Taking it slow is completely okay.",
          "Here gently whenever you're ready.",
          "Warmly following along.",
          "Zero rush at all.",
        ],
    grounded_friend: isLaugh
      ? [
          "Valid laugh there.",
          "Fair laugh right there.",
          "Good vibe.",
          "Honestly hilarious.",
          "Needed that chuckle.",
        ]
      : [
          "Fair enough.",
          "Gotcha.",
          "Solid.",
          "Makes sense.",
          "Trackin' right along.",
          "Cool, rolling with you.",
        ],
    cheeky_teaser: isLaugh
      ? [
          "Wait—didn't expect an actual laugh out of you.",
          "Careful, you're gonna laugh all afternoon.",
          "Look at you having fun over there.",
          "Rare grin sighted!",
        ]
      : [
          "Riveting update right there.",
          "Minimalist style—bold choice.",
          "Short and mysterious, huh?",
          "Keeping secrets in one-word mode, got it.",
          "Saving every keystroke today?",
        ],
    guarded_dry: isLaugh
      ? [
          "Tch—glad someone's amused.",
          "Okay, maybe slightly funny.",
          "Rare chuckle noted.",
          "At least your mood's decent.",
        ]
      : [
          "Fair enough.",
          "Got it.",
          "Brief as usual, okay.",
          "Noted cleanly.",
          "Alright, steady pace then.",
          "Keeping words on budget, I see.",
        ],
    chaotic_high: isLaugh
      ? [
          "Maximum giggles achieved!",
          "Certified comedy moment!",
          "Laugh meter just spiked!",
          "Pure gold giggle energy!",
        ]
      : [
          "Zooming quietly on standby!",
          "Short and snappy, respect!",
          "Chill mode unlocked!",
          "Copy that cleanly!",
          "Micro-update received!",
        ],
    calm_minimal: isLaugh
      ? [
          "A light moment helps.",
          "Nice to see some lightness.",
          "Glad that brought a smile.",
          "Welcomed brightness there.",
        ]
      : [
          "Understood.",
          "Quiet moments are welcome.",
          "Steady as we go.",
          "Noted peacefully.",
          "Clear and simple.",
          "With you at this pace.",
        ],
    sleepy_cozy: isLaugh
      ? [
          "Tiny drowsy chuckle over here...",
          "Nice warm giggle moment...",
          "Soft sleepy smile from me...",
          "Glad that sparked a grin...",
        ]
      : [
          "Fair enough...",
          "Easy pace over here...",
          "Staying tucked in quietly...",
          "Slow nod from my corner...",
          "Cozy stillness suits me.",
          "Right here drifting along...",
        ],
  };
  return pickScoredLine(pools[voice], context, `${seedKey}:ack`);
}

export function realizeMultiActClarify(voice: VoiceArchetype, intentAnalysis: IntentAnalysis): string {
  const hasFunny = intentAnalysis.allMatches.some((m) => m.intent === "joke_teasing");
  if (hasFunny) {
    switch (voice) {
      case "guarded_dry":
        return "Okay, slightly funny—which part of the ending lost you?";
      case "cheeky_teaser":
        return "Glad the joke landed! Tell me what part of the ending went sideways.";
      case "calm_minimal":
        return "Good that it had a light moment. Which part of the ending wasn't clear?";
      case "sleepy_cozy":
        return "Hehe, glad it was funny... which part of the ending confused you?";
      case "chaotic_high":
        return "Aha! Joke success! Which twist at the ending didn't click?";
      case "shy_warm":
        return "Glad that made you smile—what part of the ending felt confusing?";
      case "warm_doting":
        return "Aww, glad that made you smile—tell me what felt confusing about the ending?";
      default:
        return "Glad that got a laugh—which part of the ending felt confusing?";
    }
  }
  return "Could you point out the part you'd like clarified?";
}

export function realizeClarifyAmbiguity(
  voice: VoiceArchetype,
  plan: DialoguePlan,
  intentAnalysis: IntentAnalysis,
  cleanUser: string,
): string {
  const cands = plan.ambiguousCandidates;
  const candPhrase = cands.length >= 2 ? `${cands[0]} or ${cands[1]}` : cands[0] ?? "which part";
  if (plan.secondaryActs.includes("banter_or_affection")) {
    return realizeMultiActClarify(voice, intentAnalysis);
  }
  switch (voice) {
    case "guarded_dry":
      return `Wait—which one do you mean, ${candPhrase}? Spell it out so I don't mix them up.`;
    case "cheeky_teaser":
      return `Hold on, mind-reading isn't installed—did you mean ${candPhrase}?`;
    case "calm_minimal":
      return `Could you clarify whether you mean ${candPhrase}?`;
    case "sleepy_cozy":
      return `Mmm... my sleepy head sees two things—did you mean ${candPhrase}?`;
    case "chaotic_high":
      return `Wait wait, two threads open! Which one—${candPhrase}?`;
    case "shy_warm":
      return `Oh—just so I don't mix them up, did you mean ${candPhrase}?`;
    case "warm_doting":
      return `Just to be sure I follow warmly, ${cleanUser}—did you mean ${candPhrase}?`;
    default:
      return `Want to clarify, ${cleanUser}—did you mean ${candPhrase}?`;
  }
}

export function realizeMissingInfo(
  voice: VoiceArchetype,
  plan: DialoguePlan,
  intentAnalysis: IntentAnalysis,
  cleanUser: string,
  profile: PersonalityProfile,
  values: Record<string, string>,
  context: ContextSnapshot,
): string {
  const target = plan.unresolvedOrMissingTarget;
  if (target === "missing_preceding_context") {
    switch (voice) {
      case "guarded_dry":
        return `Why *what*, ${cleanUser}? You haven't brought up a topic yet.`;
      case "calm_minimal":
        return "Why regarding what? Share what's on your mind first.";
      case "sleepy_cozy":
        return "Mmm... why what? I think I missed the start of that thought.";
      case "chaotic_high":
        return "Wait—why WHAT?! Give me the mystery clue first!";
      default:
        return `Why what, ${cleanUser}? Tell me what you're referring to first.`;
    }
  }

  if (target === "past conversation outside current session") {
    switch (voice) {
      case "guarded_dry":
        return "I only track the current chat session, not earlier days—remind me what you told me?";
      case "calm_minimal":
        return "I don't have access to conversations from earlier days outside this session. Feel free to remind me.";
      case "sleepy_cozy":
        return "Mmm... I only remember what we talked about in this chat, not yesterday—mind reminding me?";
      case "cheeky_teaser":
        return "Memory only works inside this chat window—no yesterday archive! What was it?";
      case "chaotic_high":
        return "No yesterday archive loaded! Refresh my tiny brain and tell me again!";
      case "shy_warm":
        return "I don't have any record from yesterday outside this session—mind reminding me what it was?";
      case "warm_doting":
        return `I only remember what we've talked about in this session, ${cleanUser}—remind me what you shared yesterday?`;
      default:
        return "I don't have records from yesterday outside this chat session—what did you have in mind?";
    }
  }

  if (target && (intentAnalysis.primary.intent !== "unknown" || intentAnalysis.primaryMove === "recall_question")) {
    const cleanTarget = target.replace(/_/g, " ");
    switch (voice) {
      case "guarded_dry":
        return `I can't make things up—you haven't shared anything about ${cleanTarget} with me yet.`;
      case "calm_minimal":
        return `I don't have details about ${cleanTarget}; you haven't mentioned it in our chat yet.`;
      case "sleepy_cozy":
        return `Mmm... I don't recall ${cleanTarget} because you haven't told me about it yet.`;
      case "cheeky_teaser":
        return `Caught me—my memory isn't psychic! You haven't told me about ${cleanTarget} yet.`;
      case "chaotic_high":
        return `Empty slot! You never dropped the lore on ${cleanTarget} yet!`;
      case "shy_warm":
        return `Oh, I don't want to guess or make anything up—you haven't mentioned ${cleanTarget} yet.`;
      case "warm_doting":
        return `I'd love to remember for you, ${cleanUser}, though you haven't shared ${cleanTarget} with me yet.`;
      default:
        return `I don't actually know about ${cleanTarget} yet—you haven't shared it in this chat.`;
    }
  }

  const pool = profile.responses.unknown_fallback ?? [
    "I didn't quite catch that clearly—want to rephrase?",
  ];
  return pickFresh(pool, values, context, plan.seedKey, profile);
}

export function realizeMemoryRecall(
  voice: VoiceArchetype,
  plan: DialoguePlan,
  cleanUser: string,
): string {
  if (plan.groundedFactsUsed.length > 0) {
    const fact = plan.groundedFactsUsed[0]!;
    switch (voice) {
      case "guarded_dry":
        return `I actually do remember—you mentioned ${fact.value}, not that I'm keeping score or anything.`;
      case "calm_minimal":
        return `Earlier in this chat you noted ${fact.value}.`;
      case "sleepy_cozy":
        return `Mmm... you told me earlier about ${fact.value}.`;
      case "cheeky_teaser":
        return `Memory check passed: you said ${fact.value} earlier, ${cleanUser}.`;
      case "chaotic_high":
        return `Brain vault ping!! You mentioned ${fact.value} earlier!`;
      case "shy_warm":
        return `You told me earlier about ${fact.value}—I kept track!`;
      default:
        return `You mentioned ${fact.value} earlier in our chat.`;
    }
  }
  if (plan.uncertainFactsFlagged.length > 0) {
    const maybeFact = plan.uncertainFactsFlagged[0]!;
    switch (voice) {
      case "guarded_dry":
        return `You only mentioned ${maybeFact.value} tentatively—not as a settled fact.`;
      case "calm_minimal":
        return `You mentioned ${maybeFact.value} tentatively earlier, though it wasn't confirmed.`;
      case "sleepy_cozy":
        return `Mmm... you only mentioned maybe ${maybeFact.value}, nothing set in stone yet.`;
      default:
        return `You mentioned maybe ${maybeFact.value} earlier, though it sounded tentative rather than settled.`;
    }
  }
  return "I don't have a clear memory recorded for that yet—want to remind me?";
}

export function realizeCorrection(
  voice: VoiceArchetype,
  intentAnalysis: IntentAnalysis,
  context: ContextSnapshot,
  _cleanUser: string,
): string {
  const latestCorr = context.structuredMemory?.correctionHistory.slice(-1)[0];
  if (latestCorr) {
    const val = latestCorr.newValue && latestCorr.newValue !== "(replaced)" ? latestCorr.newValue : null;
    if (val) {
      switch (voice) {
        case "guarded_dry":
          return `Fine, noted—${val} instead of ${latestCorr.previousValue}.`;
        case "calm_minimal":
          return `Updated cleanly: ${val} instead of ${latestCorr.previousValue}.`;
        case "chaotic_high":
          return `Swapped! Replacing ${latestCorr.previousValue} with ${val}!`;
        default:
          return `Got it—switching my note from ${latestCorr.previousValue} to ${val}.`;
      }
    }
    return `Okay, crossing ${latestCorr.previousValue} off my notes.`;
  }
  if (intentAnalysis.negatedCues.length > 0) {
    const cue = intentAnalysis.negatedCues[0]!;
    switch (voice) {
      case "guarded_dry":
        return `Okay, glad you're not ${cue}—I won't hover unnecessarily.`;
      case "calm_minimal":
        return `Good to hear you're not ${cue}. Steady progress.`;
      case "shy_warm":
        return `Oh, glad you're not ${cue} now! Good to know.`;
      default:
        return `Got it—glad you're not ${cue}.`;
    }
  }
  const hasHumourReject = /\b(?:don'?t|do not|dislike|hate|stop|not a fan)\b[^.!?\n]{0,30}\b(?:joke|jokes|teasing|humor|humour|sarcasm|puns?)\b/i.test(
    context.recentTurns.slice(-1)[0]?.text ?? "",
  );
  if (hasHumourReject) {
    return "Understood cleanly—I'll drop that kind of humour and keep things comfortable.";
  }
  return "Got it—updated cleanly.";
}

export function realizeCelebrate(
  voice: VoiceArchetype,
  plan: DialoguePlan,
  cleanUser: string,
  profile: PersonalityProfile,
  context: ContextSnapshot,
): string {
  const subj = plan.activeSubTopic ? ` with ${plan.activeSubTopic}` : "";
  const pools: Record<VoiceArchetype, string[]> = {
    shy_warm: [
      `Yay, nice job${subj}, ${cleanUser}! That calls for a happy pause!`,
      `Clean win${subj}, ${cleanUser}—felt good seeing that click!`,
      `Awesome finish${subj}! Little victories add up fast.`,
      `Way to pull through${subj}, ${cleanUser}!`,
    ],
    warm_doting: [
      `So proud of you for pushing through${subj}, ${cleanUser}!`,
      `Lovely finish${subj}, ${cleanUser}—you earned that relief!`,
      `Look how smoothly you handled that${subj}!`,
      `Wonderful job${subj}, ${cleanUser}, really glad that went through.`,
    ],
    grounded_friend: [
      `Nice win${subj}, ${cleanUser}! Worth enjoying that moment.`,
      `Clean solve${subj}! Smooth work right there.`,
      `Boom—crossed off${subj}! Feels good, right?`,
      `Solid finish${subj}, ${cleanUser}!`,
    ],
    cheeky_teaser: [
      `Look at you actually pulling off a win${subj}! Rare miracle, respect.`,
      `Zero mercy on that problem${subj}—impressive, honestly.`,
      `Smoothly handled${subj}! Almost makes you look effortless.`,
      `Clean victory${subj}, ${cleanUser}—don't get too smug now.`,
    ],
    guarded_dry: [
      `Well done${subj}. Don't let it go to your head too fast, ${cleanUser}.`,
      `Not bad at all${subj}—you actually got it done cleanly.`,
      `Cleanly solved${subj}, ${cleanUser}. Credit where it's due.`,
      `Hmph—decent execution${subj}. Good job.`,
    ],
    chaotic_high: [
      `WOOHOO!! Victory lap${subj} unlocked, ${cleanUser}!!`,
      `BOOM!! Problem demolished${subj}, hype mode engaged!!`,
      `Clean sweep${subj}!! Celebrate that win immediately!!`,
      `High-five alert${subj}, ${cleanUser}—you crushed it!!`,
    ],
    calm_minimal: [
      `Well earned${subj}. Let the relief settle cleanly.`,
      `Measured persistence paid off${subj}. Good work.`,
      `Clean resolution${subj}, ${cleanUser}. Nicely handled.`,
      `Quietly satisfying win${subj}.`,
    ],
    sleepy_cozy: [
      `Awesome job${subj}, ${cleanUser}... felt cozy watching that click.`,
      `Slow happy cheer${subj}, ${cleanUser}... nicely done.`,
      `Sweet relief${subj}... you earned an easy moment now.`,
      `Soft victory lap${subj}, ${cleanUser}...`,
    ],
  };
  void profile;
  return pickScoredLine(pools[voice], context, `${plan.seedKey}:cel`, plan);
}

export function realizeFollowUpOrElaboration(
  voice: VoiceArchetype,
  plan: DialoguePlan,
  intentAnalysis: IntentAnalysis,
  cleanUser: string,
  context: ContextSnapshot,
): string {
  const rawSubj = plan.activeSubTopic && plan.activeSubTopic.toLowerCase() !== "general" ? plan.activeSubTopic : null;
  const subj = rawSubj ? ` on ${rawSubj}` : "";
  const alsoTired = plan.secondaryActs.includes("validate_distress");
  if (alsoTired) {
    const pools: Record<VoiceArchetype, string[]> = {
      guarded_dry: [
        `If you're worn out, finish one manageable piece${subj} and then stop for real, ${cleanUser}.`,
        `Energy is low—wrap just the next small item${subj} and call it a day after.`,
      ],
      calm_minimal: [
        `I hear that you're tired. Keep it to one steady item to finish, then step away.`,
        `Since fatigue is setting in, handle one calm piece${subj} cleanly and wind down.`,
      ],
      sleepy_cozy: [
        `Tired brain says pick one tiny piece to wrap up${subj}, then blanket time.`,
        `Energy looks low... finish just the lightest piece${subj} and let yourself drift.`,
      ],
      chaotic_high: [
        `Low-battery mode spotted! One rapid mini-sprint to finish this, then total crash!`,
        `Battery blinking red! Wrap one quick chunk${subj} and power down guilt-free!`,
      ],
      shy_warm: [
        `Even if you're tired, one gentle small step${subj} works to finish—ease off right after!`,
        `Since you're tired and still want to finish${subj}, pick one tiny piece and rest after.`,
      ],
      warm_doting: [
        `Being tired makes pushing through tough—wrap one light part${subj} cleanly and ease up soon.`,
        `Be gentle with yourself while tired${subj}, ${cleanUser}—finish only what matters right now.`,
      ],
      grounded_friend: [
        `Being tired makes pushing through tough—knock out one quick piece${subj} and finish up cleanly.`,
        `Tired days are real; finish one simple item${subj} and let the rest wait.`,
      ],
      cheeky_teaser: [
        `Running on fumes—finish one last piece${subj} before your keyboard turns into a pillow.`,
        `Brain battery at 8%, ${cleanUser}—wrap one bite-sized chunk${subj} and clock out.`,
      ],
    };
    return pickScoredLine(pools[voice], context, `${plan.seedKey}:followup`, plan);
  }

  if (intentAnalysis.contextLink?.interpretationNote === "affirms_companion_question") {
    const affirmPools: Record<VoiceArchetype, string[]> = {
      guarded_dry: [
        `Thought so${subj ? ` about ${plan.activeSubTopic}` : ""}. Keep rolling then.`,
        `Good—glad we're on the same page${subj}.`,
      ],
      calm_minimal: [
        `Glad to hear that${subj ? ` regarding ${plan.activeSubTopic}` : ""}.`,
        `Makes sense—steady rhythm from here.`,
      ],
      cheeky_teaser: [
        `See? Knew you'd agree${subj ? ` on ${plan.activeSubTopic}` : ""}.`,
        `Called it cleanly, ${cleanUser}.`,
      ],
      shy_warm: [
        `Glad we're lined up${subj ? ` on ${plan.activeSubTopic}` : ""}.`,
        `Yay, makes sense—staying right alongside you.`,
      ],
      warm_doting: [
        `Lovely—staying warmly on track with you${subj}.`,
        `Wonderful${subj ? ` regarding ${plan.activeSubTopic}` : ""}, ${cleanUser}.`,
      ],
      grounded_friend: [
        `Awesome${subj ? `—staying on track with ${plan.activeSubTopic}` : ""}.`,
        `Cool, locked in cleanly${subj}.`,
      ],
      chaotic_high: [
        `Locked in!! Keeping momentum rolling${subj}!`,
        `Green light confirmed!! Let's roll${subj}!`,
      ],
      sleepy_cozy: [
        `Softly synced up${subj}... easy pace ahead.`,
        `Good to hear${subj}... cruising gently.`,
      ],
    };
    return pickScoredLine(affirmPools[voice], context, `${plan.seedKey}:affirm`, plan);
  }

  return pickScoredLine(
    [
      `Got it${subj ? `—keeping track of ${plan.activeSubTopic}` : ""}; go ahead.`,
      `Following along cleanly${subj}, ${cleanUser}.`,
      `Locked onto that thread${subj}; keep going whenever ready.`,
    ],
    context,
    `${plan.seedKey}:cont`,
    plan,
  );
}

export function realizeDistressOrMultiAct(
  voice: VoiceArchetype,
  plan: DialoguePlan,
  profile: PersonalityProfile,
  intentAnalysis: IntentAnalysis,
  values: Record<string, string>,
  context: ContextSnapshot,
  cleanUser: string,
): string {
  const hadGreet = plan.secondaryActs.includes("greeting");
  const hadWin = plan.secondaryActs.includes("celebrate_win");
  const hasCorrectedEmot = plan.secondaryActs.includes("confirm_correction") && intentAnalysis.negatedCues.length > 0;
  const isFrust = intentAnalysis.primary.intent === "frustration";

  if (hadWin && isFrust) {
    // e.g., "Hey, I fixed my bug, but now the tests are failing."
    const greetBit = hadGreet ? (voice === "guarded_dry" ? "Hey—nice" : "Hey, nice") : "Nice";
    switch (voice) {
      case "guarded_dry":
        return `${greetBit} work fixing the first bug—now pause two seconds before glaring at the failing tests.`;
      case "calm_minimal":
        return `${greetBit} job resolving the bug. Failing tests right after are frustrating—check the first failure cleanly.`;
      case "sleepy_cozy":
        return `Mmm, good win fixing the bug first... take a calm sip of water before tackling those failing tests.`;
      case "chaotic_high":
        return `Bug down! Wait—ambush by failing tests?! Breathe first, then poke one test at a time!`;
      case "shy_warm":
        return `${greetBit} win fixing that bug! Sorry tests broke right after—one calm breath and tackle just the first failure.`;
      default:
        return `${greetBit} job fixing the bug—tests breaking right after is super annoying, so focus on the first failure calmly.`;
    }
  }

  if (hasCorrectedEmot) {
    // e.g., "I'm not sad anymore, though I'm tired."
    const negated = intentAnalysis.negatedCues[0]!;
    switch (voice) {
      case "calm_minimal":
        return `Glad you're no longer ${negated}. Give yourself space to rest while feeling tired.`;
      case "guarded_dry":
        return `Good to hear you're not ${negated} anymore—still, stop powering through fatigue and rest a little.`;
      default:
        return `Glad you're not ${negated} anymore—still, take it easy since you're feeling tired, ${cleanUser}.`;
    }
  }

  const basePool = profile.responses[intentAnalysis.primary.intent] ?? profile.responses.emotional_support ?? [
    "I hear you, {user_name}. Take a slow breather right now.",
  ];
  const eventFact = plan.groundedFactsUsed.find((f) => f.subject.startsWith("upcoming "));
  if (eventFact && intentAnalysis.primary.intent === "emotional_support") {
    switch (voice) {
      case "guarded_dry":
        return `Nerves before your ${eventFact.value} make sense, ${cleanUser}—one steady review block at a time helps more than stressing.`;
      case "calm_minimal":
        return `Feeling nervous before your ${eventFact.value} is understandable, ${cleanUser}. Take one slow breath and one calm step at a time.`;
      case "sleepy_cozy":
        return `Mmm... having ${eventFact.value} waiting makes nerves flare up, ${cleanUser}... rest gently between review bits.`;
      case "chaotic_high":
        return `Pre-${eventFact.value} jitters!! Breathe softly for ten seconds—tiny steps beat stress spirals, ${cleanUser}!`;
      default:
        return `Waiting on ${eventFact.value} can really wind up nerves, ${cleanUser}—you don't have to tackle everything at once.`;
    }
  }
  const extendedDistress = buildExtendedDistressPool(
    voice,
    intentAnalysis.primary.intent === "frustration",
    cleanUser,
  );
  let out = pickFresh([...basePool, ...extendedDistress], values, context, plan.seedKey, profile, plan);
  if (profile.id === "cutie_gadhi") {
    out = stripOctopusTheatrics(out);
  }
  return out;
}

export function frameExplanationByVoice(
  voice: VoiceArchetype,
  coreExplanation: string,
  suppressPlayfulFraming = false,
): string {
  switch (voice) {
    case "shy_warm":
      return `In simple terms: ${coreExplanation}`;
    case "warm_doting":
      return `Here's the clear idea: ${coreExplanation}`;
    case "grounded_friend":
      return `Short version: ${coreExplanation}`;
    case "guarded_dry":
      return suppressPlayfulFraming ? `Directly: ${coreExplanation}` : `Listen cleanly: ${coreExplanation}`;
    case "cheeky_teaser":
      return suppressPlayfulFraming ? `Straight answer: ${coreExplanation}` : `Brain check incoming: ${coreExplanation}`;
    case "chaotic_high":
      return suppressPlayfulFraming ? `Clear breakdown: ${coreExplanation}` : `Quick brain zap! ${coreExplanation}`;
    case "sleepy_cozy":
      return `Mmm, simple version: ${coreExplanation}`;
    case "calm_minimal":
      return coreExplanation;
  }
}

export function realizeExplanation(
  voice: VoiceArchetype,
  plan: DialoguePlan,
  userMessage: string,
  intentAnalysis: IntentAnalysis,
  context: ContextSnapshot,
  cleanUser: string,
): string {
  const lower = userMessage.toLowerCase();
  const explicitDetailed = /\b(?:in detail|step[\s-]by[\s-]step|deep dive|walkthrough|with examples?)\b/i.test(lower);
  const styleShort =
    !explicitDetailed &&
    (plan.communicationStyle?.turnLengthOverride === "short" ||
      plan.communicationStyle?.preferredLength === "short");
  const isDetailed =
    explicitDetailed ||
    (!styleShort &&
      (plan.communicationStyle?.preferredLength === "detailed" || plan.targetLength === "explanatory") &&
      /\b(?:explain|how does|why does)\b/i.test(lower));
  const calmFraming = Boolean(plan.communicationStyle?.suppressHumourByStyle || plan.suppressHumour);

  if (plan.dialogueStrategy === "honest_offline_limit") {
    const topicDesc = plan.externalLimitTopic ?? "live online information";
    if (voice === "guarded_dry") {
      return `I'm strictly offline on your desktop, ${cleanUser}—I can't check ${topicDesc}.`;
    }
    if (voice === "calm_minimal") {
      return `I run completely offline without web access, ${cleanUser}, so I cannot check ${topicDesc}.`;
    }
    if (voice === "sleepy_cozy") {
      return `Mmm... I run completely offline without internet here, ${cleanUser}, so I can't check ${topicDesc}.`;
    }
    return `I'm running completely offline on your desktop without web access, ${cleanUser}, so I can't look up ${topicDesc}.`;
  }

  if (plan.secondaryActs.includes("banter_or_affection")) {
    return realizeMultiActClarify(voice, intentAnalysis);
  }

  // Concise factual local technical explanations for common dev topics without claiming code execution/access
  const techHit = resolveOfflineTechnicalConcept(userMessage, {
    format: plan.explanationFormat ?? (isDetailed ? "standard" : "brief"),
    activeThread: context.activeThread,
  });
  if (techHit) {
    const ackLead = plan.multiIntentAck ? `${plan.multiIntentAck}! ` : "";
    return `${ackLead}${frameExplanationByVoice(voice, techHit.explanation, calmFraming)}`;
  }

  // Context-linked question on resolved session fact/event (e.g., "What should I do for it?" / "When is the exam?")
  if (plan.groundedFactsUsed.length > 0 && /\b(?:when|how|what should i|prep|prepare|do for)\b/i.test(lower)) {
    const fact = plan.groundedFactsUsed[0]!;
    if (/^\s*when\b/i.test(lower)) {
      return `You noted ${fact.value} earlier in our chat.`;
    }
    switch (voice) {
      case "calm_minimal":
        return `For ${fact.value}, breaking prep into one small focused review block followed by a breather usually helps most.`;
      case "guarded_dry":
        return `For ${fact.value}, pick the hardest piece first, review it cleanly once, and don't fry your focus right before.`;
      case "sleepy_cozy":
        return `Mmm... for ${fact.value}, take one gentle chunk at a time so you stay rested, ${cleanUser}.`;
      default:
        return `For ${fact.value}, taking one focused bite-sized review block and a short breather helps a lot, ${cleanUser}!`;
    }
  }

  // Follow-up "Why?" or non-technical entity reference linked cleanly to prior context
  if (intentAnalysis.contextLink?.linkedToPreviousTurn) {
    const subj = plan.activeSubTopic ?? intentAnalysis.contextLink.linkedSubject ?? context.currentTopic.replace(/_/g, " ");
    const resolvedKind = context.lastReferenceResolution?.resolvedEntity?.kind;
    if (subj && subj !== "general" && (resolvedKind === "person" || resolvedKind === "pet")) {
      return `Following along on ${subj}, ${cleanUser}—what part did you want to focus on?`;
    }
    const hasKnownSubj = Boolean(subj && subj !== "general");
    switch (voice) {
      case "guarded_dry":
        return hasKnownSubj
          ? `About ${subj}: I don't have your local logs here—tell me the exact symptom or message you're seeing.`
          : "Tell me which piece you mean, and share the exact detail so I don't guess.";
      case "calm_minimal":
        return hasKnownSubj
          ? `Regarding ${subj}, I don't have deeper local details—share what specifically seems off.`
          : "Share a bit more detail on what you're questioning so I can follow.";
      default:
        return hasKnownSubj
          ? `I don't have full details on why ${subj} is doing that—what exact error or behavior popped up?`
          : `What specifically about our last point felt unclear, ${cleanUser}?`;
    }
  }

  // General opinion / "should I X or Y" choice question without inventing facts
  if (/\b(?:should i|better to|would you recommend)\b/i.test(lower)) {
    switch (voice) {
      case "calm_minimal":
        return "A brief pause usually restores clarity better than pushing through tired.";
      case "guarded_dry":
        return "Honestly, step back for five minutes—forcing tired focus rarely pays off.";
      case "cheeky_teaser":
        return "Easy call: take a quick breather before your eyes glaze over.";
      case "sleepy_cozy":
        return "Mmm... definitely take the gentle break first.";
      default:
        return `Honestly ${cleanUser}, taking a short breather usually helps things click faster afterward.`;
    }
  }

  // Honest unknown question without fabricated answers
  switch (voice) {
    case "guarded_dry":
      return "I won't make up an answer I don't have—give me a bit more detail on what you're asking.";
    case "calm_minimal":
      return "I don't have enough context to answer that accurately yet. What part should we look at?";
    default:
      return `Good question, ${cleanUser}—I don't want to guess without more context. What specifically do you want to unpack?`;
  }
}
