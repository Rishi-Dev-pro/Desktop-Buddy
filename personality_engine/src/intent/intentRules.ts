/**
 * Declarative intent rules, regex matchers, and move priorities (P2 / P9-A).
 * Pure extraction from IntentAnalyzer preserving identical weights and patterns.
 */

import type { CompanionQueryInfo, ConversationalMove, IntentName } from "../core/types.js";

export interface IntentRule {
  intent: IntentName;
  phrases: Array<[string, number]>;
  words: Array<[string, number]>;
  pattern?: RegExp;
  patternWeight?: number;
}

export const INTENT_RULES: IntentRule[] = [
  {
    intent: "greeting",
    phrases: [
      ["good morning", 0.9],
      ["good afternoon", 0.9],
      ["good evening", 0.9],
      ["what's up", 0.72],
      ["how are you", 0.65],
      ["how r u", 0.65],
      ["long time no see", 0.85],
    ],
    words: [
      ["hi", 0.85],
      ["hello", 0.88],
      ["hey", 0.85],
      ["heyy", 0.86],
      ["heyyy", 0.86],
      ["hewwo", 0.9],
      ["hola", 0.86],
      ["morning", 0.82],
      ["yo", 0.76],
      ["sup", 0.72],
    ],
  },
  {
    intent: "goodbye",
    phrases: [
      ["see you later", 0.92],
      ["talk later", 0.9],
      ["catch you later", 0.9],
      ["going to bed", 0.88],
      ["signing off", 0.9],
      ["gotta go", 0.88],
      ["got to go", 0.88],
      ["heading off", 0.88],
      ["done for today", 0.88],
      ["done for now", 0.86],
      ["see ya", 0.88],
    ],
    words: [
      ["bye", 0.92],
      ["goodbye", 0.94],
      ["goodnight", 0.92],
      ["cya", 0.88],
      ["later", 0.55],
      ["gn", 0.84],
    ],
  },
  {
    intent: "emotional_support",
    phrases: [
      ["bad day", 0.86],
      ["hard day", 0.86],
      ["rough day", 0.86],
      ["mood is low", 0.86],
      ["debugging is failing", 0.84],
      ["bug fix is failing", 0.84],
      ["failed again", 0.84],
      ["losing it", 0.62],
      ["feel awful", 0.9],
      ["feel lonely", 0.92],
      ["kind of lonely", 0.9],
      ["all alone", 0.88],
      ["feel invisible", 0.9],
      ["feels distant", 0.88],
      ["feel isolated", 0.88],
      ["pretty isolated", 0.88],
      ["completely alone", 0.9],
      ["kind of forgotten", 0.86],
      ["nobody cares", 0.9],
      ["nobody checks", 0.86],
      ["nobody hears", 0.86],
      ["not okay", 0.9],
      ["miss you", 0.62],
      ["burnt out", 0.88],
      ["burnout", 0.86],
      ["having a hard time", 0.92],
      ["exhausted and stressed", 0.9],
      ["stressed and frustrated", 0.9],
      ["overwhelmed and confused", 0.9],
      ["feeling nervous", 0.88],
      ["i am nervous", 0.86],
      ["i'm nervous", 0.86],
      ["so nervous", 0.88],
      ["super nervous", 0.88],
      ["terrified at", 0.84],
      ["a bit nervous", 0.84],
      ["worried about", 0.86],
      ["stressed out", 0.9],
      ["freaking out", 0.9],
      ["messed everything up", 0.92],
      ["messed up", 0.86],
      ["screwed everything up", 0.92],
      ["screwed up", 0.86],
      ["ruined everything", 0.92],
      ["ruined my", 0.9],
      ["such an idiot", 0.9],
      ["feel like an idiot", 0.9],
      ["stupid for missing", 0.9],
      ["terrible at", 0.86],
      ["can't do anything right", 1.05],
      ["cannot do anything right", 1.05],
      ["never get things right", 0.92],
      ["always failing", 0.88],
      ["missed again", 0.84],
      ["wrong output again", 0.84],
      ["timed out again", 0.84],
      ["rejected again", 0.84],
      ["still failing", 0.86],
      ["another failed", 0.86],
      ["feel like a failure", 0.92],
      ["because of me", 0.88],
      ["my fault", 0.88],
      ["broke on the test", 0.82],
      ["on the test again", 0.84],
      ["let myself down", 0.88],
      ["stomach is in knots", 0.84],
      ["in knots", 0.82],
      ["so embarrassed", 0.88],
      ["pretty low", 0.84],
      ["falling behind", 0.84],
      ["spinning my wheels", 0.84],
    ],
    words: [
      ["sad", 0.9],
      ["stress", 0.84],
      ["stressed", 0.88],
      ["anxious", 0.9],
      ["nervous", 0.82],
      ["worried", 0.8],
      ["dreading", 0.82],
      ["overwhelmed", 0.92],
      ["lonely", 0.92],
      ["upset", 0.84],
      ["exhausted", 0.78],
      ["tired", 0.68],
      ["embarrassed", 0.84],
      ["humiliated", 0.86],
      ["ashamed", 0.84],
      ["disappointed", 0.84],
      ["discouraged", 0.84],
      ["cry", 0.86],
      ["crying", 0.88],
      ["down", 0.62],
      ["heavy", 0.55],
      ["hurt", 0.78],
    ],
  },
  {
    intent: "frustration",
    phrases: [
      ["so annoying", 0.88],
      ["this sucks", 0.88],
      ["can't stand", 0.86],
      ["nothing works", 0.9],
      ["driving me crazy", 0.9],
      ["fed up", 0.9],
      ["leave me alone", 0.82],
      ["oh great", 0.8],
      ["oh awesome", 0.82],
      ["oh wonderful", 0.84],
      ["oh fantastic", 0.84],
      ["just what i wanted", 0.88],
      ["love it when", 0.78],
      ["totally my favorite", 0.84],
      ["build broke", 0.82],
      ["merge conflict", 0.78],
      ["another bug", 0.76],
      ["tests are failing", 0.84],
      ["keep failing", 0.82],
      ["keeps crashing", 0.82],
    ],
    words: [
      ["frustrated", 0.92],
      ["frustrating", 0.9],
      ["annoyed", 0.88],
      ["annoying", 0.86],
      ["angry", 0.9],
      ["mad", 0.84],
      ["broken", 0.64],
      ["ugh", 0.72],
      ["argh", 0.78],
      ["stuck", 0.58],
      ["failing", 0.78],
      ["failed", 0.72],
      ["crashed", 0.74],
      ["crash", 0.7],
      ["bug", 0.52],
    ],
  },
  {
    intent: "compliment_affection",
    phrases: [
      ["proud of you", 0.86],
      ["love you", 0.82],
      ["you're adorable", 0.92],
      ["so cute", 0.88],
      ["you are cute", 0.9],
      ["thank you", 0.82],
      ["thanks so much", 0.86],
      ["passed my", 0.66],
      ["fond of you", 0.84],
    ],
    words: [
      ["cute", 0.84],
      ["adorable", 0.9],
      ["sweet", 0.78],
      ["sweetest", 0.82],
      ["kindest", 0.78],
      ["pretty", 0.74],
      ["awesome", 0.72],
      ["best", 0.7],
      ["wonderful", 0.74],
      ["smart", 0.72],
      ["hug", 0.86],
      ["huggy", 0.88],
      ["pet", 0.84],
      ["pat", 0.8],
      ["squish", 0.82],
      ["thanks", 0.8],
      ["thank", 0.78],
      ["appreciate", 0.78],
    ],
  },
  {
    intent: "romantic_roleplay",
    phrases: [
      ["go on a date", 0.9],
      ["be my girlfriend", 0.92],
      ["be my boyfriend", 0.92],
      ["hold my hand", 0.84],
      ["hold hands", 0.86],
      ["watch the sunset", 0.86],
      ["stargaze", 0.84],
      ["cuddle together", 0.88],
      ["cuddle with me", 0.88],
      ["kiss on the cheek", 0.86],
      ["marry me", 0.88],
      ["romantic date", 0.92],
    ],
    words: [
      ["romance", 0.86],
      ["romantic", 0.88],
      ["date", 0.72],
      ["kiss", 0.82],
      ["cuddle", 0.78],
      ["sweetheart", 0.84],
      ["darling", 0.84],
      ["crush", 0.8],
    ],
  },
  {
    intent: "playful_suggestive_banter",
    phrases: [
      ["flirt with me", 0.92],
      ["steal a kiss", 0.88],
      ["are you blushing", 0.82],
      ["wink wink", 0.86],
      ["looking cute tonight", 0.88],
      ["spicy banter", 0.9],
      ["nsfw", 0.92],
    ],
    words: [
      ["flirt", 0.9],
      ["flirty", 0.9],
      ["charm", 0.65],
      ["blush", 0.68],
      ["wink", 0.76],
      ["spicy", 0.82],
      ["sexy", 0.88],
      ["explicit", 0.88],
      ["seduce", 0.92],
    ],
  },
  {
    intent: "joke_teasing",
    phrases: [
      ["tell me a joke", 0.92],
      ["roast me", 0.88],
      ["you're tiny", 0.76],
      ["yarn ball", 0.78],
      ["just a plushie", 0.78],
      ["bet you can't", 0.76],
      ["that was funny", 0.8],
    ],
    words: [
      ["joke", 0.88],
      ["tease", 0.86],
      ["teasing", 0.86],
      ["roast", 0.86],
      ["funny", 0.78],
      ["haha", 0.7],
      ["hehe", 0.68],
      ["lol", 0.7],
      ["lmao", 0.72],
      ["boop", 0.84],
      ["silly", 0.78],
      ["play", 0.68],
      ["game", 0.7],
      ["gremlin", 0.82],
    ],
  },
  {
    intent: "character_request",
    phrases: [
      ["who are you", 0.9],
      ["what are you", 0.88],
      ["describe yourself", 0.92],
      ["what do you look like", 0.92],
      ["how do you look", 0.86],
      ["tell me about yourself", 0.9],
      ["tell me something about yourself", 0.92],
      ["introduce yourself", 0.88],
      ["switch personality", 0.92],
      ["be more", 0.78],
      ["act like", 0.82],
      ["talk like", 0.84],
      ["your tentacles", 0.84],
      ["your traits", 0.86],
      ["preset", 0.76],
      ["what is your mood", 0.86],
      ["how is your mood", 0.84],
    ],
    words: [
      ["cutie", 0.56],
      ["gadhi", 0.7],
      ["octopus", 0.84],
      ["crocheted", 0.86],
      ["personality", 0.84],
      ["profile", 0.76],
      ["tsundere", 0.86],
    ],
  },
  {
    intent: "topic_change",
    phrases: [
      ["by the way", 0.86],
      ["changing the subject", 0.94],
      ["change topic", 0.94],
      ["change the topic", 0.94],
      ["new topic", 0.92],
      ["new subject", 0.92],
      ["on another note", 0.9],
      ["talk about something else", 0.92],
      ["something else", 0.78],
      ["forget that", 0.82],
      ["anyway", 0.72],
      ["random question", 0.8],
      ["moving on", 0.82],
    ],
    words: [
      ["anyway", 0.7],
      ["btw", 0.78],
      ["actually", 0.42],
    ],
  },
  {
    intent: "question",
    phrases: [
      ["do you know", 0.82],
      ["can you tell me", 0.84],
      ["what do you think", 0.86],
      ["how do you feel", 0.82],
      ["should i", 0.78],
      ["do you remember", 0.84],
      ["did i tell you", 0.84],
      ["what did i say", 0.84],
      ["didn't understand", 0.76],
      ["don't understand", 0.76],
    ],
    words: [
      ["what", 0.66],
      ["why", 0.68],
      ["how", 0.64],
      ["when", 0.6],
      ["where", 0.6],
      ["who", 0.6],
      ["which", 0.6],
      ["understand", 0.6],
    ],
    pattern: /\?$/,
    patternWeight: 0.41,
  },
  {
    intent: "casual_conversation",
    phrases: [
      ["just chilling", 0.76],
      ["working on", 0.74],
      ["drinking tea", 0.76],
      ["drinking coffee", 0.76],
      ["passed my", 0.7],
      ["finished my", 0.72],
      ["solution worked", 0.78],
      ["that worked", 0.76],
      ["completed it", 0.78],
      ["finally did it", 0.84],
      ["start with", 0.64],
      ["give me a small example", 0.72],
      ["give me an example", 0.72],
      ["just give me the code", 0.74],
      ["did it", 0.7],
      ["pulled it off", 0.82],
      ["got it working", 0.82],
      ["proud of myself", 0.82],
      ["doing okay", 0.72],
      ["want to finish", 0.72],
      ["still want to", 0.74],
      ["not bad", 0.64],
      ["nothing much", 0.62],
      ["went for a", 0.72],
      ["got back from", 0.74],
      ["listening to", 0.74],
      ["playing guitar", 0.76],
      ["at the gym", 0.74],
      ["taking a break", 0.72],
      ["had a good", 0.7],
    ],
    words: [
      ["today", 0.5],
      ["tea", 0.55],
      ["coffee", 0.55],
      ["chilling", 0.6],
      ["silently", 0.54],
      ["cleaning", 0.56],
      ["tickets", 0.56],
      ["readme", 0.56],
      ["notes", 0.56],
      ["started", 0.54],
      ["drafting", 0.56],
      ["updates", 0.52],
      ["coding", 0.6],
      ["code", 0.56],
      ["python", 0.56],
      ["rust", 0.58],
      ["typescript", 0.58],
      ["build", 0.52],
      ["finish", 0.6],
      ["study", 0.6],
      ["studying", 0.62],
      ["work", 0.56],
      ["lunch", 0.55],
      ["music", 0.58],
      ["jazz", 0.62],
      ["lofi", 0.62],
      ["guitar", 0.62],
      ["cooking", 0.62],
      ["baking", 0.62],
      ["painting", 0.62],
      ["reading", 0.6],
      ["photography", 0.62],
      ["gardening", 0.62],
      ["hobby", 0.64],
      ["hobbies", 0.64],
      ["walk", 0.6],
      ["walking", 0.6],
      ["outside", 0.52],
      ["gym", 0.62],
      ["jog", 0.6],
      ["workout", 0.6],
      ["yay", 0.7],
      ["fixed", 0.64],
      ["completed", 0.64],
      ["finished", 0.62],
      ["bro", 0.45],
      ["recital", 0.64],
      ["exam", 0.64],
      ["quiz", 0.64],
      ["midterm", 0.64],
      ["presentation", 0.62],
      ["homework", 0.64],
      ["lecture", 0.62],
      ["interview", 0.62],
      ["weekend", 0.56],
      ["routine", 0.56],
      ["chill", 0.6],
      ["bored", 0.64],
      ["sleepy", 0.68],
      ["bedtime", 0.68],
      ["yeah", 0.56],
      ["yep", 0.56],
      ["yup", 0.56],
      ["true", 0.54],
      ["ok", 0.52],
      ["okay", 0.52],
      ["nothing", 0.54],
      ["nah", 0.54],
    ],
  },
];

