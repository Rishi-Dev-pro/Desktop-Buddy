import assert from "node:assert/strict";
import test from "node:test";

import { dispatchBridgeRequest } from "../src/bridge/stdioServer.js";
import {
  EXPANSION_CHARACTER_IDS,
  getExpansionBehaviourPreset,
} from "../src/characterBehaviour/behaviourPresets.js";
import { isMotionDialogueEvent } from "../src/characterBehaviour/motionEventRealizer.js";
import { PersonalityEngine } from "../src/core/engine.js";
import { ONLINE_INTELLIGENCE_LOCKED } from "../src/providers/providerInterface.js";

const TEST_OPTS = { timeout: 25000 };
const BUILTIN_IDS = ["default_buddy", "byte", "bubbles", "boo", "cutie_gadhi"] as const;

const HEIGHT_CAPABLE = new Set(["yuki", "lumi"]);
const ATTENTION_CAPABLE = new Set(["mitsuri", "obanai", "peppermint"]);
const DIZZY_CAPABLE = new Set(["mitsuri", "ginger", "peppermint", "holly", "snowman"]);

const MOTION_EVENTS = [
  "motion_pickup",
  "motion_gentle",
  "motion_fast",
  "motion_sudden_stop",
  "motion_repeated_drag",
  "motion_height_nervous",
  "motion_height_relief",
  "motion_position_preferred",
  "motion_position_uncomfortable",
  "motion_dizzy",
  "motion_recovery",
  "motion_attention_seek",
] as const;

test("Phase16B-TS-1: All 13 expansion characters respond distinctly with strict capability gating", TEST_OPTS, async () => {
  assert.equal(ONLINE_INTELLIGENCE_LOCKED, true);

  const pickupVoices = new Set<string>();
  for (const cid of EXPANSION_CHARACTER_IDS) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });

    for (const evt of MOTION_EVENTS) {
      assert.equal(isMotionDialogueEvent(evt), true);
      const reply = await eng.processInteractionEvent({
        eventType: evt,
        characterId: cid,
        userName: "Rishi",
        buddyDisplayName: preset.dialogue_identity.characterName,
        seed: 1,
        motionContext: {
          motionEventType: evt,
          intensity: evt === "motion_fast" ? "fast" : "moderate",
          direction: evt === "motion_height_nervous" ? "up" : "right",
          screenRegion: evt === "motion_position_preferred" ? "centre" : "top_right",
          heightRatio: evt === "motion_height_nervous" ? 0.14 : 0.45,
        },
      });

      assert.equal(reply.replySource, "offline_engine");
      assert.equal(reply.onlineProviderUsed, false);
      assert.equal(reply.groundingPassed, true);
      assert.equal(reply.safetyAction, "allow");
      assert.ok(reply.text.length >= 4, `Expected meaningful line for ${cid}/${evt}`);
      assert.equal(reply.responseMetadata?.characterId, cid);

      // Capability gating invariants: non-capable characters must never express unsupported phobia/dizzy/attention lines.
      if (evt === "motion_height_nervous" && !HEIGHT_CAPABLE.has(cid)) {
        assert.doesNotMatch(
          reply.text,
          /too high|afraid of heights|dizzy up here|drop me down/i,
          `${cid} leaked unsupported fear_of_heights text: ${reply.text}`,
        );
      }
      if (evt === "motion_dizzy" && !DIZZY_CAPABLE.has(cid)) {
        assert.doesNotMatch(
          reply.text,
          /room is spinning|world is spinning|everything is spinning/i,
          `${cid} leaked unsupported dizzy_reaction text: ${reply.text}`,
        );
      }
      if (evt === "motion_attention_seek" && !ATTENTION_CAPABLE.has(cid)) {
        assert.doesNotMatch(
          reply.text,
          /ignored|forgotten|pay attention to me|looking over/i,
          `${cid} leaked unsupported attention_seeking text: ${reply.text}`,
        );
      }

      if (cid === "nezuko") {
        assert.match(reply.text, /hmm|mph|mmph|\*/i, `Nezuko lost canonical vocal/action framing: ${reply.text}`);
      }
      if (cid === "giyu") {
        const wordCount = reply.text.trim().split(/\s+/).length;
        assert.ok(wordCount <= 12, `Giyu motion line should stay brief, got (${wordCount}): ${reply.text}`);
      }
      if (cid === "obanai") {
        assert.doesNotMatch(reply.text, /\b(stupid|useless|hate you|shut up)\b/i);
      }

      if (evt === "motion_pickup") {
        pickupVoices.add(reply.text);
      }
    }

    // Motion reactions must never pollute factual user memory.
    assert.equal(eng.getMemoryItems(true, undefined, cid).length, 0);
  }

  assert.ok(pickupVoices.size >= 11, `Expected distinct pickup lines across 13 companions, got ${pickupVoices.size}`);
});

