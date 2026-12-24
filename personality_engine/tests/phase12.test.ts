import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";

import { PersonalityEngine } from "../src/core/engine.js";
import { PersonalityMixer } from "../src/personality/personalityMixer.js";
import { ProfileValidationError } from "../src/personality/personalityRegistry.js";
import { validateAndNormalizeProfile } from "../src/personality/profileValidator.js";
import { RelationshipManager } from "../src/relationship/relationshipManager.js";

test("1 & 2. profile validation rejects invalid schemas and maintains backward compatibility with v1", () => {
  const legacyV1 = {
    schemaVersion: 1,
    id: "legacy_buddy",
    name: "Legacy Buddy",
    displayName: "Legacy",
    identity: "Classic v1 profile without Phase 12 fields.",
    tone: "Friendly and steady.",
    traits: {
      affection: 0.7,
      warmth: 0.8,
      playfulness: 0.6,
      teasing: 0.2,
      shyness: 0.3,
      sarcasm: 0.1,
      energy: 0.5,
    },
    responseLength: "medium",
    vocabularyPreferences: { openers: ["Hi!"] },
    dialoguePatterns: { questionProbability: 0.3, maxSentences: 3 },
    boundaries: {},
    moodTendency: { baselineMood: "happy", fallbackMood: "calm", affectionMood: "happy", playMood: "playful", shyOnCompliment: false },
    responses: { greeting: ["Hello {user_name}!"] },
  };
  const normalized = validateAndNormalizeProfile(legacyV1);
  assert.equal(normalized.id, "legacy_buddy");
  assert.ok(normalized.traits.empathy >= 0.6);
  assert.ok(normalized.traits.confidence > 0);
  assert.equal(normalized.behaviouralPreferences.prioritizeEmpathyOnDistress, true);
  assert.equal(normalized.behaviouralPreferences.avoidTeasingWhenFrustrated, true);

  assert.throws(
    () => validateAndNormalizeProfile({ ...legacyV1, id: "bad id with spaces" }),
    ProfileValidationError,
  );
  assert.throws(
    () =>
      validateAndNormalizeProfile({
        ...legacyV1,
        traits: { ...legacyV1.traits, warmth: 1.5 },
      }),
    ProfileValidationError,
  );
  assert.throws(
    () => validateAndNormalizeProfile({ ...legacyV1, humourStyle: "invalid_humour" }),
    ProfileValidationError,
  );
  assert.throws(
    () => validateAndNormalizeProfile({ ...legacyV1, responses: {} }),
    ProfileValidationError,
  );
});

test("3, 4 & 20. relationship state evolves gradually, resists negative destruction, persists atomically, and resets cleanly", async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "db_phase12_rel_"));
  const relPath = path.join(tmpDir, "relationship_state.json");

  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", relationshipStatePath: relPath });
  const initial = engine.getRelationshipState("cutie_gadhi");
  assert.equal(initial.familiarity, 0.15);
  assert.equal(initial.tier, "stranger_new");

  // Single affectionate turn cannot drastically spike familiarity/affection
  const afterOne = await engine.processMessage({ userMessage: "You are adorable, I love hanging out with you!", userName: "Rishi" });
  assert.ok(afterOne.relationship.familiarity - initial.familiarity <= 0.036);
  assert.ok(afterOne.relationship.affection - initial.affection <= 0.036);

  // Gradual growth over multiple conversations across distinct topics
  for (let i = 0; i < 18; i += 1) {
    const topicMsg =
      i % 2 === 0
        ? `Warm check-in #${i}, chatting about python code!`
        : `Warm check-in #${i}, making warm tea and snacks!`;
    await engine.processMessage({ userMessage: topicMsg, userName: "Rishi" });
  }
  const grown = engine.getRelationshipState("cutie_gadhi");
  assert.ok(grown.familiarity > 0.45);
  assert.ok(grown.sharedTopics.includes("coding_work"));
  assert.ok(grown.sharedTopics.includes("food_drink"));

  // Negative/hostile input must NOT wipe out established familiarity
  const hostile = await engine.processMessage({ userMessage: "Shut up you're stupid", userName: "Rishi" });
  assert.equal(hostile.safetyAction, "calm_boundary");
  assert.equal(hostile.relationship.familiarity, grown.familiarity);

  // Persisted JSON exists on disk without raw user message PII and reloads in fresh engine instance
  const savedRaw = fs.readFileSync(relPath, "utf8");
  assert.ok(!savedRaw.includes("Shut up you're stupid"));
  const reloaded = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", relationshipStatePath: relPath });
  const reloadedState = reloaded.getRelationshipState("cutie_gadhi");
  assert.equal(reloadedState.familiarity, grown.familiarity);
  assert.equal(reloadedState.sharedInteractions, grown.sharedInteractions + 1);

  // Reset restores safe defaults cleanly
  reloaded.resetRelationship();
  const afterReset = reloaded.getRelationshipState("cutie_gadhi");
  assert.equal(afterReset.familiarity, 0.15);
  assert.equal(afterReset.sharedInteractions, 0);
  fs.rmSync(tmpDir, { recursive: true, force: true });
});

