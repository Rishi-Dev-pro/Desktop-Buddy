# Phase 15 — Initial Intelligence Audit (Baseline)

**Project:** Desktop Buddy (`D:\projects 2.0\main\D-buddy`)  
**Scope:** Strictly read-only pre-implementation audit of `personality_engine/src/` and empirical baseline probe across all 13 expansion characters.

---

## 1. Audited Baseline Status

- **TypeScript check (`npm run --silent typecheck`):** 0 errors (`TS_TYPECHECK=0`).
- **Node regression suite (`npm test --silent`):** 88/88 passed, 0 failed, 0 skipped (`2390.19 ms`).
- **Global Online Mode Lock (`P0`):** Intact (`ONLINE_INTELLIGENCE_LOCKED` enforced in `PersonalityEngine` and `stdioServer.ts`).
- **Measured Single-Process Baseline Latency & Memory (60-turn cycled probe across 3 characters):**
  - `shinobu`: median `0.537 ms`, p95 `1.518 ms`, RSS `54.67 MB`, unique replies `27/60` (`duplicateRate: 0.550`).
  - `tanjiro`: median `0.471 ms`, p95 `1.297 ms`, RSS `54.95 MB`, unique replies `32/60` (`duplicateRate: 0.467`).
  - `lumi`: median `0.395 ms`, p95 `0.763 ms`, RSS `55.09 MB`, unique replies `29/60` (`duplicateRate: 0.517`).

---

## 2. Empirical Baseline Findings by Required Audit Dimension

### 2.1 Weaknesses in Understanding User Intent
- **Self-blame / low confidence / disappointment missed:** On `"I messed everything up."`, none of the 13 characters detected distress or disappointment. Every character routed to neutral `warm_checkin` cheerfulness (e.g., `mitsuri`: *"So happy to meet and cheer for you beside your work, Rishi!"*, `tanjiro`: *"Keeping attentive company beside your work, Rishi."*, `obanai`: *"Steady output there. Just make sure you aren't skipping meals or water."*).
- **High-energy / uppercase slang celebrations missed:** On `"BRO I FINALLY DID IT!"`, all 13 characters misclassified the message as unknown/unclear (`admit_missing_info`), replying with variations of *"I'm afraid I missed your meaning slightly there..."* (`shinobu`) or *"Say that straighter—I won't pretend to understand vague gibberish."* (`obanai`).
- **Sarcasm paired with frustration + positive surface word (`"wonderful"`):** On `"Oh wonderful, my build broke right before lunch. Just what I wanted."`, `intentAnalyzer.ts` scored `"wonderful"` (`0.74`) under `compliment_affection` cleanly enough to fool the engine into flattered gratitude (e.g., `mitsuri`: *"Eek—aww, thank you, Rishi!! Hearing that makes me grin ear to ear!"*, `nezuko`: *"Mmh!! *happy blush spin* Thank you, thank you, Rishi~!!"*), ignoring the broken build and sarcastic framing (`"just what I wanted"`).
- **Emotion-label corrections misread as topic pivots:** On `"Actually, I said I was tired, not angry."`, the engine detected tiredness but appended an awkward topic pivot string (`"Let us turn attention cleanly toward getting some rest."`, `"Alright—looking cleanly at getting some rest instead."`) rather than confirming the corrected emotional state cleanly.

### 2.2 Weaknesses in Multi-Turn Context Tracking & Reference Resolution
- **Generic pronominal completion & continuation cues (`referenceResolver.ts` L128–200):** On `"I finally completed it."` immediately following `"I have been debugging the auth flow bug."`, all 13 characters failed resolution and emitted `admit_missing_info` (*"I'm afraid I missed your meaning slightly there..."*).
- **Ordinal & comparative entity selection:** On `"What about the second one?"` after `"Between Shinobu and Mitsuri, I am trying out Mitsuri's theme."` + `"Shinobu made a calm tea joke."`, all 13 characters fell into `admit_missing_info` / gibberish recovery.
- **Explicit subject/fact corrections & reset commands (`"Actually, forget that. Let's talk about something else."`, `"No, the other character."`, `"Continue from where we stopped."`):** `referenceResolver.ts` handles explicit ordinals over `facts` and `TYPED_DEMONSTRATIVE_PATTERNS`, but lacks structured tracking for recent multi-option choices, unnamed `"it"` completion/failure linked to immediate turn work items, and soft topic-clear moves.

