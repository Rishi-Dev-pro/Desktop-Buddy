/**
 * Deterministic, zero-dependency extractor for session facts, entities,
 * user preferences, epistemic status, and explicit corrections (P1).
 * Privacy-first: skips emails, phone numbers, and secret-like inputs cleanly.
 */

import type { EntityKind, EpistemicStatus, FactCategory } from "../core/types.js";

export interface ExtractedFactCandidate {
  category: FactCategory;
  key: string;
  subject: string;
  value: string;
  canonicalValue: string;
  entityKind: EntityKind;
  epistemicStatus: EpistemicStatus;
  exclusiveSlot?: boolean;
  confidence?: number;
  provenance?: string;
  relativeTime?: string;
}

export interface ExtractedPreferenceCandidate {
  key: string;
  value: string;
  polarity: "prefer" | "avoid";
  epistemicStatus: EpistemicStatus;
}

export interface ExtractedEntityCandidate {
  label: string;
  canonicalLabel: string;
  kind: EntityKind;
  epistemicStatus: EpistemicStatus;
}

export interface TurnExtractionResult {
  facts: ExtractedFactCandidate[];
  entities: ExtractedEntityCandidate[];
  preferences: ExtractedPreferenceCandidate[];
  supersedeTargets: string[];
  correctsLatestValue?: string;
  hasUncertaintyMarker: boolean;
  isCorrectionTurn: boolean;
  isThreadReset?: boolean;
  learningGoal?: string;
  offeredOptions?: string[];
  activeSubTopic: string | null;
}

const UNCERTAINTY_RE =
  /\b(?:maybe|might|probably|possibly|perhaps|thinking about|considering|not sure if|not certain|could be)\b/i;
const ASSUMPTION_RE = /\b(?:i assume|assuming|i suppose|guessing|i guess)\b/i;
const CORRECTION_RE =
  /\b(?:actually|correction|nah\s+wait|wait\s+no|no,?\s*wait|no,\s*i meant|(?:i|oops)\s+meant|meant\s+the\s+(?:other|second)|pick\s+the\s+other|instead of|switched (?:from|over to|to)|changed (?:from|to)|moved (?:from|to)|not .+ anymore|no longer)\b/i;

const SENSITIVE_SKIP_RE = /\b(?:password|passcode|api[\s_-]?key|secret|token|gsk_|ssn|credit\s+card)\b|\[email\]|\[phone\]/i;

const KNOWN_TECH_RE =
  /\b(rust|python|typescript|javascript|node\.?js|react|next\.?js|vue|pyside6|qt|sql|postgres|docker|git|c\+\+|go|golang|java|kotlin|html|css|shader|shaders|webgl|blender|linux|windows)\b/gi;

