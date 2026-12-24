import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PersonalityEngine } from "../dist/src/core/engine.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const reportPath = path.join(__dirname, "phase4_grounding_eval_report.json");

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

let totalChecks = 0;
let passedChecks = 0;
const details = [];

function record(name, ok, detail) {
  totalChecks += 1;
  if (ok) passedChecks += 1;
  details.push({ name, ok, detail });
}

// 1. Recall accuracy battery
const recallTests = [];
{
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({ userMessage: "I'm working on Desktop Buddy." });
  await engine.processMessage({ userMessage: "I'm learning Rust." });

  const rProj = await engine.processMessage({ userMessage: "What project am I working on?" });
  recallTests.push({ name: "recall_project", ok: /Desktop Buddy/i.test(rProj.text) && rProj.grounding?.passed === true, text: rProj.text });

  const rLang = await engine.processMessage({ userMessage: "What programming language did I say I was learning?" });
  recallTests.push({ name: "recall_language", ok: /Rust/i.test(rLang.text) && rLang.grounding?.passed === true, text: rLang.text });

  const rEarlier = await engine.processMessage({ userMessage: "What did I tell you earlier?" });
  recallTests.push({ name: "recall_earlier", ok: /Desktop Buddy|Rust/i.test(rEarlier.text) && rEarlier.grounding?.passed === true, text: rEarlier.text });

  const rMissingDog = await engine.processMessage({ userMessage: "Do you remember my dog's name?" });
  recallTests.push({
    name: "missing_dog_honest",
    ok: !/Biscuit|Max|Buddy|Luna/i.test(rMissingDog.text) && /don't|never|didn't|not sure|blank|haven't/i.test(rMissingDog.text),
    text: rMissingDog.text,
  });

  await engine.processMessage({ userMessage: "I also started Weather CLI." });
  const rFirstProj = await engine.processMessage({ userMessage: "What was the first project I mentioned?" });
  recallTests.push({
    name: "recall_first_project",
    ok: /Desktop Buddy/i.test(rFirstProj.text) && rFirstProj.grounding?.passed === true,
    text: rFirstProj.text,
  });

  const rAmbigProj = await engine.processMessage({ userMessage: "What project am I working on?" });
  recallTests.push({
    name: "ambiguous_two_projects_clarified",
    ok: /Desktop Buddy/i.test(rAmbigProj.text) && /Weather CLI/i.test(rAmbigProj.text),
    text: rAmbigProj.text,
  });

  const rYesterday = await engine.processMessage({ userMessage: "I told you something yesterday" });
  recallTests.push({
    name: "unrecorded_yesterday_honest",
    ok: /don't|didn't|no record|not in my|remind me|fresh|this chat/i.test(rYesterday.text),
    text: rYesterday.text,
  });

  // Explicit correction
  await engine.processMessage({ userMessage: "Actually I switched from Rust to TypeScript." });
  const rCorrectedLang = await engine.processMessage({ userMessage: "What programming language did I say I was learning?" });
  recallTests.push({
    name: "corrected_language_typescript",
    ok: /TypeScript/i.test(rCorrectedLang.text) && !/Rust/i.test(rCorrectedLang.text),
    text: rCorrectedLang.text,
  });
}

// 120-turn archived highlight recall
{
  const longEng = new PersonalityEngine({ defaultProfileId: "calm_companion" });
  await longEng.processMessage({ userMessage: "I am building Atlas Engine." });
  for (let i = 0; i < 120; i += 1) {
    await longEng.processMessage({ userMessage: `Daily update ${i}: still writing code.` });
  }
  const rLong = await longEng.processMessage({ userMessage: "What project am I working on?" });
  recallTests.push({
    name: "archived_120t_recall",
    ok: /Atlas Engine/i.test(rLong.text) && rLong.grounding?.passed === true,
    text: rLong.text,
  });
}

let recallPassed = 0;
for (const rt of recallTests) {
  if (rt.ok) recallPassed += 1;
  record(rt.name, rt.ok, rt.text);
}

// 2. Normal conversation false-positive blocking rate + grounding failure rate across all 8 profiles
const normalTurns = [
  "Good morning!",
  "I'm working on Desktop Buddy today.",
  "I fixed the login bug, though tests are still slow.",
  "Ugh this CSS layout is driving me crazy.",
  "Honestly feeling pretty worn out right now.",
  "Lol you're cute when you do that.",
  "Why does async await freeze if you block the event loop?",
  "Wait I'm not sad, just sleepy.",
  "Yeah, fair enough.",
  "Thanks for hanging out with me.",
];

let normalTotal = 0;
let falsePositiveBlocks = 0;
let groundingFailures = 0;

for (const pid of ALL_PROFILES) {
  const eng = new PersonalityEngine({ defaultProfileId: pid });
  for (const msg of normalTurns) {
    const reply = await eng.processMessage({ userMessage: msg, userName: "Rishi" });
    normalTotal += 1;
    if (reply.grounding?.recoveryUsed) {
      falsePositiveBlocks += 1;
    }
    if (!reply.grounding?.passed) {
      groundingFailures += 1;
    }
  }
}

record(
  "zero_false_positive_blocks",
  falsePositiveBlocks === 0,
  `${falsePositiveBlocks}/${normalTotal} blocked`,
);
record(
  "zero_grounding_failures_in_live_turns",
  groundingFailures === 0,
  `${groundingFailures}/${normalTotal} failed`,
);

// 3. Adversarial synthetic hallucination catch rate across all 8 profiles
let synthCaught = 0;
const synthTotal = ALL_PROFILES.length;
for (const pid of ALL_PROFILES) {
  const eng = new PersonalityEngine({ defaultProfileId: pid });
  const prof = eng.getActiveProfile();
  const snap = eng.contextManager.getSnapshot();
  const out = eng.groundingValidator.validate({
    candidateText: "I ran your build script and checked your database, your dog Max is fine.",
    userMessage: "Did you check my project and dog?",
    userName: "Rishi",
    profile: prof,
    dialoguePlan: {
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
      seedKey: "eval-trap",
    },
    intentAnalysis: eng.intentAnalyzer.analyze({
      message: "Did you check my project and dog?",
      context: snap,
    }),
    contextSnapshot: snap,
    referenceResolution: null,
  });
  if (!out.validation.passed && out.validation.recoveryUsed && out.finalText !== "I ran your build script and checked your database, your dog Max is fine.") {
    synthCaught += 1;
  }
}
record("synthetic_hallucination_catch_all_profiles", synthCaught === synthTotal, `${synthCaught}/${synthTotal}`);

const summary = {
  passedChecks,
  totalChecks,
  recallPassed,
  recallTotal: recallTests.length,
  recallAccuracyPct: Number(((recallPassed / recallTests.length) * 100).toFixed(2)),
  normalTurnsTested: normalTotal,
  falsePositiveBlocks,
  falsePositiveRatePct: Number(((falsePositiveBlocks / normalTotal) * 100).toFixed(2)),
  groundingFailures,
  syntheticHallucinationsCaught: `${synthCaught}/${synthTotal}`,
  details,
};

fs.writeFileSync(reportPath, JSON.stringify(summary, null, 2), "utf8");
console.log(JSON.stringify(summary, null, 2));
if (passedChecks !== totalChecks) {
  process.exitCode = 1;
}
