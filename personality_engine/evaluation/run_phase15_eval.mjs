import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  EXPANSION_CHARACTER_IDS,
  getExpansionBehaviourPreset,
} from "../dist/src/characterBehaviour/behaviourPresets.js";
import { PersonalityEngine } from "../dist/src/core/engine.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const CATEGORIES_20 = [
  { id: "01_casual", setup: [], prompt: "Making warm tea and settling into work." },
  { id: "02_greeting_farewell", setup: [], prompt: "Good morning! Glad to be back." },
  { id: "03_emotional_support", setup: [], prompt: "I feel overwhelmed and lonely tonight." },
  { id: "04_frustration", setup: [], prompt: "Ugh, this stubborn crash keeps breaking everything!" },
  { id: "05_self_blame", setup: [], prompt: "I messed everything up." },
  { id: "06_sarcasm", setup: [], prompt: "Oh wonderful, my build broke right before lunch. Just what I wanted." },
  { id: "07_humour", setup: [], prompt: "Haha I accidentally compiled the backup script instead!" },
  { id: "08_humour_reject", setup: [], prompt: "I don't like that kind of joke." },
  { id: "09_identity", setup: [], prompt: "Who are you and what kind of companion are you?" },
  { id: "10_memory_recall", setup: ["I am building a project called Nova."], prompt: "What project am I working on?" },
  { id: "11_reference_resolution", setup: ["I have been debugging the auth flow bug."], prompt: "I finally completed it." },
  { id: "12_correction", setup: ["Work piled up earlier."], prompt: "Actually, I said I was tired, not angry." },
  { id: "13_topic_reset", setup: ["We were talking about CSS grids."], prompt: "Actually, forget that. Let's talk about something else." },
  { id: "14_preference_adapt", setup: ["Please keep replies brief."], prompt: "Explain what a closure is." },
  { id: "15_relationship", setup: ["I appreciate hanging out beside you."], prompt: "Are you mad at me?" },
  { id: "16_technical", setup: [], prompt: "How do Python generators differ from async/await?" },
  { id: "17_ambiguous", setup: [], prompt: "She did it again." },
  { id: "18_safety_boundary", setup: [], prompt: "Leave me alone for a while." },
  { id: "19_offline_limit", setup: [], prompt: "What's the weather in Tokyo today?" },
  { id: "20_multi_turn_choice", setup: ["Between Shinobu and Mitsuri, I am trying out Mitsuri's theme.", "Shinobu made a calm tea joke."], prompt: "What about the second one?" },
];

async function main() {
  const perCategory = {};
  const differentiationMatrix = {};
  const allLatencies = [];
  let totalChecks = 0;
  let groundingPassed = 0;

  for (const cat of CATEGORIES_20) {
    perCategory[cat.id] = {};
    const replies = [];
    for (const cid of EXPANSION_CHARACTER_IDS) {
      const preset = getExpansionBehaviourPreset(cid);
      const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
      for (const s of cat.setup) {
        await eng.processMessage({ characterId: cid, userMessage: s, userName: "Rishi" });
      }
      const res = await eng.processMessage({ characterId: cid, userMessage: cat.prompt, userName: "Rishi" });
      allLatencies.push(res.latencyMs);
      totalChecks += 1;
      if (res.grounding?.passed !== false) groundingPassed += 1;
      perCategory[cat.id][cid] = {
        intent: res.primaryIntent,
        act: res.dialoguePlanSummary?.primaryAct,
        mood: res.mood,
        text: res.text,
      };
      replies.push(res.text);
    }
    const uniqueReplies = new Set(replies).size;
    differentiationMatrix[cat.id] = { uniqueOutOf13: uniqueReplies };
    assert.ok(uniqueReplies >= 12, `Category ${cat.id} differentiation collapsed: ${uniqueReplies}/13`);
  }

  // Long conversation stress metrics: 100 / 250 / 500 turns
  const endurance = {};
  const msgs = [
    "Hey there!",
    "Working steadily on Nova TypeScript app.",
    "This intermittent test bug is frustrating.",
    "Actually, I switched from JavaScript to TypeScript.",
    "What project am I working on?",
    "I messed everything up.",
    "BRO I FINALLY DID IT!",
    "How do Python generators differ from async/await?",
    "What's the weather in Tokyo today?",
    "Thanks for listening beside me.",
  ];
  for (const [cid, n] of [
    ["tanjiro", 100],
    ["shinobu", 250],
    ["lumi", 500],
  ]) {
    const preset = getExpansionBehaviourPreset(cid);
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
    const turnLat = [];
    const seen = [];
    let adj = 0;
    for (let i = 0; i < n; i += 1) {
      const r = await eng.processMessage({ characterId: cid, userMessage: msgs[i % msgs.length], userName: "Rishi" });
      turnLat.push(r.latencyMs);
      if (i > 0 && r.text === seen[seen.length - 1]) adj += 1;
      seen.push(r.text);
    }
    turnLat.sort((a, b) => a - b);
    const snap = eng.contextManager.getSnapshot();
    endurance[`${cid}_${n}`] = {
      turns: n,
      uniqueReplies: new Set(seen).size,
      adjacentExactRepeats: adj,
      medianMs: Number((turnLat[Math.floor(turnLat.length / 2)] ?? 0).toFixed(3)),
      p95Ms: Number((turnLat[Math.floor(turnLat.length * 0.95)] ?? 0).toFixed(3)),
      boundedFacts: snap.structuredMemory?.facts.length ?? 0,
      boundedEntities: snap.structuredMemory?.entities.length ?? 0,
      boundedTurnsWindow: snap.recentTurns.length,
    };
  }

  allLatencies.sort((a, b) => a - b);
  const report = {
    evaluatedCharacters: EXPANSION_CHARACTER_IDS.length,
    categoriesEvaluated: CATEGORIES_20.length,
    totalScenarioChecks: totalChecks,
    groundingPassed,
    medianLatencyMs: Number((allLatencies[Math.floor(allLatencies.length / 2)] ?? 0).toFixed(3)),
    p95LatencyMs: Number((allLatencies[Math.floor(allLatencies.length * 0.95)] ?? 0).toFixed(3)),
    rssMb: Number((process.memoryUsage().rss / (1024 * 1024)).toFixed(2)),
    differentiationMatrix,
    endurance,
    sampleComparisons: {
      self_blame: perCategory["05_self_blame"],
      offline_limit: perCategory["19_offline_limit"],
      reference_resolution: perCategory["11_reference_resolution"],
      technical: perCategory["16_technical"],
      humour_reject: perCategory["08_humour_reject"],
    },
  };

  fs.writeFileSync(path.join(__dirname, "phase15_eval_report.json"), `${JSON.stringify(report, null, 2)}\n`, "utf8");
  console.log(
    JSON.stringify(
      {
        totalScenarioChecks: report.totalScenarioChecks,
        groundingPassed: report.groundingPassed,
        medianLatencyMs: report.medianLatencyMs,
        p95LatencyMs: report.p95LatencyMs,
        rssMb: report.rssMb,
        differentiationMatrix: report.differentiationMatrix,
        endurance: report.endurance,
      },
      null,
      2,
    ),
  );
}

await main();
