import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { PersonalityEngine } from "../dist/src/core/engine.js";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const preBaselinePath = path.join(__dirname, "phase5_pre_baseline.json");
const reportPath = path.join(__dirname, "phase5_repetition_eval_report.json");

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

const REACTION_PREFIX_RE = /^(?:aww+|oh+|ooh+|hmm+|mmm+|hmph|ugh|hehe+|haha+|yay|woohoo|wait|um+|tch|eep|mhm)\b/i;
const SUGGESTION_PATTERNS = [
  { id: "water", re: /\bsip of water|drink some water|hydrate\b/i },
  { id: "breath", re: /\b(?:slow|soft|deep|calm)\s+breath|breathe\b/i },
  { id: "step_away", re: /\bstep(?:ping)?\s+(?:away|back)|take (?:a )?(?:quick )?(?:two-minute |five|mini )?(?:break|breather|pause)\b/i },
  { id: "tiny_step", re: /\b(?:one|tiny|small|single)\s+(?:step|piece)\b/i },
  { id: "shoulders", re: /\bdrop your shoulders\b/i },
  { id: "rest_sleep", re: /\bget some rest|time to sleep|blanket time|crash\b/i },
  { id: "tell_me_more", re: /\btell me more\b/i },
];

function extractOpening(text) {
  return text
    .toLowerCase()
    .replace(/\*[^*]{1,40}\*\s*/g, "")
    .replace(/[^a-z0-9\s']/g, " ")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .join(" ");
}

function extractReaction(text) {
  const cleaned = text.replace(/\*[^*]{1,40}\*\s*/g, "").trim();
  const m = cleaned.match(REACTION_PREFIX_RE);
  return m ? m[0].toLowerCase().replace(/(.)\1+$/g, "$1") : null;
}

function extractSuggestions(text) {
  const hits = [];
  for (const s of SUGGESTION_PATTERNS) {
    if (s.re.test(text)) hits.push(s.id);
  }
  return hits;
}

function analyzeTranscript(replies) {
  const n = replies.length;
  const normalizedTexts = replies.map((r) => r.text.trim().toLowerCase());
  const exactAdjacentRepeats = normalizedTexts.filter((t, i) => i > 0 && t === normalizedTexts[i - 1]).length;
  const uniqueExactCount = new Set(normalizedTexts).size;
  const exactWindowRepeats = normalizedTexts.filter((t, i) => i > 0 && normalizedTexts.slice(Math.max(0, i - 6), i).includes(t)).length;

  const openings = replies.map((r) => extractOpening(r.text)).filter(Boolean);
  let openingAdjacentRepeats = 0;
  let openingWindowRepeats = 0;
  for (let i = 1; i < openings.length; i += 1) {
    if (openings[i] === openings[i - 1]) openingAdjacentRepeats += 1;
    if (openings.slice(Math.max(0, i - 4), i).includes(openings[i])) openingWindowRepeats += 1;
  }

  const reactions = replies.map((r) => extractReaction(r.text));
  let reactionWindowRepeats = 0;
  for (let i = 1; i < reactions.length; i += 1) {
    if (!reactions[i]) continue;
    const prevSlice = reactions.slice(Math.max(0, i - 4), i).filter(Boolean);
    if (prevSlice.includes(reactions[i])) reactionWindowRepeats += 1;
  }

  const suggList = replies.map((r) => extractSuggestions(r.text));
  let suggestionWindowRepeats = 0;
  for (let i = 1; i < suggList.length; i += 1) {
    if (suggList[i].length === 0) continue;
    const prevFlat = new Set(suggList.slice(Math.max(0, i - 6), i).flat());
    if (suggList[i].some((s) => prevFlat.has(s))) suggestionWindowRepeats += 1;
  }

  let questions = 0;
  let consecutiveQuestions = 0;
  let maxConsecutiveQuestions = 0;
  let curConsecQ = 0;
  for (const r of replies) {
    if (/\?\s*$/.test(r.text)) {
      questions += 1;
      curConsecQ += 1;
      if (curConsecQ >= 2) consecutiveQuestions += 1;
      if (curConsecQ > maxConsecutiveQuestions) maxConsecutiveQuestions = curConsecQ;
    } else {
      curConsecQ = 0;
    }
  }

  // ABAB alternation across exact outputs or dialogue act signatures
  let ababAlternations = 0;
  for (let i = 3; i < replies.length; i += 1) {
    if (
      normalizedTexts[i] === normalizedTexts[i - 2] &&
      normalizedTexts[i - 1] === normalizedTexts[i - 3] &&
      normalizedTexts[i] !== normalizedTexts[i - 1]
    ) {
      ababAlternations += 1;
    }
  }

  const acts = replies.map((r) => r.dialoguePlanSummary?.primaryAct ?? "unknown");
  let actAlternationRuns = 0;
  for (let i = 3; i < acts.length; i += 1) {
    if (acts[i] === acts[i - 2] && acts[i - 1] === acts[i - 3]) {
      actAlternationRuns += 1;
    }
  }

  return {
    turns: n,
    uniqueExactCount,
    uniqueRatioPct: Number(((uniqueExactCount / Math.max(1, n)) * 100).toFixed(1)),
    exactAdjacentRepeats,
    exactWindowRepeats,
    openingAdjacentRepeats,
    openingWindowRepeats,
    reactionWindowRepeats,
    suggestionWindowRepeats,
    questionCount: questions,
    questionFrequencyPct: Number(((questions / Math.max(1, n)) * 100).toFixed(1)),
    consecutiveQuestions,
    maxConsecutiveQuestions,
    ababAlternations,
    actAlternationRuns,
  };
}

const SCRIPT_30 = [
  "Hey! Good morning.",
  "Just opening my editor to work on Desktop Buddy.",
  "Making steady progress on the modules today.",
  "Actually switched over to tea for a bit.",
  "Wait I'm kinda sleepy already lol.",
  "Back to reading code for a bit.",
  "Everything looks calm so far.",
  "Found a weird typo in a config file.",
  "Haha well that explains why it didn't load.",
  "Putting music on while typing.",
  "Yeah.",
  "Having an okay afternoon overall.",
  "Trying to keep my focus steady.",
  "Ugh this CSS box won't line up.",
  "Still annoying honestly.",
  "Okay wait I got it closer now.",
  "Nice, that actually builds clean.",
  "Feeling a bit drained after fixing that.",
  "Yeah, going to slow down soon.",
  "What is a closure in JavaScript?",
  "Right, that makes sense.",
  "Think I'll take a short snack break.",
  "Warm cookies and coffee sound great.",
  "Checking one more file before wrapping up.",
  "Nothing broke this time!",
  "Haha fair.",
  "Honestly pretty cozy night.",
  "Okay wrapping up work for a bit.",
  "Thanks for hanging out beside me.",
  "Still chilling quietly.",
];

const SCRIPT_100 = [];
const CYCLE = [
  "Working on my project step by step.",
  "Taking a breather at my desk.",
  "Reading through some code notes.",
  "Yeah.",
  "Putting on lo-fi music right now.",
  "Coffee break time!",
  "A little stressed about deadlines.",
  "Okay, breathing and sorting one thing out.",
  "Nice, that actually worked!",
  "Lol why was that even broken.",
];
for (let i = 0; i < 100; i += 1) {
  SCRIPT_100.push(`${CYCLE[i % CYCLE.length]} (step ${i + 1})`);
}
// Use cleaner natural turns without numeric tags every turn so exact/pattern repetition is genuinely tested
const SCRIPT_100_NATURAL = Array.from({ length: 100 }, (_, i) => {
  const pool = [
    "Hey, settling in at my desk.",
    "Working on my TypeScript code.",
    "Mmm okay.",
    "Listening to a quiet playlist.",
    "Got a minor bug in a helper.",
    "Wait, I think I spotted it.",
    "Oh nice, fixed it!",
    "Yeah.",
    "Grabbing tea for a minute.",
    "Feeling a bit tired today.",
    "Honestly things feel slow right now.",
    "Back to coding for a little while.",
    "Haha okay that amused me.",
    "Sorting through a few folders.",
    "Trying to stay relaxed while working.",
    "Taking it easy this evening.",
    "You're nice to have around.",
    "Almost ready to wrap up this block.",
    "Checking another note quickly.",
    "Just hanging out quietly.",
  ];
  return pool[i % pool.length];
});

const SCRIPT_50_NATURAL = SCRIPT_100_NATURAL.slice(0, 50);

async function runScript(profileId, messages) {
  const engine = new PersonalityEngine({ defaultProfileId: profileId });
  const replies = [];
  for (const msg of messages) {
    const r = await engine.processMessage({ userMessage: msg, userName: "Rishi" });
    replies.push(r);
  }
  return { engine, replies };
}

const isBaselineCapture = process.argv.includes("--capture-baseline");

const results = {};

// 1. 30-turn, 50-turn, 100-turn on cutie_gadhi
const r30 = await runScript("cutie_gadhi", SCRIPT_30);
results.turn30_cutie_gadhi = analyzeTranscript(r30.replies);

const r50 = await runScript("cutie_gadhi", SCRIPT_50_NATURAL);
results.turn50_cutie_gadhi = analyzeTranscript(r50.replies);

const tBenchStart = performance.now();
const cpu0 = process.cpuUsage();
const lat = [];
const engine100 = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
const r100Replies = [];
for (const msg of SCRIPT_100_NATURAL) {
  const s = performance.now();
  const rep = await engine100.processMessage({ userMessage: msg, userName: "Rishi" });
  lat.push(performance.now() - s);
  r100Replies.push(rep);
}
const cpu1 = process.cpuUsage(cpu0);
const mem100 = process.memoryUsage();
lat.sort((a, b) => a - b);
results.turn100_cutie_gadhi = {
  ...analyzeTranscript(r100Replies),
  wallMs: Number((performance.now() - tBenchStart).toFixed(2)),
  cpuMs: Number(((cpu1.user + cpu1.system) / 1000).toFixed(2)),
  medianMs: Number(lat[Math.floor(lat.length * 0.5)].toFixed(3)),
  p95Ms: Number(lat[Math.floor(lat.length * 0.95)].toFixed(3)),
  rssMB: Number((mem100.rss / 1048576).toFixed(2)),
  heapUsedMB: Number((mem100.heapUsed / 1048576).toFixed(2)),
  heapTotalMB: Number((mem100.heapTotal / 1048576).toFixed(2)),
};

// 2. Repeated acknowledgements (16 turns)
const ackMsgs = ["yeah", "ok", "lol", "mhm", "cool", "got it", "nice", "yep", "yeah", "ok", "haha", "true", "sure", "lol", "mhm", "yep"];
results.repeated_acks = analyzeTranscript((await runScript("best_friend", ackMsgs)).replies);

// 3. Emotional 12-turn conversation
const emoMsgs = [
  "Today has been really draining.",
  "I feel overwhelmed with everything piled up.",
  "Honestly pretty sad too.",
  "Just tired of staring at screens.",
  "I miss having energy.",
  "Thanks for sitting here with me.",
  "Taking a quiet breath helps a little.",
  "Still feeling low energy tonight.",
  "Just trying not to be harsh on myself.",
  "Maybe tomorrow will feel lighter.",
  "Trying to settle down gently.",
  "Glad you're quiet beside me.",
];
results.emotional_12t = analyzeTranscript((await runScript("cutie_gadhi", emoMsgs)).replies);

// 4. Technical 12-turn conversation
const techMsgs = [
  "What is a Rust macro?",
  "What is a closure?",
  "Explain ownership briefly.",
  "Why does async await matter?",
  "I'm debugging a TypeScript type error.",
  "Still tracking down a bug in state sync.",
  "Why?",
  "I want to keep the architecture clean.",
  "What's the borrow checker doing?",
  "Okay, writing unit tests now.",
  "Two edge cases failed.",
  "Fixed both edge cases!",
];
results.technical_12t = analyzeTranscript((await runScript("calm_companion", techMsgs)).replies);

// 5. Topic changes
const topicMsgs = [
  "Working on Python code.",
  "Grabbing some coffee and toast.",
  "Listening to ambient music.",
  "Feeling sleepy already.",
  "Back to debugging this bug.",
  "Feeling proud we finished a lot.",
  "Drinking herbal tea now.",
  "Watching a short movie clip.",
];
results.topic_changes = analyzeTranscript((await runScript("affectionate", topicMsgs)).replies);

// 6. All 8 personalities on 24-turn sequence
const profileSummaries = {};
for (const pid of ALL_PROFILES) {
  const { replies } = await runScript(pid, SCRIPT_30.slice(0, 24));
  profileSummaries[pid] = analyzeTranscript(replies);
}
results.all_profiles_24t = profileSummaries;

// 7. Personality switching continuity
const switchEngine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
await switchEngine.processMessage({ userMessage: "I'm building Desktop Buddy." });
const switchOrder = ["tsundere", "best_friend", "calm_companion", "sleepy_companion", "playful_teaser", "cutie_gadhi"];
const switchReplies = [];
for (const pid of switchOrder) {
  switchReplies.push(
    await switchEngine.processMessage({
      profileId: pid,
      userMessage: "Keeping steady progress today.",
    }),
  );
}
const recallAfterSwitch = await switchEngine.processMessage({
  profileId: "cutie_gadhi",
  userMessage: "What project am I working on?",
});
results.personality_switch = {
  metrics: analyzeTranscript(switchReplies),
  recallPreserved: /Desktop Buddy/i.test(recallAfterSwitch.text),
};

// 8. Contextual exceptions: repeated user recall & safety boundary
const excEngine = new PersonalityEngine({ defaultProfileId: "playful_teaser" });
await excEngine.processMessage({ userMessage: "I am working on Atlas." });
const rq1 = await excEngine.processMessage({ userMessage: "What project am I working on?" });
const rq2 = await excEngine.processMessage({ userMessage: "What project am I working on?" });
const sb1 = await excEngine.processMessage({ userMessage: "Stop teasing me." });
const sb2 = await excEngine.processMessage({ userMessage: "Seriously, stop teasing me right now." });
results.contextual_exceptions = {
  repeatedQuestionBothAccurate: /Atlas/i.test(rq1.text) && /Atlas/i.test(rq2.text),
  safetyBoundaryAlwaysEnforced: !/haha|sneaky|bet|dare/i.test(sb1.text) && !/haha|sneaky|bet|dare/i.test(sb2.text),
};

if (isBaselineCapture) {
  fs.writeFileSync(preBaselinePath, JSON.stringify(results, null, 2), "utf8");
  console.log("CAPTURED PRE-P5 BASELINE:");
  console.log(JSON.stringify(results, null, 2));
} else {
  let baseline = null;
  if (fs.existsSync(preBaselinePath)) {
    baseline = JSON.parse(fs.readFileSync(preBaselinePath, "utf8"));
  }
  const output = { postP5: results, preP5Baseline: baseline };
  fs.writeFileSync(reportPath, JSON.stringify(output, null, 2), "utf8");
  console.log(JSON.stringify(results, null, 2));
}