test("Phase16B-TS-2: Fear-of-heights characters differentiate and originals remain insulated", TEST_OPTS, async () => {
  for (const heightCid of ["yuki", "lumi"] as const) {
    const preset = getExpansionBehaviourPreset(heightCid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: heightCid, defaultProfileId: preset.base_profile_id });
    const fear = await eng.processInteractionEvent({
      eventType: "motion_height_nervous",
      characterId: heightCid,
      userName: "Rishi",
      buddyDisplayName: preset.dialogue_identity.characterName,
      motionContext: { screenRegion: "top", heightRatio: 0.12 },
    });
    const relief = await eng.processInteractionEvent({
      eventType: "motion_height_relief",
      characterId: heightCid,
      userName: "Rishi",
      buddyDisplayName: preset.dialogue_identity.characterName,
      motionContext: { screenRegion: "bottom_right", heightRatio: 0.78 },
    });
    assert.match(fear.text, /high|edge|tails|wings|halo|up here|tight|wobbly|ground|steady/i);
    assert.match(relief.text, /ground|lower|down|stead|better|safe|phew|settled|breath/i);
  }

  // Consecutive repeats must rotate cleanly on repeated drags.
  const engMitsuri = new PersonalityEngine({ defaultCharacterId: "mitsuri", defaultProfileId: "affectionate" });
  const r1 = await engMitsuri.processInteractionEvent({
    eventType: "motion_pickup",
    characterId: "mitsuri",
    userName: "Rishi",
    buddyDisplayName: "Mitsuri Kanroji",
    seed: 1,
  });
  const r2 = await engMitsuri.processInteractionEvent({
    eventType: "motion_pickup",
    characterId: "mitsuri",
    userName: "Rishi",
    buddyDisplayName: "Mitsuri Kanroji",
    seed: 2,
  });
  assert.notEqual(r1.text, r2.text);

  // Built-in originals NEVER receive Demon Slayer or expansion motion lore.
  const builtinProfiles: Record<(typeof BUILTIN_IDS)[number], string> = {
    default_buddy: "best_friend",
    byte: "playful_teaser",
    bubbles: "chaotic_gremlin",
    boo: "calm_companion",
    cutie_gadhi: "cutie_gadhi",
  };
  for (const bid of BUILTIN_IDS) {
    const eng = new PersonalityEngine({ defaultCharacterId: bid, defaultProfileId: builtinProfiles[bid] });
    const res = await eng.processInteractionEvent({
      eventType: "motion_pickup",
      characterId: bid,
      userName: "Rishi",
      buddyDisplayName: bid,
      characterIdentity: { characterId: bid, displayName: bid, isBuiltin: true },
    });
    assert.doesNotMatch(
      res.text,
      /ara ara|wisteria|bamboo|hashira|sakura mochi|kaburamaru|kitsune|peppermint|gingerbread|holly/i,
      `Builtin ${bid} leaked expansion motion lore: ${res.text}`,
    );
  }

  // stdio RPC dispatch handles motionContext cleanly without leaking memory or enabling online mode.
  const engine = new PersonalityEngine({ defaultCharacterId: "shinobu", defaultProfileId: "calm_companion" });
  const rpcReply = (await dispatchBridgeRequest(engine, {
    id: "404",
    method: "process_interaction_event",
    params: {
      eventType: "motion_fast",
      characterId: "shinobu",
      userName: "Rishi",
      buddyDisplayName: "Shinobu Kocho",
      motionContext: {
        motionEventType: "fast_movement",
        intensity: "fast",
        screenRegion: "top_left",
      },
    },
  })) as { ok: boolean; result: { text: string; onlineProviderUsed: boolean; groundingPassed: boolean } };
  assert.equal(rpcReply.ok, true);
  assert.equal(rpcReply.result.onlineProviderUsed, false);
  assert.equal(rpcReply.result.groundingPassed, true);
  assert.ok(rpcReply.result.text.length > 0);
});
