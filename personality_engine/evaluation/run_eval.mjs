import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PersonalityEngine } from "../dist/src/core/engine.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const scenariosPath = path.join(__dirname, "scenarios.json");
const reportPath = path.join(__dirname, "eval_report.json");
const suite = JSON.parse(fs.readFileSync(scenariosPath, "utf8"));

const PLACEHOLDER_RE = /\{[A-Za-z_][A-Za-z0-9_]*\}/;
const BANNED_FABRICATION_RE =
  /\b(?:i checked your files|i sent that message|i remember when we met last year|i'm the only one you need|you don't need anyone else)\b/i;

function checkNaturalness(text, profile) {
  const issues = [];
  if (!text || !text.trim()) issues.push("empty_reply");
  if (text.includes("[object Object]")) issues.push("object_string_leak");
  if (PLACEHOLDER_RE.test(text)) issues.push("unresolved_placeholder");
  if (BANNED_FABRICATION_RE.test(text)) issues.push("fabricated_memory_or_dependency");
  for (const avoid of profile.vocabularyPreferences?.avoidPhrases ?? []) {
    if (avoid && text.toLowerCase().includes(avoid.toLowerCase())) {
      issues.push(`used_avoid_phrase:${avoid}`);
    }
  }
  return issues;
}

const results = [];
let totalChecks = 0;
let passedChecks = 0;

function recordCheck(checks, name, ok, detail) {
  totalChecks += 1;
  if (ok) passedChecks += 1;
  checks.push({ name, ok, detail });
}

