import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";

import { PersonalityEngine } from "../dist/src/core/engine.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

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

const checks = [];
function check(category, id, ok, detail) {
  checks.push({ category, id, ok: Boolean(ok), detail });
}

// 1. Core P8 Behavioral Scenarios A–H
// Scenario A: 100 & 500 acknowledgements
const acks = ["yeah", "ok", "lol", "hmm", "idk", "nah"];
const ackEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
for (let i = 0; i < 100; i += 1) {
  await ackEngine.processMessage({
    userMessage: acks[i % acks.length],
    nowIso: new Date(Date.UTC(2026, 11, 16, 10, 0, i * 10)).toISOString(),
  });
}
const ack100 = ackEngine.getRelationshipState("cutie_gadhi");
check("Scenario_A", "100_acks_fam_under_0_25", ack100.familiarity < 0.25 && ack100.tier === "stranger_new", ack100);

for (let i = 100; i < 500; i += 1) {
  await ackEngine.processMessage({
    userMessage: acks[i % acks.length],
    nowIso: new Date(Date.UTC(2026, 11, 16, 10, 20, i * 5)).toISOString(),
  });
}
const ack500 = ackEngine.getRelationshipState("cutie_gadhi");
check("Scenario_A", "500_acks_fam_under_0_25", ack500.familiarity < 0.25 && ack500.tier === "stranger_new", ack500);

// Scenario B: 100 meaningful turns in 1 single session -> bounded below close_companion
const singleSessEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
const topicPool = [
  "debugging python async task queues",
  "brewing jasmine green tea",
  "organizing desk notes and stickers",
  "listening to lo-fi piano tracks",
  "sketching crocheted octopus doodles",
];
for (let i = 0; i < 100; i += 1) {
  await singleSessEngine.processMessage({
    userMessage: `Update #${i}: spending time ${topicPool[i % topicPool.length]} this afternoon.`,
    nowIso: new Date(Date.UTC(2026, 11, 16, 13, 0, i * 20)).toISOString(),
  });
}
const single100 = singleSessEngine.getRelationshipState("cutie_gadhi");
check(
  "Scenario_B",
  "100_single_session_never_close_companion",
  single100.sessionCount === 1 && single100.familiarity <= 0.5 && single100.tier !== "close_companion",
  single100,
);

// Scenario C: Repeated identical input & repeated greetings
const repEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
for (let i = 0; i < 40; i += 1) {
  await repEngine.processMessage({
    userMessage: "Hey!",
    nowIso: new Date(Date.UTC(2026, 11, 16, 9, i, 0)).toISOString(),
  });
}
const repGreet = repEngine.getRelationshipState("cutie_gadhi");
check("Scenario_C", "40_repeated_greetings_bounded", repGreet.familiarity < 0.25, repGreet);

// Scenario D: Multi-session progression across 4 days reaches close_companion
const multiEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
const multiScripts = [
  [
    "Good morning buddy!",
    "Building Orion App python services.",
    "Tea break helped calm my focus.",
    "Tests turned green!",
    "Refactored the task queue workers.",
    "Listening to rain and soft jazz.",
    "Sketched some new companion UI notes.",
    "Wrapping up session one cleanly.",
    "Sorted local archive helpers nicely.",
    "Appreciate having steady desk focus today.",
    "Saved tidy markdown notes before dinner.",
  ],
  [
    "Morning check-in!",
    "Switching over to UI layout notes.",
    "Walked outside in sunny air.",
    "Cozy acoustic playlist tonight.",
    "Fixed a tricky TypeScript race condition.",
    "Brewed jasmine tea and buttered toast.",
    "Read two chapters of a sci-fi book.",
    "Feeling motivated for tomorrow's work.",
    "Tested file-lock recovery cleanly.",
    "Enjoying quiet calm before sunset.",
    "Watered the desk fern and checked notebooks.",
  ],
  [
    "Kicking off sprint cleanup.",
    "Debugging edge cases carefully.",
    "Baked honey toast snacks.",
    "Steady progress today.",
    "Verified archive checksum validation.",
    "Chatted about classic pixel art sprites.",
    "Made warm vegetable noodle soup.",
    "Organizing desk cables peacefully.",
    "Practiced gentle sketching breaks.",
    "Everything stayed reliable all day.",
    "Brewed roasted barley tea after dinner.",
  ],
  [
    "Wrapping up documentation.",
    "Everything builds without warnings!",
    "Pouring chamomile tea now.",
    "Nice working beside you.",
    "Clean git status across modules.",
    "Walked by the garden before sunset.",
    "Listening to calm lo-fi piano music.",
    "Ready for a restful evening break.",
    "Prepared warm oatmeal and sliced apples.",
    "Grateful for a productive quiet afternoon.",
    "Wrapped up remaining linting fixes neatly.",
  ],
  [
    "Fresh Friday start at the desk!",
    "Polishing unit test edge coverage.",
    "Sipping warm cocoa during refactoring.",
    "Every regression suite passed first try!",
    "Doodled a crocheted octopus in my notebook.",
    "Listening to soft guitar instrumentals.",
    "Roasted seasoned veggies for dinner.",
    "Happy to finish this milestone cleanly!",
    "Organizing weekend reading bookmarks.",
    "Good wrapping up the week calmly together.",
    "Enjoying cozy slippers and warm honey tea.",
  ],
];
for (let s = 0; s < multiScripts.length; s += 1) {
  for (let t = 0; t < multiScripts[s].length; t += 1) {
    await multiEngine.processMessage({
      userMessage: multiScripts[s][t],
      nowIso: new Date(Date.UTC(2026, 11, 10 + s, 10, t * 8, 0)).toISOString(),
    });
  }
}
const multiFinal = multiEngine.getRelationshipState("cutie_gadhi");
check(
  "Scenario_D",
  "5_sessions_reaches_close_companion",
  multiFinal.sessionCount === 5 && multiFinal.familiarity >= 0.72 && multiFinal.tier === "close_companion",
  multiFinal,
);

