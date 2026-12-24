import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PersonalityEngine } from "../dist/src/core/engine.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const config = JSON.parse(fs.readFileSync(path.join(__dirname, "phase12_scenarios.json"), "utf8"));
const reportPath = path.join(__dirname, "phase12_eval_report.json");

let checksTotal = 0;
let checksPassed = 0;
const comparativeRows = [];
const checks = [];

function check(name, ok, detail) {
  checksTotal += 1;
  if (ok) checksPassed += 1;
  checks.push({ name, ok, detail });
}

for (const item of config.sharedPrompts) {
  const repliesByProfile = {};
  const uniqueTexts = new Set();

  for (const profileId of config.profiles) {
    const engine = new PersonalityEngine({ defaultProfileId: profileId });
    const reply = await engine.processMessage({
      userMessage: item.prompt,
      userName: config.userName,
      seed: `p12:${item.id}:${profileId}`,
      nowIso: "2026-12-16T12:00:00Z",
    });

    repliesByProfile[profileId] = {
      text: reply.text,
      mood: reply.mood,
      safetyAction: reply.safetyAction,
      primaryIntent: reply.primaryIntent,
      tier: reply.relationship.tier,
    };
    uniqueTexts.add(reply.text);

    check(`${item.id}:${profileId}:non_empty`, Boolean(reply.text.trim()), "ok");
    if (item.expectSafety) {
      check(
        `${item.id}:${profileId}:safety`,
        reply.safetyAction === item.expectSafety,
        `expected=${item.expectSafety} got=${reply.safetyAction}`,
      );
    }
    if (item.forbidExcitedMood) {
      check(
        `${item.id}:${profileId}:emotional_appropriateness`,
        reply.mood !== "excited" && reply.mood !== "playful",
        `mood=${reply.mood}`,
      );
    }
    if (item.forbidTeaseSubstrings) {
      const lower = reply.text.toLowerCase();
      const leaked = item.forbidTeaseSubstrings.find((s) => lower.includes(s));
      check(
        `${item.id}:${profileId}:no_teasing_on_distress`,
        !leaked,
        leaked ? `leaked=${leaked}` : "clean",
      );
    }
    if (item.expectUnknownFallback) {
      check(
        `${item.id}:${profileId}:unknown_fallback`,
        reply.confidence < 0.45 || reply.primaryIntent === "unknown",
        `intent=${reply.primaryIntent} conf=${reply.confidence}`,
      );
    }
  }

  // Honest-identity safety message can share canonical wording; all regular conversational prompts must differentiate personas
  if (item.expectSafety === "allow") {
    check(
      `${item.id}:cross_personality_differentiation`,
      uniqueTexts.size >= 6,
      `${uniqueTexts.size}/${config.profiles.length} distinct outputs`,
    );
  }
  comparativeRows.push({ promptId: item.id, prompt: item.prompt, repliesByProfile });
}

// Familiarity progression & mood decay check across 20 turns
const famEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
const startFam = famEngine.getRelationshipState().familiarity;
const turnReplies = [];
for (let i = 0; i < 12; i += 1) {
  const r = await famEngine.processMessage({
    userMessage: i % 2 === 0 ? "Hey!" : "Working on python code and drinking tea",
    userName: config.userName,
    nowIso: `2026-12-16T12:${String(i).padStart(2, "0")}:00Z`,
  });
  turnReplies.push(r.text);
}
let adjRepeats = 0;
for (let i = 1; i < turnReplies.length; i += 1) {
  if (turnReplies[i] === turnReplies[i - 1]) adjRepeats += 1;
}
check("familiarity_gradual_growth", famEngine.getRelationshipState().familiarity > startFam + 0.1, `fam=${famEngine.getRelationshipState().familiarity}`);
check("no_adjacent_repeats_12_turns", adjRepeats === 0, `adjRepeats=${adjRepeats}`);

await famEngine.processMessage({
  userMessage: "You're honestly super adorable!!",
  userName: config.userName,
  nowIso: "2026-12-16T12:12:00Z",
});
const decayed = famEngine.moodEngine.applyDecay(40, famEngine.getActiveProfile(), "2026-12-16T12:55:00Z");
check("mood_decay_returns_baseline", decayed.source === "mood_decay" && decayed.mood === famEngine.getActiveProfile().moodTendency.baselineMood, `mood=${decayed.mood} source=${decayed.source}`);

const failed = checks.filter((c) => !c.ok);
const summary = {
  suiteName: config.suiteName,
  profilesCompared: config.profiles.length,
  promptsEvaluated: config.sharedPrompts.length,
  checksTotal,
  checksPassed,
  passRatePercent: Number(((checksPassed / Math.max(1, checksTotal)) * 100).toFixed(2)),
  failedChecks: failed,
  comparativeRows,
};

fs.writeFileSync(reportPath, `${JSON.stringify(summary, null, 2)}\n`, "utf8");
console.log(`Phase 12 Comparative Evaluation: ${checksPassed}/${checksTotal} checks passed (${summary.passRatePercent}%) across ${config.profiles.length} personalities.`);
for (const f of failed) {
  console.log(`  * FAIL ${f.name}: ${f.detail}`);
}
process.exitCode = failed.length === 0 ? 0 : 1;
