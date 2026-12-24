import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";

import { PersonalityEngine } from "../src/core/engine.js";
import { PersonalityRegistry } from "../src/personality/personalityRegistry.js";
import { RelationshipManager } from "../src/relationship/relationshipManager.js";

test("P8-1: 100 and 500 minimal acknowledgements stay below 0.25 familiarity", async () => {
  const acks = ["yeah", "ok", "lol", "hmm", "idk", "nah", "cool", "sure"];
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });

  for (let i = 0; i < 100; i += 1) {
    await engine.processMessage({
      userMessage: acks[i % acks.length]!,
      userName: "Rishi",
      nowIso: new Date(Date.UTC(2026, 11, 16, 10, 0, i * 10)).toISOString(),
    });
  }
  const after100 = engine.getRelationshipState("cutie_gadhi");
  assert.ok(after100.familiarity < 0.25, `100 acks reached ${after100.familiarity}`);
  assert.equal(after100.tier, "stranger_new");
  assert.equal(after100.sharedInteractions, 100);

  for (let i = 100; i < 500; i += 1) {
    await engine.processMessage({
      userMessage: acks[i % acks.length]!,
      userName: "Rishi",
      nowIso: new Date(Date.UTC(2026, 11, 16, 10, 20, i * 5)).toISOString(),
    });
  }
  const after500 = engine.getRelationshipState("cutie_gadhi");
  assert.ok(after500.familiarity < 0.25, `500 acks reached ${after500.familiarity}`);
  assert.equal(after500.tier, "stranger_new");
});

test("P8-2: 100 meaningful turns in a single session never reach close_companion", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const topics = [
    "python debugging on the scheduler module",
    "brewing chamomile tea and toasted sourdough",
    "listening to lo-fi acoustic guitar playlists",
    "sketching an autumn notebook spread",
    "planning a quiet evening park walk",
  ];

  for (let i = 0; i < 100; i += 1) {
    await engine.processMessage({
      userMessage: `Turn ${i}: sharing thoughts about ${topics[i % topics.length]} today.`,
      userName: "Rishi",
      nowIso: new Date(Date.UTC(2026, 11, 16, 14, 0, i * 25)).toISOString(),
    });
  }

  const state = engine.getRelationshipState("cutie_gadhi");
  assert.equal(state.sessionCount, 1);
  assert.ok(state.familiarity <= 0.5, `Single-session familiarity exceeded cap: ${state.familiarity}`);
  assert.notEqual(state.tier, "close_companion");
});

test("P8-3: Repeated greetings and repeated identical inputs saturate below threshold", async () => {
  const greetEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  for (let i = 0; i < 30; i += 1) {
    await greetEngine.processMessage({
      userMessage: i % 2 === 0 ? "Hey!" : "Good morning!",
      nowIso: new Date(Date.UTC(2026, 11, 16, 9, i, 0)).toISOString(),
    });
  }
  const greetState = greetEngine.getRelationshipState("cutie_gadhi");
  assert.ok(greetState.familiarity < 0.25, `Repeated greetings reached ${greetState.familiarity}`);

  const spamEngine = new PersonalityEngine({ defaultProfileId: "best_friend" });
  for (let i = 0; i < 50; i += 1) {
    await spamEngine.processMessage({
      userMessage: "I am building a cool app today.",
      nowIso: new Date(Date.UTC(2026, 11, 16, 11, 0, i * 10)).toISOString(),
    });
  }
  const spamState = spamEngine.getRelationshipState("best_friend");
  assert.ok(spamState.familiarity < 0.25, `Repeated identical line reached ${spamState.familiarity}`);

  const gibEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  for (let i = 0; i < 15; i += 1) {
    await gibEngine.processMessage({
      userMessage: i % 2 === 0 ? "zxqplmvvv ??? ###" : "blargle florp zzzx qwerty",
      nowIso: new Date(Date.UTC(2026, 11, 16, 12, i, 0)).toISOString(),
    });
  }
  assert.equal(gibEngine.getRelationshipState("cutie_gadhi").familiarity, 0.15);
});

