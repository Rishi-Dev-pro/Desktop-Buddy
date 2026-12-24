# Phase 15 — Personalization & Memory Retrieval Architecture

**Project:** Desktop Buddy (`D:\projects 2.0\main\D-buddy`)  
**Scope:** Zero-dependency TypeScript personalization, selective memory retrieval, privacy isolation, and Schema v2 persistence synchronization (`communicationStyleTracker.ts`, `factExtractor.ts`, `referenceResolver.ts`, `companionMemoryManager.ts`, `src/desktop_buddy/interaction/companion_memory.py`).

---

## 1. Architecture Overview

Phase 15 builds additively on top of the P0–P9 multi-layer memory and per-character isolation pipeline (`PersonalityEngine`, `ConversationContextManager`, `CompanionMemoryManager`, `CommunicationStyleTracker`):

1. **Demonstrated & Explicit Preference Tracking (`communicationStyleTracker.ts`):**
   - `ExplicitStyleInstructions` extends cleanly with optional `avoidHumourStyles?: string[]` and `encouragementPreference?: "quiet" | "steady" | "warm_enthusiastic" | null`.
   - `DurableCommunicationStyle` adds optional `preferredTopicTags?: string[]`.
   - `EffectiveCommunicationStyle` exposes `avoidHumourStyles`, `encouragementPreference`, `preferredTopicTags`, and `suppressHumourByStyle`.
   - Rejection statements such as `"I don't like that kind of joke."`, `"stop teasing"`, or `"drop sarcasm"` record concrete humour avoidance tags (`sarcastic_teasing`, `teasing`, `puns`, or `general_jokes`), lower `humourAppetite` (`<= 0.25`), activate `suppressHumourByStyle`, and persist cleanly inside the active character's `companion_memory.json` bucket.
   - Quiet encouragement instructions (`"Give me quiet encouragement, don't overhype."`) set `encouragementPreference = "quiet"`, suppressing hype double-exclamations across realization without mutating permanent personality traits.
2. **Rich Contextual Fact & Reference Extraction (`factExtractor.ts`, `referenceResolver.ts`):**
   - Extracts active debugging/task work (`"I have been debugging the auth flow bug."` -> `issue` / `project` entity `"auth flow bug"`).
   - Extracts comparative named pairs (`"Between Shinobu and Mitsuri..."` / named actors `"Shinobu made a calm tea joke."`) for deterministic ordinal and contrast resolution (`"What about the second one?"` -> `"Mitsuri"`).
   - Resolves pronominal completion (`"I finally completed it."`) strictly to the most recent active work/task entity when present; if zero work entities exist, celebrates achievement warmly without inventing a task name.
   - Handles explicit topic abandonment (`"Actually, forget that. Let's talk about something else."`) and resumption (`"Continue from where we stopped."`) cleanly without misclassifying as missing-info errors.
   - Preserves strict anti-hallucination boundaries: ambiguous ungrounded cues (e.g., `"She did it again."` with no prior person) never invent or guess entities.
3. **Selective Memory Retrieval (`responsePlanner.ts`):**
   - Distinguishes confirmed facts, tentative notes (`uncertainFactsFlagged`), corrections, preferences (`pref:avoid_humour`), and missing context.
   - On relaxed check-in turns (`interactionCount >= 3` and `interactionCount % 3 === 1`), `DialoguePlanner` selects at most one relevant, non-redundant confirmed fact (`event`, `activity`, `project`, or `goal`) into `plan.memoryCallbackFact` only when not recently echoed, skipping style/internal keys (`pref:avoid_humour`, `slot:reply_length`) and skipping turns with distress or boundaries.
4. **Cross-Boundary Schema Validation (`companion_memory.py` + `companionMemoryManager.ts`):**
   - Both TypeScript `CompanionMemoryManager` and Python `CompanionMemoryStore` (`_ALLOWED_STYLE_KEYS`, `_ALLOWED_EXPLICIT_INSTR_KEYS`) validate `preferredTopicTags` and `avoidHumourStyles` strictly against max item counts, string length caps (`<= 32` chars), and raw PII checks (emails, phone numbers, secret tokens), ensuring backups and restarts remain secure and strictly isolated per `character_id`.