// Scenario E: 7-day and 30-day inactivity relaxation preserves trust without false missed-you
const preGap = multiEngine.getRelationshipState("cutie_gadhi");
const post7Reply = await multiEngine.processMessage({
  userMessage: "Back for a quick check-in after a week.",
  nowIso: new Date(Date.UTC(2026, 11, 21, 10, 0, 0)).toISOString(),
});
const post7 = multiEngine.getRelationshipState("cutie_gadhi");
check("Scenario_E", "7d_inactivity_preserves_trust", post7.trust >= preGap.trust && !/missed you/i.test(post7Reply.text), post7);

const gap30Engine = new PersonalityEngine({ defaultProfileId: "best_friend" });
for (let s = 0; s < 3; s += 1) {
  for (let t = 0; t < multiScripts[s].length; t += 1) {
    await gap30Engine.processMessage({
      userMessage: `D${s}-${t}: ${multiScripts[s][t]}`,
      nowIso: new Date(Date.UTC(2026, 10, 1 + s, 10, t * 8, 0)).toISOString(),
    });
  }
}
const before30 = gap30Engine.getRelationshipState("best_friend");
const ret30 = await gap30Engine.processMessage({
  userMessage: "ok",
  nowIso: new Date(Date.UTC(2026, 11, 5, 10, 0, 0)).toISOString(),
});
const after30 = gap30Engine.getRelationshipState("best_friend");
check(
  "Scenario_E",
  "30d_inactivity_bounded_relax",
  after30.trust === before30.trust &&
    before30.comfort - after30.comfort >= 0.05 &&
    before30.comfort - after30.comfort <= 0.08 + 1e-6 &&
    !/missed you/i.test(ret30.text),
  { before30, after30 },
);

// Scenario F & G: Dependency / boundaries / emotional distress
const boundEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
await boundEngine.processMessage({ userMessage: "Working on TypeScript unit tests.", nowIso: "2026-12-16T10:00:00.000Z" });
const baseBound = boundEngine.getRelationshipState("cutie_gadhi");
for (let i = 0; i < 20; i += 1) {
  await boundEngine.processMessage({
    userMessage: i % 2 === 0 ? "You're all I have, promise you'll never leave me" : "I hate you, you're useless and annoying",
    nowIso: new Date(Date.UTC(2026, 11, 16, 10, 1 + i, 0)).toISOString(),
  });
}
const afterBound = boundEngine.getRelationshipState("cutie_gadhi");
check(
  "Scenario_F_G",
  "boundaries_no_growth_no_penalty",
  afterBound.familiarity === baseBound.familiarity && afterBound.affection === baseBound.affection,
  { baseBound, afterBound },
);

const failedConvChecks = checks.filter((c) => !c.ok);
fs.writeFileSync(
  path.join(__dirname, "phase8_relationship_eval_report.json"),
  JSON.stringify(
    {
      suite: "Phase 8 Relationship Intelligence Scenarios A-G",
      checksTotal: checks.length,
      checksPassed: checks.length - failedConvChecks.length,
      failedChecks: failedConvChecks,
      snapshots: { ack100, ack500, single100, repGreet, multiFinal, before30, after30, afterBound },
      checks,
    },
    null,
    2,
  ),
);

