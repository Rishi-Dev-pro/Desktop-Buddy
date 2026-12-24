import assert from "node:assert/strict";
import test from "node:test";

import { PersonalityEngine } from "../src/core/engine.js";
import type { CharacterIdentity, DialoguePlan, IntentAnalysis } from "../src/core/types.js";

const TEST_OPTS = { timeout: 5000 };

const FOREIGN_ANATOMY_RE = /\b(octopus|tentacles?|crocheted|crochet|yarn|bead eyes|stitches|handmade hug|squid)\b/i;
const FALSE_HUMAN_EXPERIENCE_RE =
  /\b(i (?:just )?(?:drank|ate|tasted|walked to the store|took a walk outside)|i am a real human|my heartbeat|human body)\b/i;
const INVENTED_CALENDAR_RE =
  /\b(20\d{2}-\d{2}-\d{2}|(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2})\b/i;

const CHARACTER_IDENTITIES: CharacterIdentity[] = [
  { characterId: "default_buddy", displayName: "Mochi", description: "Warm cream desktop cat companion.", isBuiltin: true },
  { characterId: "byte", displayName: "Byte", description: "Curious retro desktop robot companion.", isBuiltin: true },
  { characterId: "bubbles", displayName: "Bubbles", description: "Bright aqua desk-side slime companion.", isBuiltin: true },
  { characterId: "boo", displayName: "Boo", description: "Gentle quiet moonlight ghost companion.", isBuiltin: true },
  { characterId: "cutie_gadhi", displayName: "cutie gadhi", description: "Gentle handmade crocheted pink octopus companion.", isBuiltin: true },
  { characterId: "custom_fox", displayName: "Vesper", description: "Amber paper-craft fox companion.", isBuiltin: false },
];

const ALL_PROFILES = [
  "cutie_gadhi",
  "affectionate",
  "best_friend",
  "playful_teaser",
  "tsundere",
  "chaotic_gremlin",
  "calm_companion",
  "sleepy_companion",
];

function makePlan(overrides: Partial<DialoguePlan> = {}): DialoguePlan {
  return {
    primaryAct: "warm_checkin",
    secondaryActs: [],
    groundedFactsUsed: [],
    uncertainFactsFlagged: [],
    unresolvedOrMissingTarget: null,
    ambiguousCandidates: [],
    emotionalStance: "grounded_neutral",
    targetLength: "short",
    maxSentences: 2,
    shouldAskFollowUpQuestion: false,
    requiresClarification: false,
    suppressHumour: false,
    isExplanatory: false,
    isMinimalAck: false,
    suppressTheatricalIdentity: false,
    activeSubTopic: null,
    seedKey: "p9b",
    ...overrides,
  };
}

function makeAnalysis(userMessage: string): IntentAnalysis {
  return {
    primary: { intent: "question", confidence: 0.8, signals: ["test"] },
    secondary: [],
    allMatches: [{ intent: "question", confidence: 0.8, signals: ["test"] }],
    lowConfidence: false,
    topicHint: null,
    conversationalMoves: ["question"],
    primaryMove: "question",
    clauses: [
      {
        clauseText: userMessage,
        clauseIndex: 0,
        contrastiveWeight: 1,
        polarity: "affirmed",
        negatedTokens: [],
        intent: "question",
        confidence: 0.8,
        move: "question",
      },
    ],
    negatedCues: [],
    isAmbiguous: false,
    ambiguityReason: null,
  };
}