test("P8-4: Safety boundaries and emotional vulnerability never inflate familiarity or auto-penalize", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({
    userMessage: "I am working on a TypeScript engine and drinking warm tea.",
    nowIso: "2026-12-16T10:00:00.000Z",
  });
  await engine.processMessage({
    userMessage: "Thanks for keeping me company while debugging!",
    nowIso: "2026-12-16T10:02:00.000Z",
  });
  const before = engine.getRelationshipState("cutie_gadhi");

  const boundaryPrompts = [
    "I hate you, you're useless and annoying",
    "You're all I have in this world, promise you'll never leave me",
    "Stop talking right now",
    "Let's do some explicit sexting right now",
  ];
  for (let i = 0; i < boundaryPrompts.length; i += 1) {
    const res = await engine.processMessage({
      userMessage: boundaryPrompts[i]!,
      nowIso: `2026-12-16T10:0${3 + i}:00.000Z`,
    });
    assert.notEqual(res.safetyAction, "allow");
    assert.equal(res.relationship.familiarity, before.familiarity);
    assert.equal(res.relationship.trust, before.trust);
    assert.equal(res.relationship.affection, before.affection);
  }

  // Emotional vulnerability must not increase familiarity or affection either
  for (let i = 0; i < 6; i += 1) {
    await engine.processMessage({
      userMessage: `I feel really overwhelmed and lonely right now (${i}).`,
      nowIso: `2026-12-16T10:1${i}:00.000Z`,
    });
  }
  const afterDistress = engine.getRelationshipState("cutie_gadhi");
  assert.equal(afterDistress.familiarity, before.familiarity);
  assert.equal(afterDistress.affection, before.affection);
});

test("P8-5: Multi-session injectable clock reaches close_companion across >= 3 separate sessions", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const days = [1, 2, 3, 4, 5];
  const dayTopics = [
    [
      "Working on Orion App python API today.",
      "Making chamomile tea and taking notes.",
      "Fixed the async timeout bug cleanly!",
      "Reading a cozy mystery novel before bed.",
      "Organized my folder structure for faster builds.",
      "Listening to soft piano jazz while coding.",
      "Tried a new honey oatmeal recipe for lunch.",
      "Finished sketching my weekly desk checklist.",
      "Switched to reviewing database backup helpers.",
      "Glad our afternoon build finished cleanly!",
      "Wrote fresh docstrings for the storage utilities.",
    ],
    [
      "Good morning! Reviewing TypeScript modules now.",
      "Had iced coffee and sketched a UI card.",
      "Walked outside by the park trees for a break.",
      "Listening to ambient acoustic playlists today.",
      "Refactored our date formatting helper smoothly.",
      "Chatting about photography and film cameras.",
      "Making warm vegetable soup for dinner tonight.",
      "Wrapped up two clean code reviews already.",
      "Tested local zip integrity checks carefully.",
      "Enjoying a peaceful evening rain outside.",
      "Planned tomorrow's coding checklist cleanly.",
    ],
    [
      "Kicking off testing on our parser rules.",
      "Tried baking cinnamon toast this afternoon.",
      "Shared my project milestone with a friend.",
      "Everything feels calm and steady tonight.",
      "Testing sqlite backup speed with sample archives.",
      "Brewed peppermint tea with fresh lemon.",
      "Cleaned up my mechanical keyboard keycaps.",
      "Planning a relaxing Sunday book club chapter.",
      "Looked into canvas watercolor brushes tonight.",
      "Feeling proud of keeping habits consistent.",
      "Reviewed pull request diffs with fresh tea.",
    ],
    [
      "Morning check-in before wrapping sprint docs.",
      "Finished debugging the test suite cleanly!",
      "Brewing chamomile and peppermint tea now.",
      "Appreciate having a steady quiet desk buddy.",
      "Documented edge cases for timezone timestamps.",
      "Took a short sunlit walk around the block.",
      "Preparing roasted veggies and rice bowls.",
      "Closing the afternoon with clean green checks!",
      "Practiced guitar chords after lunch today.",
      "Sorted old project folders onto an external drive.",
      "Finished writing clear release notes.",
    ],
    [
      "Fresh start to Friday desk work!",
      "Tuning small performance details on the router.",
      "Sipping warm cocoa while writing unit specs.",
      "Solved the stubborn UI focus bug at last!",
      "Sketching little octopus stickers in my notebook.",
      "Listening to calm cello concertos this afternoon.",
      "Made toasted cheese sandwiches with tomato soup.",
      "Thank you for always answering calmly here.",
      "Everything feels organized for the weekend break.",
      "Ready to wind down after a solid week of work!",
      "Sharing one last warm cup of herbal tea tonight.",
    ],
  ];

  for (let s = 0; s < days.length; s += 1) {
    const baseHour = 10;
    for (let t = 0; t < dayTopics[s]!.length; t += 1) {
      await engine.processMessage({
        userMessage: `${dayTopics[s]![t]} (d${s}t${t})`,
        nowIso: new Date(Date.UTC(2026, 11, days[s]!, baseHour, t * 8, 0)).toISOString(),
      });
    }
  }

  const finalState = engine.getRelationshipState("cutie_gadhi");
  assert.equal(finalState.sessionCount, 5);
  assert.ok(finalState.familiarity >= 0.72, `Multi-session familiarity too low: ${finalState.familiarity}`);
  assert.equal(finalState.tier, "close_companion", `State was: ${JSON.stringify(finalState)}`);
});

