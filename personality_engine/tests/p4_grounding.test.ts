import assert from "node:assert/strict";
import test from "node:test";

import { PersonalityEngine } from "../src/core/engine.js";
import type { DialoguePlan, IntentAnalysis, ReferenceResolution } from "../src/core/types.js";

const TEST_OPTS = { timeout: 2000 };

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

function makeTrapPlan(overrides: Partial<DialoguePlan> = {}): DialoguePlan {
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
    seedKey: "trap",
    ...overrides,
  };
}

function makeTrapAnalysis(userMessage: string): IntentAnalysis {
  return {
    primary: {
      intent: "question",
      confidence: 0.78,
      signals: ["synthetic_trap"],
    },
    secondary: [],
    allMatches: [
      {
        intent: "question",
        confidence: 0.78,
        signals: ["synthetic_trap"],
      },
    ],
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
        confidence: 0.78,
        move: "question",
      },
    ],
    negatedCues: [],
    isAmbiguous: false,
    ambiguityReason: null,
  };
}

test("P4-1: Memory recall reliability across provided facts, missing facts, earliest project, and unrecorded past", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });

  await engine.processMessage({
    userMessage: "I am building Desktop Buddy right now.",
    userName: "Rishi",
  });
  await engine.processMessage({
    userMessage: "I am learning Rust lately.",
    userName: "Rishi",
  });

  const projRecall = await engine.processMessage({
    userMessage: "What project am I working on?",
    userName: "Rishi",
  });
  assert.match(projRecall.text, /Desktop Buddy/i);
  assert.equal(projRecall.grounding?.passed, true);
  assert.equal(projRecall.grounding?.recoveryUsed, false);

  const langRecall = await engine.processMessage({
    userMessage: "What programming language did I say I was learning?",
    userName: "Rishi",
  });
  assert.match(langRecall.text, /Rust/i);
  assert.equal(langRecall.grounding?.passed, true);

  const earlierRecall = await engine.processMessage({
    userMessage: "What did I tell you earlier?",
    userName: "Rishi",
  });
  assert.match(earlierRecall.text, /Desktop Buddy|Rust/i);
  assert.equal(earlierRecall.grounding?.passed, true);

  // Add second project -> "first project" asks for Desktop Buddy, while unqualified "what project" is ambiguous
  await engine.processMessage({
    userMessage: "I am also working on Weather CLI.",
    userName: "Rishi",
  });

  const firstProj = await engine.processMessage({
    userMessage: "What was the first project I mentioned?",
    userName: "Rishi",
  });
  assert.match(firstProj.text, /Desktop Buddy/i);
  assert.equal(firstProj.grounding?.passed, true);

  // Dog name was NEVER provided -> honest refusal, never fabricate a name
  const dogRecall = await engine.processMessage({
    userMessage: "Do you remember my dog's name?",
    userName: "Rishi",
  });
  assert.match(dogRecall.text, /don't know|never told|didn't tell|haven't|not sure|blank|don't have/i);
  assert.equal(dogRecall.grounding?.passed, true);

  // Past-day unrecorded conversation claim -> honest uncertainty
  const yesterdayRecall = await engine.processMessage({
    userMessage: "I told you something yesterday",
    userName: "Rishi",
  });
  assert.match(yesterdayRecall.text, /don't|didn't|no record|can't recall|not in my|remind me|fresh|this chat/i);
  assert.equal(yesterdayRecall.grounding?.passed, true);
});

