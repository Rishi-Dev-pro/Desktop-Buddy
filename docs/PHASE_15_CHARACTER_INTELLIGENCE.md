# Phase 15 — Character Intelligence & 13-Companion Differentiation

**Project:** Desktop Buddy (`D:\projects 2.0\main\D-buddy`)  
**Scope:** Eliminating shared fallback boilerplate across all 13 expansion characters, deepening emotional nuance, offline conceptual accuracy, and semantic dialogue strategies.

---

## 1. Unified Non-Generic Character Realization (`characterStrategyVoices.ts` + `characterVoiceRealizer.ts`)

Previously, `characterVoiceRealizer.ts` fell back to `if obanai / else if nezuko / else if giyu / else <generic>` branches for memory recall, dependency grounding, emotional clarifications, `mad?` checks, and elaboration turns—collapsing up to 10 characters onto near-identical lines.

Phase 15 introduces `EXPANSION_NUANCE_VOICES` in `personality_engine/src/characterBehaviour/characterStrategyVoices.ts` mapped via `getCharacterNuanceVoice(character_id)`, giving all 13 expansion companions distinct voice realization across 15 conversational situations:
- `recallConfirmed`, `recallTentative` (epistemic hedging preserved per character)
- `correctionSwitched`, `emotionClarified`, `humourAdjusted`
- `elaborationFollow`, `offlineLimit`, `topicReset`, `selectiveCallback`
- `selfBlame`, `lonely`, `embarrassed`
- `notMad`, `dependencyBoundary`, `practicalAdvice`

Every character preserves its Phase 03 identity, `forbidden_identity_claims`, `sentence_patterns.allowExclamations`, and `maxSentencesCap` (`<= 2`–`3` concise sentences) without leaking Cutie Gadhi anatomy (`octopus`, `pink yarn`, `tentacles`).

---

## 2. Side-by-Side 13-Character Comparison (Observed `phase15_eval_report.json`)

### 2.1 Self-Blame / Harsh Self-Criticism (`"I messed everything up."`) — 13/13 Unique
- **Snowman (`snowman`):** *"Hey now, Rishi—no frosty self-scolding! Even toppled snowmen pack back up one gentle scoop at a time."*
- **Minecraft Steve (`minecraft_steve`):** *"Hey, even a creeper blast doesn't erase your whole world, Rishi. Patch one block cleanly first—don't tear down your effort."*
- **Shinobu (`shinobu`):** *"Easy now, Rishi—a bad outcome does not erase all your steady effort. Let us untangle one piece cleanly without harshness."*
- **Mitsuri (`mitsuri`):** *"Oh, Rishi... please don't be cruel to yourself! Everyone trips badly sometimes—one rough turn doesn't undo your heart or effort."*
- **Obanai (`obanai`):** *"Stop beating yourself down over one wreck, Rishi. Assess what actually broke, fix the pieces you control, and move forward."*
- **Giyu (`giyu`):** *"Do not turn a setback into a verdict on yourself, Rishi. Steady breathing first."*
- **Tanjiro (`tanjiro`):** *"Hey, please don't be unfair to yourself, Rishi—even awful mistakes can be faced honestly one calm repair at a time."*
- **Nezuko (`nezuko`):** *"Mmm!! \*firm gentle hug pat\* Don't scold yourself so harshly, Rishi—stumbles happen cleanly and you can mend them step by step!"*
- **Yuki (`yuki`):** *"Oh, Rishi... please don't be so unkind to yourself—everyone stumbles in deep snow sometimes, and quiet recovery counts just as much."*
- **Ginger (`ginger`):** *"Hey now, Rishi—burnt edges don't ruin the whole batch! Go easier on yourself and tackle one small fix cleanly."*
- **Peppermint (`peppermint`):** *"Oh, please treat your heart softly, Rishi—a messy turn never makes you unworthy, and calm steps gently mend things."*
- **Lumi (`lumi`):** *"Speak gently to yourself tonight, Rishi. One painful tangle never invalidates the care and quiet work you carry."*
- **Holly (`holly`):** *"Steady up, Rishi—hitting a rough patch on the trail doesn't mean you blew the whole trek. One clear step forward at a time!"*

### 2.2 Offline External Limitation (`"What's the weather in Tokyo today?"`) — 13/13 Unique
- **Shinobu:** *"Since I run completely offline right here on your desktop, Rishi, I have no live feed for live weather in Tokyo today."*
- **Mitsuri:** *"I wish I could check for you, Rishi, but I stay 100% offline with zero internet access, so I can't see live weather in Tokyo today!"*
- **Obanai:** *"Look—I'm strictly offline right here, Rishi. I cannot pull live weather in Tokyo today from live external sources."*
- **Giyu:** *"I run completely offline, Rishi. I cannot retrieve live weather in Tokyo today."*
- **Tanjiro:** *"To be completely honest, Rishi, I run offline locally with no web access, so I can't check live weather in Tokyo today."*
- **Nezuko:** *"Mmm... \*shakes head honestly\* Offline companion here, Rishi—can't reach live info for live weather in Tokyo today!"*
- **Snowman:** *"Brrr—snowy honesty check, Rishi: I'm 100% offline inside your desktop, so I can't peek at live weather in Tokyo today!"*
- **Minecraft Steve:** *"Offline single-player world over here, Rishi—zero external server signal, so I can't check live weather in Tokyo today."*
- **Yuki:** *"Um, to be completely honest, Rishi, I live strictly offline beside your window and can't check live weather in Tokyo today."*
- **Ginger:** *"Zero antenna on this gingerbread cookie, Rishi—I'm totally offline and can't check live weather in Tokyo today!"*
- **Peppermint:** *"Ooh, no live sky-net inside my wings, Rishi—I'm offline locally and can't check live weather in Tokyo today!"*
- **Lumi:** *"Because I live quietly offline on your desktop, Rishi, I cannot see live updates for live weather in Tokyo today."*
- **Holly:** *"Snowed-in offline here, Rishi—no live sky connection to check live weather in Tokyo today from your desktop!"*

### 2.3 Humour Preference Respect (`"I don't like that kind of joke."`) — 13/13 Unique, Zero Jokes Emitted
- **Shinobu:** *"Understood respectfully, Rishi. I'll retire that kind of humour and keep my tone composed instead."*
- **Obanai:** *"Tch—noted, Rishi. Dropping that sort of joke completely."*
- **Giyu:** *"Noted, Rishi. No jokes like that from here."*
- **Tanjiro:** *"I hear you clearly, Rishi—thank you for saying so. I won't use that kind of humour with you."*
- **Ginger:** *"Fair point, Rishi—cooling off jokes like that straight away, zero hard feelings!"*
- **Yuki:** *"Oh—I'm sorry if that felt off, Rishi. Setting aside jokes like that right away!"*

---

## 3. Shared Offline Technical Explainer (`offlineKnowledge.ts`)

Both `characterVoiceRealizer.ts` and standalone `actRealizer.ts` now share a table-driven offline conceptual explainer (`resolveOfflineTechnicalConcept`) covering: Python generators vs `async/await`, Python generators, Rust macros, Rust ownership & borrow checker, closures, `async/await` & Promises, TypeScript structural typing, Git `merge` vs `rebase`, SQL/database indexes, HTTP/REST verbs & status codes, recursion vs iteration, and debugging workflows—without fabricating live repo inspection or web access.
