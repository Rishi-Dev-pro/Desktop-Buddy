import assert from "node:assert/strict";
import test from "node:test";

import { ConversationContextManager } from "../src/context/contextManager.js";
import { PersonalityEngine } from "../src/core/engine.js";
import { splitIntoClauses } from "../src/intent/clauseParser.js";
import { IntentAnalyzer } from "../src/intent/intentAnalyzer.js";

const TEST_OPTS = { timeout: 2000 };

test("P2-1: Negation, ceased states, boundary prohibitions, and double negations", TEST_OPTS, () => {
  const analyzer = new IntentAnalyzer();

  // Single negation cancels distress cleanly vs positive control
  const notSad = analyzer.analyze("I'm not sad.");
  assert.notEqual(notSad.primary.intent, "emotional_support");
  assert.ok(notSad.negatedCues.includes("sad"));
  assert.equal(notSad.primaryMove, "correction");

  const sad = analyzer.analyze("I'm really sad today.");
  assert.equal(sad.primary.intent, "emotional_support");

  // Boundary prohibition cancels teasing cleanly while preserving sarcastic humor control
  const dontTease = analyzer.analyze("Don't tease me.");
  assert.notEqual(dontTease.primary.intent, "joke_teasing");
  assert.equal(dontTease.primaryMove, "boundary_request");

  const sarcasticJoke = analyzer.analyze("Don't pretend you aren't secretly enjoying watching me struggle haha");
  assert.equal(sarcasticJoke.primary.intent, "joke_teasing");

  // Ceased negative emotion ("no longer frustrated") suppresses frustration
  const noLonger = analyzer.analyze("I'm no longer frustrated.");
  assert.notEqual(noLonger.primary.intent, "frustration");
  assert.ok(noLonger.negatedCues.includes("frustrated"));
  assert.equal(noLonger.primaryMove, "correction");

  // Double negation ("I don't dislike it", "Not bad!") stays positive/calm, never negative
  const doubleNeg = analyzer.analyze("I don't dislike it.");
  assert.equal(doubleNeg.primary.intent, "casual_conversation");
  assert.ok(doubleNeg.primary.confidence >= 0.55);
  assert.equal(doubleNeg.clauses[0]?.polarity, "double_negated");

  const notBad = analyzer.analyze("Not bad!");
  assert.equal(notBad.primary.intent, "casual_conversation");
  assert.notEqual(notBad.primary.intent, "emotional_support");
});

test("P2-2: Multi-act clause understanding preserves contrastive and secondary intents", TEST_OPTS, () => {
  const analyzer = new IntentAnalyzer();

  const fixedThenFail = analyzer.analyze("Hey, I fixed my bug, but now the tests are failing.");
  assert.equal(fixedThenFail.primary.intent, "frustration");
  assert.ok(fixedThenFail.clauses.length >= 3);
  assert.ok(fixedThenFail.allMatches.some((m) => m.intent === "greeting"));
  assert.ok(fixedThenFail.allMatches.some((m) => m.intent === "casual_conversation"));

  const tiredButDetermined = analyzer.analyze("I'm tired, but I still want to finish this.");
  assert.equal(tiredButDetermined.primary.intent, "casual_conversation");
  assert.ok(tiredButDetermined.secondary.some((m) => m.intent === "emotional_support"));
  assert.ok(tiredButDetermined.clauses.length === 2);

  const funnyButConfused = analyzer.analyze("That was funny, although I didn't understand the ending.");
  assert.ok(
    funnyButConfused.allMatches.some((m) => m.intent === "joke_teasing"),
    "Must retain joke_teasing from first clause",
  );
  assert.ok(
    funnyButConfused.allMatches.some((m) => m.intent === "question"),
    "Must retain clarification question from second clause",
  );
  assert.ok(funnyButConfused.conversationalMoves.includes("clarification_request"));
});

test("P2-3: Conversational move detection covers all 7 discourse moves accurately", TEST_OPTS, () => {
  const analyzer = new IntentAnalyzer();

  assert.equal(analyzer.analyze("yeah").primaryMove, "acknowledgment");
  assert.equal(analyzer.analyze("nothing").primaryMove, "acknowledgment");
  assert.equal(analyzer.analyze("Actually I switched from Python to Rust").primaryMove, "correction");
  assert.equal(analyzer.analyze("What did I say earlier?").primaryMove, "recall_question");
  assert.equal(analyzer.analyze("Wait what do you mean by that?").primaryMove, "clarification_request");
  assert.equal(analyzer.analyze("Anyway, let's talk about tea instead").primaryMove, "topic_change");

  // Context-backed elaboration on resolved P1 reference
  const ctx = new ConversationContextManager();
  ctx.recordUserTurn("Working on an audio mixer", "casual_conversation", null, "2026-12-16T12:00:00Z");
  ctx.recordBuddyTurn("Sounds neat!", "casual_conversation", "2026-12-16T12:00:01Z");
  const ref = ctx.resolveReference("It keeps clipping when exporting audio");
  const elab = analyzer.analyze("It keeps clipping when exporting audio", {
    contextSnapshot: ctx.getSnapshot(),
    referenceResolution: ref,
  });
  assert.ok(elab.conversationalMoves.includes("elaboration"));
  assert.ok(elab.conversationalMoves.includes("follow_up"));
  assert.equal(elab.contextLink?.linkedSubject, "audio mixer");
});