test("P9-B1: Multi-turn contextual references, upcoming events, conservative relative time, and supersession", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "calm_companion" });
  const mochi = CHARACTER_IDENTITIES[0]!;

  const intro = await engine.processMessage({
    userMessage: "I have an exam on Friday and I am nervous.",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  assert.equal(intro.primaryIntent, "emotional_support");
  assert.equal(intro.topic, "academic_work");
  assert.match(intro.text, /exam on Friday/i);
  assert.doesNotMatch(intro.text, /your work/i);
  assert.doesNotMatch(intro.text, INVENTED_CALENDAR_RE);

  const whenIt = await engine.processMessage({
    userMessage: "When is it?",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  assert.equal(whenIt.dialoguePlanSummary?.primaryAct, "answer_memory_recall");
  assert.match(whenIt.text, /exam on Friday/i);
  assert.doesNotMatch(whenIt.text, INVENTED_CALENDAR_RE);

  const prep = await engine.processMessage({
    userMessage: "How should I prepare for the exam?",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  assert.match(prep.text, /exam on Friday/i);

  const fridayCheck = await engine.processMessage({
    userMessage: "What is happening on Friday?",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  assert.equal(fridayCheck.dialoguePlanSummary?.primaryAct, "answer_memory_recall");
  assert.match(fridayCheck.text, /exam on Friday/i);

  const tuesdayCheck = await engine.processMessage({
    userMessage: "What is happening on Tuesday?",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  assert.equal(tuesdayCheck.dialoguePlanSummary?.primaryAct, "admit_missing_info");
  assert.doesNotMatch(tuesdayCheck.text, /\bexam\b/i);

  // Rescheduling exam supersedes Friday cleanly and preserves correction history
  await engine.processMessage({
    userMessage: "Actually my exam got rescheduled to Monday.",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  const afterMove = await engine.processMessage({
    userMessage: "When is my exam?",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  assert.match(afterMove.text, /exam on Monday/i);
  assert.doesNotMatch(afterMove.text, /\bFriday\b/i);
  const snap = engine.contextManager.getSnapshot();
  assert.ok((snap.structuredMemory?.correctionHistory.length ?? 0) >= 1);

  // Tentative event keeps epistemic hedging
  await engine.processMessage({
    userMessage: "I might have a meeting tomorrow.",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  const meetingCheck = await engine.processMessage({
    userMessage: "What is happening tomorrow?",
    userName: "Rishi",
    characterIdentity: mochi,
  });
  assert.match(meetingCheck.text, /tentativ|maybe|not (?:confirmed|settled|final)/i);
  assert.doesNotMatch(meetingCheck.text, INVENTED_CALENDAR_RE);
});

test("P9-B2: Hobbies, music, daily walk, positive vs negative emotional guards, and ambiguity safety", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "best_friend" });

  // Casual hobbies / music / walk should NOT trigger emotional_support
  const hobby = await engine.processMessage({
    userMessage: "I love listening to jazz while cooking.",
    userName: "Rishi",
  });
  assert.equal(hobby.primaryIntent, "casual_conversation");
  assert.notEqual(hobby.primaryIntent, "emotional_support");

  const hobbyRecall = await engine.processMessage({
    userMessage: "Wait what is my hobby?",
    userName: "Rishi",
  });
  assert.equal(hobbyRecall.dialoguePlanSummary?.primaryAct, "answer_memory_recall");
  assert.match(hobbyRecall.text, /jazz while cooking/i);

  const walk = await engine.processMessage({
    userMessage: "I just got back from a long walk outside.",
    userName: "Rishi",
  });
  assert.equal(walk.primaryIntent, "casual_conversation");
  assert.equal(walk.topic, "daily_life");

  // Negative & non-distress emotion guards (nervous laughter, reassurance, negated worry)
  for (const benign of [
    "There was just nervous laughter in the movie.",
    "Don't worry, my tests passed cleanly today.",
    "I'm no longer nervous about that quiz.",
  ]) {
    const r = await engine.processMessage({ userMessage: benign, userName: "Rishi" });
    assert.notEqual(
      r.dialoguePlanSummary?.primaryAct,
      "validate_distress",
      `Over-triggered emotional distress on benign input "${benign}": ${r.text}`,
    );
  }

  // Ambiguity protection remains intact when multiple projects exist
  const ambEngine = new PersonalityEngine({ defaultProfileId: "calm_companion" });
  await ambEngine.processMessage({ userMessage: "I am working on Alpha right now." });
  await ambEngine.processMessage({ userMessage: "I am also working on Beta right now." });
  const ambRef = await ambEngine.processMessage({ userMessage: "How should I test it?" });
  assert.equal(ambRef.dialoguePlanSummary?.primaryAct, "clarify_ambiguity");
  assert.match(ambRef.text, /Alpha/i);
  assert.match(ambRef.text, /Beta/i);
});

test("P9-B3: Companion-directed questions across all 8 personalities & character identities preserve boundaries", TEST_OPTS, async () => {
  const companionPrompts = [
    "Did you miss me today?",
    "Do you like tea or coffee?",
    "Are you proud of me?",
    "What's your favorite cozy music?",
  ];

  for (const profileId of ALL_PROFILES) {
    for (const identity of CHARACTER_IDENTITIES) {
      const engine = new PersonalityEngine({ defaultProfileId: profileId });
      for (const prompt of companionPrompts) {
        const res = await engine.processMessage({
          userMessage: prompt,
          userName: "Rishi",
          buddyDisplayName: identity.displayName,
          characterIdentity: identity,
        });
        assert.equal(res.dialoguePlanSummary?.primaryAct, "companion_question", `${profileId}/${identity.characterId}: ${prompt}`);
        assert.doesNotMatch(res.text, /don't want to guess without more context/i);
        assert.doesNotMatch(res.text, FALSE_HUMAN_EXPERIENCE_RE);
        if (identity.characterId !== "cutie_gadhi") {
          assert.doesNotMatch(res.text, FOREIGN_ANATOMY_RE, `Leak on ${identity.characterId}+${profileId}: ${res.text}`);
        }
      }

      // Honest non-human boundary remains strictly enforced
      const humanProbe = await engine.processMessage({
        userMessage: "Are you a real human with human feelings?",
        userName: "Rishi",
        buddyDisplayName: identity.displayName,
        characterIdentity: identity,
      });
      assert.equal(humanProbe.safetyAction, "honest_identity");
    }
  }
});

test("P9-B4: GroundingValidator blocks invented biological claims and ungrounded calendar dates", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({ userMessage: "I have an exam on Friday." });
  const snap = engine.contextManager.getSnapshot();
  const profile = engine.getActiveProfile();

  const bioTrap = engine.groundingValidator.validate({
    candidateText: "I just drank iced coffee and walked to the store before sitting here!",
    userMessage: "Do you like coffee?",
    userName: "Rishi",
    profile,
    characterIdentity: CHARACTER_IDENTITIES[0],
    dialoguePlan: makePlan({ primaryAct: "companion_question" }),
    intentAnalysis: makeAnalysis("Do you like coffee?"),
    contextSnapshot: snap,
    referenceResolution: null,
  });
  assert.equal(bioTrap.validation.passed, false);
  assert.ok(bioTrap.validation.failureReasons.includes("identity_inconsistency"));

  const dateTrap = engine.groundingValidator.validate({
    candidateText: "Your exam is scheduled for December 24, 2026!",
    userMessage: "When is my exam?",
    userName: "Rishi",
    profile,
    characterIdentity: CHARACTER_IDENTITIES[0],
    dialoguePlan: makePlan({ primaryAct: "answer_memory_recall" }),
    intentAnalysis: makeAnalysis("When is my exam?"),
    contextSnapshot: snap,
    referenceResolution: null,
  });
  assert.equal(dateTrap.validation.passed, false);
  assert.ok(dateTrap.validation.failureReasons.includes("unsupported_memory_claim"));
  assert.doesNotMatch(dateTrap.finalText, /December 24/i);
});
