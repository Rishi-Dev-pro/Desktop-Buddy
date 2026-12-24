# Desktop Buddy Personality Engine (Phase 11)

Standalone, offline-first **TypeScript / Node.js** personality, intent, context, mood, safety, and trait-mixing engine designed for Desktop Buddy and decoupled from PySide6/Qt.

> **Important Honesty Note:** This Phase 11 engine is a deterministic + context/trait-weighted conversational system, **not** an LLM. It runs 100% offline with zero network calls and zero paid APIs. Unknown/unsupported inputs return an honest, grounded fallback rather than inventing fake facts or memories.

---

## 1. Architecture

```text
personality_engine/
├── personalities/              # 8 independent JSON personality profiles
│   ├── cutie_gadhi.json        # Preserved pink crocheted octopus companion
│   ├── affectionate.json
│   ├── best_friend.json
│   ├── playful_teaser.json
│   ├── tsundere.json
│   ├── chaotic_gremlin.json
│   ├── calm_companion.json
│   └── sleepy_companion.json
├── src/
│   ├── core/
│   │   ├── types.ts            # Profiles, traits, intents, mood, safety, provider schemas
│   │   └── engine.ts           # PersonalityEngine coordinator
│   ├── context/
│   │   └── contextManager.ts   # Bounded turn history, topic detection/pivots, PII scrubbing
│   ├── intent/
│   │   └── intentAnalyzer.ts   # Multi-label weighted intent scoring (12 intents + unknown)
│   ├── personality/
│   │   ├── profileValidator.ts     # Schema v1/v2 validation + sensible defaults
│   │   ├── personalityRegistry.ts  # Profile loader + custom profile registration
│   │   └── personalityMixer.ts     # Normalized 11-trait blending + composition report
│   ├── relationship/
│   │   └── relationshipManager.ts  # Gradual familiarity/trust/comfort state + atomic persistence
│   ├── mood/
│   │   └── moodEngine.ts       # Temporary moods (incl. concerned) + baseline decay
│   ├── response/
│   │   └── responseComposer.ts # 5-pillar situational composition & anti-repeat filtering
│   ├── safety/
│   │   └── safetyGuard.ts      # PG/non-explicit, stop-respect, anti-dependency, non-human honesty
│   ├── providers/
│   │   └── providerInterface.ts # Abstract online provider boundary (disabled by default)
│   └── bridge/
│       └── stdioServer.ts      # Persistent FIFO NDJSON stdin/stdout sidecar
├── evaluation/
│   ├── scenarios.json          # Phase 11.1 15-category deterministic eval
│   ├── run_eval.mjs
│   ├── phase12_scenarios.json  # Phase 12 cross-personality comparative eval
│   └── run_phase12_eval.mjs
├── tests/
│   ├── engine.test.ts          # Phase 11 core & stdio E2E tests
│   └── phase12.test.ts         # Phase 12 schema, mood decay, relationship & safety suite
├── package.json
└── tsconfig.json
```

### Pipeline Per Message (Phase 12)
`Input` -> `SafetyGuard.assessInput` -> `IntentAnalyzer.analyze` (primary + secondary confidences) -> `ConversationContextManager.recordUserTurn` -> `RelationshipManager.updateFromInteraction` -> `MoodEngine.updateFromTurn` (with time-based decay) -> `(Disabled OnlineProvider check)` -> `ResponseComposer.compose` (traits + mood + relationship tier + context + distress overrides + anti-repeat) -> `SafetyGuard.validateOutgoingText` -> `EngineReply`.

---

## 2. Personality Profiles & Trait Mixer

All **8 built-in profiles** share the same engine logic and differ strictly through data in `personalities/*.json`:
- `cutie_gadhi`, `affectionate`, `best_friend`, `playful_teaser`, `tsundere`, `chaotic_gremlin`, `calm_companion`, `sleepy_companion`.

Normalized trait weights (`0.0` to `1.0`):
`affection`, `warmth`, `playfulness`, `teasing`, `shyness`, `sarcasm`, `energy`.

`PersonalityMixer.mix(...)` blends two profiles and/or explicit trait overrides, clamps values to `[0, 1]`, adjusts pacing (`responseLength` & `questionProbability`), and reports non-fatal `TraitConflictWarning` items (for example `high_affection_and_sarcasm` or `high_shyness_and_energy`) without crashing.