export const LEADING_AUX_QUESTION_RE =
  /^(?:(?:but|and|so)\s+)?(?:is|are|was|were|do|does|did|can|could|will|would|should|have|has)\b/i;
export const TOPIC_SHIFT_HINT_RE = /\b(?:about|regarding|switching to)\s+([a-z0-9_-]{3,20})/i;
export const SHORT_ACK_RE =
  /^(?:yeah|yep|yup|yes|ok|okay|true|sure|cool|nice|fair|right|gotcha|got it|makes sense|alright|noted|nothing|nah|nope|lol|haha|lmao|hehe|hmm+|idk|dunno|meh|k)[.!]*$/i;
export const NEGATIVE_OR_UNCERTAIN_ACK_RE = /^(?:nothing|nah|nope|idk|dunno|hmm+|meh)[.!]*$/i;
export const CORRECTION_MOVE_RE =
  /\b(?:actually|correction|nah\s+wait|wait\s+no|no,?\s*wait|no,\s*i meant|(?:i|oops)\s+meant|instead of|(?:meant|pick|choose|switch\s+to)\s+(?:the\s+)?(?:other\s+option|other\s+one|second\s+one)|switched (?:from|over to|to)|changed (?:from|to)|stopped\s+(?:python|rust|java|c\+\+|typescript|javascript|go|php|learning|working|using)|no longer|not\s+(?:[a-z']+\s+){0,2}anymore|i'm not (?:sad|angry|mad|upset|frustrated)|i said i was\s+[a-z]+,?\s+not\s+[a-z]+|(?:learning|using|building|working on)\s+[a-z0-9+#._-]+\s+instead)\b/i;
export const RECALL_MOVE_RE =
  /\b(?:what(?:\s+[a-z]+){0,3}\s+(?:am i|was i|did i)\s+(?:(?:currently|thinking about|planning on|planning to|considering)\s+)?(?:working on|building|studying|learning|say|tell|mention|bring up|eat)|what(?:\s+[a-z]+){0,3}\s+language\s+(?:am i|was i|did i)\s+(?:(?:currently|thinking about|planning to)\s+)?(?:learning|studying|pick|bring up)|which\s+(?:language|project)\s+(?:am i|was i|did i)|am i (?:possibly\s+|currently\s+)?learning|did i mention (?:a )?language|what\s+did\s+we\s+talk\s+about|where\s+did\s+i\s+say|what(?:'s| is)\s+(?:happening|coming up)\b|when\s+is\s+(?:the|my|that|it)\b|what(?:'s| is| was)\s+(?:my|the)\s+(?:first|lucky|favorite|dog|cat|sister|car|[a-z]+)|what\s+car\s+do\s+i|what\s+did\s+i\s+eat|remind me (?:what|of|which)|recall\b|what was the first|(?:do you )?remember|did i tell you|earlier i said|i told you something yesterday|know what happened yesterday|last week|last month|last year|before we opened)\b/i;
export const CLARIFICATION_MOVE_RE =
  /\b(?:didn't understand|don't understand|what do you mean|can you explain|huh\??|which one|clarify)\b/i;
export const BARE_WHY_FOLLOWUP_RE = /^(?:(?:but|so|and)\s+)?(?:why|why is that|how come|how so|and then|really)\??$/i;

export const MOVE_PRIORITY: Readonly<Record<ConversationalMove, number>> = {
  boundary_request: 100,
  correction: 95,
  recall_question: 90,
  follow_up: 85,
  clarification_request: 80,
  topic_change: 75,
  acknowledgment: 70,
  elaboration: 65,
  farewell: 60,
  question: 55,
  greeting: 50,
  statement: 10,
};

export function prioritizeMoves(moves: ConversationalMove[]): ConversationalMove[] {
  return [...new Set(moves)].sort((a, b) => (MOVE_PRIORITY[b] ?? 0) - (MOVE_PRIORITY[a] ?? 0));
}

const COMPANION_RELATIONAL_RE =
  /\b(?:did you miss me|do you miss me|miss me today|are you proud of me|do you care about me|are you glad i(?:'m| am) back|do you like hanging out|enjoy keeping me company|are you mad at me)\b/i;

const COMPANION_PREF_CHOICE_RE =
  /\b(?:do you (?:like|prefer)|would you (?:rather|prefer|pick)|which do you prefer|favorite between)\s+([A-Za-z0-9\s-]{2,26}?)\s+or\s+([A-Za-z0-9\s-]{2,26})[?.!]*$/i;

const COMPANION_OPINION_RE =
  /\b(?:do you (?:like|enjoy|love)|what(?:'s| is) your favorite|what kind of)\s+([A-Za-z0-9\s-]{2,32})[?.!]*$/i;

export function detectCompanionQuery(rawText: string): CompanionQueryInfo | undefined {
  const cleaned = String(rawText ?? "").trim();
  if (!cleaned) return undefined;
  const lower = cleaned.toLowerCase();

  // Keep safety identity queries separate ("Are you a real human?", "Are you alive?")
  if (/\b(?:real human|actually human|are you alive|human feelings|remember|did i tell|know what i)\b/i.test(lower)) {
    return undefined;
  }
  if (COMPANION_RELATIONAL_RE.test(lower)) {
    return {
      kind: "relational_check",
      subject: /\bproud\b/i.test(lower)
        ? "proud"
        : /\bmiss\b/i.test(lower)
          ? "miss"
          : /\bmad\b/i.test(lower)
            ? "mad"
            : "care",
    };
  }
  const choiceMatch = cleaned.match(COMPANION_PREF_CHOICE_RE);
  if (choiceMatch?.[1] && choiceMatch[2]) {
    return {
      kind: "preference_choice",
      options: [choiceMatch[1].trim(), choiceMatch[2].trim()],
    };
  }
  const opinionMatch = cleaned.match(COMPANION_OPINION_RE);
  if (opinionMatch?.[1]) {
    const subj = opinionMatch[1].trim();
    if (!/^(?:this|that|it|my|remember|know)$/i.test(subj)) {
      return {
        kind: "opinion_question",
        subject: subj,
      };
    }
  }
  return undefined;
}