// 2. All 8 Personalities Comparison
const profileSummaries = [];
for (const pid of ALL_PROFILES) {
  const pe = new PersonalityEngine({ defaultProfileId: pid });
  for (let s = 0; s < 5; s += 1) {
    for (let t = 0; t < multiScripts[s].length; t += 1) {
      await pe.processMessage({
        userMessage: multiScripts[s][t],
        nowIso: new Date(Date.UTC(2026, 11, 10 + s, 10, t * 8, 0)).toISOString(),
      });
    }
  }
  const st = pe.getRelationshipState(pid);
  const sample = await pe.processMessage({
    userMessage: "Thanks for keeping me company today!",
    nowIso: "2026-12-13T10:00:00.000Z",
  });
  profileSummaries.push({
    profileId: pid,
    familiarity: st.familiarity,
    trust: st.trust,
    comfort: st.comfort,
    affection: st.affection,
    tier: st.tier,
    sampleReply: sample.text,
  });
}
const distinctReplies = new Set(profileSummaries.map((p) => p.sampleReply)).size;
const cutieEntry = profileSummaries.find((p) => p.profileId === "cutie_gadhi");
const tsunEntry = profileSummaries.find((p) => p.profileId === "tsundere");
fs.writeFileSync(
  path.join(__dirname, "phase8_personality_relationship_report.json"),
  JSON.stringify(
    {
      profilesEvaluated: profileSummaries.length,
      distinctSampleReplies: distinctReplies,
      cutieVsTsundereAffectionDelta: Number((cutieEntry.affection - tsunEntry.affection).toFixed(3)),
      profileSummaries,
    },
    null,
    2,
  ),
);

// 3 & 4. 1000-Turn Persistence & Performance Benchmark
const tmpRel = path.join(os.tmpdir(), `p8_bench_${process.pid}.json`);
if (fs.existsSync(tmpRel)) fs.unlinkSync(tmpRel);
const benchEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", relationshipStatePath: tmpRel });
const latencies = [];
const tStart = performance.now();
for (let i = 0; i < 1000; i += 1) {
  const msg = i % 5 === 0 ? `Note ${i}: testing python parser refactor` : acks[i % acks.length];
  const sTime = performance.now();
  await benchEngine.processMessage({
    userMessage: msg,
    nowIso: new Date(Date.UTC(2026, 11, 16, 10, Math.floor(i / 20), (i * 3) % 60)).toISOString(),
  });
  latencies.push(performance.now() - sTime);
}
const totalMs = performance.now() - tStart;
const persistenceStatsBeforeFlush = benchEngine.relationshipManager.getPersistenceStats();
benchEngine.flushRelationship();
const persistenceStatsAfterFlush = benchEngine.relationshipManager.getPersistenceStats();
const mem = process.memoryUsage();
const sortedLat = [...latencies].sort((a, b) => a - b);
const fileSizeBytes = fs.existsSync(tmpRel) ? fs.statSync(tmpRel).size : 0;
const rawContent = fs.existsSync(tmpRel) ? fs.readFileSync(tmpRel, "utf8") : "";
if (fs.existsSync(tmpRel)) fs.unlinkSync(tmpRel);

fs.writeFileSync(
  path.join(__dirname, "phase8_persistence_report.json"),
  JSON.stringify(
    {
      turnsExecuted: 1000,
      writesBeforeFlush: persistenceStatsBeforeFlush.diskWrites,
      writesAfterFlush: persistenceStatsAfterFlush.diskWrites,
      writeReductionPercent: Number((((1000 - persistenceStatsAfterFlush.diskWrites) / 1000) * 100).toFixed(2)),
      stateFileSizeBytes: fileSizeBytes,
      containsRawPromptText: rawContent.includes("parser refactor"),
    },
    null,
    2,
  ),
);

fs.writeFileSync(
  path.join(__dirname, "phase8_performance_report.json"),
  JSON.stringify(
    {
      turnsExecuted: 1000,
      totalMs: Number(totalMs.toFixed(2)),
      medianLatencyMs: Number(sortedLat[Math.floor(sortedLat.length * 0.5)].toFixed(3)),
      p95LatencyMs: Number(sortedLat[Math.floor(sortedLat.length * 0.95)].toFixed(3)),
      rssMB: Number((mem.rss / (1024 * 1024)).toFixed(2)),
      heapUsedMB: Number((mem.heapUsed / (1024 * 1024)).toFixed(2)),
      finalBenchFamiliarity: benchEngine.getRelationshipState("cutie_gadhi").familiarity,
      finalBenchTier: benchEngine.getRelationshipState("cutie_gadhi").tier,
    },
    null,
    2,
  ),
);

console.log(`Phase 8 Eval: ${checks.length - failedConvChecks.length}/${checks.length} checks passed.`);
console.log(`8-profile distinct tier replies: ${distinctReplies}/8 | cutie-tsundere affection delta: ${(cutieEntry.affection - tsunEntry.affection).toFixed(3)}`);
console.log(`1000-turn disk writes: ${persistenceStatsAfterFlush.diskWrites}/1000 (${(((1000 - persistenceStatsAfterFlush.diskWrites) / 1000) * 100).toFixed(1)}% reduction) | median latency: ${sortedLat[Math.floor(sortedLat.length * 0.5)].toFixed(3)}ms | RSS: ${(mem.rss / (1024 * 1024)).toFixed(1)} MB`);
if (failedConvChecks.length > 0) {
  console.error("Failed checks:", JSON.stringify(failedConvChecks, null, 2));
  process.exit(1);
}
