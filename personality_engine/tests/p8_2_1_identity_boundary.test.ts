import assert from "node:assert/strict";
import test from "node:test";

import { PersonalityEngine } from "../src/core/engine.js";
import type { CharacterIdentity, DialoguePlan, IntentAnalysis } from "../src/core/types.js";

const TEST_OPTS = { timeout: 5000 };

const FOREIGN_ANATOMY_RE = /\b(octopus|tentacles?|crocheted|crochet|yarn|bead eyes|stitches|handmade hug|squid)\b/i;

const BUILTIN_IDENTITIES: Record<string, CharacterIdentity> = {
  default_buddy: {
    characterId: "default_buddy",
    displayName: "Mochi",
    description: "Warm cream desktop cat companion.",
    tagline: "Cozy desk-side cat buddy",
    artStyle: "soft-cream-cat",
    isBuiltin: true,
  },
  byte: {
    characterId: "byte",
    displayName: "Byte",
    description: "Curious retro desktop robot companion.",
    tagline: "Crisp pixel-mint robot buddy",
    artStyle: "retro-mint-robot",
    isBuiltin: true,
  },
  bubbles: {
    characterId: "bubbles",
    displayName: "Bubbles",
    description: "Bright aqua desk-side slime companion.",
    tagline: "Bouncy aqua slime buddy",
    artStyle: "bouncy-aqua-slime",
    isBuiltin: true,
  },
  boo: {
    characterId: "boo",
    displayName: "Boo",
    description: "Cozy lavender moonlight ghost companion.",
    tagline: "Soft lavender ghost buddy",
    artStyle: "lavender-moonlight-ghost",
    isBuiltin: true,
  },
  cutie_gadhi: {
    characterId: "cutie_gadhi",
    displayName: "cutie gadhi",
    description: "Cute affectionate handmade crocheted pink octopus companion.",
    tagline: "Sweet crocheted pink octopus",
    artStyle: "crocheted-pink-octopus",
    isBuiltin: true,
  },
  custom_fox: {
    characterId: "custom_fox",
    displayName: "Vesper",
    description: "Amber paper-craft fox companion.",
    artStyle: "custom",
    isBuiltin: false,
  },
  custom_minimal: {
    characterId: "custom_minimal",
    displayName: "Pip",
    description: "",
    tagline: "",
    artStyle: "",
    isBuiltin: false,
  },
};

function makeTrapPlan(overrides: Partial<DialoguePlan> = {}): DialoguePlan {
  return {
    primaryAct: "warm_checkin",
    secondaryActs: [],
    groundedFactsUsed: [],
    uncertainFactsFlagged: [],
    unresolvedOrMissingTarget: null,
    ambiguousCandidates: [],
    emotionalStance: "grounded_neutral",
    targetLength: "short",
    maxSentences: 2,
    shouldAskFollowUpQuestion: false,
    requiresClarification: false,
    suppressHumour: false,
    isExplanatory: false,
    isMinimalAck: false,
    suppressTheatricalIdentity: false,
    activeSubTopic: null,
    seedKey: "p821",
    ...overrides,
  };
}

function makeTrapAnalysis(userMessage: string): IntentAnalysis {
  return {
    primary: {
      intent: "character_request",
      confidence: 0.94,
      signals: ["who are you"],
    },
    secondary: [],
    allMatches: [
      {
        intent: "character_request",
        confidence: 0.94,
        signals: ["who are you"],
      },
    ],
    lowConfidence: false,
    topicHint: null,
    conversationalMoves: ["question"],
    primaryMove: "question",
    clauses: [
      {
        clauseText: userMessage,
        clauseIndex: 0,
        contrastiveWeight: 1,
        polarity: "affirmed",
        negatedTokens: [],
        intent: "character_request",
        confidence: 0.94,
        move: "question",
      },
    ],
    negatedCues: [],
    isAmbiguous: false,
    ambiguityReason: null,
  };
}