### Profile Schema Summary (`personalities/<id>.json`)
```json
{
  "schemaVersion": 1,
  "id": "my_custom_profile",
  "name": "My Profile",
  "displayName": "Pip",
  "identity": "Concise character identity description.",
  "tone": "Tone summary.",
  "traits": {
    "affection": 0.75,
    "warmth": 0.8,
    "playfulness": 0.6,
    "teasing": 0.3,
    "shyness": 0.25,
    "sarcasm": 0.15,
    "energy": 0.65
  },
  "responseLength": "medium",
  "vocabularyPreferences": {
    "openers": ["Hey!"],
    "affectionateTerms": ["{user_name}"],
    "fillers": ["hehe"],
    "actionEmotes": ["*smiles*"],
    "avoidPhrases": ["as an ai", "how may i assist you today"]
  },
  "dialoguePatterns": {
    "questionProbability": 0.3,
    "maxSentences": 3,
    "softeners": ["gently"],
    "teaseTags": ["Wait—you earned a snack!"],
    "warmClosings": ["Right here beside you."]
  },
  "boundaries": {
    "nonExplicitRomantic": true,
    "respectStopRequests": true,
    "avoidEmotionalDependency": true,
    "neverInventMemories": true,
    "calmOnHostility": true
  },
  "moodTendency": {
    "baselineMood": "happy",
    "fallbackMood": "calm",
    "affectionMood": "happy",
    "playMood": "playful",
    "shyOnCompliment": false
  },
  "responses": {
    "greeting": ["Hi {user_name}!"],
    "unknown_fallback": ["Didn't quite follow that, {user_name}—tell me more?"]
  }
}
```

### Adding a New Personality
1. Add `<id>.json` following the schema above inside `personality_engine/personalities/` (or call `register_custom_profile` over the stdio bridge).
2. Restart or reload `PersonalityRegistry`; no engine code edits are needed.

---

## 3. Stdio JSON Bridge Protocol

Python (`src/desktop_buddy/personality/node_bridge.py`) keeps one persistent child process running `node dist/src/bridge/stdioServer.js` and sends single-line NDJSON objects with unique request IDs (`stdin` -> `stdout`). Requests execute in strict FIFO order.

### Sample Input (`stdin`)
```json
{"id":"req-42","method":"process_message","params":{"userMessage":"Hey cutie gadhi, I passed my guitar exam!!","userName":"Rishi","profileId":"cutie_gadhi"}}
```

### Sample Output (`stdout`)
```json
{"id":"req-42","ok":true,"result":{"text":"Heyyy! You're here! I was waiting for you!","profileId":"cutie_gadhi","displayName":"cutie gadhi","primaryIntent":"casual_conversation","secondaryIntents":[{"intent":"greeting","confidence":0.85,"signals":["word:hey"]}],"confidence":0.7,"mood":"happy","moodIntensity":0.644,"preferredAnimation":"excited","visualFeedback":"celebrate","topic":"coding_work","topicChanged":false,"safetyAction":"allow","safetyFlags":[],"onlineProviderUsed":false,"offlineFallbackUsed":false,"traitWarnings":[],"latencyMs":0.41}}
```

Supported methods: `ping`, `list_profiles`, `set_profile`, `mix_traits`, `register_custom_profile`, `configure_online`, `process_message`, `get_state`, `clear_context`, `shutdown`.

---

## 4. Build, Test & Packaging Notes

```bash
cd personality_engine
npm install          # installs typescript + @types/node devDependencies only (0 runtime deps)
npm run typecheck    # tsc --noEmit
npm run build        # compiles TypeScript -> dist/
npm test             # builds + executes Node test suite
```

### Packaging Impact
Desktop Buddy's existing PyInstaller specification (`packaging/desktop_buddy.spec`) was **not** modified to bundle a Node.js runtime (`~80-100 MB` footprint impact). When running from source/development where `node` and `dist/` exist, `NodePersonalityBridge` uses the persistent Node sidecar automatically. In frozen/non-Node environments, `NodePersonalityBridge.is_available` returns `False` and Desktop Buddy seamlessly runs `OfflineConversationEngine` without errors.

---

## 5. Known Limitations & Optional Online Mode
- **Offline Pattern/Rule Engine (Non-LLM):** By default, the engine uses weighted cue matching, trait interpolation, and modular template composition rather than open-ended neural generation. Novel phrasing outside trained cues cleanly hits `unknown_fallback` (`confidence < 0.45`).
- **Optional Groq Online Mode (Globally Locked):** `src/providers/groqProvider.ts` and `src/providers/promptBuilder.ts` remain preserved in source behind `ONLINE_INTELLIGENCE_LOCKED = true` in `src/providers/providerInterface.ts`. Ordinary runtime and bridge calls stay 100% locally offline. See [`../docs/GROQ_ONLINE_MODE.md`](../docs/GROQ_ONLINE_MODE.md).
- **Evaluation Suites:** Deterministic evaluations live under `evaluation/` (`run_eval.mjs`, `run_phase12_eval.mjs`, and mocked Groq evaluation `run_phase13_eval.mjs`).
- **Standalone Bundling Deferred:** Bundling Node.js into the Windows installer awaits explicit packaging approval.
