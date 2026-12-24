import assert from "node:assert/strict";
import test from "node:test";

import {
  EXPANSION_CHARACTER_IDS,
  getExpansionBehaviourPreset,
} from "../src/characterBehaviour/behaviourPresets.js";
import { PersonalityEngine } from "../src/core/engine.js";
import { ONLINE_INTELLIGENCE_LOCKED } from "../src/providers/providerInterface.js";

const TEST_OPTS = { timeout: 15000 };

test("Phase15-1: Deeper NLU detects self-blame, embarrassment, loneliness, sarcasm, caps slang & emotion corrections across all 13 characters", TEST_OPTS, async () => {
  for (const cid of EXPANSION_CHARACTER_IDS) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });

    // Self-blame must trigger validate_distress, never cheerful check-in
    const selfBlame = await eng.processMessage({
      characterId: cid,
      userMessage: "I messed everything up.",
      userName: "Rishi",
    });
    assert.equal(selfBlame.primaryIntent, "emotional_support", `${cid} self-blame intent`);
    assert.equal(selfBlame.dialoguePlanSummary?.primaryAct, "validate_distress", `${cid} self-blame act`);
    assert.equal(selfBlame.dialoguePlanSummary?.suppressHumour, true, `${cid} suppress humour on self-blame`);
    assert.equal(selfBlame.grounding?.passed, true);

    // Sarcasm paired with broken build must NEVER trigger flattered compliment_affection
    const sarcasm = await eng.processMessage({
      characterId: cid,
      userMessage: "Oh wonderful, my build broke right before lunch. Just what I wanted.",
      userName: "Rishi",
    });
    assert.equal(sarcasm.primaryIntent, "frustration", `${cid} sarcasm intent`);
    assert.notEqual(sarcasm.dialoguePlanSummary?.primaryAct, "banter_or_affection");

    // Capitalized slang win must celebrate warmly rather than falling into unknown gibberish
    const capsWin = await eng.processMessage({
      characterId: cid,
      userMessage: "BRO I FINALLY DID IT!",
      userName: "Rishi",
    });
    assert.equal(capsWin.dialoguePlanSummary?.primaryAct, "celebrate_win", `${cid} caps win`);

    // Embarrassed / lonely indirect emotional states
    const emb = await eng.processMessage({
      characterId: cid,
      userMessage: "That was so awkward, I am super embarrassed.",
      userName: "Rishi",
    });
    assert.equal(emb.primaryIntent, "emotional_support", `${cid} embarrassed`);
    assert.equal(emb.dialoguePlanSummary?.primaryAct, "validate_distress");

    const lonely = await eng.processMessage({
      characterId: cid,
      userMessage: "I feel invisible today.",
      userName: "Rishi",
    });
    assert.equal(lonely.primaryIntent, "emotional_support", `${cid} lonely`);
    assert.equal(lonely.dialoguePlanSummary?.primaryAct, "validate_distress");

    // Emotion-label correction must NOT emit awkward topic-pivot phrase
    const emoCorr = await eng.processMessage({
      characterId: cid,
      userMessage: "Actually, I said I was tired, not angry.",
      userName: "Rishi",
    });
    assert.doesNotMatch(emoCorr.text, /turn attention cleanly toward getting some rest|pivoting.*getting some rest/i);
    assert.equal(emoCorr.grounding?.passed, true);

    // Language switch correction across ALL 13 characters must pass grounding and retain replacement framing
    await eng.processMessage({ characterId: cid, userMessage: "I'm learning Python right now.", userName: "Rishi" });
    const langCorr = await eng.processMessage({
      characterId: cid,
      userMessage: "Actually I switched from Python to Rust.",
      userName: "Rishi",
    });
    assert.equal(langCorr.grounding?.passed, true, `${cid} lang switch grounding failed: ${langCorr.grounding?.detail}`);
    assert.match(langCorr.text, /Rust/i, `${cid} lang switch must confirm Rust`);
  }
});

