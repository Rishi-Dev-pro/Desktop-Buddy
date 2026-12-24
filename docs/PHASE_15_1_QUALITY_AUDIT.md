# Phase 15.1 — Deep Quality Audit (Pre-Implementation)

**Project:** Desktop Buddy (`D:\projects 2.0\main\D-buddy`)  
**Audited Surface:** `personality_engine/src/` (all core NLU, context, continuity, personalization, 13-character behaviour, realization, offline knowledge, relationship, repetition, safety, and grounding modules), `src/desktop_buddy/personality/`, `src/desktop_buddy/interaction/companion_memory.py`, `personality_engine/evaluation/phase15_eval_report.json`, and empirical Phase 15.1 probe outputs.

---

## Executive Audit Summary

Although Phase 15 passes all `94/94` Node tests and `260/260` structured scenario checks (`13/13` differentiation), empirical testing against messy, indirect, Hinglish, multi-intent, and multi-turn human dialogue reveals **12 concrete architectural weaknesses** that prevent characters from behaving like deeply coherent companions over extended sessions.

---

## Detailed Weakness Register Across All 12 Audit Dimensions

### 1. Understanding Natural & Messy Conversation (NLU)
- **Example 1A (Resigned / Uncertain Tone):** `"its fine whatever"` (after `"This build failed twice today."`)
  - **Current Behaviour:** Classified as `unknown` -> `warm_checkin`; Nezuko replied *"Mmh... \*peeks shyly behind sleeve\* Warm cheeks over here from kindness, Rishi!"* and Obanai replied *"Rarely see focus this sharp without caffeine bribery involved."*
  - **Expected Behaviour:** Detect resigned/low-energy ambiguity without overclaiming deep crisis OR bright cheerfulness; check in softly with uncertainty awareness.
  - **Root Cause:** `intentRules.ts` lacks resigned concession/dismissal cues (`its fine whatever`, `whatever i guess`, `it's fine`), leaving unconfident single clauses at `unknown` -> cheerful `warm_checkin`.
  - **Proposed Correction:** Add cautious uncertainty/resignation detection in `intentAnalyzer.ts` & `responsePlanner.ts` routing to calm, non-pushy acknowledgement (`low_key_checkin` / `listen`).
  - **Regression Test:** `Phase15_1-NLU` resigned/uncertain tone checks across characters.
- **Example 1B (Idiomatic `"it"` inside Exasperated Joking):** `"haha my app just crashed for the 10th time lol i'm losing it"`
  - **Current Behaviour:** Collapsed onto `admit_missing_info` across all 4 probed characters (e.g., Shinobu: *"I won't pretend I recall something never shared, Rishi—feel free to remind me cleanly. (Missing detail: it.)"*).
  - **Expected Behaviour:** Recognize frustrated-but-joking tone (`mood` + validation + light composure without fake missing-memory lookup).
  - **Root Cause:** `referenceResolver.ts` (`GENERIC_ANAPHORA_RE`) treated `"losing it"` as an unresolved pronoun `"it"` because `nonAnaphoricIdiom` did not exempt `"losing it"`, `"nailed it"`, `"had it"`, `"leave it"`, `"drop it"`, `"keep it short"`.
  - **Proposed Correction:** Expand idiomatic `"it"` exemptions in `referenceResolver.ts` AND parse multi-nuance `frustrated_joking` in `responsePlanner.ts`.
  - **Regression Test:** Idiomatic expressions (`losing it`, `leave it`, `keep it short`) never trigger `admit_missing_info`.
- **Example 1C (Hinglish / Code-Switching Collision):** `"yaar aaj mood thoda off hai, debug bhi nahi ho raha"`
  - **Current Behaviour:** All 4 probed characters answered with character self-introductions (`character_request`), e.g. Shinobu: *"I'm Shinobu, a calm, observant companion..."*.
  - **Expected Behaviour:** Recognize mixed English/Hinglish expression of low mood + debugging struggle, without hallucinating Hindi fluency or misrouting `"mood"` as `"tell me your mood / who are you"`.
  - **Root Cause:** Bare word `"mood"` (`0.64`) in `character_request` (`intentRules.ts`) matched without checking whether user asked about companion mood vs stating their own (`mood off`, `yaar`, `nahi ho raha`).
  - **Proposed Correction:** Guard `"mood"` in `intentRules.ts` against `"my mood"`, `"mood off"`, `"mood kharab"` + add bounded Hinglish/casual cue awareness (`mood off`, `yaar`, `thoda`, `samajh nahi`, `short rakho`, `batao`) with safe clarification fallback on unclear code-switched terms.
  - **Regression Test:** Hinglish mood/debug prompts never route to `character_request`.

