# Phase 15.1 — Memory, Reference Resolution & Personalization

## 1. Reference & Anaphora Safety Upgrades (`context/referenceResolver.ts`)

1. **Idiomatic `"it"` Exemption (`IDIOMATIC_IT_RE`)**:
   - Idiomatic expressions (`"losing it"`, `"nailed it"`, `"crushed it"`, `"leave it"`, `"drop it"`, `"keep it short"`, `"keep it brief"`, `"worth it"`, `"got it"`) no longer trigger false `"Missing detail: it."` lookups.
   - Example: `"haha my app just crashed for the 10th time lol i'm losing it"` routes cleanly to `frustrated_joking` -> `validate_distress` without asking what `"it"` refers to.
2. **Ordered Option Pairs & Informal Correction Switching (`context/factExtractor.ts`, `context/referenceResolver.ts`)**:
   - Extracts option pairs from structures like `"Between Shinobu and Mitsuri, I am trying out Shinobu's theme"` (`offeredOptions: ["Shinobu", "Mitsuri"]`, `selectedOption: "Shinobu"`) and `"two helper functions: parseInput and validateInput"` (`offeredOptions: ["parseInput", "validateInput"]`).
   - Resolves `"nah wait i meant the other one"`, `"oops meant the other one"`, and `"no wait, pick the other one"` accurately to `Mitsuri` (`confirm_correction`), while keeping exploratory `"What about the second one?"` as a question/elaboration rather than a false correction.
3. **Past-Session & Missing-Attribute Guards**:
   - Past-day prompts (`"you know what happened yesterday?"`, `"What did we talk about last week?"`, `"Recall yesterday's conversation?"`) return `status: "missing"` (`admit_missing_info`), never fabricating prior-day continuity or matching unrelated active session facts.
   - Domain-specific personal questions (`live`, `birthday`, `car`, `lunch`, `lucky number`, `favorite <domain>`) check exact domain keys instead of falling back to general project recall.
4. **Modifier-Safe Ambiguity Detection**:
   - Demonstrative patterns such as `/\b(?:that|the|my|this)\s+(?:[a-z]+\s+)?project\b/i` ensure `"How's the weather project?"` still detects both `Weather App` and `Weather CLI` as ambiguous (`clarify_ambiguity`) and avoids false live-weather blocking via `\bweather\s+(?:project|app|cli|tool|service|widget|module|bug)\b` exemption.

## 2. Communication Style & Durable Schema v2 Sync

1. **Expanded Communication Style Signals (`context/communicationStyleTracker.ts`, `context/companionMemoryManager.ts`)**:
   - Added `prefersExamples`, `prefersFewerQuestions`, `dislikeExcessiveEmojis`, and `dislikeGenericMotivation` alongside existing tone/length/humour preferences.
   - Temporary turn overrides (`"keep it short"`, `"keep it concise"`, `"just give me the code"`, `"Be serious right now"`) affect the active turn or decay rapidly without overwriting persistent baseline style.
   - Explicit durable instructions (`"Always give me examples when explaining"`, `"Ask fewer questions please"`, `"I don't like teasing jokes"`) persist in `companion_memory.json` per character.
2. **Python Schema v2 Symmetrical Validation (`src/desktop_buddy/interaction/companion_memory.py`)**:
   - Extended `_ALLOWED_STYLE_KEYS` and `_ALLOWED_EXPLICIT_INSTR_KEYS` so Python backup/load/validation preserves all Phase 15.1 fields cleanly with strict boolean/bounds enforcement.

## 3. Bounded Memory Invariants

- Structured facts cap at `<= 16` active entries, tracked entities at `<= 16`, recent turns window at `<= 12`, and `ActiveConversationThread.offeredOptions` at `<= 6`.
- Verified across **1,000 continuous turns per character** across all 13 expansion characters: facts count stayed `1`, entities stayed `5`, and turn window stayed `12`.
