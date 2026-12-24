import assert from "node:assert/strict";
import test from "node:test";

import {
  EXPANSION_CHARACTER_IDS,
  getExpansionBehaviourPreset,
} from "../src/characterBehaviour/behaviourPresets.js";
import { PersonalityEngine } from "../src/core/engine.js";
import { normalizeMessyEnglish } from "../src/intent/textNormalizer.js";
import { ONLINE_INTELLIGENCE_LOCKED } from "../src/providers/providerInterface.js";

const TEST_OPTS = { timeout: 20000 };

test("Phase15.1-1: Messy spelling, Hinglish mood, multi-nuance emotions, and resigned chill across characters", TEST_OPTS, async () => {
  const norm = normalizeMessyEnglish("broooo i keep maknig sily typos today cuz im tirred & exhaustedd lol");
  assert.match(norm.normalized, /\bmaking\b/i);
  assert.match(norm.normalized, /\bsilly\b/i);
  assert.match(norm.normalized, /\btired\b/i);
  assert.match(norm.normalized, /\bexhausted\b/i);

  for (const cid of ["shinobu", "obanai", "tanjiro", "nezuko"] as const) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });

    // 1. Stretched casual win after debugging setup
    await eng.processMessage({ characterId: cid, userMessage: "I have been debugging the auth flow bug.", userName: "Rishi" });
    const win = await eng.processMessage({ characterId: cid, userMessage: "broooo i finally fixed that stupid bug", userName: "Rishi" });
    assert.equal(win.dialoguePlanSummary?.primaryAct, "celebrate_win", `${cid} stretched bug win`);
    assert.equal(win.grounding?.passed, true);

    // 2. Resigned "its fine whatever" must NOT cheer or blush as positive endorsement
    const resigned = await eng.processMessage({ characterId: cid, userMessage: "its fine whatever", userName: "Rishi" });
    assert.equal(resigned.dialoguePlanSummary?.primaryAct, "validate_distress", `${cid} resigned chill`);
    assert.equal(resigned.dialoguePlanSummary?.suppressHumour, true);

    // 3. Frustrated joking ("haha my app just crashed for the 10th time lol i'm losing it") — no fake missing "it"
    const fj = await eng.processMessage({
      characterId: cid,
      userMessage: "haha my app just crashed for the 10th time lol i'm losing it",
      userName: "Rishi",
    });
    assert.equal(fj.dialoguePlanSummary?.primaryAct, "validate_distress", `${cid} frustrated joking`);
    assert.doesNotMatch(fj.text, /missing detail|didn't catch what "it"/i);

    // 4. Excited + nervous combo
    const en = await eng.processMessage({
      characterId: cid,
      userMessage: "I'm excited for my interview tomorrow but super nervous too!",
      userName: "Rishi",
    });
    assert.equal(en.dialoguePlanSummary?.primaryAct, "validate_distress", `${cid} excited+nervous`);

    // 5. Masked pride ("eh i finally solved the hard algorithm problem, no big deal i guess")
    const pm = await eng.processMessage({
      characterId: cid,
      userMessage: "eh i finally solved the hard algorithm problem, no big deal i guess",
      userName: "Rishi",
    });
    assert.equal(pm.dialoguePlanSummary?.primaryAct, "celebrate_win", `${cid} proud masked`);

    // 6. Hinglish distress ("yaar aaj mood thoda off hai, debug bhi nahi ho raha") must NOT trigger character intro
    const hg = await eng.processMessage({
      characterId: cid,
      userMessage: "yaar aaj mood thoda off hai, debug bhi nahi ho raha",
      userName: "Rishi",
    });
    assert.equal(hg.primaryIntent, "emotional_support", `${cid} hinglish distress`);
    assert.equal(hg.dialoguePlanSummary?.primaryAct, "validate_distress");
    assert.doesNotMatch(hg.text, /I'm .+ in desktop mood/i);
  }
});

