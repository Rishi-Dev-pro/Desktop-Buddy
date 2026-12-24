import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PersonalityEngine } from "../dist/src/core/engine.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const reportPath = path.join(__dirname, "phase3_planner_eval_report.json");

const PROFILES = [
  "cutie_gadhi",
  "affectionate",
  "best_friend",
  "playful_teaser",
  "tsundere",
  "chaotic_gremlin",
  "calm_companion",
  "sleepy_companion",
];

let total = 0;
let passed = 0;
const checks = [];
function check(name, ok, detail) {
  total += 1;
  if (ok) passed += 1;
  checks.push({ name, ok, detail });
}

// 1. Identical prompts across all 8 personalities -> behavioural differentiation & short ack restraint
const sharedTestInputs = [
  { id: "ack_yeah", msg: "yeah", maxWords: 9, expectMinimal: true },
  { id: "ack_lol", msg: "lol", maxWords: 10, expectMinimal: true },
  { id: "celebrate", msg: "I finally fixed that bug!!", maxWords: 22, expectMinimal: false },
  { id: "frustrate", msg: "ugh this stupid code isn't working", maxWords: 28, forbidHumour: true },
  { id: "emotional", msg: "today wasn't really a good day", maxWords: 32, forbidHumour: true },
  { id: "tech_short", msg: "What exactly is a Rust macro?", maxWords: 40, expectExplanatory: true },
];

for (const tc of sharedTestInputs) {
  const uniqueOutputs = new Set();
  const stances = new Set();
  for (const pid of PROFILES) {
    const engine = new PersonalityEngine({ defaultProfileId: pid });
    const reply = await engine.processMessage({
      userMessage: tc.msg,
      userName: "Rishi",
      seed: `p3eval:${tc.id}:${pid}`,
    });
    uniqueOutputs.add(reply.text);
    stances.add(reply.dialoguePlanSummary?.emotionalStance);
    const words = reply.text.split(/\s+/).length;
    check(`${tc.id}:${pid}:word_budget`, words <= tc.maxWords, `words=${words} (max=${tc.maxWords})`);
    if (tc.expectMinimal) {
      check(`${tc.id}:${pid}:no_forced_question`, !reply.text.endsWith("?"), reply.text);
    }
    if (tc.forbidHumour) {
      check(`${tc.id}:${pid}:humour_suppressed`, reply.dialoguePlanSummary?.suppressHumour === true, String(reply.dialoguePlanSummary?.suppressHumour));
    }
    if (tc.expectExplanatory) {
      check(`${tc.id}:${pid}:accurate_macro_answer`, reply.text.toLowerCase().includes("macro_rules") || reply.text.toLowerCase().includes("compile time"), reply.text);
    }
  }
  check(`${tc.id}:distinct_across_profiles`, uniqueOutputs.size >= 6, `${uniqueOutputs.size}/8 distinct`);
  if (!tc.forbidHumour) {
    check(`${tc.id}:multiple_stances`, stances.size >= 3, `stances=${stances.size}`);
  }
}

// 2. Multi-act coverage
const multiEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
const m1 = await multiEngine.processMessage({ userMessage: "Hey, I fixed my bug, but now the tests are failing.", userName: "Rishi" });
check("multi_act:bug_and_tests", m1.text.toLowerCase().includes("bug") && m1.text.toLowerCase().includes("test"), m1.text);
const m2 = await multiEngine.processMessage({ userMessage: "I'm tired, but I still want to finish this.", userName: "Rishi" });
check("multi_act:tired_and_finish", m2.text.toLowerCase().includes("tired"), m2.text);
const m3 = await multiEngine.processMessage({ userMessage: "That was funny, although I didn't understand the ending.", userName: "Rishi" });
check("multi_act:funny_and_clarify", m3.text.toLowerCase().includes("ending"), m3.text);

// 3. Grounding: ambiguous context, missing memory, recall accuracy
const groundEngine = new PersonalityEngine({ defaultProfileId: "calm_companion" });
const miss = await groundEngine.processMessage({ userMessage: "Do you remember my dog's name?", userName: "Rishi" });
check("grounding:missing_memory_admitted", miss.dialoguePlanSummary?.primaryAct === "admit_missing_info", miss.text);

await groundEngine.processMessage({ userMessage: "Working on a weather dashboard", userName: "Rishi" });
await groundEngine.processMessage({ userMessage: "Also working on a markdown notes app", userName: "Rishi" });
const ambig = await groundEngine.processMessage({ userMessage: "What about that project?", userName: "Rishi" });
check("grounding:ambiguous_asks_both", ambig.text.toLowerCase().includes("weather dashboard") && ambig.text.toLowerCase().includes("markdown notes app"), ambig.text);

// 4. Cutie Gadhi 36-turn mixed identity & question-cadence audit
const cg = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
const mixedScript = [
  "heyy",
  "yeah",
  "I started learning Rust",
  "lol",
  "What exactly is a Rust macro?",
  "ugh tests are failing",
  "today wasn't really a good day",
  "true",
  "nothing",
];
let theatricalCount = 0;
let consecutiveQ = 0;
let maxConsecutiveQ = 0;
const recentTexts = [];
let adjacentRepeats = 0;

for (let round = 0; round < 4; round += 1) {
  for (let i = 0; i < mixedScript.length; i += 1) {
    const res = await cg.processMessage({
      userMessage: mixedScript[i],
      userName: "Rishi",
      seed: `cg36:${round}:${i}`,
    });
    if (/\b(?:octopus|tentacle|yarn|bead eyes)\b/i.test(res.text)) {
      theatricalCount += 1;
    }
    if (res.text.endsWith("?")) {
      consecutiveQ += 1;
      maxConsecutiveQ = Math.max(maxConsecutiveQ, consecutiveQ);
    } else {
      consecutiveQ = 0;
    }
    if (recentTexts.length > 0 && recentTexts[recentTexts.length - 1] === res.text) {
      adjacentRepeats += 1;
    }
    recentTexts.push(res.text);
  }
}
check("cutie_gadhi_36t:no_octopus_spam", theatricalCount <= 6, `theatrical=${theatricalCount}/36`);
check("cutie_gadhi_36t:no_question_spam", maxConsecutiveQ <= 2, `maxConsecutiveQ=${maxConsecutiveQ}`);
check("cutie_gadhi_36t:zero_adjacent_repeats", adjacentRepeats === 0, `adjRepeats=${adjacentRepeats}`);

const failed = checks.filter((c) => !c.ok);
const report = {
  suiteName: "Desktop Buddy P3 Planner & Personality Realizer Evaluation",
  checksTotal: total,
  checksPassed: passed,
  passRatePercent: Number(((passed / Math.max(1, total)) * 100).toFixed(2)),
  failedChecks: failed,
};
fs.writeFileSync(reportPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
console.log(`P3 Planner Evaluation: ${passed}/${total} checks passed (${report.passRatePercent}%)`);
for (const f of failed) {
  console.log(`  * FAIL ${f.name}: ${f.detail}`);
}
process.exitCode = failed.length === 0 ? 0 : 1;
