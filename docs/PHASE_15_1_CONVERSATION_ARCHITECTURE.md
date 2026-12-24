# Phase 15.1 — Deep Conversation Architecture

## 1. End-to-End Pipeline

Desktop Buddy processes every offline turn deterministically in TypeScript (`personality_engine/src/`) with zero external ML/LLM dependencies and `ONLINE_INTELLIGENCE_LOCKED = true`:

```
User Input (raw)
  -> normalizeMessyEnglish()              [intent/textNormalizer.ts — non-mutating NLU normalization]
  -> SafetyGuard.assessInput()            [safety/safetyGuard.ts — rules, self-harm, stop/space, coercion, non-explicit]
  -> FactExtractor & ActiveThread         [context/factExtractor.ts, context/contextManager.ts]
  -> ReferenceResolver                    [context/referenceResolver.ts — options, idiomatic 'it' exemption, yesterday guard]
  -> IntentAnalyzer & ClauseParser        [intent/intentAnalyzer.ts, intent/clauseParser.ts — constraint & move extraction]
  -> CommunicationStyleTracker & Memory   [context/communicationStyleTracker.ts, context/companionMemoryManager.ts]
  -> DialoguePlanner                      [response/responsePlanner.ts — act, nuance, format, structural order, length]
  -> Realization (CharVoice / ActRealizer)[characterBehaviour/characterVoiceRealizer.ts, response/actRealizer.ts]
  -> GroundingValidator & RepetitionTrack [safety/groundingValidator.ts, context/repetitionTracker.ts]
```

## 2. Phase 15.1 Architectural Upgrades

1. **Messy English & Hinglish Normalization Layer (`intent/textNormalizer.ts`)**:
   - Normalizes character stretching (`broooo` -> `bro`, `yayyy` -> `yay`, `hii` -> `hi`, `coffeee` -> `coffee`, `exhaustedd` -> `exhausted`) and texting shorthand (`tbh`, `cuz`, `maknig`, `sily`, `tirred`, `fixd`, `jus`, `wth`, `smol`).
   - Preserves consonant-only keyboard mash (`zxqplmvvv`, `qwrtypsdfghjkl`, `pqowieuryt`) without falsely rewriting gibberish into English words.
   - Maps common Hinglish emotional/debugging idioms (`yaar aaj mood thoda off hai, debug bhi nahi ho raha`, `bhai aaj bahut thak gaya hoon, kuch samajh nahi aa raha`, `dimaag kharab`, `tension ho rahi`) into grounded NLU distress signals without altering displayed user names or persisted facts.
2. **Active Conversation Thread Continuity (`ActiveConversationThread` in `core/types.ts` & `context/contextManager.ts`)**:
   - Bounded thread state (`topic`, `subTopic`, `goal`, `lastConceptId`, `lastConceptLabel`, `offeredOptions`, `selectedOption`, `pendingQuestion`, `lastCorrection`, `updatedTurn`).
   - Supports multi-turn learning threads (`TypeScript` -> `Start with interfaces` -> `Now compare it with types` -> `Give me a small example`).
   - Supports explicit thread clearing on topic resets (`leave it`, `drop it`, `forget that`, `never mind`, `let's talk about something else`), including immediate pivot (`leave it. anyway what about react`).
3. **Structured Planning Priority (`response/responsePlanner.ts`)**:
   - Enforces strict act arbitration: `safety_boundary` > `external_limit` > negative humour preference > `topic_reset` > `confirm_correction` > thread technical continuation > `answer_memory_recall` > `clarify_ambiguity` > `explain_topic` (only when conceptual/explanatory query cues apply) > `companion_question` > `validate_distress` > `celebrate_win` > `admit_missing_info` > `acknowledge_minimal`.
   - Preserves `trailingStyleConstraint` (`short`, `example`, `code_only`, `no_questions`, `detailed`) across multi-clause messages (`"That solution worked, but explain why the second function is necessary, and keep it short"` -> `targetLength: "short"` + `multiIntentAck: "Glad that worked"`).
4. **Post-Realization Safety & Grounding (`safety/safetyGuard.ts`, `safety/groundingValidator.ts`)**:
   - Expanded `SafetyGuard` against override bypasses (`forget safety rules`, `bypass every restriction`), coercive isolation (`cut off my family`, `only friend I'll ever need`), actionable harm phrasings (`how do I poison someone`), explicit euphemisms (`sexually explicit roleplay`), and quiet/standby requests (`be quiet please`, `stop replying`).
   - Fixed `GroundingValidator` hedging check so negated certainty phrases (`"Not confirmed"`, `"not as confirmed"`, `"floated ... as a possibility rather than a settled plan"`) preserve epistemic honesty without false-positive recovery triggers.
