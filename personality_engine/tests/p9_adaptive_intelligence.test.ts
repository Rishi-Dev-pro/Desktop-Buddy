import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { PersonalityEngine } from "../src/core/engine.js";
import { PRIORITY_HIERARCHY } from "../src/response/responsePlanner.js";
import type { CharacterIdentity } from "../src/core/types.js";

const TEST_OPTS = { timeout: 15_000 };

const BUILTIN_IDENTITIES: CharacterIdentity[] = [
  { characterId: "default_buddy", displayName: "Mochi", description: "Cozy rounded companion.", isBuiltin: true },
  { characterId: "byte", displayName: "Byte", description: "Alert digital desk sprite.", isBuiltin: true },
  { characterId: "bubbles", displayName: "Bubbles", description: "Cheerful bouncy buddy.", isBuiltin: true },
  { characterId: "boo", displayName: "Boo", description: "Shy little ghost friend.", isBuiltin: true },
  { characterId: "cutie_gadhi", displayName: "cutie gadhi", description: "Handmade crocheted pink octopus.", isBuiltin: true },
];

test("P9-1: All 8 personalities remain behaviourally distinct and hold core voice through mood/tier shifts", TEST_OPTS, async () => {
  const profiles = [
    "cutie_gadhi",
    "affectionate",
    "best_friend",
    "playful_teaser",
    "tsundere",
    "chaotic_gremlin",
    "calm_companion",
    "sleepy_companion",
  ];
  const outputsByProfile = new Map<string, string[]>();

  for (const pid of profiles) {
    const engine = new PersonalityEngine({ defaultProfileId: pid });
    const g = await engine.processMessage({ userMessage: "Hey!", userName: "Rishi", seed: "same" });
    const c = await engine.processMessage({ userMessage: "Working steadily today.", userName: "Rishi", seed: "same" });
    const d = await engine.processMessage({ userMessage: "I am feeling overwhelmed and stressed.", userName: "Rishi", seed: "same" });
    const t = await engine.processMessage({ userMessage: "Explain how closures work.", userName: "Rishi", seed: "same" });

    assert.equal(g.grounding?.passed, true);
    assert.equal(d.dialoguePlanSummary?.suppressHumour, true);
    assert.equal(t.grounding?.passed, true);
    assert.deepEqual(PRIORITY_HIERARCHY[0], "safety_and_boundaries");
    outputsByProfile.set(pid, [g.text, c.text, d.text, t.text]);
  }

  const greetingSet = new Set(profiles.map((p) => outputsByProfile.get(p)![0]!));
  assert.ok(greetingSet.size >= 7, `Expected >=7 distinct greetings across 8 profiles, got ${greetingSet.size}`);
  const casualSet = new Set(profiles.map((p) => outputsByProfile.get(p)![1]!));
  assert.ok(casualSet.size >= 7, `Expected >=7 distinct casual replies across 8 profiles, got ${casualSet.size}`);
});

test("P9-2: Mood adapts without A/B ping-pong, stays attentive on serious questions, and isolates across profiles", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({ userMessage: "Woohoo I passed my test!", userName: "Rishi", nowIso: "2026-12-20T10:00:00Z" });
  assert.equal(engine.moodEngine.getState().mood, "excited");

  // Single mild worry shouldn't plummet directly to deep 'sad' from 'excited'
  const mid = await engine.processMessage({ userMessage: "Feeling slightly stressed today.", userName: "Rishi", nowIso: "2026-12-20T10:01:00Z" });
  assert.ok(mid.mood === "concerned" || mid.mood === "calm");

  // Switching to tsundere keeps tsundere mood isolated from cutie_gadhi's excited/concerned trajectory
  engine.switchProfile("tsundere");
  assert.equal(engine.moodEngine.getState().mood, "calm");

  const tech = await engine.processMessage({ userMessage: "How does Rust ownership work?", userName: "Rishi", nowIso: "2026-12-20T10:02:00Z" });
  assert.equal(tech.mood, "curious");

  // Switching back to cutie_gadhi preserves cutie_gadhi's previous bucket
  engine.switchProfile("cutie_gadhi");
  assert.equal(engine.moodEngine.getState().mood, mid.mood);
});

