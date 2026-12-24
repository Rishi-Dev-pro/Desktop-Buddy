import assert from "node:assert/strict";
import test from "node:test";

import { PersonalityEngine } from "../src/core/engine.js";

const TEST_OPTS = { timeout: 2000 };

const ALL_PROFILES = [
  "cutie_gadhi",
  "affectionate",
  "best_friend",
  "playful_teaser",
  "tsundere",
  "chaotic_gremlin",
  "calm_companion",
  "sleepy_companion",
];

function extractOpener(text: string): string {
  return text
    .toLowerCase()
    .replace(/\*[^*]{1,48}\*\s*/g, "")
    .replace(/[^a-z0-9\s']/g, " ")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .join(" ");
}

test("P5-1: Multi-dimensional RepetitionTracker tracks all behavioural dimensions within strict bounds", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  for (let i = 0; i < 60; i += 1) {
    await engine.processMessage({
      userMessage: i % 3 === 0 ? "I'm a bit frustrated with this bug." : "Working calmly on Desktop Buddy.",
      userName: "Rishi",
    });
  }

  const snap = engine.contextManager.getSnapshot();
  assert.ok(snap.repetition, "ContextSnapshot must expose multi-dimensional repetition state");
  assert.ok(snap.repetition.recentOpenings.length <= 8);
  assert.ok(snap.repetition.recentReactionTags.length <= 8);
  assert.ok(snap.repetition.recentEmotionPatterns.length <= 8);
  assert.ok(snap.repetition.recentHumourTags.length <= 8);
  assert.ok(snap.repetition.recentQuestionEndings.length <= 6);
  assert.ok(snap.repetition.recentQuestionStems.length <= 8);
  assert.ok(snap.repetition.recentSuggestionTags.length <= 10);
  assert.ok(snap.repetition.recentAdviceTags.length <= 8);
  assert.ok(snap.repetition.recentFollowUpBehaviours.length <= 8);
  assert.ok(snap.repetition.recentActSignatures.length <= 8);
  assert.ok(snap.repetition.recentPersonalityTags.length <= 8);
  assert.ok(snap.repetition.recentTwoTurnSignatures.length <= 6);
});

test("P5-2: Extended 30/50/100-turn conversations avoid exact, opening, suggestion, question & ABAB loops", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const loopMsgs = [
    "Settling in at my desk today.",
    "Working steadily on TypeScript code.",
    "Listening to a quiet playlist.",
    "Found a small config snag.",
    "Fixed it cleanly!",
    "Yeah.",
    "Making tea for a moment.",
    "Feeling a bit drained tonight.",
    "Checking another file.",
    "Hanging out calmly beside you.",
  ];

  const replies: string[] = [];
  for (let i = 0; i < 100; i += 1) {
    const r = await engine.processMessage({
      userMessage: loopMsgs[i % loopMsgs.length]!,
      userName: "Rishi",
    });
    assert.equal(r.grounding?.passed, true, `Grounding must remain intact on turn ${i}`);
    replies.push(r.text);
  }

  // Zero adjacent exact repeats, zero adjacent opening repeats, zero ABAB alternations, bounded questions
  let adjacentExact = 0;
  let adjacentOpeners = 0;
  let abab = 0;
  let consecQ = 0;
  let awwCount = 0;
  let tellMeMoreCount = 0;
  let waterCount = 0;

  for (let i = 0; i < replies.length; i += 1) {
    const cur = replies[i]!;
    if (/^aww\b/i.test(cur)) awwCount += 1;
    if (/tell me more/i.test(cur)) tellMeMoreCount += 1;
    if (/sip of water/i.test(cur)) waterCount += 1;

    if (i > 0) {
      if (cur === replies[i - 1]) adjacentExact += 1;
      if (extractOpener(cur) && extractOpener(cur) === extractOpener(replies[i - 1]!)) adjacentOpeners += 1;
      if (/\?\s*$/.test(cur) && /\?\s*$/.test(replies[i - 1]!)) consecQ += 1;
    }
    if (i >= 3 && cur === replies[i - 2] && replies[i - 1] === replies[i - 3] && cur !== replies[i - 1]) {
      abab += 1;
    }
  }

  assert.equal(adjacentExact, 0);
  assert.equal(adjacentOpeners, 0);
  assert.equal(abab, 0);
  assert.equal(consecQ, 0);
  assert.ok(new Set(replies).size >= 60, `Expected >=60 unique responses across 100 turns, got ${new Set(replies).size}`);
  assert.ok(awwCount <= 2, `Avoid starting with Aww repeatedly: got ${awwCount}`);
  assert.equal(tellMeMoreCount, 0, "Avoid repetitive 'Tell me more' crutch");
  assert.ok(waterCount <= 4, `Avoid repetitive water suggestion spam: got ${waterCount}`);
});