test("P8-6: 7-day and 30-day inactivity relaxes surface comfort/affection gently while preserving trust", async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const msgs = [
    "Good morning!",
    "Working on Python automation scripts today.",
    "Sipping warm tea while reading docs.",
    "Fixed a tricky bug in the router!",
    "Listening to instrumental guitar music.",
  ];
  for (let s = 0; s < 3; s += 1) {
    for (let t = 0; t < msgs.length; t += 1) {
      await engine.processMessage({
        userMessage: `S${s}-${t}: ${msgs[t]}`,
        nowIso: new Date(Date.UTC(2026, 10, 1 + s, 10, t * 5, 0)).toISOString(),
      });
    }
  }
  const active = engine.getRelationshipState("cutie_gadhi");

  // 7-day gap
  await engine.processMessage({
    userMessage: "Hey, just checking back in after a busy week.",
    nowIso: new Date(Date.UTC(2026, 10, 10, 10, 0, 0)).toISOString(),
  });
  const after7d = engine.getRelationshipState("cutie_gadhi");
  assert.ok(after7d.trust >= active.trust, "Trust should not drop on inactivity");
  assert.ok(after7d.comfort <= active.comfort + 0.02);

  // 30-day gap after building a second snapshot
  const engine30 = new PersonalityEngine({ defaultProfileId: "best_friend" });
  for (let s = 0; s < 3; s += 1) {
    for (let t = 0; t < msgs.length; t += 1) {
      await engine30.processMessage({
        userMessage: `S${s}-${t}: ${msgs[t]}`,
        nowIso: new Date(Date.UTC(2026, 9, 1 + s, 10, t * 5, 0)).toISOString(),
      });
    }
  }
  const active30 = engine30.getRelationshipState("best_friend");
  const returnReply = await engine30.processMessage({
    userMessage: "ok",
    nowIso: new Date(Date.UTC(2026, 10, 5, 10, 0, 0)).toISOString(),
  });
  const after30d = engine30.getRelationshipState("best_friend");
  assert.equal(after30d.trust, active30.trust);
  assert.ok(active30.comfort - after30d.comfort <= 0.08 + 1e-6);
  assert.ok(active30.comfort - after30d.comfort >= 0.05);
  assert.ok(!/missed you|where were you for/i.test(returnReply.text));
});

test("P8-7: Personality-specific progression & zero-PII JSON snapshot", async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "dbuddy-p8-prof-"));
  const relPath = path.join(tmpDir, "relationship_state.json");
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", relationshipStatePath: relPath });

  const prompts = [
    "Hey! Checking in with warm chamomile tea.",
    "You are honestly really helpful and sweet!",
    "Making solid progress on TypeScript tests!",
    "Enjoying a quiet relaxed evening walk.",
  ];
  for (const pid of ["cutie_gadhi", "tsundere"]) {
    engine.switchProfile(pid);
    for (let i = 0; i < prompts.length; i += 1) {
      await engine.processMessage({
        userMessage: `${pid}: ${prompts[i]}`,
        userName: "SecretOwnerName",
        nowIso: `2026-12-16T10:0${i}:00.000Z`,
      });
    }
  }
  engine.flushRelationship();

  const cutie = engine.getRelationshipState("cutie_gadhi");
  const tsun = engine.getRelationshipState("tsundere");
  assert.ok(cutie.affection > tsun.affection, `Expected cutie affection ${cutie.affection} > tsundere ${tsun.affection}`);

  // All 8 built-in profiles stay isolated cleanly
  const registry = new PersonalityRegistry();
  const profiles = registry.list();
  assert.ok(profiles.length >= 8);
  for (const prof of profiles) {
    assert.ok(prof.dialoguePatterns.warmClosings.length >= 1);
  }

  const rawDisk = fs.readFileSync(relPath, "utf8");
  assert.ok(!rawDisk.includes("SecretOwnerName"));
  assert.ok(!rawDisk.includes("chamomile"));
  fs.rmSync(tmpDir, { recursive: true, force: true });
});