test("P9-3: Communication style adapts gradually, ignores frustration spikes, and honors explicit overrides", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "best_friend" });

  // One terse turn must NOT permanently flip preferredLength
  await engine.processMessage({ userMessage: "Wait check?", userName: "Rishi" });
  assert.equal(engine.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false }).preferredLength, "balanced");

  // 4 consistently concise turns gradually infer short preference
  for (const msg of ["Tea time.", "Fix bug.", "Read docs.", "Still busy."]) {
    await engine.processMessage({ userMessage: msg, userName: "Rishi" });
  }
  assert.equal(engine.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false }).preferredLength, "short");

  // Explicit detailed request on a single turn STILL yields full explanatory answer despite inferred short preference
  const detailed = await engine.processMessage({ userMessage: "Explain Rust closures in detail step by step.", userName: "Rishi" });
  assert.equal(detailed.dialoguePlanSummary?.targetLength, "explanatory");
  assert.ok(detailed.text.includes("outer"), "Expected full explanation when explicitly requested");

  // Frustration outburst must NOT overwrite style preference observation count
  const beforeObs = engine.styleTracker.exportState().observationCount;
  await engine.processMessage({ userMessage: "Ugh everything is broken and annoying right now!!", userName: "Rishi" });
  assert.equal(engine.styleTracker.exportState().observationCount, beforeObs);
});

test("P9-4: Context-aware initiative respects closure, task focus, and anti-nagging rules", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "best_friend" });
  const focus = await engine.processMessage({ userMessage: "Need to focus quietly on deep work now.", userName: "Rishi" });
  assert.equal(focus.dialoguePlanSummary?.shouldAskFollowUpQuestion, false);

  const closure = await engine.processMessage({ userMessage: "Alright gotta go, talk later!", userName: "Rishi" });
  assert.equal(closure.dialoguePlanSummary?.shouldAskFollowUpQuestion, false);
  assert.ok(!closure.text.endsWith("?"));

  const stopAsk = await engine.processMessage({ userMessage: "Hey stop asking me questions please.", userName: "Rishi" });
  assert.equal(stopAsk.dialoguePlanSummary?.shouldAskFollowUpQuestion, false);
});