### 2.3 Weaknesses in Remembering & Using User Information
- **Negative / anti-preference instructions ignored in realization:** On `"I don't like that kind of joke."`, all 13 characters replied immediately with a joke / light quip (`lightQuips`, e.g., `shinobu`: *"Looking remarkably disciplined today, Rishi—have you finally befriended your sleep schedule?"*, `mitsuri`: *"Note to self: cheer gently enough not to rattle your coffee cup!"*, `ginger`: *"Look at you cruising cleanly like a master baker ignoring burnt edges, Rishi!"*).
- **`CommunicationStyleTracker` (`communicationStyleTracker.ts` L1–160):** Tracks 4 scalar scores (`lengthScore`, `formalityScore`, `humourAppetite`, `technicalDepth`) and `explicitInstructions`, but lacks explicit tracking of disallowed humour styles, preferred encouragement intensity (e.g., quiet vs hyped), recurring topic interests, or demonstrated emotional support preferences.
- **Single-slot recall surface (`characterVoiceRealizer.ts` L321–335):** Recall primarily surfaces `groundedFactsUsed[0]` cleanly during explicit `answer_memory_recall`, while natural selective callback during adjacent turns (e.g., connecting upcoming exams/events or active preferences when relevant without forcing) is minimal.

### 2.4 Weaknesses in Character Differentiation
- **Shared boilerplate in `characterVoiceRealizer.ts`:**
  - Lines `156–161` (`ground_dependency`), `324–335` (`answer_memory_recall`), `360–362` (`confirm_correction`), `455–461` (`followup_elaboration`), and `707–713` (`advice`/`should i / or`) check `if (Obanai) ... else if (Nezuko) ... else if (Giyu) ... else <generic>`, flattening the remaining 9–10 characters (`shinobu`, `mitsuri`, `tanjiro`, `snowman`, `minecraft_steve`, `yuki`, `ginger`, `peppermint`, `lumi`, `holly`) onto shared fallback prose templates during recall, correction confirmations, elaboration follow-ups, and dependency grounding.
- **Template cadence assembly (`characterVoiceRealizer.ts` L554–639):** Routine turns concatenate static pools + `topicPivots` + `warmClosings` + `followUpQuestions` + `dedupTails`, making multi-turn exchanges sound modular/assembled rather than naturally shaped by each character's conversational logic.

### 2.5 Weaknesses in Emotional & Relational Intelligence
- Subtle emotional states—specifically **self-blame/failure** (`"I messed everything up."`), **exhausted/quiet overload** vs **anger** (`"I said I was tired, not angry"`), **sarcastic frustration**, **embarrassment**, **loneliness**, and **mixed pride + worry**—need stronger separation in `intentAnalyzer.ts`, `moodEngine.ts`, and `responsePlanner.ts` so high-arousal cheerful characters (`mitsuri`, `ginger`, `peppermint`) still sound warm and distinctly *themselves* without tone-deaf bubbly celebration during user distress.

### 2.6 Repetition & Template-Like Responses
- In the 60-turn cycled probe (`12` recurring prompts × `5` cycles), duplicate reply rates reached `55.0%` (`shinobu`), `46.7%` (`tanjiro`), and `51.7%` (`lumi`).
- Even with `RepetitionTracker` active, small per-intent candidate pools plus predictable `dedupTails` / `warmClosings` cause recurring phrasing in long sessions (100–500 turns).