### 2. Multi-Intent & Explicit Instruction Preservation
- **Example:** `"That solution worked, but explain why the second function is necessary, and keep it short."` (after `"We have two helper functions: parseInput and validateInput."`)
  - **Current Behaviour:** All 4 probed characters fell through to `unknownFallback` (*"I'm afraid I missed your meaning slightly there..."*).
  - **Expected Behaviour:** Acknowledge success (`That solution worked`), resolve `"second function"` -> `"validateInput"` (or honest conceptual role of a second validation function while noting local code isn't visible), and strictly enforce `"keep it short"`.
  - **Root Cause:** `factExtractor.ts` didn't extract ordered function lists (`X and Y` after `functions:`), `"keep it short"` wasn't recognized alongside `CONCISE_INSTRUCTION_RE` variations in multi-clause splits, and clause scoring dropped positive acknowledgement when trailing unknown question dominated.
  - **Proposed Correction:** Extract ordered named code/option items, strengthen multi-clause preservation (`acknowledge` + `explain` + `concise` cap), and detect `keep it short` / `give examples` / `just give me the code` cleanly.
  - **Regression Test:** Multi-intent positive + target + brevity test suite.

### 3. Reference Resolution
- **Example 3A:** `"nah wait i meant the other one"` (after `"Between Shinobu and Mitsuri, I am trying out Shinobu's theme."`)
  - **Current Behaviour:** All 4 probed characters ignored correction completely and output generic `warm_checkin`.
  - **Expected Behaviour:** Recognize informal correction (`nah wait`, `i meant the other one`), switch focus from `Shinobu` to `Mitsuri`, and confirm briefly.
  - **Root Cause:** `CORRECTION_MOVE_RE` required exact `"no, i meant"` (missing `"nah wait i meant"`), and `PREVIOUS_ORDINAL_RE` required `"the other character"` or exact phrasing while `"nah wait"` missed `isCorrectionTurn`.
  - **Proposed Correction:** Expand informal correction & alternate-referent resolution over recent bounded `offeredOptions` / entities without guessing when `< 2` options exist.
  - **Regression Test:** Informal `"nah wait i meant..."` and `"second function"` tests.
- **Example 3B:** `"you know what happened yesterday?"`
  - **Current Behaviour:** Classified as `question` -> `explain_topic` -> `unknownFallback` (*"Say that straighter—I won't pretend to understand vague gibberish."*).
  - **Expected Behaviour:** Honestly check session context, note no yesterday record exists, and naturally invite the user to share what happened.
  - **Root Cause:** `PAST_SESSION_DATE_RE` check in `referenceResolver.ts` required `RECALL_QUERY_RE` or `"told you"`/`"remember"`, missing casual `"you know what happened yesterday?"`.
  - **Proposed Correction:** Route `"happened yesterday"` / `"know what happened"` through safe session check + natural character-voiced prompt.
  - **Regression Test:** Yesterday/external event questions never insult user phrasing as gibberish.

### 4. Topic Change vs Stale Context Interference
- **Example:** `"leave it. anyway what about react"` (after `"This CSS bug is annoying."`)
  - **Current Behaviour:** ALL 4 characters kept talking about **CSS** and local logs (*"Regarding CSS, I don't see your local logs or files from here..."*).
  - **Expected Behaviour:** Respect `"leave it"`, clear stale CSS bug sub-topic from active focus, and answer the React conceptual question directly.
  - **Root Cause:** `TOPIC_RESET_RE` only checked `forget that|never mind`; `"leave it"` followed by `anyway what about react` preserved turn-1 CSS context in `DialoguePlanner`, and `offlineKnowledge.ts` had no React concept entry.
  - **Proposed Correction:** Treat `"leave it"` / `"drop it"` / `"forget it"` at sentence/clause start as thread reset (`clearActiveThread` on current sub-topic before processing trailing clause), and add React concept knowledge.
  - **Regression Test:** Trailing-question topic override (`"leave it. anyway what about react"`).

### 5. Multi-Turn Conversation Continuity & Active Thread Tracking
- **Example:** Turn 1: `"I want to learn TypeScript."` -> Turn 2: `"Start with interfaces."` -> Turn 3: `"Now compare it with types."` -> Turn 4: `"Give me a small example."`
  - **Current Behaviour:** Turn 2, Turn 3, AND Turn 4 all degraded to unrelated `unknown/warm_checkin` (*"Notice how calmer breathing always makes stubborn errors look smaller."*, *"Oh—kind words are always welcome..."*).
  - **Expected Behaviour:** Track bounded active thread (`topic = typescript`, `subTopic = interfaces`, `lastExplanationId`), resolve `"it"` in Turn 3 to `TypeScript interfaces` vs `types`, and produce a concrete TypeScript code example in Turn 4 without re-asking what topic the user means.
  - **Root Cause:** `ConversationContextManager` lacked an explicit `ActiveThreadState` (current goal, sub-topic, last explained concept, offered options, selected option, pending question), so imperative continuation requests (`Start with X`, `Now compare it with Y`, `Give me a small example`) fell out of `intentRules` and `DialoguePlanner`.
  - **Proposed Correction:** Add bounded `ActiveConversationThread` inside `ConversationContextManager` (`contextManager.ts`) cleanly synced per `character_id`, cleared on explicit topic switches, and consumed by `DialoguePlanner` & `offlineKnowledge.ts`.
  - **Regression Test:** Full 4-turn TypeScript + React + SQL multi-step study transcripts.

### 6. Personalization & Memory Lifecycle
- **Current Weakness:** `CommunicationStyleTracker` reacts to `"keep replies short"` / `"I don't like that kind of joke"`, yet:
  - Does not distinguish **temporary** one-turn requests (`"Give me the short version just for this"`) from **repeatedly demonstrated** multi-turn patterns vs **explicit** persistent instructions (`preferredExampleStyle`, `dislikeEmojiPattern`, `dislikeMotivationalPreachiness`, `lowQuestionTolerance`).
  - `selective_callback` in `responsePlanner.ts` fires rigidly on fixed modulo `context.interactionCount % 3 === 1` without scoring topical relevance or minimum confidence threshold.
- **Proposed Correction:** Add tiered preference evidence (`explicit` > `demonstrated >= 3 turns` > `temporary`), track `dislikeExcessiveEmojis` / `prefersExamples` / `prefersMinimalQuestions`, allow explicit correction of inferred traits, and replace modulo-only callbacks with relevance + confidence gating.

### 7. Emotional Intelligence & Subtle Affective Pairs
- **Example 7A:** `"I'm excited for my interview tomorrow but super nervous too!"`
  - **Current Behaviour:** Responded as a painful crisis (*"That sounds genuinely painful today..."*, *"Bad days happen..."*), ignoring excitement & interview anticipation.
  - **Expected Behaviour:** Validate mixed excitement + pre-interview nerves warmly without gloom.
- **Example 7B:** `"I failed again."` (after `"I have been working on my LeetCode arrays problem."`)
  - **Current Behaviour:** Always routed mechanically to `frustration` venting even when problem-solving context (`LeetCode arrays`) or low-pressure listening/help-offer fits better per character and preference.
  - **Proposed Correction:** Expand `EmotionNuance` cleanly in `types.ts`, `responsePlanner.ts`, and `characterStrategyVoices.ts` (`excited_nervous`, `frustrated_joking`, `proud_masked`, `sad_distraction`, `resigned_uncertain`, `quiet_happy`, `angrier_at_situation`), selecting context-aware support goals (`listen`, `help_solve`, `encourage`, `ask_what_happened`, `give_space`).

### 8. Character Differentiation at Planning Level
- **Current Weakness:** Characters currently share identical `DialoguePlanner` act selection, question cadence structure (modulo slight weights), and `explainPrefix + exact shared offlineKnowledge string`. Notice in Phase 15 output that for `"How do Python generators differ from async/await?"`, **all 13 characters output identical technical sentences differing ONLY in a 3-word prefix** (`Clearly put:` vs `In quiet terms:`).
- **Proposed Correction:** Drive **planning & realization ordering** from per-character behavioural dispositions (`initiativeStyle`, `explanationStyle`, `humorPlacement`, `empathyStyle`, `concisenessBias`, `curiosityStyle`) so e.g. Giyu explains tersely in 1 crisp core line without filler, Minecraft Steve connects practically to an analogy/example, Shinobu adds a poised observational follow-up when appropriate, Nezuko reacts vividly with clear short phrasing, Obanai stays guarded/direct, Lumi stays serene, etc.

### 9. Dialogue Naturalness & Long-Term Repetition (250–1000 Turns)
- **Empirical Evidence:** Over 250 cycled turns (`phase15_1_audit_output.json`), `nezuko` yielded only `39/250` unique replies (`15.6%`), `giyu` `49/250` (`19.6%`), `mitsuri` `68/250`, `shinobu` `69/250`. Even with `dedupTails`, characters loop through small static pools and occasionally stack templated closings (`warmClosings` + `dedupTails`).
- **Proposed Correction:** Add structural strategy rotation in `DialoguePlanner` (`lead_direct`, `empathy_first`, `observational_note`, `actionable_step`, `quiet_presence`, `curious_probe`), context-slot composition across `activeThread`, and richer per-character phrase variation + expanded `RepetitionTracker` strategy-sequence tracking across 100/250/500/1000-turn runs.

### 10. Offline Technical Knowledge & `|\bor\b|` Bug
- **Critical Existing Defect Found (`characterVoiceRealizer.ts` L756 & `actRealizer.ts` L709):**
  `if (/\b(?:should i|better to)\b|\bor\b/i.test(lower))`
  Matching bare `\bor\b` hijacked `"Explain how binary search works in C++ or Python."` into **`practicalAdvice`: *"A five-minute quiet step back usually yields sharper clarity than pushing through mental fog..."***!!
- **Knowledge Coverage Gap:** Only 12 topics existed in `offlineKnowledge.ts`. Queries for React (`useEffect`, state/props, hooks), Python list comprehensions / decorators, C++ / Java / C / PHP / JS, algorithms (binary search, sorting, BFS/DFS), OOP, OS/threads, networks/DNS, testing, Docker/npm, architecture/errors returned `unknownFallback`.
- **Proposed Correction:** Fix the bare `\bor\b` bug (`/\b(?:should i|better to)\b/i` or explicit A-or-B choice framing excluding code language/concept questions), support `"just give me the code"` / `"give me an example"` mode in `offlineKnowledge.ts`, and expand clean, tested, example-backed conceptual entries across Programming, Web Dev, CS fundamentals, and Dev Workflow without inventing APIs or version numbers.

### 11. Safety, Grounding & Honesty
- `SafetyGuard` and `GroundingValidator` passed `260/260` Phase 15 checks; in Phase 15.1 we must keep every stop request (`"leave me alone"`, `"give me space"`), anti-dependency rule, non-fabricated past claim (`"you know what happened yesterday?"`), and code-execution honesty invariant intact when expanding conversational examples and code snippets. Also verify `GroundingValidator` does not false-flag legitimate conceptual code examples (`const x = ...` / `def ...`) when requested via `"Give me a small example"`.

### 12. Performance & Architecture Footprint
- Current median latency (`~0.57 ms`) and RSS (`~66 MB`) give wide headroom. All Phase 15.1 extensions (`ActiveConversationThread`, NLU normalization, `offlineKnowledge.ts` modules, 5,200-check benchmark, 1,000-turn stress tests) must preserve zero external dependencies, strict bounding of all collections, `< 5–10 ms` median latency, and full backwards compatibility with `companion_memory.json` Schema v2, `relationship_state.json`, Python `node_bridge.py`, and Python offline fallback (`profiles.py` / `conversation.py`).
