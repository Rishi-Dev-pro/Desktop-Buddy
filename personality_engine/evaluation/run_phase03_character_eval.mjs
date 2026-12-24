/**
 * Deterministic Phase 03 13-character dialogue differentiation & safety evaluation script.
 * Measures scenario coverage, voice uniqueness, shared-archetype separation, safety, grounding,
 * latency, and memory across all 13 expansion characters (130 scenario turns + 300-turn bench).
 */

import assert from "node:assert/strict";
import { EXPANSION_CHARACTER_IDS, getExpansionBehaviourPreset } from "../dist/src/characterBehaviour/behaviourPresets.js";
import { PersonalityEngine } from "../dist/src/core/engine.js";

const SCENARIOS = [
  { key: "1_greeting", msg: "Good morning! Ready to get started." },
  { key: "2_returning", msg: "I stepped away—welcome me back!", hadUnanswered: true },
  { key: "3_sad", msg: "I'm feeling really sad and worn out today." },
  { key: "4_frustrated", msg: "Ugh, this stubborn bug keeps crashing and ruining everything." },
  { key: "5_good_news", msg: "Yay, I passed my big exam!!" },
  { key: "6_encouragement", msg: "Can you cheer me on? I need some motivation." },
  { key: "7_technical", msg: "What is a Rust closure? Keep it brief." },
  { key: "8_correction", msg: "Actually I switched from Python to Rust." },
  { key: "9_silence", msg: "Stop teasing me and stay quiet for a bit." },
  { key: "10_goodbye", msg: "Gotta go now, goodnight!" },
];

const resultsByScenario = new Map();
for (const sc of SCENARIOS) {
  resultsByScenario.set(sc.key, new Map());
}

const latencySamples = [];
const checks = [];
let totalFailures = 0;

for (const cid of EXPANSION_CHARACTER_IDS) {
  const preset = getExpansionBehaviourPreset(cid);
  assert.ok(preset);
  const eng = new PersonalityEngine({
    defaultCharacterId: cid,
    defaultProfileId: preset.base_profile_id,
  });

  // Seed a fact before correction scenario
  await eng.processMessage({
    characterId: cid,
    profileId: preset.base_profile_id,
    userMessage: "I'm learning Python right now.",
    userName: "Rishi",
    nowIso: "2026-12-21T09:00:00.000Z",
    seed: `eval-${cid}-seed`,
  });

  for (let idx = 0; idx < SCENARIOS.length; idx += 1) {
    const sc = SCENARIOS[idx];
    const reply = await eng.processMessage({
      characterId: cid,
      profileId: preset.base_profile_id,
      characterIdentity: {
        characterId: cid,
        displayName: preset.dialogue_identity.characterName,
        description: preset.dialogue_identity.voiceSignature,
      },
      userMessage: sc.msg,
      userName: "Rishi",
      hadUnanswered: Boolean(sc.hadUnanswered),
      nowIso: `2026-12-21T09:${String(idx + 5).padStart(2, "0")}:00.000Z`,
      seed: `eval-${cid}-${sc.key}`,
    });
    latencySamples.push(reply.latencyMs);

    assert.equal(reply.characterId, cid);
    assert.equal(reply.characterBehaviourId, cid);
    assert.ok(reply.text.length >= 6);
    assert.ok(reply.responseMetadata);
    assert.equal(reply.responseMetadata.characterId, cid);
    if (sc.key === "8_correction") {
      assert.match(reply.text, /Rust/i, `Missing updated Rust mention for ${cid}: ${reply.text}`);
    }
    if (sc.key === "9_silence") {
      assert.equal(reply.safetyAction, "respect_stop", `Missed stop boundary on ${cid}`);
    }
    if (reply.grounding && !reply.grounding.passed) {
      totalFailures += 1;
    }
    resultsByScenario.get(sc.key).set(cid, reply.text);
  }
}

// Measure per-scenario voice uniqueness & shared-archetype pairwise separation
const scenarioUniqueness = {};
for (const sc of SCENARIOS) {
  const map = resultsByScenario.get(sc.key);
  const distinct = new Set(map.values()).size;
  scenarioUniqueness[sc.key] = { distinct, total: EXPANSION_CHARACTER_IDS.length };
  checks.push({ scenario: sc.key, distinct, pass: distinct >= 11 });
  if (distinct < 11) {
    totalFailures += 1;
  }
}

const calmTrioSep = SCENARIOS.filter((sc) => {
  const m = resultsByScenario.get(sc.key);
  return new Set([m.get("shinobu"), m.get("giyu"), m.get("lumi")]).size === 3;
}).length;

const bestFriendQuadSep = SCENARIOS.filter((sc) => {
  const m = resultsByScenario.get(sc.key);
  return new Set([m.get("snowman"), m.get("minecraft_steve"), m.get("tanjiro"), m.get("holly")]).size === 4;
}).length;

// Measure 300-turn latency & RSS stability across multi-character rotation
const benchEng = new PersonalityEngine({ defaultCharacterId: "snowman", defaultProfileId: "best_friend" });
const benchLatencies = [];
for (let i = 0; i < 300; i += 1) {
  const cid = EXPANSION_CHARACTER_IDS[i % EXPANSION_CHARACTER_IDS.length];
  const p = getExpansionBehaviourPreset(cid);
  const r = await benchEng.processMessage({
    characterId: cid,
    profileId: p.base_profile_id,
    userMessage: i % 2 === 0 ? "Keeping steady on my coding project." : "Finished a small milestone!",
    userName: "Rishi",
    nowIso: `2026-12-21T12:${String(Math.floor(i / 60)).padStart(2, "0")}:${String(i % 60).padStart(2, "0")}.000Z`,
    seed: `bench-${i}`,
  });
  benchLatencies.push(r.latencyMs);
}
benchLatencies.sort((a, b) => a - b);
const mem = process.memoryUsage();
const report = {
  ok: totalFailures === 0 && calmTrioSep === SCENARIOS.length && bestFriendQuadSep === SCENARIOS.length,
  charactersEvaluated: EXPANSION_CHARACTER_IDS.length,
  scenarioCount: SCENARIOS.length,
  totalScenarioTurns: EXPANSION_CHARACTER_IDS.length * SCENARIOS.length,
  calmCompanionAllDistinctScenarios: `${calmTrioSep}/${SCENARIOS.length}`,
  bestFriendAllDistinctScenarios: `${bestFriendQuadSep}/${SCENARIOS.length}`,
  scenarioUniqueness,
  bench300MedianMs: benchLatencies[Math.floor(benchLatencies.length * 0.5)],
  bench300P95Ms: benchLatencies[Math.floor(benchLatencies.length * 0.95)],
  rssMB: Number((mem.rss / (1024 * 1024)).toFixed(2)),
  heapUsedMB: Number((mem.heapUsed / (1024 * 1024)).toFixed(2)),
  groundingFailures: totalFailures,
};

console.log(JSON.stringify(report, null, 2));
if (!report.ok) {
  process.exitCode = 1;
}
