import assert from "node:assert/strict";
import test from "node:test";

import { PersonalityEngine } from "../src/core/engine.js";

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

test("P3-1: DialoguePlanner plans acts, stance, length, humour suppression, and question cadence", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });

  // Short acknowledgment -> minimal act, 1 short sentence, no follow-up question
  const ack = await engine.processMessage({ userMessage: "yeah", userName: "Rishi" });
  assert.equal(ack.dialoguePlanSummary?.primaryAct, "acknowledge_minimal");
  assert.equal(ack.dialoguePlanSummary?.targetLength, "minimal");
  assert.equal(ack.dialoguePlanSummary?.shouldAskFollowUpQuestion, false);
  assert.ok(ack.text.split(/\s+/).length <= 10);
  assert.ok(!ack.text.endsWith("?"));

  // Frustration -> humour strictly suppressed
  const frust = await engine.processMessage({ userMessage: "ugh this stupid code isn't working", userName: "Rishi" });
  assert.equal(frust.dialoguePlanSummary?.primaryAct, "validate_distress");
  assert.equal(frust.dialoguePlanSummary?.suppressHumour, true);

  // Technical explanation -> concise factual answer without octopus yarn clutter
  const tech = await engine.processMessage({ userMessage: "What exactly is a Rust macro?", userName: "Rishi" });
  assert.equal(tech.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.ok(tech.text.toLowerCase().includes("compile time") || tech.text.toLowerCase().includes("macro_rules"));
  assert.ok(!/\b(?:tentacle|yarn|octopus|blush)\b/i.test(tech.text));
});

test("P3-2: Multi-act planner addresses both clauses coherently without bloat", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "best_friend" });

  const bugTests = await engine.processMessage({
    userMessage: "Hey, I fixed my bug, but now the tests are failing.",
    userName: "Rishi",
  });
  assert.equal(bugTests.dialoguePlanSummary?.primaryAct, "validate_distress");
  assert.ok(bugTests.dialoguePlanSummary?.secondaryActs.includes("celebrate_win"));
  assert.ok(bugTests.text.toLowerCase().includes("bug"));
  assert.ok(bugTests.text.toLowerCase().includes("test"));

  const tiredWork = await engine.processMessage({
    userMessage: "I'm tired, but I still want to finish this.",
    userName: "Rishi",
  });
  assert.equal(tiredWork.dialoguePlanSummary?.primaryAct, "followup_elaboration");
  assert.ok(tiredWork.dialoguePlanSummary?.secondaryActs.includes("validate_distress"));
  assert.ok(tiredWork.text.toLowerCase().includes("tired"));

  const funnyConfused = await engine.processMessage({
    userMessage: "That was funny, although I didn't understand the ending.",
    userName: "Rishi",
  });
  assert.ok(funnyConfused.text.toLowerCase().includes("ending"));
  assert.ok(/\b(?:laugh|funny|smile|joke)\b/i.test(funnyConfused.text));
});

test("P3-3: Ambiguity & missing info trigger truthful clarification or honest refusal", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "tsundere" });

  // Missing dog name -> must never invent one
  const trap = await engine.processMessage({ userMessage: "Do you remember my dog's name?", userName: "Rishi" });
  assert.equal(trap.dialoguePlanSummary?.primaryAct, "admit_missing_info");
  assert.ok(/\b(?:haven't shared|haven't mentioned|don't recall|make things up|haven't told)\b/i.test(trap.text));

  // Two active projects -> must clarify instead of guessing
  await engine.processMessage({ userMessage: "Working on the weather app", userName: "Rishi" });
  await engine.processMessage({ userMessage: "Also building a shader editor", userName: "Rishi" });
  const ambig = await engine.processMessage({ userMessage: "How is that project looking?", userName: "Rishi" });
  assert.equal(ambig.dialoguePlanSummary?.primaryAct, "clarify_ambiguity");
  assert.ok(ambig.text.toLowerCase().includes("weather app"));
  assert.ok(ambig.text.toLowerCase().includes("shader editor"));
});

test("P3-4: All 8 personalities differentiate behaviour on identical minimal, celebration & emotional prompts", TEST_OPTS, async () => {
  const ackSet = new Set<string>();
  const celebSet = new Set<string>();
  for (const pid of ALL_PROFILES) {
    const engine = new PersonalityEngine({ defaultProfileId: pid });
    const a = await engine.processMessage({ userMessage: "yeah", userName: "Rishi", seed: `ack:${pid}` });
    const c = await engine.processMessage({ userMessage: "I finally fixed that bug!!", userName: "Rishi", seed: `cel:${pid}` });
    assert.ok(a.text.split(/\s+/).length <= 8, `Minimal ack too long for ${pid}: ${a.text}`);
    ackSet.add(a.text);
    celebSet.add(c.text);
  }
  assert.ok(ackSet.size >= 7, `Expected distinct ack behaviours, got ${ackSet.size}/8`);
  assert.equal(celebSet.size, 8);
});

test("P3-5: Cutie Gadhi preserves warmth/shyness without repeating octopus/yarn on routine or serious turns", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const routinePrompts = [
    "Hey",
    "yeah",
    "What exactly is a Rust macro?",
    "ugh this stupid code isn't working",
    "today wasn't really a good day",
    "true",
    "I'm working on a Rust CLI tool",
    "Explain closures in detail please",
  ];
  let theatricalMentions = 0;
  for (let i = 0; i < routinePrompts.length; i += 1) {
    const r = await engine.processMessage({ userMessage: routinePrompts[i]!, userName: "Rishi", seed: `cg:${i}` });
    if (/\b(?:octopus|tentacle|yarn|bead eyes)\b/i.test(r.text)) {
      theatricalMentions += 1;
    }
  }
  assert.ok(theatricalMentions <= 1, `Cutie Gadhi mentioned octopus/yarn too often on routine/serious turns: ${theatricalMentions}`);

  // Direct compliment/identity query STILL shows her iconic crocheted octopus charm!
  const who = await engine.processMessage({ userMessage: "Who are you?", userName: "Rishi" });
  assert.ok(/\b(?:octopus|crocheted|yarn)\b/i.test(who.text));
});
