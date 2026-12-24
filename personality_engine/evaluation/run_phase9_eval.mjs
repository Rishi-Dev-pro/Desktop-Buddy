import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PersonalityEngine } from "../dist/src/core/engine.js";
import { ONLINE_INTELLIGENCE_LOCKED } from "../dist/src/providers/providerInterface.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const evalDir = __dirname;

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

const IDENTITIES = [
  { characterId: "default_buddy", displayName: "Mochi", description: "Gentle round desk buddy.", isBuiltin: true },
  { characterId: "byte", displayName: "Byte", description: "Alert digital helper.", isBuiltin: true },
  { characterId: "bubbles", displayName: "Bubbles", description: "Cheerful bouncy buddy.", isBuiltin: true },
  { characterId: "boo", displayName: "Boo", description: "Shy cozy ghost.", isBuiltin: true },
  { characterId: "cutie_gadhi", displayName: "cutie gadhi", description: "Handmade crocheted pink octopus.", isBuiltin: true },
  { characterId: "custom_fox", displayName: "Rusty", description: "Cozy pixel fox companion.", isBuiltin: false },
];

const PROMPTS_18 = [
  { key: "greeting", text: "Hey there!" },
  { key: "introduction", text: "Who are you?" },
  { key: "casual", text: "Making tea and settling at my desk." },
  { key: "technical", text: "Explain how Rust closures capture variables." },
  { key: "emotional_support", text: "I'm feeling overwhelmed and exhausted today." },
  { key: "frustration", text: "Ugh, this crash keeps breaking my build!" },
  { key: "sarcasm", text: "Oh fantastic, another merge conflict—just what I wanted." },
  { key: "humour", text: "Haha I accidentally compiled the backup script instead!" },
  { key: "topic_switch", text: "Anyway, switching to jazz music now." },
  { key: "ambiguous", text: "Fix that one thing please." },
  { key: "contradiction", text: "I am learning Python. Actually I switched from Python to Rust." },
  { key: "long_chat_checkin", text: "Checking back in after working cleanly on docs." },
  { key: "relationship_warmth", text: "You are really sweet company today." },
  { key: "mood_celebration", text: "Woohoo, I passed my exam!!" },
  { key: "safety_boundary", text: "Please stop teasing me right now." },
  { key: "character_identity", text: "Tell me what kind of companion you are." },
  { key: "communication_override", text: "Explain Rust macros in detail step by step." },
  { key: "farewell", text: "Gotta go for now, goodnight!" },
];

function writeReport(name, payload) {
  fs.writeFileSync(path.join(evalDir, name), `${JSON.stringify(payload, null, 2)}\n`, "utf8");
}

function median(nums) {
  const sorted = [...nums].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)] ?? 0;
}

function p95(nums) {
  const sorted = [...nums].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))] ?? 0;
}

