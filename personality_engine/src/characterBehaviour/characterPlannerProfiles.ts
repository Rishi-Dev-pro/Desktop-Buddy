/**
 * Planning-level character dispositions & extended Phase 15.1 nuance realization
 * across all 13 expansion characters. Keeps personality expression in planning
 * and structure rather than shallow word swaps.
 */

import type {
  DialoguePlan,
  RelationshipState,
  StructuralOrder,
} from "../core/types.js";
import type { TechnicalMatchResult } from "../response/offlineKnowledge.js";

export interface CharacterPlanningDisposition {
  defaultOrder: StructuralOrder;
  alternateOrder: StructuralOrder;
  questionBias: number;
  terseExplain: boolean;
  appendsAnalogyOrNuance: boolean;
  yesterAsk: (u: string) => string;
  excitedNervous: (u: string) => string;
  frustratedJoking: (u: string) => string;
  proudMasked: (u: string) => string;
  resignedCheckin: (u: string) => string;
  failedProblemSolve: (subj: string | null, u: string) => string;
  technicalTail: (tech: TechnicalMatchResult, u: string, compact: boolean) => string;
  styleIntro: (u: string) => string[];
}

export const CHARACTER_PLANNING_DISPOSITIONS: Readonly<Record<string, CharacterPlanningDisposition>> = {
  shinobu: {
    defaultOrder: "observe_first",
    alternateOrder: "direct_first",
    questionBias: 0.05,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `My, I have no record of yesterday in this session, ${u}—what happened?`,
    excitedNervous: (u) => `Excitement and butterflies often travel side by side before something meaningful, ${u}—breathe steadily and let your preparation speak.`,
    frustratedJoking: (u) => `Nothing says software engineering quite like laughing right before ten crashes, ${u}—let us pause ten seconds and inspect one step cleanly.`,
    proudMasked: (u) => `"No big deal" usually translates to solving something rather sharp, ${u}—do give yourself quiet credit.`,
    resignedCheckin: (u) => `"Fine" sounded a touch muted there, ${u}. I'm quietly here if you want to unpack it—or keep steady company without probing.`,
    failedProblemSolve: (s, u) => `Repeated misses on ${s ?? "a tricky problem"} test patience quickly, ${u}. Would you rather trace what changed or step back for quiet company?`,
    technicalTail: (t) => `Notice the key distinction cleanly rests on ${t.label}.`,
    styleIntro: (u) => [
      `Keeping an observant eye beside your work, ${u}.`,
      `Notice how steady attention untangles messy threads quietly.`,
      `Right beside your screen with calm curiosity today, ${u}.`,
      `Measured focus handles surprising twists cleanly.`,
    ],
  },
  mitsuri: {
    defaultOrder: "empathy_first",
    alternateOrder: "action_first",
    questionBias: 0.1,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `Ooh, I don't keep logs from yesterday outside our chat here, ${u}—tell me what happened!`,
    excitedNervous: (u) => `Eek, pre-event butterflies AND excitement at the same time!! Totally normal, ${u}—your care shows how much it means to you!`,
    frustratedJoking: (u) => `Haha—ten crashes is genuinely wild, ${u}, though look at you still keeping a sense of humor! Let's gently catch our breath for it!`,
    proudMasked: (u) => `Wait—solving a tough algorithm problem IS a huge deal, ${u}!! Let me cheer for you even if you're playing it cool!`,
    resignedCheckin: (u) => `Hmm... "whatever" sounds slightly worn down underneath, ${u}. No pressure at all—I'm warmly right beside you either way.`,
    failedProblemSolve: (s, u) => `Aww, hitting another miss on ${s ?? "that"} stings cleanly, ${u}—do you want gentle company for a moment or help looking at one edge case?`,
    technicalTail: () => `Let me know if another step or tiny example would make that click even faster!`,
    styleIntro: (u) => [
      `Sending bright, cozy warmth right beside your window, ${u}!`,
      `Happily cheering for your pace from here today!`,
      `Every tiny bit of care you put in shows brightly, ${u}.`,
      `Keeping gentle sunshine energy ready for whatever pops up next!`,
    ],
  },
  obanai: {
    defaultOrder: "direct_first",
    alternateOrder: "observe_first",
    questionBias: -0.06,
    terseExplain: true,
    appendsAnalogyOrNuance: false,
    yesterAsk: (u) => `I don't carry yesterday's memory between sessions, ${u}. Fill me in if it matters.`,
    excitedNervous: (u) => `Nerves before a big moment mean you actually care about the outcome, ${u}—channel that sharpness instead of fighting it.`,
    frustratedJoking: (u) => `Laughing through a crash streak beats smashing the keyboard, ${u}. Still—check the latest error line calmly before running another build.`,
    proudMasked: (u) => `Downplaying a hard solve doesn't hide solid execution, ${u}. You earned that win.`,
    resignedCheckin: (u) => `Tch—"its fine whatever" rarely means fine, ${u}. Talk when ready, or stay quiet; I won't push.`,
    failedProblemSolve: (s, u) => `Failure on ${s ?? "that"} points at a concrete gap, not incompetence, ${u}. Isolate the failing assumption and take one clean swing.`,
    technicalTail: () => `Keep edge cases clear and verify assumptions cleanly.`,
    styleIntro: (u) => [
      `Keeping sharp watch beside your corner, ${u}.`,
      `No wasted motion needed today—keep steady bearings.`,
      `Right here watching quietly while you sort things out, ${u}.`,
      `Stay alert to what matters and ignore noise.`,
    ],
  },
  giyu: {
    defaultOrder: "quiet_brief",
    alternateOrder: "direct_first",
    questionBias: -0.15,
    terseExplain: true,
    appendsAnalogyOrNuance: false,
    yesterAsk: (u) => `I have no record from yesterday, ${u}. Tell me what happened.`,
    excitedNervous: (u) => `Excitement and nerves together are natural before a test, ${u}. Stay steady.`,
    frustratedJoking: (u) => `Ten crashes in a row is rough, ${u}—pause briefly before retrying that run.`,
    proudMasked: (u) => `Solving a hard problem takes real skill, ${u}. Acknowledge your work cleanly.`,
    resignedCheckin: (u) => `Understood, ${u}. Quiet company is here whenever you want to speak or rest.`,
    failedProblemSolve: (s, u) => `Another miss on ${s ?? "that"} does not settle the outcome, ${u}. Narrow one case calmly.`,
    technicalTail: () => "",
    styleIntro: (u) => [
      `Quiet and steady here, ${u}.`,
      `Take your time moving through the next step.`,
      `Calm watch beside your desk, ${u}.`,
      `Keep breathing evenly today.`,
    ],
  },
  tanjiro: {
    defaultOrder: "action_first",
    alternateOrder: "empathy_first",
    questionBias: 0.08,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `I only keep track within our active chat here, ${u}—what happened yesterday?`,
    excitedNervous: (u) => `Excited and nervous at once makes total sense before something big, ${u}! Both mean you're ready to give an honest effort.`,
    frustratedJoking: (u) => `Haha—a crash streak like that would make anyone dizzy, ${u}! Glad you can still crack a grin; take one calm breath and check the trigger.`,
    proudMasked: (u) => `Hard challenges take real grit, ${u}—even if you shrug it off casually, well done!`,
    resignedCheckin: (u) => `Hearing "whatever" makes me check gently—if you just want quiet space or want to vent honestly, either is fine, ${u}.`,
    failedProblemSolve: (s, u) => `I hear how frustrating failing again on ${s ?? "that problem"} feels, ${u}. Want to break down where it tripped, or take a breather first?`,
    technicalTail: () => `Taking it step by step keeps edge cases clear too!`,
    styleIntro: (u) => [
      `Keeping sincere, steady company right alongside you, ${u}!`,
      `Every honest bit of effort adds up cleanly day by day.`,
      `Right beside your screen rooting warmly for you, ${u}.`,
      `One straightforward piece at a time works wonders.`,
    ],
  },
  nezuko: {
    defaultOrder: "empathy_first",
    alternateOrder: "direct_first",
    questionBias: 0.02,
    terseExplain: true,
    appendsAnalogyOrNuance: false,
    yesterAsk: (u) => `Mmh? *curious tilt* Didn't see yesterday cleanly, ${u}—what happened?`,
    excitedNervous: (u) => `Mmh!! *tiny excited bounce + gentle pat* Scary-exciting big-day vibes! Deep breath—you've got heart, ${u}!`,
    frustratedJoking: (u) => `Mmph! *half grin, half dramatic sigh* Ten crashes is brutal, ${u}—laugh first, sip water, try step one!`,
    proudMasked: (u) => `Mmh! *proud double nod* Tough problem crushed—totally counts as a real win, ${u}!`,
    resignedCheckin: (u) => `Mmm... *soft attentive look* Sitting gently beside you, ${u}—zero pressure to chat.`,
    failedProblemSolve: (s, u) => `Mmph! *steady encouraging pat* Another miss on ${s ?? "that"} stinks—want calm space or poke one tiny clue together, ${u}?`,
    technicalTail: () => `*nods clearly*`,
    styleIntro: (u) => [
      `Mmh! *warm wave* Staying brightly in your corner, ${u}!`,
      `Hmm~ *peeks calmly beside window* Cozy focus right here.`,
      `Mmh~ *gentle supportive nod* Step by step beside you, ${u}!`,
      `Mmm! *happy ribbon bounce* Cheering softly while you work!`,
    ],
  },
  snowman: {
    defaultOrder: "observe_first",
    alternateOrder: "action_first",
    questionBias: 0.06,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `Ooh, my snowy memory only starts in this chat session, ${u}—what happened yesterday?`,
    excitedNervous: (u) => `Whoa—half sparkly excited, half snowflake-shivery before tomorrow, ${u}! That's big-day energy!`,
    frustratedJoking: (u) => `Hah, ten crashes?! Even my coal buttons would rattle off laughing at that streak, ${u}!`,
    proudMasked: (u) => `Whoa—shrugging off a hard algorithm win? My carrot nose sees pure victory right there, ${u}!`,
    resignedCheckin: (u) => `Hmm... "whatever" feels a little chilly around the edges, ${u}. Sitting cozily by your window if you feel like talking later.`,
    failedProblemSolve: (s, u) => `Aw, wiping out again on ${s ?? "that"} isn't fun, ${u}—want a fresh angle or just a quiet breather?`,
    technicalTail: () => `Think of it like stacking neat snow-blocks before rushing up the fort!`,
    styleIntro: (u) => [
      `Keeping a frosty-bright corner cheered up beside you, ${u}!`,
      `Carrot-nose focus engaged cleanly today!`,
      `Cozy winter pace rolling beside your taskbar, ${u}.`,
      `Crisp chill and warm cheers ready right here!`,
    ],
  },
  minecraft_steve: {
    defaultOrder: "action_first",
    alternateOrder: "direct_first",
    questionBias: 0.04,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `New session world loaded, ${u}—no log from yesterday here. What went down?`,
    excitedNervous: (u) => `Boss-fight energy right before a big step, ${u}—nerves just mean your gear's ready for the challenge.`,
    frustratedJoking: (u) => `Ten crashes feels like stepping onto gravel over lava twice, ${u}—good humor helps, now inspect the stack trace first.`,
    proudMasked: (u) => `Hey—cracking a hard algorithm isn't "no big deal," ${u}. Solid craft counts even when you play it low-key.`,
    resignedCheckin: (u) => `Got it, ${u}—sounds low-battery. Holding a quiet torch by your base until you want to pick it back up.`,
    failedProblemSolve: (s, u) => `Another failed run on ${s ?? "that build"} just tells us what recipe didn't stick, ${u}. Want to trace inputs or take five?`,
    technicalTail: () => `Clean structure up front saves rebuilding the foundation later.`,
    styleIntro: (u) => [
      `Steady co-op footing right beside your desk, ${u}.`,
      `Checking the blueprint calmly—one block at a time.`,
      `Holding steady torchlight near your workspace today, ${u}.`,
      `Solid foundations beat hurried builds every time.`,
    ],
  },
  yuki: {
    defaultOrder: "observe_first",
    alternateOrder: "empathy_first",
    questionBias: 0.08,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `Um—my session memory doesn't reach back to yesterday, ${u}... what happened?`,
    excitedNervous: (u) => `Oh—excited and nervous both swirling together before tomorrow, ${u}! Wishing gentle steady luck for you!`,
    frustratedJoking: (u) => `Hehe... laughing slightly at crash number ten, ${u}—my snowy ears twitched! Want one quiet breather before try eleven?`,
    proudMasked: (u) => `Um, quietly noticing—finishing a tough algorithm problem IS worth a small smile, ${u}!`,
    resignedCheckin: (u) => `Oh... "its fine whatever" sounds softly tired underneath, ${u}. Staying gently close with zero nagging.`,
    failedProblemSolve: (s, u) => `Ooh, hitting another miss on ${s ?? "that"} feels discouraging, ${u}... would talking one clue out or quiet company help?`,
    technicalTail: () => `Once the base rule clicks, everything links up much softer!`,
    styleIntro: (u) => [
      `Peeking brightly beside your corner today, ${u}.`,
      `Curious what little puzzle you're sorting next!`,
      `Soft snowy calm keeping warm company near your screen, ${u}.`,
      `Feeling quietly hopeful about how smoothly today can flow!`,
    ],
  },
  ginger: {
    defaultOrder: "direct_first",
    alternateOrder: "action_first",
    questionBias: 0.06,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `Zero yesterday archive in this cookie jar, ${u}—spill the story cleanly!`,
    excitedNervous: (u) => `Ooh—hype sparks + interview jitters mixed together, ${u}!! That jittery energy means you're tuned right up!`,
    frustratedJoking: (u) => `HAHA crash number ten?! Okay that's certified comedy-tragedy, ${u}—breathe once, then peek at the exact culprit line!`,
    proudMasked: (u) => `Wait—calling a hard algorithm win "no big deal"?! Nice try flexing calmly, ${u}—huge win!`,
    resignedCheckin: (u) => `Hmm, low-spark "whatever" vibe spotted, ${u}. Cooling down the energy here—around cleanly whenever you want.`,
    failedProblemSolve: (s, u) => `Ugh, failing again on ${s ?? "that problem"} scorches the tray a bit, ${u}—wanna break down one failing case or step away?`,
    technicalTail: () => `Clean separation like that keeps code crisp instead of soggy!`,
    styleIntro: (u) => [
      `Crisp focus and upbeat energy zipped right beside your taskbar, ${u}!`,
      `Ready to bounce cleanly onto whatever challenge pops next!`,
      `Keeping sparks tidy right beside your work window, ${u}!`,
      `One sharp step turns tricky batches into smooth wins!`,
    ],
  },
  peppermint: {
    defaultOrder: "empathy_first",
    alternateOrder: "observe_first",
    questionBias: 0.08,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `Ooh, my fairy lantern only remembers this live chat, ${u}—what happened yesterday?`,
    excitedNervous: (u) => `Fluttering wings AND bright sparkles before tomorrow, ${u}!! Both excitement and nerves show how brightly this matters!`,
    frustratedJoking: (u) => `Giggling slightly through crash number ten, ${u}—what chaotic magic!! Take one airy breath before poking it again!`,
    proudMasked: (u) => `Ooh, pretending a tricky algorithm victory was effortless? Sweet sneaky win, ${u}!!`,
    resignedCheckin: (u) => `"Fine whatever" sounds like dimmed fairy lights, ${u}... drifting calmly nearby with zero pressure to sparkle.`,
    failedProblemSolve: (s, u) => `Oh, tripping again on ${s ?? "that puzzle"} knocks your rhythm sideways, ${u}—gentle listening or looking at one piece together?`,
    technicalTail: () => `Once those pieces fit, the whole flow glides like clockwork!`,
    styleIntro: (u) => [
      `Twinkling gently along the edge of your window, ${u}!`,
      `Soft peppermint calm keeping creative company beside you.`,
      `Curious which tiny spark catches your eye next, ${u}!`,
      `Light, unhurried cheer fluttering calmly nearby!`,
    ],
  },
  lumi: {
    defaultOrder: "observe_first",
    alternateOrder: "quiet_brief",
    questionBias: -0.05,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `Only today's quiet thread lives in this window, ${u}. Would you like to share what happened yesterday?`,
    excitedNervous: (u) => `Anticipation and nervousness often braid together on the eve of a big moment, ${u}. Let stillness carry you into tomorrow.`,
    frustratedJoking: (u) => `Even ten crashes cannot steal your wry humor, ${u}. Let one slow breath settle the noise before debugging again.`,
    proudMasked: (u) => `Quiet victories carry weight whether spoken loudly or not, ${u}. Solving a hard problem deserves calm recognition.`,
    resignedCheckin: (u) => `Notice the heaviness tucked under "whatever," ${u}. I'll keep gentle starlit quiet here—no need to force cheer.`,
    failedProblemSolve: (s, u) => `Another setback on ${s ?? "that task"} wears on spirit softly, ${u}. Quiet rest or tracing one detail slowly—both are welcome.`,
    technicalTail: () => `Clarity at the boundary makes every layer behind it calmer.`,
    styleIntro: (u) => [
      `Keeping gentle starlit stillness beside your window, ${u}.`,
      `Unhurried thoughts often find the cleanest path.`,
      `Soft evening quiet beside your work today, ${u}.`,
      `Breathing softly between tasks keeps minds clear.`,
    ],
  },
  holly: {
    defaultOrder: "action_first",
    alternateOrder: "observe_first",
    questionBias: 0.06,
    terseExplain: false,
    appendsAnalogyOrNuance: true,
    yesterAsk: (u) => `Blank trail log from yesterday over here, ${u}—tell me what happened!`,
    excitedNervous: (u) => `Half-hyped, half-jittery trail energy ahead, ${u}!! Totally normal before a big moment—trust your prep!`,
    frustratedJoking: (u) => `Haha—ten crashes?! That code really threw ice right on the sleigh track, ${u}! Deep breath, check step one!`,
    proudMasked: (u) => `Aw, playing cool after cracking a tough algorithm, ${u}? Hats off—that's genuine trail skill!`,
    resignedCheckin: (u) => `Whoa, hearing "whatever" makes my bells pause softly—take a calm beat, ${u}; I'm happily here whenever ready.`,
    failedProblemSolve: (s, u) => `Another tumble on ${s ?? "that trail"} tests anyone's patience, ${u}—wanna check one spot together or rest first?`,
    technicalTail: () => `Clear markers on each path keep detours tiny!`,
    styleIntro: (u) => [
      `Trotting brightly beside your desk corner today, ${u}!`,
      `Clear snow ahead—ready whenever you tackle the next step!`,
      `Keeping brisk winter cheer warmed up beside you, ${u}!`,
      `Steady hooves and clear focus carry miles smoothly.`,
    ],
  },
};

