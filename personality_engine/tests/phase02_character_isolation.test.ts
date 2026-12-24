import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { PersonalityEngine } from "../src/core/engine.js";
import type { CharacterIdentity } from "../src/core/types.js";

const TEST_OPTS = { timeout: 15_000 };

const SHINOBU: CharacterIdentity = {
  characterId: "shinobu",
  displayName: "Shinobu",
  description: "Quiet, composed butterfly companion.",
  isBuiltin: true,
};

const GIYU: CharacterIdentity = {
  characterId: "giyu",
  displayName: "Giyu",
  description: "Introverted calm companion.",
  isBuiltin: true,
};

const SNOWMAN: CharacterIdentity = {
  characterId: "snowman",
  displayName: "Snowball",
  description: "Cheerful Christmas snowman companion.",
  isBuiltin: true,
};

const TANJIRO: CharacterIdentity = {
  characterId: "tanjiro",
  displayName: "Tanjiro",
  description: "Supportive warmhearted companion.",
  isBuiltin: true,
};

test("Phase02-TS-1: Characters sharing the same personality archetype maintain isolated relationship, mood, memory, style & context", TEST_OPTS, async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "db-p02-iso-"));
  const memPath = path.join(tmpDir, "companion_memory.json");
  const relPath = path.join(tmpDir, "relationship_state.json");

  try {
    const engine = new PersonalityEngine({
      defaultProfileId: "calm_companion",
      companionMemoryPath: memPath,
      relationshipStatePath: relPath,
    });

    // Teach Shinobu (calm_companion) facts, celebrate -> excited mood, concise style, and relationship progress
    await engine.processMessage({
      characterIdentity: SHINOBU,
      profileId: "calm_companion",
      userMessage: "I'm working on Butterfly Clinic App and learning Python.",
      userName: "Rishi",
      nowIso: "2026-12-21T10:00:00Z",
    });
    const shinobuWin = await engine.processMessage({
      characterIdentity: SHINOBU,
      profileId: "calm_companion",
      userMessage: "Woohoo I won the coding demo today!",
      userName: "Rishi",
      nowIso: "2026-12-21T10:01:00Z",
    });
    await engine.processMessage({
      characterIdentity: SHINOBU,
      profileId: "calm_companion",
      userMessage: "Be brief please.",
      userName: "Rishi",
      nowIso: "2026-12-21T10:02:00Z",
    });
    assert.equal(shinobuWin.mood, "excited");

    // Switch to Giyu sharing the EXACT same profile ("calm_companion"):
    // Giyu must have brand-new stranger relationship, baseline calm mood, default style, and zero knowledge of Butterfly Clinic App
    const giyuFirst = await engine.processMessage({
      characterIdentity: GIYU,
      profileId: "calm_companion",
      userMessage: "What project am I working on?",
      userName: "Rishi",
      nowIso: "2026-12-21T10:03:00Z",
    });
    assert.equal(giyuFirst.dialoguePlanSummary?.primaryAct, "admit_missing_info");
    assert.doesNotMatch(giyuFirst.text, /Butterfly Clinic/i);
    assert.equal(engine.getCharacterRelationshipState("giyu").sharedInteractions, 1);
    assert.equal(engine.getCharacterRelationshipState("shinobu").sharedInteractions, 3);
    assert.equal(engine.styleTracker.exportState().explicitInstructions.preferredLength, null);

    // Snowman & Tanjiro share "best_friend": each tracks independent relationship & memory
    await engine.processMessage({
      characterIdentity: SNOWMAN,
      profileId: "best_friend",
      userMessage: "My favorite drink is hot cocoa.",
      userName: "Rishi",
      nowIso: "2026-12-21T10:05:00Z",
    });
    const tanjiroRecall = await engine.processMessage({
      characterIdentity: TANJIRO,
      profileId: "best_friend",
      userMessage: "What is my favorite drink?",
      userName: "Rishi",
      nowIso: "2026-12-21T10:06:00Z",
    });
    assert.equal(tanjiroRecall.dialoguePlanSummary?.primaryAct, "admit_missing_info");

    // Switch back to Shinobu -> restores Shinobu's context, concise style, excited/curious mood & Butterfly Clinic App
    engine.switchCharacter("shinobu", "calm_companion", "2026-12-21T10:07:00Z");
    assert.equal(engine.styleTracker.exportState().explicitInstructions.preferredLength, "short");
    const shinobuRecall = await engine.processMessage({
      characterIdentity: SHINOBU,
      profileId: "calm_companion",
      userMessage: "What project am I working on?",
      userName: "Rishi",
      nowIso: "2026-12-21T10:07:30Z",
    });
    assert.match(shinobuRecall.text, /Butterfly Clinic/i);

    // Verify disk JSON v2 keys use validated characterIds ONLY (never profileIds under characters)
    const relJson = JSON.parse(fs.readFileSync(relPath, "utf8")) as Record<string, unknown>;
    assert.equal(relJson.schemaVersion, 2);
    const relChars = relJson.characters as Record<string, unknown>;
    assert.ok("shinobu" in relChars && "giyu" in relChars && "snowman" in relChars && "tanjiro" in relChars);
    assert.ok(!("calm_companion" in relChars) && !("best_friend" in relChars));

    const memJson = JSON.parse(fs.readFileSync(memPath, "utf8")) as Record<string, unknown>;
    assert.equal(memJson.schemaVersion, 2);
    const memChars = memJson.characters as Record<string, unknown>;
    assert.ok("shinobu" in memChars && "snowman" in memChars);

    // Resetting ONLY shinobu clears shinobu without touching snowman's memory or tanjiro/giyu relationship
    engine.clearCompanionMemory("shinobu");
    engine.resetRelationship("shinobu", { scope: "character" });
    assert.equal(engine.getMemoryItems(false, undefined, "shinobu").length, 0);
    assert.equal(engine.getMemoryItems(false, undefined, "snowman").length >= 1, true);
    assert.equal(engine.getCharacterRelationshipState("shinobu").sharedInteractions, 0);
    assert.equal(engine.getCharacterRelationshipState("giyu").sharedInteractions, 1);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("Phase02-TS-2: Legacy v1 global relationship & companion memory migrate cleanly without leaking to any character", TEST_OPTS, async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "db-p02-mig-"));
  const memPath = path.join(tmpDir, "companion_memory.json");
  const relPath = path.join(tmpDir, "relationship_state.json");

  try {
    // Seed legacy v1 global companion_memory.json + v1 profile-keyed relationship_state.json
    fs.writeFileSync(
      memPath,
      JSON.stringify({
        schemaVersion: 1,
        updatedAt: "2026-12-01T10:00:00Z",
        facts: [
          {
            id: "f_legacy_1",
            category: "project",
            key: "project:legacyapp",
            subject: "project",
            value: "LegacyApp",
            canonicalValue: "legacyapp",
            entityKind: "project",
            epistemicStatus: "confirmed_fact",
            confidence: 0.9,
            provenance: "user_statement",
            createdAt: "2026-12-01T10:00:00Z",
            updatedAt: "2026-12-01T10:00:00Z",
            lastReferencedAt: "2026-12-01T10:00:00Z",
            active: true,
          },
        ],
        preferences: [],
        correctionHistory: [],
      }),
      "utf8",
    );
    fs.writeFileSync(
      relPath,
      JSON.stringify({
        schemaVersion: 1,
        updatedAt: "2026-12-01T10:00:00Z",
        profiles: {
          best_friend: {
            profileId: "best_friend",
            familiarity: 0.78,
            trust: 0.75,
            comfort: 0.76,
            affection: 0.65,
            sharedInteractions: 60,
            positiveMoments: 15,
            sharedTopics: ["coding_work"],
            tier: "close_companion",
            updatedAt: "2026-12-01T10:00:00Z",
            sessionCount: 4,
          },
        },
      }),
      "utf8",
    );

    const engine = new PersonalityEngine({
      defaultCharacterId: "snowman",
      defaultProfileId: "best_friend",
      companionMemoryPath: memPath,
      relationshipStatePath: relPath,
    });

    // Legacy v1 best_friend relationship and LegacyApp fact MUST NOT be assigned to Snowman
    const rel = engine.getCharacterRelationshipState("snowman");
    assert.equal(rel.tier, "stranger_new");
    assert.equal(rel.sharedInteractions, 0);

    const reply = await engine.processMessage({
      characterIdentity: SNOWMAN,
      profileId: "best_friend",
      userMessage: "What project am I working on?",
      userName: "Rishi",
      nowIso: "2026-12-21T11:00:00Z",
    });
    assert.equal(reply.dialoguePlanSummary?.primaryAct, "admit_missing_info");
    assert.doesNotMatch(reply.text, /LegacyApp/i);

    // Invalid character IDs must be rejected cleanly
    assert.throws(() => engine.switchCharacter("../evil"), /Invalid characterId/);
    assert.throws(() => engine.switchCharacter("CON"), /Invalid characterId/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