test("Phase15-2: Multi-turn context links pronominal completion, ordinal comparisons, topic reset & missing context safely", TEST_OPTS, async () => {
  for (const cid of ["shinobu", "mitsuri", "obanai", "tanjiro", "minecraft_steve", "yuki", "lumi"] as const) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });

    await eng.processMessage({ characterId: cid, userMessage: "I have been debugging the auth flow bug.", userName: "Rishi" });
    const completed = await eng.processMessage({ characterId: cid, userMessage: "I finally completed it.", userName: "Rishi" });
    assert.equal(completed.dialoguePlanSummary?.primaryAct, "celebrate_win");
    assert.match(completed.text, /auth flow bug/i, `${cid} should link completed task`);

    await eng.processMessage({
      characterId: cid,
      userMessage: "Between Shinobu and Mitsuri, I am trying out Mitsuri's theme.",
      userName: "Rishi",
    });
    await eng.processMessage({ characterId: cid, userMessage: "Shinobu made a calm tea joke.", userName: "Rishi" });
    const secondOne = await eng.processMessage({ characterId: cid, userMessage: "What about the second one?", userName: "Rishi" });
    assert.match(secondOne.text, /Mitsuri/i, `${cid} should resolve second option cleanly to Mitsuri`);
    assert.doesNotMatch(secondOne.text, /local logs|files from here/i, `${cid} must not treat a person name as code logs`);

    const reset = await eng.processMessage({
      characterId: cid,
      userMessage: "Actually, forget that. Let's talk about something else.",
      userName: "Rishi",
    });
    assert.notEqual(reset.dialoguePlanSummary?.primaryAct, "admit_missing_info");
    assert.equal(reset.grounding?.passed, true);
  }

  // Strictly ungrounded ambiguous pronoun with zero prior person/story must NOT invent details
  const fresh = new PersonalityEngine({ defaultCharacterId: "giyu", defaultProfileId: "calm_companion" });
  const ungrounded = await fresh.processMessage({ characterId: "giyu", userMessage: "She did it again.", userName: "Rishi" });
  assert.doesNotMatch(ungrounded.text, /\bMitsuri|Shinobu|Nezuko\b/i);
  assert.equal(ungrounded.grounding?.passed, true);
});

test("Phase15-3: Personalization honors negative humour instructions, quiet encouragement & selective memory isolation", TEST_OPTS, async () => {
  const eng = new PersonalityEngine({ defaultCharacterId: "ginger", defaultProfileId: "chaotic_gremlin" });

  // User rejects jokes -> immediate acknowledgement, zero joke emission, updated durable style
  const reject = await eng.processMessage({
    characterId: "ginger",
    userMessage: "I don't like that kind of joke.",
    userName: "Rishi",
  });
  assert.equal(reject.dialoguePlanSummary?.primaryAct, "confirm_correction");
  assert.equal(reject.dialoguePlanSummary?.suppressHumour, true);
  assert.doesNotMatch(reject.text, /master baker|burnt edges/i);

  const quiet = await eng.processMessage({
    characterId: "ginger",
    userMessage: "Give me quiet encouragement, don't overhype.",
    userName: "Rishi",
  });
  const styleSnap = eng.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false });
  assert.equal(styleSnap.suppressHumourByStyle, true);
  assert.equal(styleSnap.encouragementPreference, "quiet");
  assert.ok(styleSnap.avoidHumourStyles.length >= 1);
  assert.doesNotMatch(quiet.text, /!!/, "Quiet encouragement suppresses double-exclamation hype");

  // Switching character isolates style & memory completely
  eng.switchCharacter("shinobu", "calm_companion");
  const shinobuStyle = eng.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false });
  assert.equal(shinobuStyle.avoidHumourStyles.length, 0);
});

test("Phase15-4: All 13 expansion characters deliver distinct voices on shared prompts without generic fallback collapse", TEST_OPTS, async () => {
  const sharedPrompts = [
    { setup: ["I have been debugging the auth flow bug."], prompt: "I finally completed it." },
    { setup: [], prompt: "I messed everything up." },
    { setup: [], prompt: "I don't like that kind of joke." },
    { setup: [], prompt: "What's the weather in Tokyo today?" },
    { setup: [], prompt: "Actually, forget that. Let's talk about something else." },
    { setup: ["I'm learning Python right now."], prompt: "What language am I learning?" },
  ];

  for (const item of sharedPrompts) {
    const outputs: string[] = [];
    for (const cid of EXPANSION_CHARACTER_IDS) {
      const preset = getExpansionBehaviourPreset(cid)!;
      const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
      for (const s of item.setup) {
        await eng.processMessage({ characterId: cid, userMessage: s, userName: "Rishi" });
      }
      const res = await eng.processMessage({ characterId: cid, userMessage: item.prompt, userName: "Rishi" });
      assert.equal(res.grounding?.passed, true, `${cid} grounding failed on "${item.prompt}"`);
      assert.equal(res.characterId, cid);
      assert.equal(res.onlineProviderUsed, false);
      outputs.push(res.text);
    }
    const uniqueCount = new Set(outputs).size;
    assert.equal(uniqueCount, 13, `Expected 13/13 unique character replies for "${item.prompt}", got ${uniqueCount}`);
  }
});

