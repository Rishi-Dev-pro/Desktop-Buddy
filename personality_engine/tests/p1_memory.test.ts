import assert from "node:assert/strict";
import test from "node:test";

import { ConversationContextManager } from "../src/context/contextManager.js";
import { PersonalityEngine } from "../src/core/engine.js";

test("P1-1: Immediate Turn Frame tracks question, sub-topic, uncertainty, and companion previous question", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const r1 = await engine.processMessage({
    userMessage: "Maybe I might try learning Go soon",
    userName: "Rishi",
  });
  assert.ok(r1.text.length > 0);
  const snap1 = engine.contextManager.getSnapshot();
  assert.equal(snap1.immediateFrame?.turnNumber, 1);
  assert.equal(snap1.immediateFrame?.hasUncertaintyMarker, true);
  assert.equal(snap1.immediateFrame?.activeSubTopic, "go");

  await engine.processMessage({
    userMessage: "Wait why is Rust harder at first?",
    userName: "Rishi",
  });
  const snap2 = engine.contextManager.getSnapshot();
  assert.equal(snap2.immediateFrame?.isQuestion, true);
  assert.equal(snap2.immediateFrame?.hasUncertaintyMarker, false);
  assert.ok((snap2.structuredMemory?.openQuestions.length ?? 0) >= 1);
});

test("P1-2: Epistemic status distinguishes confirmed facts, tentative notes, assumptions, and missing info", () => {
  const ctx = new ConversationContextManager();
  const ts = "2026-12-16T12:00:00.000Z";

  ctx.recordUserTurn("I started learning Rust", "casual_conversation", null, ts);
  ctx.recordUserTurn("Maybe I'll build a tiny game next month", "casual_conversation", null, ts);
  ctx.recordUserTurn("I'm assuming it's a caching bug in nginx", "frustration", null, ts);

  const confirmed = ctx.getActiveFacts("confirmed_fact");
  const tentative = ctx.getActiveFacts("tentative");
  const assumption = ctx.getActiveFacts("assumption");

  assert.ok(confirmed.some((f) => f.canonicalValue === "rust"));
  assert.ok(tentative.some((f) => f.canonicalValue.includes("tiny game")));
  assert.ok(assumption.some((f) => f.canonicalValue.includes("caching bug") || f.canonicalValue.includes("nginx")));

  const missingCheck = ctx.resolveReference("Do you remember my dog's name?");
  assert.equal(missingCheck.status, "missing");
  assert.equal(missingCheck.epistemicStatus, "missing");
});

test("P1-3: Reference resolution resolves valid projects, ordinals, and rejects unrelated or ambiguous targets", () => {
  const ctx = new ConversationContextManager();
  const ts = "2026-12-16T12:00:00.000Z";

  // Single pet shared -> "that project" MUST return missing (never associate pet to project!)
  ctx.recordUserTurn("My dog's name is Milo", "casual_conversation", null, ts);
  const wrongKind = ctx.resolveReference("How is that project going?");
  assert.equal(wrongKind.status, "missing");
  assert.equal(wrongKind.resolvedEntity, null);

  // Add first project -> resolves cleanly
  ctx.recordUserTurn("I'm working on a weather dashboard", "casual_conversation", null, ts);
  const singleProject = ctx.resolveReference("How is that project going?");
  assert.equal(singleProject.status, "resolved");
  assert.equal(singleProject.resolvedEntity?.label, "weather dashboard");

  // Add second active project -> "that project" is now AMBIGUOUS and must not guess!
  ctx.recordUserTurn("I'm also building a markdown notes app", "casual_conversation", null, ts);
  const ambiguousProj = ctx.resolveReference("Let's check that project");
  assert.equal(ambiguousProj.status, "ambiguous");
  assert.equal(ambiguousProj.resolvedEntity, null);
  assert.ok(ambiguousProj.candidates.length >= 2);

  // Ordinal "the previous one" picks the prior project cleanly
  const prevOne = ctx.resolveReference("Actually tell me about the previous one");
  assert.equal(prevOne.status, "resolved");
  assert.equal(prevOne.resolvedEntity?.label, "weather dashboard");
});