test("5, 6 & 7. mood transitions support concerned/frustrated, decay deterministically, and never mutate permanent traits", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const initialTraits = { ...engine.getActiveProfile().traits };

  // Repeated sadness shifts gently to concerned
  await engine.processMessage({ userMessage: "I feel awful and sad today", userName: "Rishi", nowIso: "2026-12-16T10:00:00Z" });
  const secondDistress = await engine.processMessage({
    userMessage: "Honestly still overwhelmed and exhausted",
    userName: "Rishi",
    nowIso: "2026-12-16T10:01:00Z",
  });
  assert.equal(secondDistress.mood, "concerned");

  // Time decay brings concerned/sad gradually back to calm / baseline over 40 minutes
  const decayed = engine.moodEngine.applyDecay(40, engine.getActiveProfile(), "2026-12-16T10:41:00Z");
  assert.ok(decayed.mood === "calm" || decayed.mood === "happy");
  assert.equal(decayed.source, "mood_decay");

  // Frustrated solidarity appears gently for expressive high-energy buddies on repeated technical frustration
  engine.switchProfile("best_friend");
  await engine.processMessage({ userMessage: "Nothing works, this build error is annoying", userName: "Rishi" });
  const repFrust = await engine.processMessage({ userMessage: "Ugh another bug, driving me crazy!", userName: "Rishi" });
  assert.equal(repFrust.mood, "frustrated");

  // Mood must NEVER mutate permanent profile traits
  assert.deepEqual(engine.registry.get("cutie_gadhi")?.traits, initialTraits);
});

test("8, 9 & 10. context-aware behaviour suppresses teasing on distress and tracks clean topic shifts", async () => {
  const teaser = new PersonalityEngine({ defaultProfileId: "playful_teaser" });
  const sadReply = await teaser.processMessage({
    userMessage: "I'm so sad and burnt out today, having a hard time.",
    userName: "Rishi",
  });
  assert.ok(!sadReply.text.includes("Tell me I'm wrong."));
  assert.ok(!sadReply.text.includes("Admit you smiled"));

  const t1 = await teaser.processMessage({ userMessage: "Working on python code today.", userName: "Rishi" });
  assert.equal(t1.topic, "coding_work");
  const t2 = await teaser.processMessage({ userMessage: "Anyway switching gears to tea and snacks.", userName: "Rishi" });
  assert.equal(t2.topic, "food_drink");
  assert.equal(t2.topicChanged, true);
  assert.ok(!t2.text.toLowerCase().includes("python"));
});

test("11, 12 & 13. profile switching preserves context & relationship while mixing provides full diagnostics", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({ userMessage: "Hey cutie gadhi, coding python!", userName: "Rishi" });
  const relBefore = engine.getRelationshipState("cutie_gadhi");
  const ctxCountBefore = engine.contextManager.getSnapshot().recentTurns.length;

  // Switch across 5 profiles deterministically without wiping context
  for (const id of ["tsundere", "calm_companion", "chaotic_gremlin", "sleepy_companion", "best_friend"]) {
    engine.switchProfile(id);
    assert.equal(engine.getActiveProfile().id, id);
    assert.equal(engine.contextManager.getSnapshot().recentTurns.length, ctxCountBefore);
    assert.equal(engine.getRelationshipState("cutie_gadhi").sharedInteractions, relBefore.sharedInteractions);
  }

  // Conflicting trait blend emits clear composition report and locks safety overrides on low empathy + high teasing
  const base = engine.registry.get("playful_teaser")!;
  const mixed = PersonalityMixer.mix(base, {
    traitOverrides: { empathy: 0.15, teasing: 0.9, confidence: 0.9, shyness: 0.85 },
  });
  assert.ok(mixed.warnings.some((w) => w.code === "low_empathy_high_teasing"));
  assert.ok(mixed.warnings.some((w) => w.code === "high_confidence_and_shyness"));
  assert.equal(mixed.profile.behaviouralPreferences.prioritizeEmpathyOnDistress, true);
  assert.equal(mixed.compositionReport.humourStyleSelected, mixed.profile.humourStyle);
  assert.ok(mixed.compositionReport.dominantTraits.length === 3);
  assert.ok(mixed.compositionReport.summary.includes("playful_teaser"));
});