export function canonicalizeLabel(raw: string): string {
  return raw
    .toLowerCase()
    .replace(/[^a-z0-9+#.\s-]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 48);
}

function cleanPhrase(raw: string): string {
  return raw
    .replace(/^[\s"'`]+|[\s"'`.,!?;:]+$/g, "")
    .replace(/^(?:a|an|the|my|some|this|that)\s+/i, "")
    .replace(/\s+(?:today|tonight|tomorrow|yesterday|soon|later|right now|lately|at the moment|for now|next week|next month|anymore)$/i, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 56);
}

function splitAtClauseEnd(fragment: string): string {
  return fragment.split(/(?:[.!?;]|,\s+(?:and|but|so|actually|btw)\b|\s+\band\s+i\b|\s+\bbut\s+i\b)/i)[0] ?? fragment;
}

export function detectClauseEpistemicStatus(text: string): EpistemicStatus {
  if (ASSUMPTION_RE.test(text)) {
    return "assumption";
  }
  if (UNCERTAINTY_RE.test(text)) {
    return "tentative";
  }
  return "confirmed_fact";
}

export function extractTurnMemorySignals(sanitizedText: string): TurnExtractionResult {
  const text = String(sanitizedText ?? "").trim();
  const empty: TurnExtractionResult = {
    facts: [],
    entities: [],
    preferences: [],
    supersedeTargets: [],
    hasUncertaintyMarker: false,
    isCorrectionTurn: false,
    activeSubTopic: null,
  };
  if (!text || SENSITIVE_SKIP_RE.test(text)) {
    return empty;
  }

  const epistemic = detectClauseEpistemicStatus(text);
  const isCorrectionTurn = CORRECTION_RE.test(text);
  const isThreadReset =
    /\b(?:leave it|drop it|forget (?:that|it)|never\s*mind|let'?s talk about something else|change the topic|new subject)\b/i.test(
      text,
    );
  const goalMatch = text.match(/\bi\s+(?:want to|would like to|plan to)\s+learn\s+([A-Za-z0-9+#._\-\s]{2,28})/i);
  const learningGoal = goalMatch?.[1] ? cleanPhrase(splitAtClauseEnd(goalMatch[1])) : undefined;
  const offeredOptions: string[] = [];

  const facts: ExtractedFactCandidate[] = [];
  const entities: ExtractedEntityCandidate[] = [];
  const preferences: ExtractedPreferenceCandidate[] = [];
  const supersedeTargets: string[] = [];

  const pushEntity = (rawLabel: string, kind: EntityKind, status: EpistemicStatus = epistemic) => {
    const label = cleanPhrase(rawLabel);
    const canonicalLabel = canonicalizeLabel(label);
    if (!label || canonicalLabel.length < 2 || /^(?:it|that|this|something|anything|nothing|stuff|things|work|project)$/i.test(canonicalLabel)) {
      return;
    }
    if (!entities.some((e) => e.canonicalLabel === canonicalLabel && e.kind === kind)) {
      entities.push({ label, canonicalLabel, kind, epistemicStatus: status });
    }
  };

  // 1. Explicit switches / corrections: "switched from X to Y", OR bare "Actually, I switched to Rust."
  let correctsLatestValue: string | undefined;
  const switchMatch = text.match(
    /\b(?:switched|changed|moved)\s+from\s+([A-Za-z0-9+#._\-\s]{2,36}?)\s+to\s+([A-Za-z0-9+#._\-\s]{2,40})/i,
  );
  if (switchMatch) {
    const oldVal = cleanPhrase(switchMatch[1]!);
    const newVal = cleanPhrase(splitAtClauseEnd(switchMatch[2]!));
    if (oldVal) supersedeTargets.push(canonicalizeLabel(oldVal));
    if (newVal) {
      const can = canonicalizeLabel(newVal);
      const isTech = KNOWN_TECH_RE.test(newVal);
      KNOWN_TECH_RE.lastIndex = 0;
      const kind: EntityKind = isTech ? "technology" : "project";
      facts.push({
        category: isTech ? "learning" : "project",
        key: `${kind}:${can}`,
        subject: isTech ? "focus_tech" : "focus_project",
        value: newVal,
        canonicalValue: can,
        entityKind: kind,
        epistemicStatus: epistemic,
      });
      pushEntity(newVal, kind, epistemic);
    }
  } else {
    const bareSwitchMatch = text.match(
      /\b(?:switched|changed|moved)\s+(?:over\s+)?to\s+(?:a\s+|the\s+|my\s+)?([A-Za-z0-9+#._\-\s]{2,40})/i,
    );
    if (bareSwitchMatch?.[1]) {
      const newVal = cleanPhrase(splitAtClauseEnd(bareSwitchMatch[1]));
      const can = canonicalizeLabel(newVal);
      if (newVal && can.length >= 2) {
        const isTech = KNOWN_TECH_RE.test(newVal);
        KNOWN_TECH_RE.lastIndex = 0;
        const isFoodDrink = /\b(?:tea|coffee|matcha|water|juice)\b/i.test(newVal);
        if (!isFoodDrink) {
          if (epistemic === "confirmed_fact") {
            correctsLatestValue = newVal;
          }
          const kind: EntityKind = isTech ? "technology" : "project";
          facts.push({
            category: isTech ? "learning" : "project",
            key: `${kind}:${can}`,
            subject: isTech ? "focus_tech" : "focus_project",
            value: newVal,
            canonicalValue: can,
            entityKind: kind,
            epistemicStatus: epistemic,
          });
          pushEntity(newVal, kind, epistemic);
        }
      }
    }
  }

  // "not X anymore" / "dropped X" / "stopped learning/working on X" / "instead of X"
  const negTargetPatterns = [
    /\bno longer\s+(?:learning|using|working on|building|doing)\s+([A-Za-z0-9+#._\-\s]{2,40})/i,
    /\b(?:stopped\s+(?:working on|learning|using|building)|dropped|cancelled|canceled|quit)\s+([A-Za-z0-9+#._\-\s]{2,40})/i,
    /\bstopped\s+([A-Za-z0-9+#._-]{2,24})(?=[,.!\s]|$)/i,
    /\bnot\s+(?:working on|learning|using)\s+([A-Za-z0-9+#._\-\s]{2,36})\s+anymore\b/i,
    /\binstead of\s+([A-Za-z0-9+#._\-\s]{2,36})/i,
  ];
  for (const re of negTargetPatterns) {
    const m = text.match(re);
    if (m?.[1]) {
      const cleanedOld = cleanPhrase(splitAtClauseEnd(m[1]));
      if (cleanedOld) supersedeTargets.push(canonicalizeLabel(cleanedOld));
    }
  }

  // "nah wait i meant the other one" / "i meant the other option" handled by referenceResolver & thread, not raw literal string "other one"
  const meantMatch = text.match(
    /\b(?:nah\s+wait\s+|no,?\s*)?(?:i\s+meant|correction:\s*(?:it's|its)?|make\s+that)\s+(?:a\s+|an\s+|the\s+|my\s+)?([A-Za-z0-9+#._\-\s]{2,40})/i,
  );
  if (meantMatch?.[1] && isCorrectionTurn && !/^(?:other\s+one|second\s+one|first\s+one|other\s+character)$/i.test(meantMatch[1].trim())) {
    const corrected = cleanPhrase(splitAtClauseEnd(meantMatch[1]));
    const canCorr = canonicalizeLabel(corrected);
    if (corrected && canCorr.length >= 2) {
      correctsLatestValue = corrected;
      const isTech = KNOWN_TECH_RE.test(corrected);
      KNOWN_TECH_RE.lastIndex = 0;
      const kind: EntityKind = isTech ? "technology" : "project";
      facts.push({
        category: isTech ? "learning" : "project",
        key: `${kind}:${canCorr}`,
        subject: isTech ? "focus_tech" : "focus_project",
        value: corrected,
        canonicalValue: canCorr,
        entityKind: kind,
        epistemicStatus: epistemic,
      });
      pushEntity(corrected, kind, epistemic);
    }
  }

  // 2. Learning / skill assertions: "started learning Rust", "learning Python", "maybe I will learn Elixir"
  const learnMatch = text.match(
    /\b(?:started learning|currently learning|(?:will|might|going to|want to|planning to)\s+learn|learning|studying|picking up)\s+([A-Za-z0-9+#._\-\s]{2,40})/i,
  );
  if (learnMatch?.[1] && !/^(?:how|to|more|about|something|anything|it|that|this)\b/i.test(learnMatch[1])) {
    const val = cleanPhrase(splitAtClauseEnd(learnMatch[1]));
    const can = canonicalizeLabel(val);
    if (val && can.length >= 2) {
      facts.push({
        category: "learning",
        key: `learning:${can}`,
        subject: "learning",
        value: val,
        canonicalValue: can,
        entityKind: "technology",
        epistemicStatus: epistemic,
      });
      pushEntity(val, "technology", epistemic);
    }
  }

  // 3. Project / work item assertions
  const projectMatch =
    text.match(
      /\b(?:(?:working on|building|creating|developing|my project is)\s+(?:a\s+|an\s+|the\s+|my\s+)?|(?:build|create|develop)\s+(?:a\s+|an\s+|the\s+|my\s+))([A-Za-z0-9+#._\-\s]{2,48})/i,
    ) ?? text.match(/\b(?:[Ss]tarted)\s+([A-Z][A-Za-z0-9+#._\-\s]{1,46})/);
  if (projectMatch?.[1]) {
    const rawFrag = splitAtClauseEnd(projectMatch[1]);
    // Ignore "working on fixing a bug" -> captured better by problem_issue, unless clear noun phrase follows
    const val = cleanPhrase(rawFrag.replace(/\s+(?:with|using|because|since)\s+.*$/i, ""));
    const can = canonicalizeLabel(val);
    if (val && can.length >= 3 && !/^(?:today|this|that|it|some bug)$/i.test(can)) {
      const isGenericBug = /\b(?:bug|error|crash|issue|fix)\b/i.test(val);
      const kind: EntityKind = isGenericBug ? "issue" : "project";
      facts.push({
        category: isGenericBug ? "problem_issue" : "project",
        key: `${kind}:${can}`,
        subject: isGenericBug ? "current_issue" : "project",
        value: val,
        canonicalValue: can,
        entityKind: kind,
        epistemicStatus: epistemic,
      });
      pushEntity(val, kind, epistemic);
    }
  }

  // 4. Problem / bug / failure assertions (including active debugging work)
  const debugTaskMatch = text.match(
    /\b(?:debugging|investigating|tracking down|troubleshooting|refactoring|rewriting)\s+(?:the\s+|a\s+|my\s+)?([A-Za-z0-9+#._\-\s]{3,42})/i,
  );
  if (debugTaskMatch?.[1]) {
    const val = cleanPhrase(splitAtClauseEnd(debugTaskMatch[1]));
    const can = canonicalizeLabel(val);
    if (val && can.length >= 3 && !/^(?:it|that|this|something|anything)$/i.test(can)) {
      const kind: EntityKind = /\b(?:bug|error|issue|crash|problem|failure|test)\b/i.test(val) ? "issue" : "project";
      facts.push({
        category: kind === "issue" ? "problem_issue" : "project",
        key: `${kind}:${can}`,
        subject: kind === "issue" ? "issue" : "project",
        value: val,
        canonicalValue: can,
        entityKind: kind,
        epistemicStatus: epistemic,
      });
      pushEntity(val, kind, epistemic);
    }
  }

  const issueMatch = text.match(
    /\b(?:bug in|issue with|problem with|error in|failing on|crash(?:ing)? in)\s+(?:the\s+|my\s+)?([A-Za-z0-9+#._\-\s]{2,44})/i,
  );
  if (issueMatch?.[1]) {
    const val = cleanPhrase(splitAtClauseEnd(issueMatch[1]));
    const can = canonicalizeLabel(val);
    if (val && can.length >= 2) {
      facts.push({
        category: "problem_issue",
        key: `issue:${can}`,
        subject: "issue",
        value: val,
        canonicalValue: can,
        entityKind: "issue",
        epistemicStatus: epistemic,
      });
      pushEntity(val, "issue", epistemic);
    }
  }

  // 5. Exclusive factual slots (pet name, favorite X, corrected identity attributes)
  const petNameMatch = text.match(
    /\bmy\s+(dog|cat|pet|bird|hamster|rabbit)(?:'s\s+name\s+is|\s+is\s+named|\s+is\s+called|\s+name\s+is)\s+([A-Z][A-Za-z0-9'-]{1,24}|[a-z][a-z0-9'-]{1,24})/i,
  );
  if (petNameMatch) {
    const species = petNameMatch[1]!.toLowerCase();
    const petName = cleanPhrase(petNameMatch[2]!);
    facts.push({
      category: "person_pet",
      key: `slot:pet_name:${species}`,
      subject: `${species}'s name`,
      value: petName,
      canonicalValue: canonicalizeLabel(petName),
      entityKind: "pet",
      epistemicStatus: epistemic,
      exclusiveSlot: true,
    });
    pushEntity(petName, "pet", epistemic);
  }

  const friendNameMatch = text.match(
    /\bmy\s+(friend|best\s+friend|sister|brother|partner|teammate|boss|coworker)\s+(?:is\s+named\s+|named\s+|is\s+)?([A-Z][A-Za-z'-]{1,24})\b/,
  );
  if (friendNameMatch) {
    const role = friendNameMatch[1]!.toLowerCase();
    const personName = cleanPhrase(friendNameMatch[2]!);
    if (!/^(?:I|My|The|That|Actually|And|But)$/i.test(personName)) {
      facts.push({
        category: "person_pet",
        key: `slot:person:${role}`,
        subject: `my ${role}`,
        value: personName,
        canonicalValue: canonicalizeLabel(personName),
        entityKind: "person",
        epistemicStatus: epistemic,
        exclusiveSlot: role !== "friend" && role !== "coworker",
      });
      pushEntity(personName, "person", epistemic);
    }
  }

  // 5b. Comparison / named companion or subject pairs ("Between X and Y", "functions: parseInput and validateInput", "X made a joke")
  const codePairMatch = text.match(
    /\b(?:helper\s+)?(?:functions?|methods?|options?|choices?|files?)\s*:\s*([A-Za-z_][A-Za-z0-9_-]{1,28})\s+and\s+([A-Za-z_][A-Za-z0-9_-]{1,28})\b/i,
  );
  if (codePairMatch?.[1] && codePairMatch?.[2]) {
    offeredOptions.push(codePairMatch[1], codePairMatch[2]);
    pushEntity(codePairMatch[1], "item", epistemic);
    pushEntity(codePairMatch[2], "item", epistemic);
  }
  const betweenMatch = text.match(
    /(?:^|\b)[Bb]etween\s+([A-Z][A-Za-z0-9_-]{1,24})\s+(?:and|or)\s+([A-Z][A-Za-z0-9_-]{1,24})\b/,
  );
  if (betweenMatch?.[1] && betweenMatch?.[2]) {
    offeredOptions.push(betweenMatch[1], betweenMatch[2]);
    pushEntity(betweenMatch[1], "person", epistemic);
    pushEntity(betweenMatch[2], "person", epistemic);
  }
  const namedActorMatch = text.match(/^([A-Z][a-z]{2,20})\s+(?:made|said|suggested|mentioned|asked|tried|told)\b/);
  if (namedActorMatch?.[1] && !/^(?:Today|Yesterday|Tomorrow|Actually|Honestly|Maybe|Anyway|Please)$/i.test(namedActorMatch[1])) {
    pushEntity(namedActorMatch[1], "person", epistemic);
  }

  const favMatch = text.match(/\bmy\s+favorite\s+([a-z]{3,20})\s+is\s+([A-Za-z0-9+#._\-\s]{2,36})/i);
  if (favMatch) {
    const domain = favMatch[1]!.toLowerCase();
    const val = cleanPhrase(splitAtClauseEnd(favMatch[2]!));
    if (val) {
      facts.push({
        category: "preference",
        key: `slot:favorite:${domain}`,
        subject: `favorite ${domain}`,
        value: val,
        canonicalValue: canonicalizeLabel(val),
        entityKind: "item",
        epistemicStatus: epistemic,
        exclusiveSlot: true,
      });
    }
  }

  // 6. Explicit preferences ("I prefer X (over Y)", "I love/like X", "I dislike/hate X", "keep replies short")
  const preferOverMatch = text.match(
    /\bi\s+prefer\s+([A-Za-z0-9\s-]{2,32}?)\s+(?:over|instead of|rather than)\s+([A-Za-z0-9\s-]{2,32})/i,
  );
  if (preferOverMatch) {
    const liked = cleanPhrase(preferOverMatch[1]!);
    const disliked = cleanPhrase(splitAtClauseEnd(preferOverMatch[2]!));
    if (liked) {
      const canLiked = canonicalizeLabel(liked);
      preferences.push({ key: `pref:${canLiked}`, value: liked, polarity: "prefer", epistemicStatus: epistemic });
      facts.push({
        category: "preference",
        key: `pref:${canLiked}`,
        subject: "preference",
        value: liked,
        canonicalValue: canLiked,
        entityKind: "item",
        epistemicStatus: epistemic,
      });
    }
    if (disliked) {
      supersedeTargets.push(canonicalizeLabel(disliked));
      preferences.push({
        key: `pref:${canonicalizeLabel(disliked)}`,
        value: disliked,
        polarity: "avoid",
        epistemicStatus: epistemic,
      });
    }
  } else {
    const singlePref = text.match(/\bi\s+(prefer|like|love|enjoy|dislike|hate)\s+([A-Za-z0-9\s-]{2,36})/i);
    if (singlePref && !/\b(?:love you|like you|miss you)\b/i.test(text)) {
      const verb = singlePref[1]!.toLowerCase();
      const val = cleanPhrase(splitAtClauseEnd(singlePref[2]!));
      const can = canonicalizeLabel(val);
      if (val && can.length >= 2 && !/^(?:it|that|this|to|working)$/i.test(can)) {
        const polarity: "prefer" | "avoid" = verb === "dislike" || verb === "hate" ? "avoid" : "prefer";
        preferences.push({ key: `pref:${can}`, value: val, polarity, epistemicStatus: epistemic });
        facts.push({
          category: "preference",
          key: `pref:${can}`,
          subject: polarity === "avoid" ? "dislikes" : "preference",
          value: val,
          canonicalValue: can,
          entityKind: "item",
          epistemicStatus: epistemic,
        });
      }
    }
  }

  // Negative humour preference ("I don't like that kind of joke")
  const avoidHumourMatch = text.match(
    /\b(?:don'?t|do not|dislike|hate|stop|not a fan of)\b[^.!?\n]{0,30}\b(?:that kind of\s+)?(jokes?|teasing|sarcasm|puns?|humor|humour)\b/i,
  );
  if (avoidHumourMatch?.[1]) {
    const val = `unwanted ${avoidHumourMatch[1].toLowerCase()}`;
    const can = canonicalizeLabel(val);
    preferences.push({ key: "pref:avoid_humour", value: val, polarity: "avoid", epistemicStatus: "confirmed_fact" });
    facts.push({
      category: "preference",
      key: "pref:avoid_humour",
      subject: "dislikes",
      value: val,
      canonicalValue: can,
      entityKind: "topic",
      epistemicStatus: "confirmed_fact",
    });
  }

  // Interaction style preference
  if (/\b(?:keep|prefer)\s+(?:replies|answers|responses)\s+(short|brief|concise|detailed|long)\b/i.test(text)) {
    const m = text.match(/\b(short|brief|concise|detailed|long)\b/i);
    if (m) {
      const val = m[1]!.toLowerCase() === "detailed" || m[1]!.toLowerCase() === "long" ? "detailed replies" : "short replies";
      facts.push({
        category: "preference",
        key: "slot:reply_length",
        subject: "reply style",
        value: val,
        canonicalValue: canonicalizeLabel(val),
        entityKind: "topic",
        epistemicStatus: "confirmed_fact",
        exclusiveSlot: true,
      });
      preferences.push({
        key: "slot:reply_length",
        value: val,
        polarity: "prefer",
        epistemicStatus: "confirmed_fact",
      });
    }
  }

  // 6b. Hobby, creative pastime, and daily routine activity extraction (P9-B)
  const hobbyDeclMatch = text.match(/\bmy\s+(?:favorite\s+)?(?:hobby|pastime)\s+is\s+([A-Za-z0-9\s-]{2,36})/i);
  if (hobbyDeclMatch?.[1]) {
    const val = cleanPhrase(splitAtClauseEnd(hobbyDeclMatch[1]));
    const can = canonicalizeLabel(val);
    if (val && can.length >= 2) {
      facts.push({
        category: "activity",
        key: `activity:${can}`,
        subject: "hobby",
        value: val,
        canonicalValue: can,
        entityKind: "activity",
        epistemicStatus: epistemic,
        confidence: epistemic === "confirmed_fact" ? 0.9 : 0.6,
        provenance: "explicit_hobby",
      });
      pushEntity(val, "activity", epistemic);
    }
  }

  const leisureActivityMatch = text.match(
    /\b(?:i\s+(?:love|enjoy|like)\s+(listening to [A-Za-z0-9\s-]{2,32}|playing [A-Za-z0-9\s-]{2,28}|cooking|baking|painting|sketching|drawing|gardening|reading|photography|cycling|running|hiking)|(?:just\s+got\s+back\s+from|went\s+(?:for|to))\s+(?:a\s+|an\s+|the\s+)?((?:long\s+)?walk(?:\s+outside)?|run|jog|gym|workout|hike|grocery\s+shopping|library))\b/i,
  );
  if (leisureActivityMatch) {
    const rawAct = leisureActivityMatch[1] ?? leisureActivityMatch[2] ?? "";
    const actVal = cleanPhrase(splitAtClauseEnd(rawAct));
    const canAct = canonicalizeLabel(actVal);
    if (actVal && canAct.length >= 3) {
      facts.push({
        category: "activity",
        key: `activity:${canAct}`,
        subject: leisureActivityMatch[1] ? "hobby / interest" : "recent activity",
        value: actVal,
        canonicalValue: canAct,
        entityKind: "activity",
        epistemicStatus: epistemic,
        confidence: epistemic === "confirmed_fact" ? 0.84 : 0.58,
        provenance: leisureActivityMatch[1] ? "hobby_expression" : "daily_activity",
      });
      pushEntity(actVal, "activity", epistemic);
    }
  }

  // 6c. Conservative upcoming events & relative time expressions (never invents calendar dates!)
  const WEEKDAYS = "(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)";
  const EVENT_NOUNS = "(exam|quiz|midterm|final|test|interview|presentation|appointment|dentist(?:\\s+appointment)?|meeting|recital|flight|trip|wedding|demo)";
  const EVENT_TIME_TAIL =
    `((?:on\\s+)?${WEEKDAYS}|tomorrow|tonight|this\\s+(?:weekend|evening|afternoon|morning|week)|next\\s+(?:week|month|${WEEKDAYS}))`;
  const eventMatch =
    text.match(
      new RegExp(
        `\\b(?:the\\s+|my\\s+)?${EVENT_NOUNS}\\s+(?:is|(?:was|got)\\s+(?:moved|rescheduled))\\s+(?:to\\s+|for\\s+)?${EVENT_TIME_TAIL}\\b`,
        "i",
      ),
    ) ??
    text.match(
      new RegExp(
        `\\b(?:i\\s+have|i've\\s+got|got|there's|there\\s+is|have|preparing\\s+for|studying\\s+for)\\s+(?:an?\\s+|the\\s+|my\\s+)?${EVENT_NOUNS}\\b(?:\\s+(on\\s+${WEEKDAYS}|tomorrow|tonight|this\\s+(?:weekend|evening|afternoon|morning|week)|next\\s+(?:week|month|${WEEKDAYS})))?`,
        "i",
      ),
    );
  if (eventMatch?.[1]) {
    const eventNoun = cleanPhrase(eventMatch[1]).toLowerCase();
    const relTimeRaw = eventMatch[2] ? cleanPhrase(eventMatch[2]).replace(/^on\s+/i, "") : "";
    const fullEvent = relTimeRaw ? `${eventNoun} on ${relTimeRaw}`.replace(/\s+on\s+(tomorrow|tonight|this\s+\w+|next\s+\w+)$/i, " $1") : eventNoun;
    const canEvent = canonicalizeLabel(fullEvent);
    if (eventNoun && canEvent.length >= 3) {
      const movedOrCorrected = /\b(?:actually|moved|rescheduled)\b/i.test(text);
      facts.push({
        category: "event",
        key: `slot:event:${canonicalizeLabel(eventNoun)}`,
        subject: `upcoming ${eventNoun}`,
        value: fullEvent,
        canonicalValue: canEvent,
        entityKind: "event",
        epistemicStatus: epistemic,
        exclusiveSlot: true,
        confidence: epistemic === "confirmed_fact" ? 0.88 : 0.56,
        provenance: movedOrCorrected ? "user_correction" : "relative_event_statement",
        relativeTime: relTimeRaw || undefined,
      });
      pushEntity(eventNoun, "event", epistemic);
    }
  }

  // 7. Known tech entities mentioned cleanly in sentence (if not already marked for removal)
  KNOWN_TECH_RE.lastIndex = 0;
  let techMatch: RegExpExecArray | null;
  while ((techMatch = KNOWN_TECH_RE.exec(text)) !== null) {
    const rawTech = techMatch[1]!;
    const canTech = canonicalizeLabel(rawTech);
    if (!supersedeTargets.includes(canTech)) {
      pushEntity(rawTech, "technology", epistemic);
    }
  }

  // Choose finest activeSubTopic for Layer 1 frame
  const activeSubTopic =
    entities[0]?.canonicalLabel ?? facts[0]?.canonicalValue ?? null;

  const hasUncertaintyMarker = epistemic !== "confirmed_fact";

  return {
    facts,
    entities,
    preferences,
    supersedeTargets,
    correctsLatestValue,
    hasUncertaintyMarker,
    isCorrectionTurn,
    ...(isThreadReset ? { isThreadReset: true } : {}),
    ...(learningGoal ? { learningGoal } : {}),
    ...(offeredOptions.length > 0 ? { offeredOptions } : {}),
    activeSubTopic,
  };
}