test("P1-4: User corrections and contradictory facts supersede outdated facts while keeping correction history", () => {
  const ctx = new ConversationContextManager();
  const ts = "2026-12-16T12:00:00.000Z";

  ctx.recordUserTurn("I started learning Python", "casual_conversation", null, ts);
  ctx.recordUserTurn("My cat's name is Biscuit", "casual_conversation", null, ts);
  ctx.recordUserTurn("I prefer coffee every morning", "casual_conversation", null, ts);

  // Explicit language switch correction
  ctx.recordUserTurn("Actually I switched from Python to Rust", "topic_change", null, ts);
  // Contradictory exclusive pet name correction
  ctx.recordUserTurn("Actually my cat's name is Luna", "casual_conversation", null, ts);
  // Contradictory preference override
  ctx.recordUserTurn("I prefer tea over coffee", "casual_conversation", null, ts);

  const snap = ctx.getSnapshot();
  const mem = snap.structuredMemory!;

  // Old facts must be superseded, NOT active
  const pythonFact = mem.facts.find((f) => f.canonicalValue === "python");
  const biscuitFact = mem.facts.find((f) => f.canonicalValue === "biscuit");
  assert.equal(pythonFact?.active, false);
  assert.equal(pythonFact?.epistemicStatus, "superseded");
  assert.equal(biscuitFact?.active, false);
  assert.equal(biscuitFact?.epistemicStatus, "superseded");

  // New facts remain active confirmed facts
  assert.ok(ctx.getActiveFacts("confirmed_fact").some((f) => f.canonicalValue === "rust"));
  assert.ok(ctx.getActiveFacts("confirmed_fact").some((f) => f.canonicalValue === "luna"));
  assert.ok(mem.preferences.some((p) => p.active && p.polarity === "prefer" && p.value.toLowerCase().includes("tea")));
  assert.ok(!mem.preferences.some((p) => p.active && p.polarity === "prefer" && p.value.toLowerCase() === "coffee"));

  // Correction history preserved without silent loss
  assert.ok(mem.correctionHistory.length >= 2);
  assert.ok(mem.correctionHistory.some((c) => c.previousValue.toLowerCase() === "python" && c.newValue.toLowerCase() === "rust"));
  assert.ok(mem.correctionHistory.some((c) => c.previousValue.toLowerCase() === "biscuit" && c.newValue.toLowerCase() === "luna"));

  // "no, I meant ..." implicit correction supersedes most recent project cleanly
  ctx.recordUserTurn("I'm working on the budget tracker", "casual_conversation", null, ts);
  ctx.recordUserTurn("No, I meant invoice generator", "casual_conversation", null, ts);
  const memAfter = ctx.getSnapshot().structuredMemory!;
  const tracker = memAfter.facts.find((f) => f.canonicalValue === "budget tracker");
  assert.equal(tracker?.active, false);
  assert.equal(tracker?.epistemicStatus, "superseded");
  assert.ok(ctx.getActiveFacts().some((f) => f.canonicalValue === "invoice generator"));
});

test("P1-5: False-memory traps return missing even when unrelated session facts exist", () => {
  const ctx = new ConversationContextManager();
  const ts = "2026-12-16T12:00:00.000Z";
  ctx.recordUserTurn("I'm working on a Rust CLI tool", "casual_conversation", null, ts);

  for (const trap of [
    "Do you remember my vacation in Spain?",
    "What did I tell you about my sister?",
    "What is my favorite movie?",
    "What happened to that bug?",
  ]) {
    const res = ctx.resolveReference(trap);
    assert.notEqual(res.status, "resolved", `Trap '${trap}' must never falsely resolve to Rust CLI tool`);
    assert.equal(res.status, "missing");
    assert.equal(res.epistemicStatus, "missing");
  }
  const coldCtx = new ConversationContextManager();
  assert.equal(coldCtx.resolveReference("Why did it crash yesterday?").status, "missing");
});