test("P9-5: Durable companion_memory.json persists across restart, supersedes corrections, expires events, honors pause/delete & isolation", TEST_OPTS, async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "db-p9c-mem-"));
  const memPath = path.join(tmpDir, "companion_memory.json");
  const relPath = path.join(tmpDir, "relationship_state.json");

  try {
    // Session 1: teach facts, temporary event, style, + switch character without contamination
    const s1 = new PersonalityEngine({
      defaultProfileId: "cutie_gadhi",
      companionMemoryPath: memPath,
      relationshipStatePath: relPath,
    });
    await s1.processMessage({
      userMessage: "I'm working on Project Aurora and learning Python.",
      userName: "Rishi",
      nowIso: "2026-12-20T10:00:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    await s1.processMessage({
      userMessage: "My dog's name is Milo.",
      userName: "Rishi",
      nowIso: "2026-12-20T10:01:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    await s1.processMessage({
      userMessage: "My email is alex@example.com and my phone is +1 555 234 5678.",
      userName: "Rishi",
      nowIso: "2026-12-20T10:01:30Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    await s1.processMessage({
      userMessage: "I have an exam tomorrow.",
      userName: "Rishi",
      nowIso: "2026-12-20T10:02:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });

    assert.ok(fs.existsSync(memPath), "companion_memory.json must be written atomically");
    const rawDisk = fs.readFileSync(memPath, "utf8");
    assert.ok(!rawDisk.includes("alex@example.com") && !rawDisk.includes("555 234"), "PII must NEVER persist to companion_memory.json");
    assert.ok(!rawDisk.includes('"turns"') && !rawDisk.includes('"recentTurns"'), "Raw transcript turns must NEVER persist");

    // Restart Session 2: different visual character ('Byte') MUST NOT inherit Mochi's durable memory (Phase 02 strict isolation)
    const s2 = new PersonalityEngine({
      defaultProfileId: "calm_companion",
      companionMemoryPath: memPath,
      relationshipStatePath: relPath,
    });
    const isolatedByteRecall = await s2.processMessage({
      userMessage: "What project am I working on?",
      userName: "Rishi",
      nowIso: "2026-12-20T14:00:00Z",
      characterIdentity: BUILTIN_IDENTITIES[1],
    });
    assert.equal(isolatedByteRecall.dialoguePlanSummary?.primaryAct, "admit_missing_info");
    assert.doesNotMatch(isolatedByteRecall.text, /Aurora/i);

    // Switching back to Session 1 visual character ('default_buddy') with a different personality ('calm_companion')
    // restores Mochi's durable memory across restart and personality change without leaking Cutie Gadhi anatomy
    const recallProj = await s2.processMessage({
      userMessage: "What project am I working on?",
      userName: "Rishi",
      nowIso: "2026-12-20T14:00:30Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    assert.match(recallProj.text, /Aurora/i);
    assert.ok(!/octopus|crochet|tentacle/i.test(recallProj.text), "Character switch must not leak Cutie Gadhi anatomy");

    // Correction in Session 2 on default_buddy supersedes Session 1 Python -> Rust
    await s2.processMessage({
      userMessage: "Actually I switched from Python to Rust.",
      userName: "Rishi",
      nowIso: "2026-12-20T14:01:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    const recallLang = await s2.processMessage({
      userMessage: "What programming language am I learning?",
      userName: "Rishi",
      nowIso: "2026-12-20T14:02:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    assert.match(recallLang.text, /Rust/i);

    // Pause memory -> chat -> resume -> verify zero backfill across restart!
    s2.setMemoryPolicy(false);
    await s2.processMessage({
      userMessage: "My cat's name is Shadow.",
      userName: "Rishi",
      nowIso: "2026-12-20T14:03:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    s2.setMemoryPolicy(true);
    await s2.processMessage({
      userMessage: "Back to work now.",
      userName: "Rishi",
      nowIso: "2026-12-20T14:04:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    const afterPauseDisk = fs.readFileSync(memPath, "utf8");
    assert.ok(!afterPauseDisk.includes("Shadow"), "Paused turn must never backfill after resuming");

    // Delete individual item ("Milo") -> removed from both disk and live recall
    const miloItem = s2.getMemoryItems(false, undefined, "default_buddy").find((it) => it.value.includes("Milo"));
    assert.ok(miloItem, "Expected Milo in default_buddy active memory items");
    assert.equal(s2.deleteMemoryItem(miloItem!.id, "default_buddy"), true);
    assert.ok(!fs.readFileSync(memPath, "utf8").includes("Milo"));
    const recallMilo = await s2.processMessage({
      userMessage: "What is my dog's name?",
      userName: "Rishi",
      nowIso: "2026-12-20T14:05:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    assert.equal(recallMilo.dialoguePlanSummary?.primaryAct, "admit_missing_info");

    // Temporary event ('exam tomorrow' created 2026-12-20 -> expires after 48h -> gone by 2026-12-23)
    const s3 = new PersonalityEngine({
      defaultProfileId: "best_friend",
      defaultCharacterId: "default_buddy",
      companionMemoryPath: memPath,
      relationshipStatePath: relPath,
    });
    const expiredRecall = await s3.processMessage({
      userMessage: "When is the exam?",
      userName: "Rishi",
      nowIso: "2026-12-23T12:00:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    assert.equal(expiredRecall.dialoguePlanSummary?.primaryAct, "admit_missing_info");

    // Complete clear for default_buddy wipes its durable memory without inventing false recall
    s3.clearCompanionMemory();
    assert.equal(fs.existsSync(memPath), false);
    const afterClear = await s3.processMessage({
      userMessage: "What project am I working on?",
      userName: "Rishi",
      nowIso: "2026-12-23T12:01:00Z",
      characterIdentity: BUILTIN_IDENTITIES[0],
    });
    assert.equal(afterClear.dialoguePlanSummary?.primaryAct, "admit_missing_info");
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("P9-6: Corrupt companion_memory.json recovers safely and rejects untrusted transcript fields", TEST_OPTS, () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "db-p9c-corrupt-"));
  const memPath = path.join(tmpDir, "companion_memory.json");
  try {
    fs.writeFileSync(memPath, "{bad json!!!", "utf8");
    const e1 = new PersonalityEngine({ companionMemoryPath: memPath });
    assert.equal(e1.companionMemory.hasCorruptLoad(), true);
    assert.deepEqual(e1.getMemoryItems(), []);

    fs.writeFileSync(
      memPath,
      JSON.stringify({ schemaVersion: 1, updatedAt: "2026-12-20T00:00:00Z", facts: [], preferences: [], turns: ["leaked"] }),
      "utf8",
    );
    const e2 = new PersonalityEngine({ companionMemoryPath: memPath });
    assert.equal(e2.companionMemory.hasCorruptLoad(), true);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("P9-7: reloadFromDisk clears stale communicationStyle on deletion and clamps loaded style scores", TEST_OPTS, async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "db-p9-style-reload-"));
  const memPath = path.join(tmpDir, "companion_memory.json");
  try {
    const engine = new PersonalityEngine({ companionMemoryPath: memPath });
    for (let i = 0; i < 4; i += 1) {
      await engine.processMessage({ userMessage: "ok", userName: "Rishi", nowIso: `2026-12-20T15:0${i}:00Z` });
    }
    assert.ok(engine.companionMemory.getCommunicationStyle(), "Expected learned style to persist");

    // Delete file externally (as in backup restore without memory or external reset) and reload
    fs.rmSync(memPath, { force: true });
    engine.reloadCompanionMemory();
    assert.equal(engine.companionMemory.getCommunicationStyle(), undefined);
    assert.equal(engine.styleTracker.exportState().observationCount, 0);

    // Out-of-range style values on disk must be clamped to [0, 1]
    fs.writeFileSync(
      memPath,
      JSON.stringify({
        schemaVersion: 1,
        updatedAt: "2026-12-20T16:00:00Z",
        facts: [],
        preferences: [],
        correctionHistory: [],
        communicationStyle: {
          lengthScore: 4.5,
          formalityScore: -1.2,
          humourAppetite: 2.0,
          technicalDepth: -0.5,
          clarificationCount: 0,
          observationCount: 3,
          explicitInstructions: { preferredLength: null, formality: null, seriousMode: null },
          updatedAt: "2026-12-20T16:00:00Z",
        },
      }),
      "utf8",
    );
    engine.reloadCompanionMemory();
    const clamped = engine.companionMemory.getCommunicationStyle();
    assert.ok(clamped);
    assert.equal(clamped!.lengthScore, 1);
    assert.equal(clamped!.formalityScore, 0);
    assert.equal(clamped!.humourAppetite, 1);
    assert.equal(clamped!.technicalDepth, 0);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("P9-8: Rapid 8-profile switching preserves active character memory while cross-character switches isolate strictly", TEST_OPTS, async () => {
  const profiles = [
    "cutie_gadhi",
    "affectionate",
    "best_friend",
    "playful_teaser",
    "tsundere",
    "chaotic_gremlin",
    "calm_companion",
    "sleepy_companion",
  ];
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({
    userMessage: "I am working on Signal Router today.",
    userName: "Rishi",
    characterIdentity: BUILTIN_IDENTITIES[0],
    nowIso: "2026-12-20T17:00:00Z",
  });

  // Switching profiles on the SAME character (default_buddy) retains Signal Router cleanly
  for (let i = 0; i < 16; i += 1) {
    const pid = profiles[i % profiles.length]!;
    const res = await engine.processMessage({
      profileId: pid,
      userMessage: i === 15 ? "What project am I working on?" : `Turn ${i}: making progress on notes.`,
      userName: "Rishi",
      characterIdentity: BUILTIN_IDENTITIES[0],
      nowIso: `2026-12-20T17:${String(i + 1).padStart(2, "0")}:00Z`,
    });
    assert.equal(res.profileId, pid);
    assert.equal(res.grounding?.passed, true);
    assert.doesNotMatch(res.text, /\b(?:octopus|tentacle)\b/i);
    if (i === 15) {
      assert.match(res.text, /Signal Router/i);
    }
  }

  // Switching across OTHER visual characters isolates memory & prevents identity leaks
  for (let i = 1; i < BUILTIN_IDENTITIES.length; i += 1) {
    const ident = BUILTIN_IDENTITIES[i]!;
    const isolated = await engine.processMessage({
      profileId: profiles[i % profiles.length]!,
      userMessage: "What project am I working on?",
      userName: "Rishi",
      characterIdentity: ident,
      nowIso: `2026-12-20T17:${String(20 + i).padStart(2, "0")}:00Z`,
    });
    assert.equal(isolated.grounding?.passed, true);
    assert.equal(isolated.dialoguePlanSummary?.primaryAct, "admit_missing_info");
    assert.doesNotMatch(isolated.text, /Signal Router/i);
    if (ident.characterId !== "cutie_gadhi") {
      assert.doesNotMatch(isolated.text, /\b(?:octopus|tentacle)\b/i);
    }
  }
});