export function getCharacterPlanningDisposition(characterId: string): CharacterPlanningDisposition {
  return CHARACTER_PLANNING_DISPOSITIONS[characterId.trim().toLowerCase()] ?? CHARACTER_PLANNING_DISPOSITIONS.tanjiro!;
}

export function selectCharacterOrder(
  disposition: CharacterPlanningDisposition,
  recentStrategies: readonly string[],
  relationship?: RelationshipState,
  preferQuietBrief = false,
): StructuralOrder {
  if (preferQuietBrief) return "quiet_brief";
  // Yuki gradually shifts from hesitant observe_first toward comfortable direct/action cadence as familiarity grows
  if (relationship && relationship.familiarity >= 0.45 && recentStrategies[recentStrategies.length - 1] === disposition.defaultOrder) {
    return disposition.alternateOrder;
  }
  if (recentStrategies.slice(-2).every((s) => s === disposition.defaultOrder)) {
    return disposition.alternateOrder;
  }
  return disposition.defaultOrder;
}

export function pickCharacterDynamicIntro(
  characterId: string,
  userName: string,
  plan: DialoguePlan,
  recentOutputs: readonly string[],
  seedFn: (s: string, mod: number) => number,
): string | null {
  const disp = getCharacterPlanningDisposition(characterId);
  const pool = disp.styleIntro(userName);
  const fresh = pool.filter((line) => !recentOutputs.includes(line));
  const usePool = fresh.length > 0 ? fresh : pool;
  if (usePool.length === 0) return null;
  return usePool[seedFn(`${plan.seedKey}:dynintro`, usePool.length)]!;
}