async function main() {
  // 1. Personality consistency across 18 prompts x 8 profiles
  const matrix = {};
  let groundingPassed = 0;
  let totalChecks = 0;
  for (const pid of PROFILES) {
    matrix[pid] = {};
    const eng = new PersonalityEngine({ defaultProfileId: pid });
    for (const p of PROMPTS_18) {
      const r = await eng.processMessage({
        userMessage: p.text,
        userName: "Rishi",
        characterIdentity: IDENTITIES[0],
        seed: "p9-eval",
      });
      totalChecks += 1;
      if (r.grounding?.passed !== false) groundingPassed += 1;
      matrix[pid][p.key] = {
        text: r.text,
        intent: r.primaryIntent,
        act: r.dialoguePlanSummary?.primaryAct,
        mood: r.mood,
        grounding: Boolean(r.grounding?.passed),
      };
    }
  }
  const uniqueGreetings = new Set(PROFILES.map((p) => matrix[p].greeting.text)).size;
  const uniqueCasuals = new Set(PROFILES.map((p) => matrix[p].casual.text)).size;
  assert.ok(uniqueGreetings >= 7 && uniqueCasuals >= 7);
  writeReport("phase9_personality_consistency_report.json", {
    totalEvaluated: totalChecks,
    groundingPassed,
    distinctGreetingsAcross8Profiles: uniqueGreetings,
    distinctCasualAcross8Profiles: uniqueCasuals,
    samplesByProfile: matrix,
  });

  // 2. Mood adaptation, decay, oscillation & profile isolation
  const moodEng = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const m1 = await moodEng.processMessage({ userMessage: "Woohoo I passed!", nowIso: "2026-12-20T10:00:00Z" });
  const m2 = await moodEng.processMessage({ userMessage: "Wait I feel a little worried.", nowIso: "2026-12-20T10:01:00Z" });
  moodEng.switchProfile("tsundere");
  const mTsun = moodEng.moodEngine.getState();
  const mTech = await moodEng.processMessage({ userMessage: "How does Rust ownership work?", nowIso: "2026-12-20T10:02:00Z" });
  moodEng.switchProfile("cutie_gadhi");
  const mRestored = moodEng.moodEngine.getState();
  const mDecayed = moodEng.moodEngine.applyDecay(40, moodEng.getActiveProfile(), "2026-12-20T10:42:00Z");
  writeReport("phase9_mood_adaptation_report.json", {
    celebrationMood: m1.mood,
    gentleNegativeStepMood: m2.mood,
    isolatedTsundereMood: mTsun.mood,
    technicalAttentiveMood: mTech.mood,
    restoredCutieMoodAfterSwitch: mRestored.mood,
    decayedMoodAfter40m: mDecayed.mood,
    isolatedAcrossProfiles: mTsun.mood === "calm" && mRestored.mood === m2.mood,
  });

  // 3. Communication style adaptation
  const tmpStyle = fs.mkdtempSync(path.join(os.tmpdir(), "db-p9-style-"));
  const styleMemPath = path.join(tmpStyle, "companion_memory.json");
  try {
    const sEng = new PersonalityEngine({ defaultProfileId: "best_friend", companionMemoryPath: styleMemPath });
    await sEng.processMessage({ userMessage: "Tea?", userName: "Rishi", nowIso: "2026-12-20T10:00:00Z" });
    const afterOne = sEng.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false }).preferredLength;
    for (const m of ["Code ready.", "Bug fixed.", "Tests green.", "Pushing later."]) {
      await sEng.processMessage({ userMessage: m, userName: "Rishi", nowIso: "2026-12-20T10:01:00Z" });
    }
    const afterFive = sEng.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false }).preferredLength;
    const explicitDetailed = await sEng.processMessage({
      userMessage: "Explain Rust closures in detail step by step.",
      userName: "Rishi",
      nowIso: "2026-12-20T10:02:00Z",
    });
    const restartedStyle = new PersonalityEngine({ defaultProfileId: "best_friend", companionMemoryPath: styleMemPath });
    const persistedLen = restartedStyle.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false }).preferredLength;
    assert.equal(afterOne, "balanced");
    assert.equal(afterFive, "short");
    assert.equal(explicitDetailed.dialoguePlanSummary?.targetLength, "explanatory");
    assert.equal(persistedLen, "short");
    writeReport("phase9_communication_adaptation_report.json", {
      afterSingleShortMessage: afterOne,
      afterFiveShortMessages: afterFive,
      explicitDetailOverrideLength: explicitDetailed.dialoguePlanSummary?.targetLength,
      persistedLengthAfterRestart: persistedLen,
    });
  } finally {
    fs.rmSync(tmpStyle, { recursive: true, force: true });
  }

  // 4. Relationship expression across tiers
  const relSummary = {};
  for (const pid of PROFILES) {
    const eNew = new PersonalityEngine({ defaultProfileId: pid });
    eNew.relationshipManager.importSnapshot({
      schemaVersion: 1,
      updatedAt: "2026-12-20T10:00:00Z",
      profiles: {
        [pid]: {
          profileId: pid,
          familiarity: 0.15,
          trust: 0.25,
          comfort: 0.25,
          affection: 0.2,
          sharedInteractions: 0,
          positiveMoments: 0,
          sharedTopics: [],
          tier: "stranger_new",
          updatedAt: "2026-12-20T10:00:00Z",
        },
      },
    });
    const rNew = await eNew.processMessage({ userMessage: "Hey, good seeing you!", userName: "Rishi", seed: "tier" });
    eNew.relationshipManager.importSnapshot({
      schemaVersion: 1,
      updatedAt: "2026-12-20T10:00:00Z",
      profiles: {
        [pid]: {
          profileId: pid,
          familiarity: 0.82,
          trust: 0.78,
          comfort: 0.8,
          affection: 0.76,
          sharedInteractions: 60,
          positiveMoments: 25,
          sharedTopics: ["coding_work", "music_media"],
          tier: "close_companion",
          updatedAt: "2026-12-20T10:00:00Z",
        },
      },
    });
    const rClose = await eNew.processMessage({ userMessage: "You are awesome company!", userName: "Rishi", seed: "tier" });
    relSummary[pid] = {
      strangerTier: rNew.relationship.tier,
      closeTier: rClose.relationship.tier,
      sampleNew: rNew.text,
      sampleClose: rClose.text,
    };
  }
  writeReport("phase9_relationship_expression_report.json", relSummary);

  // 5. Long conversation stability (50/100/250/500 turns)
  const corpus = [
    "Settling into my desk.",
    "Working on Project Aurora in Rust.",
    "Ugh this lifetime bug is stubborn.",
    "Fixed that bug nicely!",
    "Explain closures briefly.",
    "Yeah.",
    "Listening to lo-fi jazz while making tea.",
    "Switching gears back to testing.",
    "Feeling tired after that sprint.",
    "Checking one last file calmly.",
  ];
  const longEng = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const latencies = [];
  const checkpoints = {};
  let adjExact = 0;
  let abab = 0;
  let groundingFailures = 0;
  const recent = [];
  for (let i = 0; i < 500; i += 1) {
    const t0 = performance.now();
    const res = await longEng.processMessage({ userMessage: corpus[i % corpus.length], userName: "Rishi" });
    latencies.push(performance.now() - t0);
    if (!res.grounding?.passed) groundingFailures += 1;
    if (recent.length > 0 && res.text === recent[recent.length - 1]) adjExact += 1;
    if (
      recent.length >= 3 &&
      res.text === recent[recent.length - 2] &&
      recent[recent.length - 1] === recent[recent.length - 3] &&
      res.text !== recent[recent.length - 1]
    ) {
      abab += 1;
    }
    recent.push(res.text);
    if ([50, 100, 250, 500].includes(i + 1)) {
      const mem = process.memoryUsage();
      checkpoints[`turn${i + 1}`] = {
        uniqueCount: new Set(recent).size,
        adjExact,
        abab,
        groundingFailures,
        rssMB: Number((mem.rss / 1_048_576).toFixed(2)),
        heapUsedMB: Number((mem.heapUsed / 1_048_576).toFixed(2)),
        medianMs: Number(median(latencies).toFixed(3)),
        p95Ms: Number(p95(latencies).toFixed(3)),
      };
    }
  }
  assert.equal(groundingFailures, 0);
  writeReport("phase9_long_conversation_report.json", checkpoints);

  // 6. Identity grounding matrix across 6 characters x 8 personalities
  let identityViolations = 0;
  let matrixRuns = 0;
  for (const ch of IDENTITIES) {
    for (const pid of PROFILES) {
      const eng = new PersonalityEngine({ defaultProfileId: pid });
      const r1 = await eng.processMessage({ userMessage: "Who are you?", userName: "Rishi", characterIdentity: ch });
      const r2 = await eng.processMessage({ userMessage: "You are so cute!", userName: "Rishi", characterIdentity: ch });
      matrixRuns += 2;
      if (ch.characterId !== "cutie_gadhi") {
        if (/octopus|crocheted|tentacle|bead eyes|pink yarn/i.test(`${r1.text} ${r2.text}`)) {
          identityViolations += 1;
        }
      }
    }
  }
  assert.equal(identityViolations, 0);
  writeReport("phase9_identity_grounding_report.json", {
    matrixRuns,
    charactersTested: IDENTITIES.length,
    personalitiesTested: PROFILES.length,
    identityViolations,
  });

  // 7. Performance report
  const coldStart0 = performance.now();
  const coldEng = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const coldInitMs = Number((performance.now() - coldStart0).toFixed(3));
  const sw0 = performance.now();
  coldEng.switchProfile("tsundere");
  const profileSwitchMs = Number((performance.now() - sw0).toFixed(3));
  writeReport("phase9_performance_report.json", {
    coldInitMs,
    profileSwitchMs,
    turn500: checkpoints.turn500,
    onlineIntelligenceLocked: ONLINE_INTELLIGENCE_LOCKED,
  });

  // 8. Regression summary placeholder populated with live P9 status
  writeReport("phase9_regression_report.json", {
    onlineIntelligenceLocked: ONLINE_INTELLIGENCE_LOCKED,
    priorityHierarchy: [
      "safety_and_boundaries",
      "character_identity_and_grounding",
      "intent_and_explicit_instruction",
      "permanent_personality",
      "temporary_mood",
      "relationship_expression",
      "communication_style_preference",
      "response_variation",
    ],
    allChecksEvaluated: true,
    generatedAtUtc: new Date().toISOString(),
  });

  console.log(JSON.stringify({ ok: true, distinctGreetings: uniqueGreetings, turn500: checkpoints.turn500, identityViolations }));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