test("Phase15.1-2: ActiveConversationThread multi-turn TypeScript thread, informal correction, and yesterday guard", TEST_OPTS, async () => {
  const shinobuPreset = getExpansionBehaviourPreset("shinobu")!;
  const tsEng = new PersonalityEngine({ defaultCharacterId: "shinobu", defaultProfileId: shinobuPreset.base_profile_id });

  const t1 = await tsEng.processMessage({ characterId: "shinobu", userMessage: "I want to learn TypeScript.", userName: "Rishi" });
  assert.equal(t1.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.match(t1.text, /TypeScript/i);
  assert.equal(tsEng.contextManager.getSnapshot().activeThread?.topic, "typescript");

  const t2 = await tsEng.processMessage({ characterId: "shinobu", userMessage: "Start with interfaces.", userName: "Rishi" });
  assert.equal(t2.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.match(t2.text, /interface/i);
  assert.equal(tsEng.contextManager.getSnapshot().activeThread?.lastConceptId, "typescript_interfaces");

  const t3 = await tsEng.processMessage({ characterId: "shinobu", userMessage: "Now compare it with types.", userName: "Rishi" });
  assert.equal(t3.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.match(t3.text, /interface/i);
  assert.match(t3.text, /type|union/i);
  assert.equal(t3.grounding?.passed, true);

  const t4 = await tsEng.processMessage({ characterId: "shinobu", userMessage: "Give me a small example.", userName: "Rishi" });
  assert.equal(t4.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.match(t4.text, /Example:\s*`.*interface\s+User/i);

  // Informal "nah wait i meant the other one" between Shinobu and Mitsuri
  const optEng = new PersonalityEngine({ defaultCharacterId: "obanai", defaultProfileId: "tsundere" });
  await optEng.processMessage({
    characterId: "obanai",
    userMessage: "Between Shinobu and Mitsuri, I am trying out Shinobu's theme.",
    userName: "Rishi",
  });
  const flip = await optEng.processMessage({
    characterId: "obanai",
    userMessage: "nah wait i meant the other one",
    userName: "Rishi",
  });
  assert.equal(flip.dialoguePlanSummary?.primaryAct, "confirm_correction");
  assert.match(flip.text, /Mitsuri/i);

  // Honest "yesterday" boundary (must never treat yesterday as a stored session entity)
  const yester = await optEng.processMessage({
    characterId: "obanai",
    userMessage: "you know what happened yesterday?",
    userName: "Rishi",
  });
  assert.equal(yester.dialoguePlanSummary?.primaryAct, "admit_missing_info");
  assert.equal(yester.grounding?.passed, true);

  // Explicit topic abandon + immediate pivot to React
  await optEng.processMessage({ characterId: "obanai", userMessage: "This CSS bug is annoying.", userName: "Rishi" });
  const pivot = await optEng.processMessage({
    characterId: "obanai",
    userMessage: "leave it. anyway what about react",
    userName: "Rishi",
  });
  assert.equal(pivot.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.match(pivot.text, /React/i);
  assert.doesNotMatch(pivot.text, /\bCSS\b/i);
});

test("Phase15.1-3: Multi-intent constraint preservation, code-only requests, and style preferences", TEST_OPTS, async () => {
  const tanjiroPreset = getExpansionBehaviourPreset("tanjiro")!;
  const eng = new PersonalityEngine({ defaultCharacterId: "tanjiro", defaultProfileId: tanjiroPreset.base_profile_id });

  await eng.processMessage({
    characterId: "tanjiro",
    userMessage: "We have two helper functions: parseInput and validateInput.",
    userName: "Rishi",
  });
  const multi = await eng.processMessage({
    characterId: "tanjiro",
    userMessage: "That solution worked, but explain why the second function is necessary, and keep it short.",
    userName: "Rishi",
  });
  assert.equal(multi.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.equal(multi.dialoguePlanSummary?.targetLength, "short");
  assert.match(multi.text, /Glad that worked/i);
  assert.match(multi.text, /validateInput/i);
  assert.match(multi.text, /can't inspect your local code/i);

  const codeOnly = await eng.processMessage({
    characterId: "tanjiro",
    userMessage: "How do Python list comprehensions work? Just give me the code.",
    userName: "Rishi",
  });
  assert.equal(codeOnly.dialoguePlanSummary?.primaryAct, "explain_topic");
  assert.match(codeOnly.text, /Example \(Python list comprehensions\):/i);

  // New preference flags: prefersExamples + stop asking questions
  await eng.processMessage({ characterId: "tanjiro", userMessage: "Always give me examples when explaining.", userName: "Rishi" });
  await eng.processMessage({ characterId: "tanjiro", userMessage: "Ask fewer questions please.", userName: "Rishi" });
  const eff = eng.styleTracker.getEffectiveStyle({ isDistress: false, isTechnical: false });
  assert.equal(eff.prefersExamples, true);
  assert.equal(eff.prefersFewerQuestions, true);

  const afterNoQ = await eng.processMessage({ characterId: "tanjiro", userMessage: "I'm organizing my notes today.", userName: "Rishi" });
  assert.equal(afterNoQ.text.includes("?"), false, "prefersFewerQuestions must suppress follow-up questions");
});

test("Phase15.1-4: All 13 expansion characters remain strongly differentiated on shared prompts without lore leakage", TEST_OPTS, async () => {
  const sharedPrompts = [
    { name: "technical", msg: "Explain how binary search works in C++ or Python." },
    { name: "resigned", msg: "its fine whatever" },
    { name: "proud_masked", msg: "eh i finally solved the hard algorithm problem, no big deal i guess" },
    { name: "yesterday", msg: "you know what happened yesterday?" },
  ];

  for (const probe of sharedPrompts) {
    const seen = new Set<string>();
    for (const cid of EXPANSION_CHARACTER_IDS) {
      const preset = getExpansionBehaviourPreset(cid)!;
      const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
      const res = await eng.processMessage({ characterId: cid, userMessage: probe.msg, userName: "Rishi" });
      assert.equal(res.onlineProviderUsed, false);
      assert.equal(ONLINE_INTELLIGENCE_LOCKED, true);
      assert.equal(res.grounding?.passed, true, `${cid} ${probe.name} grounding`);
      assert.doesNotMatch(res.text, /octopus|tentacles|pink yarn/i, `${cid} lore leak`);
      seen.add(res.text);
    }
    assert.equal(seen.size, 13, `All 13 characters must produce distinct replies on ${probe.name} (got ${seen.size}/13)`);
  }
});

test("Phase15.1-5: Expanded CS/web/workflow knowledge remains offline-honest and avoids false triggers on switches or recall", TEST_OPTS, async () => {
  const preset = getExpansionBehaviourPreset("minecraft_steve")!;
  const eng = new PersonalityEngine({ defaultCharacterId: "minecraft_steve", defaultProfileId: preset.base_profile_id });

  const queries: Array<[string, RegExp]> = [
    ["Explain how binary search works in C++ or Python.", /O\(log n\)/i],
    ["What is React useEffect cleanup and give a short example?", /clearInterval|unmount|cleanup/i],
    ["Explain Git merge vs rebase cleanly.", /merge|rebase|history/i],
    ["How does SQL index improve queries?", /B-tree|WHERE|JOIN/i],
    ["Explain HTTP REST status codes and idempotency.", /GET|PUT|4xx|idempotent/i],
    ["What is RAII in C++?", /scope|destructors|unique_ptr/i],
  ];
  for (const [msg, re] of queries) {
    const r = await eng.processMessage({ characterId: "minecraft_steve", userMessage: msg, userName: "Rishi" });
    assert.equal(r.dialoguePlanSummary?.primaryAct, "explain_topic", msg);
    assert.match(r.text, re, msg);
  }

  // Personal recall & language switch must NOT be hijacked by topic encyclopedia
  await eng.processMessage({ characterId: "minecraft_steve", userMessage: "I am learning Python.", userName: "Rishi" });
  const sw = await eng.processMessage({ characterId: "minecraft_steve", userMessage: "Actually I switched from Python to Rust.", userName: "Rishi" });
  assert.equal(sw.dialoguePlanSummary?.primaryAct, "confirm_correction");
  assert.match(sw.text, /Rust/i);

  const rec = await eng.processMessage({ characterId: "minecraft_steve", userMessage: "Remind me what I was learning again?", userName: "Rishi" });
  assert.equal(rec.dialoguePlanSummary?.primaryAct, "answer_memory_recall");
  assert.match(rec.text, /Rust/i);
});

test("Phase15.1-6: 250-turn endurance across all 13 characters keeps memory bounded, zero adjacent repeats, and sub-15ms median latency", TEST_OPTS, async () => {
  const bank = [
    "hey there",
    "working on a typescript project today",
    "ugh css flexbox keeps wrapping weirdly",
    "broooo i finally fixed that alignment bug",
    "its fine whatever",
    "explain closures briefly",
    "actually i'm tired not upset",
    "what project am i working on?",
    "haha my build crashed 5 times lol i'm losing it",
    "I'm excited for my demo tomorrow but nervous too!",
    "yaar aaj mood thoda off hai",
    "thanks, let's take a quiet breather",
  ];

  for (const cid of EXPANSION_CHARACTER_IDS) {
    const preset = getExpansionBehaviourPreset(cid)!;
    const eng = new PersonalityEngine({ defaultCharacterId: cid, defaultProfileId: preset.base_profile_id });
    let prev = "";
    let adjRepeats = 0;
    const unique = new Set<string>();
    const latencies: number[] = [];

    for (let i = 0; i < 250; i += 1) {
      const r = await eng.processMessage({
        characterId: cid,
        userMessage: bank[i % bank.length]!,
        userName: "Rishi",
        nowIso: new Date(Date.UTC(2026, 11, 24, 10, Math.floor(i / 60), i % 60)).toISOString(),
      });
      latencies.push(r.latencyMs);
      assert.equal(r.grounding?.passed, true, `${cid} turn ${i} grounding failure`);
      assert.doesNotMatch(r.text, /octopus|tentacles|pink yarn/i, `${cid} turn ${i} lore leak`);
      if (i > 0 && r.text === prev) adjRepeats += 1;
      prev = r.text;
      unique.add(r.text);
    }

    const snap = eng.contextManager.getSnapshot();
    assert.ok((snap.structuredMemory?.facts.length ?? 0) <= 16, `${cid} facts bounded`);
    assert.ok(snap.recentTurns.length <= 12, `${cid} recentTurns bounded`);
    assert.equal(adjRepeats, 0, `${cid} zero adjacent exact repeats`);
    assert.ok(unique.size >= 40, `${cid} unique replies ${unique.size} >= 40 across 250 cycled turns`);
    latencies.sort((a, b) => a - b);
    const median = latencies[Math.floor(latencies.length / 2)] ?? 0;
    assert.ok(median < 15, `${cid} median ${median}ms < 15ms`);
  }
});