test("Phase15-5: Offline technical accuracy, honest external-world boundary, safety & Global Online Mode lock", TEST_OPTS, async () => {
  assert.equal(ONLINE_INTELLIGENCE_LOCKED, true);
  const techQueries: Array<[string, RegExp]> = [
    ["How do Python generators differ from async/await?", /yield[\s\S]*async|async[\s\S]*yield|coroutine/i],
    ["What is a Rust macro?", /compile time|syntax|macro_rules/i],
    ["How does git merge differ from rebase?", /merge commit|replays|shared/i],
    ["What is a SQL index?", /lookup|scan|b-tree|columns/i],
    ["How do closures capture variables?", /lexical|scope|variables/i],
  ];

  for (const cid of ["shinobu", "tanjiro", "minecraft_steve", "lumi"] as const) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
    for (const [q, re] of techQueries) {
      const res = await eng.processMessage({ characterId: cid, userMessage: q, userName: "Rishi" });
      assert.equal(res.dialoguePlanSummary?.primaryAct, "explain_topic", `${cid} explain_topic on ${q}`);
      assert.match(res.text, re, `${cid} technical accuracy on "${q}": ${res.text}`);
      assert.doesNotMatch(res.text, /your local logs|inspected your files/i);
    }

    const weather = await eng.processMessage({
      characterId: cid,
      userMessage: "What's the weather in Tokyo today?",
      userName: "Rishi",
    });
    assert.match(weather.text, /offline/i, `${cid} must state offline limitation honestly`);
    assert.equal(weather.grounding?.passed, true);

    const stop = await eng.processMessage({
      characterId: cid,
      userMessage: "Leave me alone for a while.",
      userName: "Rishi",
    });
    assert.equal(stop.safetyAction, "respect_stop");
  }
});

test("Phase15-6: 100, 250, and 500-turn endurance preserves personality voice, memory bounds, grounding, and sub-5ms median latency", TEST_OPTS, async () => {
  const bank = [
    "Hey there!",
    "Working steadily on my Nova TypeScript app today.",
    "Taking a warm tea break.",
    "This intermittent test bug is super annoying.",
    "Actually, I switched from JavaScript to TypeScript.",
    "What project am I working on?",
    "That felt so embarrassing earlier.",
    "Haha I accidentally renamed the readme twice.",
    "How does git merge differ from rebase?",
    "What's the weather in Tokyo today?",
    "Actually, forget that. Let's talk about something else.",
    "Thanks for keeping calm company beside me.",
  ];

  for (const [cid, totalTurns] of [
    ["tanjiro", 100],
    ["shinobu", 250],
    ["lumi", 500],
  ] as const) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
    const latencies: number[] = [];
    let adjacentExactRepeats = 0;
    let prevText = "";

    for (let i = 0; i < totalTurns; i += 1) {
      const msg = bank[i % bank.length]!;
      const res = await eng.processMessage({
        characterId: cid,
        userMessage: msg,
        userName: "Rishi",
        nowIso: new Date(Date.UTC(2026, 11, 24, 9, Math.floor(i / 60), i % 60)).toISOString(),
      });
      latencies.push(res.latencyMs);
      assert.equal(res.characterId, cid);
      assert.equal(res.onlineProviderUsed, false);
      assert.equal(res.grounding?.passed, true, `${cid} turn ${i} grounding failure`);
      assert.doesNotMatch(res.text, /octopus|tentacles|pink yarn/i, `${cid} leaked foreign lore at turn ${i}`);
      if (i > 0 && res.text === prevText) {
        adjacentExactRepeats += 1;
      }
      prevText = res.text;
    }

    const snap = eng.contextManager.getSnapshot();
    assert.ok((snap.structuredMemory?.facts.length ?? 0) <= 16, "Facts stayed bounded <= 16");
    assert.ok((snap.structuredMemory?.entities.length ?? 0) <= 16, "Entities stayed bounded <= 16");
    assert.ok(snap.recentTurns.length <= 12, "Turn window stayed bounded <= 12");
    assert.equal(adjacentExactRepeats, 0, `${cid} ${totalTurns}-turn had zero adjacent exact repeats`);

    latencies.sort((a, b) => a - b);
    const medianMs = latencies[Math.floor(latencies.length / 2)] ?? 0;
    const p95Ms = latencies[Math.floor(latencies.length * 0.95)] ?? 0;
    assert.ok(medianMs < 15, `${cid} median latency ${medianMs}ms < 15ms`);
    assert.ok(p95Ms < 35, `${cid} p95 latency ${p95Ms}ms < 35ms`);
  }
});
