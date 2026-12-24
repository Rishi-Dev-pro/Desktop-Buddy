# Phase 02 — Per-Character State Isolation & Safe Migration Strategy

**Phase:** 02 — Per-Character State Isolation & Schema V2 Foundation  
**Repository:** `D:\projects 2.0\main\D-buddy`  

---

## 1. Storage Partitioning Rules

Every character-specific runtime and persistent record uses validated immutable `character_id` (`^[a-z0-9][a-z0-9_-]{0,47}$`), **never** mutable `display_name` and **never** `personality_profile` IDs:

| State Dimension | Storage / Owner | Partition Key | Isolation Guarantee |
|---|---|---|---|
| **Relationship State** | `relationship_state.json` (`RelationshipManager`) | `characters[character_id]` | Two characters sharing a base profile (e.g., `giyu` + `shinobu` on `calm_companion`, `snowman` + `tanjiro` on `best_friend`) evolve trust/familiarity/sessions independently. |
| **Dynamic Mood** | TypeScript `MoodEngine` & Python `InteractionController` session cache | `char:${character_id}` | Switching away preserves the outgoing character's mood & restores incoming mood + decay cleanly. |
| **Conversation Context** | TypeScript `PersonalityEngine.contextsByCharacter` + Python `CharacterRuntimeState` | `character_id` | Recent turn windows (`<= 12`), open questions, entity tracking, reference resolution, and repetition trackers never cross character boundaries. |
| **Durable Companion Memory** | `companion_memory.json` (`CompanionMemoryManager` / `CompanionMemoryStore`) | `characters[character_id]` | Facts, preferences, correction lineage, and pause state are strictly scoped per character (zero shared memories). |
| **Communication Preferences** | `companion_memory.json` -> `characters[character_id].communicationStyle` + `CommunicationStyleTracker` | `character_id` | Length/formality/humour/technical depth adaptation & explicit user style instructions (`be brief`, `be serious`) belong exclusively to that character. |
| **Conversation History** | `conversation_history.json` (`ConversationHistoryStore`) | `record.character_id` | Bounded per character; `ChatWindow` loads and clears history for the active character cleanly without exposing another character's transcript. |

---

## 2. Non-Destructive Migration Strategy (v1 -> v2)

Upgrading existing Desktop Buddy data directories or restoring pre-Phase 02 backups preserves prior state without ever guessing or misattributing ambiguous global history:

### A. `relationship_state.json` (`schemaVersion: 1 -> 2`)
- **Legacy v1 format:** `{ "schemaVersion": 1, "profiles": { "<profile_id>": { ... } }, "updatedAt": "..." }`.
- **Safe Migration:**
  1. Legacy `profiles` entries are loaded into read-only `legacyProfiles` archival storage when migrating to `schemaVersion: 2`.
  2. **Zero arbitrary assignment:** A legacy `"best_friend"` or `"calm_companion"` or `"cutie_gadhi"` profile bucket is **never** automatically copied onto any character (`snowman`, `tanjiro`, `giyu`, `default_buddy`, etc.), because multiple visual characters can pair with the same personality profile.
  3. All character-aware interactions write exclusively under `characters[character_id]`.
  4. Backup/restore validators (`backup.py`) accept both `schemaVersion: 1` and `schemaVersion: 2`.

### B. `companion_memory.json` (`schemaVersion: 1 -> 2`)
- **Legacy v1 format:** `{ "schemaVersion": 1, "facts": [...], "preferences": [...], "correctionHistory": [...], "communicationStyle": {...} }`.
- **Safe Migration:**
  1. Legacy v1 global facts/preferences/corrections/style are preserved verbatim inside `legacyGlobalMemory` archival storage when upgrading to `schemaVersion: 2`.
  2. **Zero shared leak:** Legacy global facts are **never** injected into `default_buddy`, `byte`, `cutie_gadhi`, or any of the 13 new characters. Each character starts with clean `characters[character_id]` memory.
  3. Both Python (`CompanionMemoryStore`, `backup.py`) and TypeScript (`CompanionMemoryManager`) validate `schemaVersion: 1` and `schemaVersion: 2` cleanly.

### C. `conversation_history.json` (`InteractionRecord.character_id`)
- **Legacy records:** Omit `character_id` (treated internally as unattributed `character_id = ""`).
- **Safe Migration:**
  1. Legacy unattributed records remain readable in global integrity/backup checks (`ConversationHistoryStore.load()` with `character_id=None`), preserving existing partial-corruption detection in `backup.py`.
  2. Character-scoped queries (`ConversationHistoryStore.load(character_id=...)`) return **only** records explicitly tagged with that exact `character_id`. Legacy unattributed messages never appear inside Mochi's, Byte's, Snowman's, or Tanjiro's chat windows.
  3. Pruning keeps up to `max_records` **per character** (capped safely by total record bound) so conversing with multiple characters never evicts another character's chat log.

### D. `settings.json`
- Additive privacy-safe defaults: `active_seasonal_theme: "none"` and `seasonal_appearance_enabled: false` (Christmas seasonal features strictly OFF by default, opt-in).
- Existing `character_id`, `personality_profile`, and all v1/v2 settings migrate cleanly without resetting user preferences.