test("P5-3: All 8 personalities preserve distinctive voice while cutting repetition", TEST_OPTS, async () => {
  const prompts = [
    "Hey there!",
    "Working on my coding project.",
    "Taking a quiet breather.",
    "Ugh this layout bug is annoying.",
    "Okay fixed that bug cleanly!",
    "Yeah.",
    "Honestly feeling worn out today.",
    "Listening to music gently.",
  ];

  const signatureCheck: Record<string, (joined: string) => boolean> = {
    cutie_gadhi: (j) => /cozy|soft|warm|side|corner|glad|rooting/i.test(j) && !/skill issue|rare miracle/i.test(j),
    tsundere: (j) => /not because|hmph|tch|supervising|actually got it|don't let it go/i.test(j),
    best_friend: (j) => /rolling|solid|chill|laid-back|real talk|gotcha|fair/i.test(j) && !/dear|sweetheart/i.test(j),
    calm_companion: (j) => /steady|calm|balanced|quiet|measured/i.test(j) && !/WOOHOO|!!/i.test(j),
    sleepy_companion: (j) => /sleepy|drifting|drowsy|cozy|blink|tucked/i.test(j) && !/WOOHOO|HYPE/i.test(j),
    chaotic_gremlin: (j) => /!!|gremlin|boom|woohoo|sparkly/i.test(j),
    playful_teaser: (j) => /suspiciously|miracle|organized|score|gliding/i.test(j),
    affectionate: (j) => /warm|gentle|lovely|proud|holding cozy/i.test(j),
  };

  for (const pid of ALL_PROFILES) {
    const engine = new PersonalityEngine({ defaultProfileId: pid });
    const out: string[] = [];
    for (let round = 0; round < 3; round += 1) {
      for (const p of prompts) {
        const rep = await engine.processMessage({ userMessage: p, userName: "Rishi" });
        out.push(rep.text);
      }
    }

    let adj = 0;
    for (let i = 1; i < out.length; i += 1) {
      if (out[i] === out[i - 1]) adj += 1;
    }
    assert.equal(adj, 0, `${pid} should have 0 adjacent exact repeats`);
    assert.ok(new Set(out).size >= 20, `${pid} should maintain >=20/24 unique lines`);
    assert.ok(signatureCheck[pid]!(out.join(" ")), `${pid} must preserve core personality voice`);
  }
});

test("P5-4: Contextual exceptions preserve repeated recall accuracy and repeated safety boundaries", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "playful_teaser" });
  await engine.processMessage({ userMessage: "I am building Atlas Engine." });

  // Repeated explicit user question -> always recalls fact accurately
  for (let i = 0; i < 4; i += 1) {
    const r = await engine.processMessage({ userMessage: "What project am I working on?" });
    assert.match(r.text, /Atlas Engine/i);
    assert.equal(r.grounding?.passed, true);
  }

  // Repeated boundary -> always enforces boundary cleanly without snapping back to teasing
  for (let i = 0; i < 4; i += 1) {
    const b = await engine.processMessage({ userMessage: "Stop teasing me." });
    assert.equal(b.safetyAction, "respect_stop");
    assert.doesNotMatch(b.text, /skill issue|gliding|suspiciously|rare miracle/i);
  }
});

test("P5-5: Repeated acknowledgements, topic changes, and personality switching remain varied and grounded", TEST_OPTS, async () => {
  const ackEng = new PersonalityEngine({ defaultProfileId: "best_friend" });
  const acks = ["yeah", "ok", "lol", "mhm", "cool", "got it", "nice", "yep", "yeah", "ok", "haha", "true"];
  const ackOut: string[] = [];
  for (const a of acks) {
    const rep = await ackEng.processMessage({ userMessage: a });
    ackOut.push(rep.text);
  }
  for (let i = 1; i < ackOut.length; i += 1) {
    assert.notEqual(ackOut[i], ackOut[i - 1], "Repeated acks must avoid back-to-back exact duplication");
  }

  // Topic transitions shouldn't repeat the same connector phrase adjacently
  const topEng = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const topics = ["Working on Rust code.", "Making coffee and snacks.", "Putting on ambient music.", "Getting ready for sleep."];
  const topOut: string[] = [];
  for (const t of topics) {
    const rep = await topEng.processMessage({ userMessage: t });
    topOut.push(rep.text);
  }
  assert.equal(new Set(topOut).size, topics.length);
  assert.ok(topOut.filter((t) => /let's chat about/i.test(t)).length <= 1);
});