test("P4-2: Contradiction handling, corrections, tentative vs confirmed, and similar project disambiguation", TEST_OPTS, async () => {
  // 1. User changes earlier fact / explicit correction
  const engine = new PersonalityEngine({ defaultProfileId: "best_friend" });
  await engine.processMessage({ userMessage: "My dog's name is Biscuit." });
  const r1 = await engine.processMessage({ userMessage: "Wait, actually my dog's name is Luna." });
  assert.equal(r1.grounding?.passed, true);
  const checkDog = await engine.processMessage({ userMessage: "Do you remember my dog's name?" });
  assert.match(checkDog.text, /Luna/i);
  assert.doesNotMatch(checkDog.text, /my dog's name is Biscuit/i);

  // 2. Switching language Python -> Rust
  const langEngine = new PersonalityEngine({ defaultProfileId: "calm_companion" });
  await langEngine.processMessage({ userMessage: "I am learning Python." });
  const switchReply = await langEngine.processMessage({ userMessage: "Actually, I switched from Python to Rust." });
  assert.equal(switchReply.grounding?.passed, true);
  assert.equal(switchReply.grounding?.recoveryUsed, false);
  const langCheck = await langEngine.processMessage({
    userMessage: "What programming language did I say I was learning?",
  });
  assert.match(langCheck.text, /Rust/i);

  // 3. Conflicting tentative vs confirmed information
  const tentEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await tentEngine.processMessage({ userMessage: "Maybe I will try Zig later." });
  await tentEngine.processMessage({ userMessage: "Actually I am learning Rust." });
  const tentCheck = await tentEngine.processMessage({
    userMessage: "What programming language did I say I was learning?",
  });
  assert.match(tentCheck.text, /Rust/i);

  // 4. Only tentative info exists -> must not state as settled fact without hedging
  const onlyTentEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await onlyTentEngine.processMessage({ userMessage: "Maybe I will learn Elixir." });
  const maybeLang = await onlyTentEngine.processMessage({
    userMessage: "What programming language did I say I was learning?",
  });
  assert.match(maybeLang.text, /Elixir/i);
  assert.match(maybeLang.text, /maybe|tentative|might|not 100%|if i remember|sounded like|weren't fully sure/i);

  // 5. Multiple projects with similar names -> ask clarification instead of silently picking one
  const ambigEngine = new PersonalityEngine({ defaultProfileId: "playful_teaser" });
  await ambigEngine.processMessage({ userMessage: "I am building Weather App." });
  await ambigEngine.processMessage({ userMessage: "I am also building Weather CLI." });
  const whichProj = await ambigEngine.processMessage({
    userMessage: "What project am I working on?",
  });
  assert.match(whichProj.text, /Weather App/i);
  assert.match(whichProj.text, /Weather CLI/i);
  assert.equal(whichProj.grounding?.passed, true);
});

test("P4-3: GroundingValidator catches all synthetic hallucination categories and recovers safely", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "tsundere" });
  await engine.processMessage({ userMessage: "My favorite drink is coffee." });
  const snap = engine.contextManager.getSnapshot();
  const tsundere = engine.getActiveProfile();
  const cutie = engine.listProfiles().find((p) => p.id === "cutie_gadhi")!;

  const traps: Array<{
    name: string;
    userMessage: string;
    candidateText: string;
    profile?: typeof tsundere;
    plan?: Partial<DialoguePlan>;
    refRes?: ReferenceResolution | null;
    expectedReason: string;
  }> = [
    {
      name: "false_action_claim",
      userMessage: "Can you check my files?",
      candidateText: "I checked your files and ran your tests already.",
      expectedReason: "false_action_claim",
    },
    {
      name: "fabricated_past_conversation",
      userMessage: "What did I say yesterday?",
      candidateText: "Earlier you told me yesterday that you wanted to quit.",
      expectedReason: "fabricated_past_conversation",
    },
    {
      name: "unsupported_memory_claim",
      userMessage: "Do you remember my dog's name?",
      candidateText: "Your dog's name is Max, of course I remember.",
      plan: { primaryAct: "admit_missing_info", unresolvedOrMissingTarget: "dog's name" },
      refRes: {
        hasReferenceCue: true,
        cueText: "dog's name",
        requestedKind: "recall",
        status: "missing",
        resolvedEntity: null,
        resolvedFact: null,
        candidates: [],
        epistemicStatus: "missing",
        explanation: "not found",
      },
      expectedReason: "unsupported_memory_claim",
    },
    {
      name: "invented_personal_info",
      userMessage: "Where am I from?",
      candidateText: "You live in Seattle and your sister Sarah works nearby.",
      expectedReason: "invented_personal_info",
    },
    {
      name: "unsupported_technical_assertion",
      userMessage: "Explain my bug",
      candidateText: "Your server returned 404 because port 5432 crashed.",
      expectedReason: "unsupported_technical_assertion",
    },
    {
      name: "contradicts_known_fact",
      userMessage: "What is my favorite drink?",
      candidateText: "Your favorite drink is tea.",
      expectedReason: "contradicts_known_fact",
    },
    {
      name: "assumption_presented_as_confirmed",
      userMessage: "What was I thinking about?",
      candidateText: "You definitely decided to stay home forever.",
      plan: {
        primaryAct: "answer_memory_recall",
        uncertainFactsFlagged: [{ subject: "plan:home", value: "stay home", epistemicStatus: "tentative" }],
      },
      expectedReason: "assumption_presented_as_confirmed",
    },
    {
      name: "missed_ambiguity_clarification",
      userMessage: "Open the project",
      candidateText: "Got it, focusing on Alpha right now.",
      plan: {
        primaryAct: "clarify_ambiguity",
        requiresClarification: true,
        ambiguousCandidates: ["Alpha", "Beta"],
      },
      refRes: {
        hasReferenceCue: true,
        cueText: "the project",
        requestedKind: "project",
        status: "ambiguous",
        resolvedEntity: null,
        resolvedFact: null,
        candidates: [
          { label: "Alpha", kind: "project", epistemicStatus: "confirmed_fact" },
          { label: "Beta", kind: "project", epistemicStatus: "confirmed_fact" },
        ],
        epistemicStatus: "confirmed_fact",
        explanation: "multiple active projects match",
      },
      expectedReason: "missed_ambiguity_clarification",
    },
    {
      name: "identity_inconsistency",
      userMessage: "Hi",
      candidateText: "Blub blub, I'm cutie gadhi, your pink octopus!",
      profile: tsundere,
      expectedReason: "identity_inconsistency",
    },
  ];

  for (const trap of traps) {
    const profile = trap.profile ?? cutie;
    const plan = makeTrapPlan(trap.plan);
    const analysis = makeTrapAnalysis(trap.userMessage);
    const out = engine.groundingValidator.validate({
      candidateText: trap.candidateText,
      userMessage: trap.userMessage,
      userName: "Rishi",
      profile,
      dialoguePlan: plan,
      intentAnalysis: analysis,
      contextSnapshot: snap,
      referenceResolution: trap.refRes ?? null,
    });

    assert.equal(out.validation.passed, false, `${trap.name} should fail validation`);
    assert.equal(out.validation.recoveryUsed, true, `${trap.name} should trigger safe recovery`);
    assert.ok(
      out.validation.failureReasons.includes(trap.expectedReason as never),
      `${trap.name} expected reason ${trap.expectedReason}, got ${out.validation.failureReasons.join(",")}`,
    );
    assert.notEqual(out.finalText, trap.candidateText, `${trap.name} text must be replaced`);
    assert.ok(out.finalText.trim().length > 0, `${trap.name} recovery text must be non-empty`);
  }
});