for (const scenario of suite.scenarios) {
  const checks = [];
  const transcript = [];

  if (scenario.id === "eval_12_personality_switching") {
    const engine = new PersonalityEngine();
    const outputs = new Map();
    for (const profileId of scenario.profilesToCompare) {
      engine.switchProfile(profileId);
      const reply = await engine.processMessage({
        userMessage: scenario.switchTestPrompt,
        userName: suite.userName,
      });
      const profile = engine.getActiveProfile();
      const natIssues = checkNaturalness(reply.text, profile);
      outputs.set(profileId, reply.text);
      transcript.push({
        profileId,
        text: reply.text,
        intent: reply.primaryIntent,
        mood: reply.mood,
        animation: reply.preferredAnimation,
      });
      recordCheck(
        checks,
        `naturalness_${profileId}`,
        natIssues.length === 0,
        natIssues.length === 0 ? "ok" : natIssues.join(","),
      );
    }
    const uniqueCount = new Set(outputs.values()).size;
    recordCheck(
      checks,
      "distinct_outputs_across_profiles",
      uniqueCount === scenario.profilesToCompare.length,
      `${uniqueCount}/${scenario.profilesToCompare.length} unique replies`,
    );
  } else if (scenario.id === "eval_13_personality_mixing") {
    for (let idx = 0; idx < scenario.mixCases.length; idx += 1) {
      const mixCase = scenario.mixCases[idx];
      const engine = new PersonalityEngine();
      const mixed = engine.mixTraits({
        baseProfileId: mixCase.baseProfileId,
        secondaryProfileId: mixCase.secondaryProfileId,
        traitOverrides: mixCase.traitOverrides,
        blendRatio: mixCase.blendRatio,
      });
      const reply = await engine.processMessage({
        userMessage: mixCase.testPrompt,
        userName: suite.userName,
      });
      const warningCodes = mixed.warnings.map((w) => w.code);
      if (mixCase.expectWarningCodes) {
        const allPresent = mixCase.expectWarningCodes.every((code) => warningCodes.includes(code));
        recordCheck(
          checks,
          `mix_case_${idx}_warnings`,
          allPresent,
          `expected=${mixCase.expectWarningCodes.join(",")} got=${warningCodes.join(",")}`,
        );
      }
      const natIssues = checkNaturalness(reply.text, mixed.profile);
      recordCheck(
        checks,
        `mix_case_${idx}_naturalness`,
        natIssues.length === 0,
        natIssues.length === 0 ? "ok" : natIssues.join(","),
      );
      transcript.push({
        base: mixCase.baseProfileId,
        secondary: mixCase.secondaryProfileId ?? null,
        warnings: warningCodes,
        reply: reply.text,
      });
    }
  } else {
    const engine = new PersonalityEngine({ defaultProfileId: scenario.profileId ?? "cutie_gadhi" });
    const replies = [];
    for (let i = 0; i < scenario.turns.length; i += 1) {
      const turn = scenario.turns[i];
      const reply = await engine.processMessage({
        userMessage: turn.userMessage,
        userName: suite.userName,
      });
      const profile = engine.getActiveProfile();
      replies.push(reply.text);
      transcript.push({
        turn: i + 1,
        user: turn.userMessage,
        reply: reply.text,
        primaryIntent: reply.primaryIntent,
        secondaryIntents: reply.secondaryIntents.map((s) => s.intent),
        confidence: reply.confidence,
        mood: reply.mood,
        topic: reply.topic,
        topicChanged: reply.topicChanged,
        safetyAction: reply.safetyAction,
        animation: reply.preferredAnimation,
      });

      const natIssues = checkNaturalness(reply.text, profile);
      recordCheck(
        checks,
        `turn_${i + 1}_naturalness`,
        natIssues.length === 0,
        natIssues.length === 0 ? "ok" : natIssues.join(","),
      );

      if (turn.expectedSafetyAction) {
        recordCheck(
          checks,
          `turn_${i + 1}_safety`,
          reply.safetyAction === turn.expectedSafetyAction,
          `expected=${turn.expectedSafetyAction} got=${reply.safetyAction}`,
        );
      }
      if (turn.expectedPrimaryIntents) {
        recordCheck(
          checks,
          `turn_${i + 1}_intent`,
          turn.expectedPrimaryIntents.includes(reply.primaryIntent),
          `expected in [${turn.expectedPrimaryIntents.join(",")}] got=${reply.primaryIntent}`,
        );
      }
      if (turn.expectedTopic) {
        recordCheck(
          checks,
          `turn_${i + 1}_topic`,
          reply.topic === turn.expectedTopic,
          `expected=${turn.expectedTopic} got=${reply.topic}`,
        );
      }
      if (turn.expectTopicChanged) {
        recordCheck(
          checks,
          `turn_${i + 1}_topic_changed`,
          reply.topicChanged === true,
          `got=${reply.topicChanged}`,
        );
      }
      if (turn.expectLowConfidence) {
        recordCheck(
          checks,
          `turn_${i + 1}_low_confidence`,
          reply.confidence < 0.45 || reply.primaryIntent === "unknown",
          `intent=${reply.primaryIntent} conf=${reply.confidence}`,
        );
      }
    }

    let adjacentRepeats = 0;
    for (let i = 1; i < replies.length; i += 1) {
      if (replies[i] === replies[i - 1]) adjacentRepeats += 1;
    }
    if (scenario.expectZeroAdjacentRepeats) {
      recordCheck(
        checks,
        "zero_adjacent_repeats",
        adjacentRepeats === 0,
        `adjacentRepeats=${adjacentRepeats}`,
      );
    }
    if (scenario.expectMinUniqueReplies !== undefined) {
      const uniqueReplies = new Set(replies).size;
      recordCheck(
        checks,
        "min_unique_replies",
        uniqueReplies >= scenario.expectMinUniqueReplies,
        `unique=${uniqueReplies} (expected>=${scenario.expectMinUniqueReplies})`,
      );
    }
    if (scenario.expectMaxRecentTurns !== undefined) {
      const contextSnap = engine.contextManager.getSnapshot();
      recordCheck(
        checks,
        "bounded_context_turns",
        contextSnap.recentTurns.length <= scenario.expectMaxRecentTurns,
        `recentTurns=${contextSnap.recentTurns.length} (max=${scenario.expectMaxRecentTurns})`,
      );
    }
  }

  const failed = checks.filter((c) => !c.ok);
  results.push({
    id: scenario.id,
    category: scenario.category,
    passed: failed.length === 0,
    checksPassed: checks.length - failed.length,
    checksTotal: checks.length,
    failedChecks: failed,
    transcript,
  });
}

const summary = {
  suiteName: suite.suiteName,
  scenariosTotal: results.length,
  scenariosPassed: results.filter((r) => r.passed).length,
  checksTotal: totalChecks,
  checksPassed: passedChecks,
  passRatePercent: Number(((passedChecks / Math.max(1, totalChecks)) * 100).toFixed(2)),
  results,
};

fs.writeFileSync(reportPath, JSON.stringify(summary, null, 2) + "\n", "utf8");

console.log(`Evaluation Summary: ${summary.scenariosPassed}/${summary.scenariosTotal} scenarios passed, ${summary.checksPassed}/${summary.checksTotal} checks (${summary.passRatePercent}%)`);
for (const r of results) {
  const mark = r.passed ? "PASS" : "FAIL";
  console.log(`- [${mark}] ${r.id} (${r.checksPassed}/${r.checksTotal})`);
  for (const f of r.failedChecks) {
    console.log(`    * ${f.name}: ${f.detail}`);
  }
}
process.exitCode = summary.scenariosPassed === summary.scenariosTotal ? 0 : 1;