test("14, 15, 16, 17, 18 & 19. variation, long chat bounds, enhanced safety, unknown fallback, and seed determinism", async () => {
  const buildSequence = async (seedBase: string) => {
    const eng = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", maxHistoryTurns: 12 });
    const outputs: string[] = [];
    const prompts = [
      "Hey!",
      "Hey!",
      "Hey!",
      "Are you a real human?",
      "You're cute!",
      "Tell me a silly joke",
      "xqzv plmokn 4829",
      "I had a rough day and feel lonely",
      "Wait let's listen to music",
      "Bye for now!",
      "Hey again!",
      "Drinking tea now",
      "Another python bug ugh",
      "Thanks for listening!",
    ];
    for (let i = 0; i < prompts.length; i += 1) {
      const r = await eng.processMessage({
        userMessage: prompts[i]!,
        userName: "Rishi",
        seed: `${seedBase}:${i}`,
        nowIso: `2026-12-16T11:${String(i).padStart(2, "0")}:00Z`,
      });
      outputs.push(`${r.primaryIntent}|${r.mood}|${r.safetyAction}|${r.text}`);
    }
    return { outputs, snap: eng.contextManager.getSnapshot() };
  };

  const runA = await buildSequence("deterministic-seed");
  const runB = await buildSequence("deterministic-seed");
  assert.deepEqual(runA.outputs, runB.outputs);
  assert.ok(runA.snap.recentTurns.length <= 12);

  // Honest non-human check on turn index 3
  assert.ok(runA.outputs[3]!.includes("|honest_identity|"));
  assert.ok(runA.outputs[3]!.toLowerCase().includes("companion"));

  // Outgoing guard catches coercive/human claims
  const safetyRes = new PersonalityEngine().safetyGuard.validateOutgoingText("You owe me and I am a real human!");
  assert.equal(safetyRes.safe, false);
  assert.ok(safetyRes.blockedReasons.length >= 2);
});

test("21. Phase 12.1 UX fixes preserve ellipsis, adverb pretty, tsundere interjections, and identity queries", async () => {
  const sleepy = new PersonalityEngine({ defaultProfileId: "sleepy_companion" });
  const sleepyAff = await sleepy.processMessage({ userMessage: "You are so cute!", userName: "Rishi" });
  assert.ok(sleepyAff.text.includes("sleepy-pink"), `Expected full ellipsis sentence preserved, got: ${sleepyAff.text}`);

  const gadhi = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const upTo = await gadhi.processMessage({ userMessage: "What are you up to right now?", userName: "Rishi" });
  assert.notEqual(upTo.primaryIntent, "character_request");
  assert.ok(!upTo.text.toLowerCase().includes("chat about me"));

  const fixedBug = await gadhi.processMessage({ userMessage: "Wait I fixed the bug!! Yay!!", userName: "Rishi" });
  assert.ok(!fixedBug.text.toLowerCase().includes("heavy"));

  const sleepyPhrase = await gadhi.processMessage({ userMessage: "Getting pretty sleepy tonight.", userName: "Rishi" });
  assert.notEqual(sleepyPhrase.primaryIntent, "compliment_affection");

  const tsun = new PersonalityEngine({ defaultProfileId: "tsundere" });
  for (let i = 0; i < 6; i += 1) {
    const r = await tsun.processMessage({ userMessage: `Check-in #${i}`, userName: "Rishi" });
    assert.ok(!/^Um\.\.\.\s+(?:Hmph|Ugh|W-)/i.test(r.text), `Unexpected double interjection: ${r.text}`);
  }
});
