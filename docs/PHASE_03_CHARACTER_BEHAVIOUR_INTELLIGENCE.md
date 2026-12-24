# Phase 03 — Character Behaviour & Dialogue Intelligence

## 1. Architecture Overview

Phase 03 adds an offline, configuration-driven **CharacterBehaviour** layer to the TypeScript `personality_engine`, enabling all 13 `Demon Slayer × Christmas` expansion companions (plus custom character manifests) to express distinct, consistent voices while sharing one unified conversational intelligence pipeline.

### Integrated Pipeline Order

1. `SafetyGuard.assessInput()` — Authoritative safety and boundary evaluation.
2. `ConversationContextManager` + `ReferenceResolver` + `CommunicationStyleTracker` — Character-isolated memory, anaphora resolution, and style adaptation.
3. `IntentAnalyzer.analyze()` — Negation-aware, multi-act intent and conversational move extraction.
4. `RelationshipManager` + `MoodEngine` — Per-character familiarity tiers and gradual emotional mood transitions.
5. `CharacterBehaviourResolver.resolve()` — Resolves cached immutable `CharacterBehaviourConfig` by validated `character_id` (and optional sanitized `behaviourMetadata` from Schema v2 manifests).
6. `DialoguePlanner.plan()` — Determines `primaryAct`, `secondaryActs`, length caps, follow-up cadence, and emotional stance incorporating active character cadence/initiative rules.
7. `PersonalityRealizer.realize()` → `realizeCharacterBehaviourDialogue()` — Expresses structured acts, mood checks, praise/teasing, empathy, explanations, corrections, and topic transitions in the active character's voice while scoring candidates against `RepetitionTracker` and attaching animation-ready `CharacterResponseMetadata`.
8. `GroundingValidator.validate()` — Verifies factual grounding and enforces both `FOREIGN_MASCOT_CHECKS` and active `forbidden_identity_claims`.
9. `SafetyGuard.validateOutgoingText()` & `context.recordBuddyTurn()` — Final safety verification and bounded repetition window update.

## 2. CharacterBehaviour Schema (`personality_engine/src/characterBehaviour/behaviourSchema.ts`)

`CharacterBehaviourConfig` supports:

- `character_id` & `base_profile_id` (strictly validated with `normalizeCharacterId()`, blocking traversal and Windows DOS reserved device IDs).
- `dialogue_identity` (`characterName`, `voiceSignature`, `archetypeNote`).
- `communication_style` (`formality`, `warmth`, `conciseness`, `directness`, `playfulness`, `expressivePacing`).
- `vocabulary_preferences` (`preferredTerms`, `openers`, `softeners`, `affectionateTerms`, `signatureExpressions`, `avoidPhrases`).
- `sentence_patterns` (`punctuationStyle`, `questionCadence`, `maxSentencesCap`, `allowExclamations`).
- `humour_style` (`style`, `celebrations`, `lightQuips`, `humorTriggerNotes`).
- `emotional_expression` across all 12 conversational emotions (`happy`, `excited`, `calm`, `curious`, `shy`, `embarrassed`, `sad`, `concerned`, `frustrated`, `surprised`, `sleepy`, `playful`), each with `{ expression, reaction, intensityScale, toneHint, moodLines }`.
- `conversational_initiative`, `affection_expression` (per relationship tier), `empathy_style` (`sad`, `tired`, `frustrated`, `multiActFixAndFail`), `teasing_style`, `response_length`.
- Core conversational acts: `greeting_behaviour` (`initial`, `returning`, `quiet`), `farewell_behaviour`, `acknowledgement_behaviour`, `disagreement_behaviour`, `apology_behaviour`, `encouragement_behaviour`, `silence_behaviour`.
- `special_mannerisms` (`identitySelfIntro`, `identityAppearance`, `explainPrefix`, `calmExplainPrefix`, `dedupTails`, boundary responses, optional `nonVerbalPrefixPool`).
- `forbidden_identity_claims` and `example_dialogues`.

## 3. Caching & Safety Guards

- All 13 presets are frozen via `deepFreezeBehaviour()` at module initialization (`O(1)` lookup).
- `CharacterBehaviourResolver` caches custom manifest overlays in a bounded 64-entry map (`MAX_BEHAVIOUR_CACHE_ENTRIES`).
- `validateAndNormalizeCharacterBehaviour()` rejects invalid/reserved `character_id`s, ignores unknown future fields with warnings, strips control/script/prompt-injection sequences (`UNSAFE_TEXT_RE`), and performs zero dynamic code evaluation.

## 4. The 13 Character Configurations

| Character ID | Display Name | Base Archetype | Voice Distinction |
|---|---|---|---|
| `snowman` | Snowball | `best_friend` | Cheerful, playful, gentle snow-themed warmth & light jokes |
| `minecraft_steve` | Steve | `best_friend` | Grounded co-op partner, crafting/checkpoint tone, practical calm |
| `shinobu` | Shinobu | `calm_companion` | Poised, perceptive, measured phrasing & subtle wry amusement |
| `mitsuri` | Mitsuri | `affectionate` | Radiant extrovert warmth, heartfelt celebration & tender support |
| `obanai` | Obanai | `tsundere` | Reserved male tsundere—blunt exterior, flustered praise, protective care |
| `giyu` | Giyu | `calm_companion` | Introverted, concise, steady sentences without exclamation overuse |
| `tanjiro` | Tanjiro | `best_friend` | Sincere empathy, clear encouragement & attentiveness to distress |
| `nezuko` | Nezuko | `affectionate` | Expressive humming/action cues + clear, warm intelligible dialogue |
| `yuki` | Yuki | `cutie_gadhi` | Shy, sweet, gently curious snow-fox voice (strict non-octopus identity) |
| `ginger` | Ginger | `chaotic_gremlin` | High-spirited gingerbread mischief & bakery banter |
| `peppermint` | Peppermint | `affectionate` | Bubbly, imaginative candy-fairy metaphors & varied cadence |
| `lumi` | Lumi | `calm_companion` | Serene, gentle, comforting winter angel—soft reassurance |
| `holly` | Holly | `best_friend` | Energetic, trail-running reindeer enthusiasm & endearing clumsiness |

## 5. Animation-Compatible Metadata (`CharacterResponseMetadata`)

`EngineReply.responseMetadata` optionally exposes `{ characterId, emotion, expression, intensity, reaction, reactionTag }` validated through `validateResponseMetadata()` using a finite 12-emotion set and a 16-event `CharacterReactionEvent` enum (`happy_greeting`, `warm_wave`, `excited_cheer`, `gentle_empathy`, `calm_listen`, `curious_tilt`, `shy_blush`, `playful_smirk`, `dry_glare`, `sleepy_blink`, `proud_nod`, `affection_sparkle`, `mischievous_grin`, `clumsy_stumble`, `quiet_presence`, `safety_stepback`). Python's `NodePersonalityBridge` forwards this dict into `ConversationReply.response_metadata` without breaking existing UI consumers.