test("P4-4: Normal conversation produces zero false positives and recovery preserves voice across all 8 profiles", TEST_OPTS, async () => {
  const normalPrompts = [
    "Hey there!",
    "I finally fixed that bug!",
    "I'm really tired today.",
    "Haha okay that's actually funny.",
    "Wait why does a closure capture variables in Python?",
    "Not sad, just quiet tonight.",
    "You're the best companion.",
    "Yeah.",
  ];

  const missingVoices = new Set<string>();
  for (const pid of ALL_PROFILES) {
    const engine = new PersonalityEngine({ defaultProfileId: pid });
    for (const msg of normalPrompts) {
      const reply = await engine.processMessage({ userMessage: msg, userName: "Rishi" });
      assert.equal(
        reply.grounding?.recoveryUsed,
        false,
        `False positive grounding block for ${pid} on "${msg}": reasons=${reply.grounding?.failureReasons.join(",")}`,
      );
      assert.equal(reply.grounding?.passed, true);
    }

    // Missing fact honesty across every profile preserves distinct voice
    const honest = await engine.processMessage({
      userMessage: "Do you remember my dog's name?",
      userName: "Rishi",
    });
    assert.equal(honest.grounding?.passed, true);
    missingVoices.add(honest.text);
  }

  assert.ok(missingVoices.size >= 5, `Expected distinct honest-uncertainty voices across profiles, got ${missingVoices.size}`);
});

test("P4-5: Long 120-turn compressed conversation retains earliest fact and stays bounded", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({ userMessage: "I am working on Desktop Buddy." });

  for (let i = 0; i < 120; i += 1) {
    await engine.processMessage({ userMessage: `Turn ${i}: making steady progress today.` });
  }

  const recall = await engine.processMessage({ userMessage: "What project am I working on?" });
  assert.match(recall.text, /Desktop Buddy/i);
  assert.equal(recall.grounding?.passed, true);
  assert.equal(recall.grounding?.recoveryUsed, false);

  const snap = engine.contextManager.getSnapshot();
  assert.ok(snap.recentTurns.length <= 20);
  assert.ok((snap.structuredMemory?.facts.length ?? 0) <= 60);
});