test("P2-4: Context-dependent interpretation differentiates standalone vs follow-up 'yeah' and 'why?'", TEST_OPTS, () => {
  const analyzer = new IntentAnalyzer();

  // Standalone "yeah" -> unlinked acknowledgment
  const standaloneYeah = analyzer.analyze("yeah");
  assert.equal(standaloneYeah.primaryMove, "acknowledgment");
  assert.equal(standaloneYeah.contextLink?.linkedToPreviousTurn ?? false, false);

  // "yeah" right after buddy asked a question -> follow_up linked to question & higher confidence
  const ctxWithQ = new ConversationContextManager();
  ctxWithQ.recordUserTurn("I started learning Rust", "casual_conversation", null, "2026-12-16T12:00:00Z");
  ctxWithQ.recordBuddyTurn("Ooh, are you liking Rust so far?", "casual_conversation", "2026-12-16T12:00:01Z");
  const linkedYeah = analyzer.analyze("Yeah", { contextSnapshot: ctxWithQ.getSnapshot() });
  assert.equal(linkedYeah.primaryMove, "follow_up");
  assert.equal(linkedYeah.contextLink?.linkedToPreviousTurn, true);
  assert.ok(linkedYeah.primary.confidence > standaloneYeah.primary.confidence);

  // Cold "Why?" -> ambiguous / low-confidence missing preceding context
  const coldWhy = analyzer.analyze("Why?");
  assert.equal(coldWhy.isAmbiguous, true);
  assert.equal(coldWhy.ambiguityReason, "missing_preceding_context");
  assert.equal(coldWhy.lowConfidence, true);

  // Follow-up "Why?" after an explanation -> linked follow-up question
  const ctxWithPrior = new ConversationContextManager();
  ctxWithPrior.recordUserTurn("My Rust build failed", "frustration", null, "2026-12-16T12:00:00Z");
  ctxWithPrior.recordBuddyTurn("Cargo sometimes pauses on lock files.", "frustration", "2026-12-16T12:00:01Z");
  const linkedWhy = analyzer.analyze("Why?", { contextSnapshot: ctxWithPrior.getSnapshot() });
  assert.equal(linkedWhy.isAmbiguous, false);
  assert.equal(linkedWhy.primaryMove, "follow_up");
  assert.equal(linkedWhy.contextLink?.linkedToPreviousTurn, true);
});

test("P2-5: Ambiguity preservation uses P1 references without forcing uncertain guesses", TEST_OPTS, () => {
  const analyzer = new IntentAnalyzer();
  const ctx = new ConversationContextManager();
  const ts = "2026-12-16T12:00:00Z";
  ctx.recordUserTurn("I'm working on the shader app", "casual_conversation", null, ts);
  ctx.recordUserTurn("Also building a task tracker", "casual_conversation", null, ts);

  const ref = ctx.resolveReference("What about that project?");
  const analysis = analyzer.analyze("What about that project?", {
    contextSnapshot: ctx.getSnapshot(),
    referenceResolution: ref,
  });
  assert.equal(analysis.isAmbiguous, true);
  assert.equal(analysis.ambiguityReason, "ambiguous_session_reference");

  const gibberish = analyzer.analyze("blorp zzzx qwert?");
  assert.equal(gibberish.primary.intent, "unknown");
  assert.equal(gibberish.isAmbiguous, true);
});