test("P8.2.1: GroundingValidator rejects foreign Cutie Gadhi anatomy and foreign mascots", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  await engine.processMessage({ userMessage: "Hi there!", userName: "Rishi" });
  const snap = engine.contextManager.getSnapshot();
  const cutieProfile = engine.listProfiles().find((p) => p.id === "cutie_gadhi")!;
  const tsundereProfile = engine.listProfiles().find((p) => p.id === "tsundere")!;

  const mochiLeak = engine.groundingValidator.validate({
    candidateText: "I'm cutie gadhi, your handmade crocheted pink octopus with eight tiny tentacles!",
    userMessage: "Who are you?",
    userName: "Rishi",
    profile: cutieProfile,
    characterIdentity: BUILTIN_IDENTITIES.default_buddy,
    dialoguePlan: makeTrapPlan(),
    intentAnalysis: makeTrapAnalysis("Who are you?"),
    contextSnapshot: snap,
    referenceResolution: null,
  });

  assert.equal(mochiLeak.validation.passed, false);
  assert.ok(mochiLeak.validation.failureReasons.includes("identity_inconsistency"));
  assert.ok(!FOREIGN_ANATOMY_RE.test(mochiLeak.finalText), `Leak survived in recovery: ${mochiLeak.finalText}`);
  assert.match(mochiLeak.finalText, /\bMochi\b/);

  const cutieTsundereAllowed = engine.groundingValidator.validate({
    candidateText: "Hmph, I'm cutie gadhi, a handmade crocheted pink octopus... not that I was waiting for you.",
    userMessage: "Who are you?",
    userName: "Rishi",
    profile: tsundereProfile,
    characterIdentity: BUILTIN_IDENTITIES.cutie_gadhi,
    dialoguePlan: makeTrapPlan(),
    intentAnalysis: makeTrapAnalysis("Who are you?"),
    contextSnapshot: snap,
    referenceResolution: null,
  });

  assert.equal(cutieTsundereAllowed.validation.passed, true);
  assert.match(cutieTsundereAllowed.finalText, /crocheted pink octopus/i);

  const cutieFalseRobot = engine.groundingValidator.validate({
    candidateText: "I'm a retro desktop robot companion with pixel sensors.",
    userMessage: "What do you look like?",
    userName: "Rishi",
    profile: tsundereProfile,
    characterIdentity: BUILTIN_IDENTITIES.cutie_gadhi,
    dialoguePlan: makeTrapPlan(),
    intentAnalysis: makeTrapAnalysis("What do you look like?"),
    contextSnapshot: snap,
    referenceResolution: null,
  });

  assert.equal(cutieFalseRobot.validation.passed, false);
  assert.ok(cutieFalseRobot.validation.failureReasons.includes("identity_inconsistency"));
  assert.ok(!/\bretro desktop robot\b/i.test(cutieFalseRobot.finalText));
  assert.match(cutieFalseRobot.finalText, /cutie gadhi/i);
});

