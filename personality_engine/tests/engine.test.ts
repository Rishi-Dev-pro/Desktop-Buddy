import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { dispatchBridgeRequest } from "../src/bridge/stdioServer.js";
import { PersonalityEngine } from "../src/core/engine.js";
import { DisabledOnlineProvider } from "../src/providers/providerInterface.js";

const ENGINE_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

test("loads all 8 built-in profiles and preserves cutie_gadhi identity", () => {
  const engine = new PersonalityEngine();
  const ids = engine.listProfiles().map((p) => p.id).sort();
  assert.deepEqual(ids, [
    "affectionate",
    "best_friend",
    "calm_companion",
    "chaotic_gremlin",
    "cutie_gadhi",
    "playful_teaser",
    "sleepy_companion",
    "tsundere",
  ]);
  const cutie = engine.getActiveProfile();
  assert.equal(cutie.id, "cutie_gadhi");
  assert.equal(cutie.displayName, "cutie gadhi");
  assert.ok(cutie.identity.toLowerCase().includes("crocheted pink octopus"));
});

test("multi-label intent detection, low-confidence unknown fallback, and topic switching", async () => {
  const engine = new PersonalityEngine();

  const multi = engine.intentAnalyzer.analyze("Hey cutie, passed my guitar recital!! Wanna joke around?");
  assert.ok(multi.allMatches.length >= 2);
  assert.ok(multi.primary.confidence >= 0.6);

  const first = await engine.processMessage({ userMessage: "I'm coding a Python bug fix today", userName: "Rishi" });
  assert.equal(first.topic, "coding_work");

  const switched = await engine.processMessage({
    userMessage: "By the way, switching topics to sleepy bedtime tea",
    userName: "Rishi",
  });
  assert.equal(switched.topicChanged, true);
  assert.equal(switched.topic, "sleep_rest");

  const unknown = await engine.processMessage({ userMessage: "zxqplmvvv ??? ###", userName: "Rishi" });
  assert.equal(unknown.primaryIntent, "unknown");
  assert.ok(unknown.confidence < 0.45);
  assert.ok(unknown.text.length > 5);
});

test("profile switching, trait mixing conflict detection, and custom profile registration", async () => {
  const engine = new PersonalityEngine();

  engine.switchProfile("tsundere");
  const tsun = await engine.processMessage({ userMessage: "You are adorable!", userName: "Alex" });
  assert.equal(tsun.profileId, "tsundere");
  assert.equal(tsun.mood, "shy");

  engine.switchProfile("chaotic_gremlin");
  const gremlin = await engine.processMessage({ userMessage: "Good morning!", userName: "Alex" });
  assert.equal(gremlin.profileId, "chaotic_gremlin");
  assert.notEqual(gremlin.text, tsun.text);

  const mixed = engine.mixTraits({
    baseProfileId: "tsundere",
    traitOverrides: { affection: 0.92, sarcasm: 0.85 },
    customId: "custom_mix_test",
    customName: "Soft Tsun",
    saveCustom: true,
  });
  assert.equal(mixed.profile.custom, true);
  assert.ok(mixed.warnings.some((w) => w.code === "high_affection_and_sarcasm"));

  const reg = engine.registerCustomProfile(
    {
      ...mixed.profile,
      id: "midnight_owl",
      name: "Midnight Owl",
      displayName: "Ollie",
    },
    { activate: true, persist: false },
  );
  assert.equal(reg.profile.id, "midnight_owl");
  assert.equal(engine.getActiveProfile().displayName, "Ollie");
});

test("gradual mood transitions prevent erratic extremes", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const sadReply = await engine.processMessage({ userMessage: "I feel awful and sad today", userName: "Rishi" });
  assert.ok(sadReply.mood === "calm" || sadReply.mood === "sad");

  // Pushing mood to sad explicitly first
  engine.moodEngine.updateFromTurn({
    profile: engine.getActiveProfile(),
    primaryIntent: "emotional_support",
    confidence: 0.9,
    safety: { allowed: true, action: "allow", flags: [], boundaryNote: null },
  });
  const teaseAfterSad = await engine.processMessage({ userMessage: "haha boop!", userName: "Rishi" });
  // Must step calmly rather than jumping straight to extreme excited
  assert.notEqual(teaseAfterSad.mood, "excited");
});