### 2.7 Technical / Explanatory Weakness & External-Knowledge Honesty
- **Severe technical coverage gap (`characterVoiceRealizer.ts` L677–723):** `realizeCharacterTechnicalOrTopic` recognizes only **3** topics (`rust`/`macro`, `closure`, `borrow checker`/`ownership`). Every other developer or conceptual question (e.g., `"How do Python generators differ from async/await?"`) failed classification into `admit_missing_info` across all 13 characters.
- **External live-data overclaim/deflection:** On `"What's the weather in Tokyo today?"`, instead of honestly stating offline limitations (no live web/weather access), all 13 characters delivered generic productivity cheer (*"Steady effort always leaves quiet marks..."*, *"You've totally got this, Rishi!"*).

### 2.8 Performance & Memory Footprint Considerations
- Current engine latency (~`0.40–0.54 ms` median, `< 1.6 ms` p95) and RSS (`~55 MB` isolated Node process) leave substantial headroom inside the Phase 15 targets (`<= 35 ms` median latency, bounded RAM, zero external dependencies, installer budget preserved). Any additions in Phase 15 must remain pure TypeScript with bounded arrays/maps and zero external packages.

---

## 3. Targeted Phase 15 Upgrade Plan (Additive over P0–P9)

1. **Part B — Deeper NLU & Multi-Turn Context:** Upgrade `clauseParser.ts`, `intentRules.ts`, `intentAnalyzer.ts`, `factExtractor.ts`, `contextManager.ts`, and `referenceResolver.ts` to handle indirect emotions (self-blame, embarrassment, loneliness, disappointment), sarcasm-with-positive-words, slang/caps wins, emotion-label corrections, pronominal completion/failure links (`"I finally completed it."`), ordinal choice disambiguation (`"second one"`, `"the other character"`), continuation cues (`"continue from where we stopped"`), explicit topic abandonment (`"Actually, forget that..."`), and boundary respect without breaking existing P2/P4 regression guarantees.
2. **Part C — Personalization & Selective Memory Retrieval:** Extend `communicationStyleTracker.ts`, `companionMemoryManager.ts`, and `contextManager.ts` (preserving Schema v2 backwards compatibility and strict PII/no-transcript guarantees) to learn explicit/demonstrated preferences (humour aversion/style, encouragement calibration, recurring interests), surface selective contextual memory relevance in `DialoguePlanner`, and suppress unwelcome humour styles cleanly.
3. **Part D & E — 13 Character Voices, Emotional Nuance & Safe Relationship Adaptation:** Remove remaining 4-character `if/else` bottlenecks in `characterVoiceRealizer.ts` (and `behaviourSchema.ts` / presets where helpful) so all 13 expansion characters voice recall, correction confirmations, elaboration, advice, dependency boundaries, technical explanations, and offline-limit honesty with unmistakable character identity while keeping relationship progression safe and strictly isolated per `character_id`.
4. **Part F & G — Semantic Pacing, Variation & Offline Technical Accuracy:** Add semantic dialogue pacing strategies (`direct_answer`, `concise_technical`, `honest_offline_limit`, `gentle_presence`, `humour_free_comfort`, `selective_callback`), structural variation beyond fixed tail concatenation, a focused offline technical knowledge explainer (Python generators vs `async/await`, JS/TS types/async, Git merge vs rebase, SQL/indexes, HTTP/REST, recursion vs iteration, debugging strategies, Big-O/concurrency fundamentals), and honest external/live-fact refusal (`groundingValidator.ts` + `characterVoiceRealizer.ts`).
5. **Parts H–J — Verification, 100/250/500-Turn Stress Tests, Compatibility & Documentation:** Verify TypeScript, all Node tests (`npm test` + new Phase 15 suite + Phase 03/09 evals), full Python `pytest` + `ruff` + `compileall`, then produce the four remaining Phase 15 reports.