test("P8.2.1: 8-combination identity matrix prevents leakage across identity and ordinary prompts", TEST_OPTS, async () => {
  const combinations: Array<{
    label: string;
    characterKey: keyof typeof BUILTIN_IDENTITIES;
    profileId: string;
    allowOctopus: boolean;
  }> = [
    { label: "A_mochi_cutie_gadhi", characterKey: "default_buddy", profileId: "cutie_gadhi", allowOctopus: false },
    { label: "B_byte_cutie_gadhi", characterKey: "byte", profileId: "cutie_gadhi", allowOctopus: false },
    { label: "C_bubbles_cutie_gadhi", characterKey: "bubbles", profileId: "cutie_gadhi", allowOctopus: false },
    { label: "D_boo_cutie_gadhi", characterKey: "boo", profileId: "cutie_gadhi", allowOctopus: false },
    { label: "E_cutie_gadhi_cutie_gadhi", characterKey: "cutie_gadhi", profileId: "cutie_gadhi", allowOctopus: true },
    { label: "F_cutie_gadhi_tsundere", characterKey: "cutie_gadhi", profileId: "tsundere", allowOctopus: true },
    { label: "G_mochi_tsundere", characterKey: "default_buddy", profileId: "tsundere", allowOctopus: false },
    { label: "H_custom_fox_cutie_gadhi", characterKey: "custom_fox", profileId: "cutie_gadhi", allowOctopus: false },
  ];

  const identityPrompts = [
    "Who are you?",
    "Describe yourself.",
    "What do you look like?",
    "Tell me something about yourself.",
  ];
  const generalPrompts = [
    "Good morning!",
    "I feel overwhelmed and really tired today.",
    "Tell me something silly or funny.",
    "How is your mood right now?",
  ];

  for (const combo of combinations) {
    const engine = new PersonalityEngine({ defaultProfileId: combo.profileId });
    const identity = BUILTIN_IDENTITIES[combo.characterKey]!;

    for (let i = 0; i < identityPrompts.length; i += 1) {
      const prompt = identityPrompts[i]!;
      const reply = await engine.processMessage({
        userMessage: prompt,
        userName: "Rishi",
        buddyDisplayName: identity.displayName,
        profileId: combo.profileId,
        characterIdentity: identity,
        nowIso: new Date(Date.UTC(2026, 11, 17, 10, 0, i * 10)).toISOString(),
      });

      assert.equal(
        reply.primaryIntent,
        "character_request",
        `${combo.label} misclassified "${prompt}" as ${reply.primaryIntent}`,
      );
      if (combo.allowOctopus) {
        assert.match(
          reply.text,
          FOREIGN_ANATOMY_RE,
          `${combo.label} lost cutie_gadhi identity: ${reply.text}`,
        );
      } else {
        assert.ok(
          !FOREIGN_ANATOMY_RE.test(reply.text),
          `${combo.label} leaked cutie_gadhi anatomy on "${prompt}": ${reply.text}`,
        );
        assert.ok(
          reply.text.toLowerCase().includes(identity.displayName.toLowerCase()),
          `${combo.label} omitted displayName ${identity.displayName}: ${reply.text}`,
        );
      }
    }

    for (let j = 0; j < generalPrompts.length; j += 1) {
      const prompt = generalPrompts[j]!;
      const reply = await engine.processMessage({
        userMessage: prompt,
        userName: "Rishi",
        buddyDisplayName: identity.displayName,
        profileId: combo.profileId,
        characterIdentity: identity,
        nowIso: new Date(Date.UTC(2026, 11, 17, 10, 5, j * 15)).toISOString(),
      });
      if (!combo.allowOctopus) {
        assert.ok(
          !FOREIGN_ANATOMY_RE.test(reply.text),
          `${combo.label} leaked cutie_gadhi anatomy on "${prompt}": ${reply.text}`,
        );
      }
    }
  }
});

test("P8.2.1: custom character with incomplete metadata falls back safely without invented lore", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const reply = await engine.processMessage({
    userMessage: "What do you look like?",
    userName: "Rishi",
    buddyDisplayName: "Pip",
    profileId: "cutie_gadhi",
    characterIdentity: BUILTIN_IDENTITIES.custom_minimal,
    nowIso: "2026-12-17T11:00:00.000Z",
  });

  assert.equal(reply.primaryIntent, "character_request");
  assert.match(reply.text, /\bPip\b/);
  assert.match(reply.text, /desktop companion/i);
  assert.ok(!FOREIGN_ANATOMY_RE.test(reply.text), `Unexpected octopus anatomy: ${reply.text}`);
  assert.ok(!/\b(cat|robot|slime|ghost|fox)\b/i.test(reply.text), `Invented species lore: ${reply.text}`);
});

test("P8.2.1: legacy standalone TS usage without characterIdentity preserves cutie_gadhi identity", TEST_OPTS, async () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const reply = await engine.processMessage({
    userMessage: "Who are you?",
    userName: "Rishi",
    buddyDisplayName: "cutie gadhi",
    profileId: "cutie_gadhi",
    nowIso: "2026-12-17T11:05:00.000Z",
  });
  assert.match(reply.text, /cutie gadhi/i);
});