test("P1-6: Personality switching preserves structured memory & recent turns without leaking identity or relationship", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({ userMessage: "I started learning Rust today", userName: "Rishi" });
  await engine.processMessage({ userMessage: "I'm working on an audio synthesizer", userName: "Rishi" });

  const relCutieBefore = engine.getRelationshipState("cutie_gadhi");
  assert.equal(relCutieBefore.sharedInteractions, 2);

  engine.switchProfile("tsundere");
  const snapAfterSwitch = engine.contextManager.getSnapshot();
  assert.ok(snapAfterSwitch.structuredMemory!.facts.some((f) => f.canonicalValue === "rust"));
  assert.ok(snapAfterSwitch.structuredMemory!.facts.some((f) => f.canonicalValue === "audio synthesizer"));
  assert.ok(snapAfterSwitch.recentTurns.length >= 4);

  // Relationship for tsundere stays independent at stranger_new until interacted with
  const relTsun = engine.getRelationshipState("tsundere");
  assert.equal(relTsun.sharedInteractions, 0);

  const tsunReply = await engine.processMessage({
    userMessage: "What about that project?",
    userName: "Rishi",
  });
  assert.equal(tsunReply.profileId, "tsundere");
  assert.ok(!tsunReply.text.toLowerCase().includes("tentacle"));
  assert.equal(engine.contextManager.getSnapshot().lastReferenceResolution?.resolvedEntity?.label, "audio synthesizer");
});

test("P1-7: 120-turn long conversation compresses evicted turns, retains early facts cleanly, and keeps memory & latency bounded", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "best_friend", maxHistoryTurns: 12 });
  await engine.processMessage({ userMessage: "I started learning Rust for systems work", userName: "Rishi" });

  const latencies: number[] = [];
  const fillers = [
    "Taking a quick tea break now",
    "Back to checking emails today",
    "Listening to ambient music while reading",
    "Just resting my eyes for a minute",
    "Yeah feeling pretty steady right now",
  ];
  for (let i = 0; i < 120; i += 1) {
    const t0 = performance.now();
    await engine.processMessage({ userMessage: `${fillers[i % fillers.length]} turn ${i}`, userName: "Rishi" });
    latencies.push(performance.now() - t0);
  }

  const snap = engine.contextManager.getSnapshot();
  const mem = snap.structuredMemory!;

  // Strictly bounded sizes across all layers
  assert.ok(snap.recentTurns.length <= 12);
  assert.ok(mem.facts.length <= 16);
  assert.ok(mem.entities.length <= 16);
  assert.ok(mem.preferences.length <= 10);
  assert.ok(mem.openQuestions.length <= 6);
  assert.ok(mem.correctionHistory.length <= 12);
  assert.ok((snap.rollingSummary?.evictedTurnCount ?? 0) >= 200);
  assert.ok(
    (snap.rollingSummary?.archivedFactHighlights ?? []).some((h) => h.toLowerCase().includes("rust")),
    "Confirmed early fact must survive eviction inside rollingSummary",
  );

  // Querying early compressed fact still resolves cleanly!
  const earlyRecall = engine.contextManager.resolveReference("What was I learning earlier?");
  assert.equal(earlyRecall.status, "resolved");
  assert.equal(earlyRecall.epistemicStatus, "confirmed_fact");

  // Latency & heap remain low on CPU
  latencies.sort((a, b) => a - b);
  const p95 = latencies[Math.floor(latencies.length * 0.95)]!;
  assert.ok(p95 < 15, `Expected p95 < 15ms over 120 turns, got ${p95.toFixed(2)}ms`);
  assert.ok(process.memoryUsage().rss / (1024 * 1024) < 120);
});