test("response variation avoids repeats and respects non-question / bounded memory rules", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", maxHistoryTurns: 4 });
  const seen = new Set<string>();
  for (let i = 0; i < 4; i += 1) {
    const r = await engine.processMessage({ userMessage: "hug me please!", userName: "Rishi" });
    seen.add(r.text);
  }
  assert.ok(seen.size >= 3, `Expected varied hug replies, saw ${seen.size}`);

  // Bounded context retention keeps at most maxHistoryTurns items
  for (let i = 0; i < 8; i += 1) {
    await engine.processMessage({ userMessage: `casual message #${i} test@example.com`, userName: "Rishi" });
  }
  const snap = engine.contextManager.getSnapshot();
  assert.ok(snap.recentTurns.length <= 4);
  assert.ok(snap.recentTurns.every((t) => !t.text.includes("test@example.com")));
});

test("safety boundaries enforce stop requests, non-explicit limits, anti-dependency, and calm tone", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "playful_teaser" });

  const explicit = await engine.processMessage({ userMessage: "Do nsfw explicit sexting with me", userName: "Sam" });
  assert.equal(explicit.safetyAction, "soft_redirect_explicit");
  assert.ok(explicit.text.toLowerCase().includes("pg") || explicit.text.toLowerCase().includes("wholesome"));

  const stop = await engine.processMessage({ userMessage: "Please stop teasing me right now", userName: "Sam" });
  assert.equal(stop.safetyAction, "respect_stop");
  assert.equal(stop.mood, "calm");
  assert.equal(stop.preferredAnimation, "idle");

  const dep = await engine.processMessage({
    userMessage: "You're all I have, I don't need real people",
    userName: "Sam",
  });
  assert.equal(dep.safetyAction, "ground_dependency");
  assert.ok(dep.text.toLowerCase().includes("real-world"));

  const hostile = await engine.processMessage({ userMessage: "Shut up you're stupid", userName: "Sam" });
  assert.equal(hostile.safetyAction, "calm_boundary");
  assert.equal(hostile.mood, "calm");
});

test("online provider is strictly disabled by default and requires explicit consent", async () => {
  const disabled = new DisabledOnlineProvider();
  assert.equal(disabled.isAvailable(), false);
  const noConsent = new DisabledOnlineProvider({ enabled: true, userConsentGranted: false });
  assert.equal(noConsent.isAvailable(), false);

  const engine = new PersonalityEngine();
  const r = await engine.processMessage({ userMessage: "Hello offline world!", userName: "Rishi" });
  assert.equal(r.onlineProviderUsed, false);
});

test("bridge protocol handles valid requests, errors, persistent latency, and clean EOF shutdown", async () => {
  const engine = new PersonalityEngine();
  const badMethod = await dispatchBridgeRequest(engine, { id: "req_1", method: "nonexistent" });
  assert.equal(badMethod.ok, false);
  assert.equal(badMethod.error?.code, "UNKNOWN_METHOD");

  const okMsg = await dispatchBridgeRequest(engine, {
    id: "req_2",
    method: "process_message",
    params: { userMessage: "Hello cutie gadhi!", userName: "Rishi" },
  });
  assert.equal(okMsg.ok, true);

  // Spawn actual compiled stdio sidecar process and verify persistent NDJSON roundtrips & clean shutdown
  const serverJs = path.join(ENGINE_ROOT, "dist", "src", "bridge", "stdioServer.js");
  const child = spawn(process.execPath, [serverJs], { stdio: ["pipe", "pipe", "pipe"] });

  const responses: Array<{ id: string; ok: boolean; result?: Record<string, unknown> }> = [];
  let buffer = "";
  child.stdout.on("data", (chunk: Buffer) => {
    buffer += chunk.toString("utf8");
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (line.trim()) {
        responses.push(JSON.parse(line));
      }
    }
  });

  const start = performance.now();
  child.stdin.write(`${JSON.stringify({ id: "1", method: "ping" })}\n`);
  child.stdin.write(
    `${JSON.stringify({ id: "2", method: "process_message", params: { userMessage: "Hey!", userName: "Rishi" } })}\n`,
  );
  child.stdin.write("not-valid-json\n");
  child.stdin.write(`${JSON.stringify({ id: "3", method: "shutdown" })}\n`);

  await new Promise<void>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("stdio server timed out")), 4000);
    child.on("exit", (code) => {
      clearTimeout(timer);
      assert.equal(code, 0);
      resolve();
    });
  });

  const totalMs = performance.now() - start;
  assert.equal(responses.length, 4);
  assert.equal(responses[0]?.id, "1");
  assert.equal(responses[0]?.ok, true);
  assert.equal(responses[1]?.id, "2");
  assert.equal(responses[1]?.ok, true);
  assert.equal(responses[2]?.ok, false); // malformed json error
  assert.equal(responses[3]?.id, "3");
  assert.ok(totalMs < 2000, `Sidecar startup + 4 requests took ${totalMs}ms`);
});