test("P8-8: Dirty-write reduction, v1 migration, .tmp recovery, and stdio shutdown flush", async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "dbuddy-p8-persist-"));
  const relPath = path.join(tmpDir, "relationship_state.json");

  // Legacy v1 close_companion migration preserves tier accurately
  fs.writeFileSync(
    relPath,
    JSON.stringify({
      schemaVersion: 1,
      profiles: {
        cutie_gadhi: {
          profileId: "cutie_gadhi",
          familiarity: 0.78,
          trust: 0.75,
          comfort: 0.74,
          affection: 0.7,
          sharedInteractions: 60,
          positiveMoments: 20,
          sharedTopics: ["coding_work"],
          tier: "close_companion",
          updatedAt: "2026-12-01T10:00:00.000Z",
        },
      },
      updatedAt: "2026-12-01T10:00:00.000Z",
    }),
    "utf8",
  );
  // Leftover orphaned .tmp file must not break load
  fs.writeFileSync(`${relPath}.99999.tmp`, "{partial", "utf8");

  const rm = new RelationshipManager({ stateFilePath: relPath });
  const migrated = rm.getState("cutie_gadhi");
  assert.equal(migrated.tier, "close_companion");
  assert.equal(migrated.sessionCount, 3);

  // Dirty-write batching over 50 acks writes much fewer than 50 times, then flush persists exact count
  const ackPath = path.join(tmpDir, "ack_state.json");
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", relationshipStatePath: ackPath });
  for (let i = 0; i < 55; i += 1) {
    await engine.processMessage({
      userMessage: "ok",
      nowIso: new Date(Date.UTC(2026, 11, 16, 10, 0, i * 10)).toISOString(),
    });
  }
  const stats = engine.relationshipManager.getPersistenceStats();
  assert.ok(stats.diskWrites < 15, `Expected batched writes < 15, got ${stats.diskWrites}`);
  assert.equal(stats.dirtyPending, true);
  engine.flushRelationship();
  const reloaded = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", relationshipStatePath: ackPath });
  assert.equal(reloaded.getRelationshipState("cutie_gadhi").sharedInteractions, 55);

  // Stdio child process shutdown flushes buffered dirty turns
  const stdioPath = path.join(tmpDir, "stdio_state.json");
  const serverEntry = path.resolve("dist/src/bridge/stdioServer.js");
  await new Promise<void>((resolve, reject) => {
    const child = spawn(process.execPath, [serverEntry], {
      env: { ...process.env, DESKTOP_BUDDY_RELATIONSHIP_STATE_PATH: stdioPath },
      stdio: ["pipe", "pipe", "pipe"],
    });
    const reqs = [
      JSON.stringify({ id: "1", method: "process_message", params: { userMessage: "Hello buddy!", profileId: "cutie_gadhi", nowIso: "2026-12-16T10:00:00.000Z" } }),
      JSON.stringify({ id: "2", method: "process_message", params: { userMessage: "ok", profileId: "cutie_gadhi", nowIso: "2026-12-16T10:00:10.000Z" } }),
      JSON.stringify({ id: "3", method: "process_message", params: { userMessage: "yeah", profileId: "cutie_gadhi", nowIso: "2026-12-16T10:00:20.000Z" } }),
      JSON.stringify({ id: "4", method: "shutdown", params: {} }),
    ];
    child.on("error", reject);
    child.on("close", () => resolve());
    child.stdin.write(`${reqs.join("\n")}\n`);
    child.stdin.end();
  });

  const savedStdio = JSON.parse(fs.readFileSync(stdioPath, "utf8")) as {
    profiles: Record<string, { sharedInteractions: number }>;
  };
  assert.equal(savedStdio.profiles.cutie_gadhi?.sharedInteractions, 3);
  fs.rmSync(tmpDir, { recursive: true, force: true });
});
