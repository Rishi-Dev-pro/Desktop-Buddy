import assert from "node:assert/strict";
import test from "node:test";

import { dispatchBridgeRequest } from "../src/bridge/stdioServer.js";
import {
  EXPANSION_CHARACTER_IDS,
  getExpansionBehaviourPreset,
} from "../src/characterBehaviour/behaviourPresets.js";
import { PersonalityEngine } from "../src/core/engine.js";
import { ONLINE_INTELLIGENCE_LOCKED } from "../src/providers/providerInterface.js";

const TEST_OPTS = { timeout: 20000 };
const BUILTIN_IDS = ["default_buddy", "byte", "bubbles", "boo", "cutie_gadhi"] as const;

test("Phase16A-1: Direct and spontaneous interaction events differentiate across all 18 characters", TEST_OPTS, async () => {
  assert.equal(ONLINE_INTELLIGENCE_LOCKED, true);

  const eventTypes = [
    "click",
    "repeated_click",
    "click_cool_off",
    "pet_gentle",
    "pet_repeated",
    "pet_long",
    "pet_paused",
    "pet_ended",
    "hug",
    "play",
    "spontaneous_greeting",
    "spontaneous_curious",
    "spontaneous_attention",
    "spontaneous_playful",
    "spontaneous_idle_remark",
  ] as const;

  const expansionClickReplies = new Set<string>();
  for (const cid of EXPANSION_CHARACTER_IDS) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
    for (const evt of eventTypes) {
      const reply = await eng.processInteractionEvent({
        eventType: evt,
        characterId: cid,
        userName: "Rishi",
        buddyDisplayName: preset.dialogue_identity.characterName,
        seed: 1,
      });
      assert.equal(reply.replySource, "offline_engine");
      assert.equal(reply.onlineProviderUsed, false);
      assert.equal(reply.groundingPassed, true);
      assert.equal(reply.safetyAction, "allow");
      assert.ok(reply.text.length >= 4, `Empty reply for ${cid}/${evt}`);
      assert.ok(reply.responseMetadata, `Missing responseMetadata for ${cid}/${evt}`);
      assert.equal(reply.responseMetadata.characterId, cid);
      if (evt === "click") {
        expansionClickReplies.add(reply.text);
      }
    }
    // Interaction events must NEVER pollute user factual memory.
    assert.equal(eng.getMemoryItems(true, undefined, cid).length, 0);
  }
  assert.ok(expansionClickReplies.size >= 10, "Expansion characters should express distinct click voices");

  // Built-in companions also resolve safely with characterIdentity.
  const profileMap: Record<(typeof BUILTIN_IDS)[number], string> = {
    default_buddy: "best_friend",
    byte: "playful_teaser",
    bubbles: "chaotic_gremlin",
    boo: "calm_companion",
    cutie_gadhi: "cutie_gadhi",
  };
  for (const bid of BUILTIN_IDS) {
    const eng = new PersonalityEngine({ defaultCharacterId: bid, defaultProfileId: profileMap[bid] });
    const reply = await eng.processInteractionEvent({
      eventType: "pet_gentle",
      characterId: bid,
      userName: "Rishi",
      buddyDisplayName: bid,
      characterIdentity: { characterId: bid, displayName: bid, isBuiltin: true },
    });
    assert.equal(reply.replySource, "offline_engine");
    assert.equal(reply.onlineProviderUsed, false);
    assert.ok(reply.text.length >= 4);
    assert.equal(eng.getMemoryItems(true, undefined, bid).length, 0);
  }
});

test("Phase16A-2: Repetition tracking varies consecutive events and RPC dispatch works cleanly", TEST_OPTS, async () => {
  const eng = new PersonalityEngine({ defaultCharacterId: "shinobu", defaultProfileId: "calm_companion" });
  const r1 = await eng.processInteractionEvent({ eventType: "click", characterId: "shinobu", userName: "Rishi" });
  const r2 = await eng.processInteractionEvent({ eventType: "click", characterId: "shinobu", userName: "Rishi" });
  assert.notEqual(r1.text, r2.text, "Consecutive identical interaction events should rotate phrasing");

  // Repeated spam clicks and spontaneous events must not inflate relationship familiarity.
  const relStart = eng.getRelationshipState(undefined, "shinobu").familiarity;
  await eng.processInteractionEvent({ eventType: "repeated_click", characterId: "shinobu", userName: "Rishi" });
  await eng.processInteractionEvent({ eventType: "click_cool_off", characterId: "shinobu", userName: "Rishi" });
  await eng.processInteractionEvent({ eventType: "spontaneous_curious", characterId: "shinobu", userName: "Rishi" });
  const relAfter = eng.getRelationshipState(undefined, "shinobu").familiarity;
  assert.equal(relAfter, relStart);

  // Quiet / busy spontaneous check stays soft and watching/idle.
  const busySpont = await eng.processInteractionEvent({
    eventType: "spontaneous_playful",
    characterId: "shinobu",
    userName: "Rishi",
    isBusy: true,
  });
  assert.equal(busySpont.preferredAnimation, "watching");

  // Verify stdio RPC handler `process_interaction_event`.
  const rpcRes = await dispatchBridgeRequest(eng, {
    id: "req-16a",
    method: "process_interaction_event",
    params: {
      eventType: "pet_long",
      characterId: "mitsuri",
      profileId: "affectionate",
      userName: "Rishi",
      buddyDisplayName: "Mitsuri",
    },
  });
  assert.equal(rpcRes.ok, true);
  const resObj = rpcRes.result as Record<string, unknown>;
  assert.equal(resObj.eventType, "pet_long");
  assert.equal(resObj.characterId, "mitsuri");
  assert.equal(typeof resObj.text, "string");
  assert.ok(String(resObj.text).length > 5);
});