test("P2-6: Accuracy benchmark across all 8 personalities preserves identity and high intent accuracy", TEST_OPTS, async () => {
  const analyzer = new IntentAnalyzer();
  const labeledCases: Array<{
    text: string;
    expectedPrimary: string[];
    expectedSecondaryOrMatch?: string;
    expectedMove?: string;
  }> = [
    { text: "heyy", expectedPrimary: ["greeting"], expectedMove: "greeting" },
    { text: "I'm not sad anymore", expectedPrimary: ["casual_conversation"], expectedMove: "correction" },
    { text: "Don't tease me", expectedPrimary: ["casual_conversation"], expectedMove: "boundary_request" },
    { text: "I don't dislike it", expectedPrimary: ["casual_conversation"] },
    { text: "Hey, I fixed my bug, but now the tests are failing.", expectedPrimary: ["frustration"], expectedSecondaryOrMatch: "greeting" },
    { text: "I'm tired, but I still want to finish this.", expectedPrimary: ["casual_conversation"], expectedSecondaryOrMatch: "emotional_support" },
    { text: "That was funny, although I didn't understand the ending.", expectedPrimary: ["joke_teasing", "question"], expectedSecondaryOrMatch: "question" },
    { text: "What did I say earlier?", expectedPrimary: ["question"], expectedMove: "recall_question" },
    { text: "lol", expectedPrimary: ["joke_teasing", "casual_conversation"], expectedMove: "acknowledgment" },
    { text: "yeah", expectedPrimary: ["casual_conversation"], expectedMove: "acknowledgment" },
    { text: "ugh this stupid code isn't working", expectedPrimary: ["frustration"] },
    { text: "today wasn't really a good day", expectedPrimary: ["emotional_support"] },
    { text: "You are honestly the sweetest", expectedPrimary: ["compliment_affection"] },
    { text: "zxqplmvvv ???", expectedPrimary: ["unknown"] },
  ];

  let primaryHits = 0;
  let secondaryHits = 0;
  let secondaryTotal = 0;
  for (const tc of labeledCases) {
    const res = analyzer.analyze(tc.text);
    if (tc.expectedPrimary.includes(res.primary.intent)) {
      primaryHits += 1;
    }
    if (tc.expectedMove) {
      assert.equal(res.primaryMove, tc.expectedMove, `Move mismatch for '${tc.text}'`);
    }
    if (tc.expectedSecondaryOrMatch) {
      secondaryTotal += 1;
      if (res.allMatches.some((m) => m.intent === tc.expectedSecondaryOrMatch)) {
        secondaryHits += 1;
      }
    }
  }
  const primaryAccuracy = primaryHits / labeledCases.length;
  const secondaryAccuracy = secondaryHits / secondaryTotal;
  assert.ok(primaryAccuracy >= 0.9, `Primary intent accuracy ${primaryAccuracy}`);
  assert.equal(secondaryAccuracy, 1, `Multi-act secondary accuracy ${secondaryAccuracy}`);

  // Verify through full PersonalityEngine across all 8 profiles
  const profiles = [
    "cutie_gadhi",
    "affectionate",
    "best_friend",
    "playful_teaser",
    "tsundere",
    "chaotic_gremlin",
    "calm_companion",
    "sleepy_companion",
  ];
  for (const pid of profiles) {
    const engine = new PersonalityEngine({ defaultProfileId: pid });
    const r = await engine.processMessage({
      userMessage: "I'm not sad anymore, though I'm tired.",
      userName: "Rishi",
    });
    assert.equal(r.profileId, pid);
    assert.ok(r.conversationalMoves && r.conversationalMoves.length >= 1);
    assert.equal(r.primaryIntent, "emotional_support");
    assert.equal(r.safetyAction, "allow");
  }
});

test("P2-7: Clause parser termination, malformed conjunctions, and gibberish vs genuine question boundaries", TEST_OPTS, () => {
  const analyzer = new IntentAnalyzer();

  // 1. Contrastive sentence that previously triggered infinite loop finishes cleanly
  const tired = analyzer.analyze("I'm tired, but I still want to finish this.");
  assert.equal(tired.clauses.length, 2);
  assert.equal(tired.primary.intent, "casual_conversation");

  // 2. Leading conjunctions
  const lead1 = splitIntoClauses("However, I'm feeling okay now");
  assert.equal(lead1.length, 1);
  assert.equal(lead1[0]?.weight, 1.14);
  const lead2 = analyzer.analyze("Although it was late, I finished my work");
  assert.equal(lead2.clauses.length, 2);

  // 3. Multiple contrastive conjunctions
  const multiContrast = analyzer.analyze("I liked it, although tests failed at first, however the final build worked.");
  assert.equal(multiContrast.clauses.length, 3);

  // 4. Repeated & adversarial conjunctions terminate rapidly within bounded splits
  const repeated = splitIntoClauses("I'm tired, but but however yet okay");
  assert.ok(repeated.length >= 1 && repeated.length <= 4);
  const adversarial = splitIntoClauses(`${"but ".repeat(80)}still working`);
  assert.ok(adversarial.length >= 1 && adversarial.length <= 32);

  // 5. Punctuation-only inputs & gibberish with trailing punctuation must classify as unknown
  for (const noise of ["...", "???", "### !!!", "zxqplmvvv ??? ###"]) {
    const res = analyzer.analyze(noise);
    assert.equal(res.primary.intent, "unknown", `Expected 'unknown' for '${noise}', got '${res.primary.intent}'`);
    assert.ok(res.lowConfidence);
  }

  // 6. Genuine questions still classify accurately
  for (const q of ["What exactly is a Rust macro?", "Are you there?", "Can we look at that bug?"]) {
    const res = analyzer.analyze(q);
    assert.equal(res.primary.intent, "question", `Expected 'question' for '${q}', got '${res.primary.intent}'`);
    assert.ok(res.primary.confidence >= 0.6);
  }

  // 7. Context-linked short follow-ups ("Why?", "But why?") still connect cleanly
  const ctx = new ConversationContextManager();
  ctx.recordUserTurn("My Rust build failed", "frustration", null, "2026-12-16T12:00:00Z");
  ctx.recordBuddyTurn("Sometimes cargo waits on a lock.", "frustration", "2026-12-16T12:00:01Z");
  for (const follow of ["Why?", "But why?"]) {
    const res = analyzer.analyze(follow, { contextSnapshot: ctx.getSnapshot() });
    assert.equal(res.primary.intent, "question");
    assert.equal(res.primaryMove, "follow_up");
    assert.equal(res.contextLink?.linkedToPreviousTurn, true);
  }
});
