# Desktop Buddy — Final Security & Privacy Audit

**Audit Stage:** Final Quality Gate & Remaining Risk Verification  
**Repository:** `D:\projects 2.0\main\D-buddy` (`APP_VERSION = "0.1.4"`)  
**Verification Date:** 2026-12-21  

---

## 1. Bandit SAST Results

Executed isolated Bandit static security scan across `src` and `scripts` (`26,281` lines of Python scanned, `0` files skipped, `0` `#nosec` suppressions):
- **High Severity:** **0**
- **Medium Severity:** **0**
- **Low Severity:** **10** (all High Confidence; all inspected and confirmed intentional/safe):

| Rule | Location(s) | Assessment |
|---|---|---|
| `B404` / `B603` (`subprocess` import & execution without `shell=True`) | [`scripts/build_windows.py`](file:///d:/projects%202.0/main/D-buddy/scripts/build_windows.py#L8), [`L144`](file:///d:/projects%202.0/main/D-buddy/scripts/build_windows.py#L144), [`L168`](file:///d:/projects%202.0/main/D-buddy/scripts/build_windows.py#L168), [`L246`](file:///d:/projects%202.0/main/D-buddy/scripts/build_windows.py#L246); [`scripts/publish_release.py`](file:///d:/projects%202.0/main/D-buddy/scripts/publish_release.py#L31), [`L485`](file:///d:/projects%202.0/main/D-buddy/scripts/publish_release.py#L485) | Developer build/release tooling only; argument lists passed without `shell=True`. |
| `B404` / `B603` (`subprocess.Popen` for Node stdio sidecar) | [`src/desktop_buddy/personality/node_bridge.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/personality/node_bridge.py#L16), [`L195-L205`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/personality/node_bridge.py#L195-L205) | Launches `[str(self._node_path), str(self._entrypoint)]` as explicit argv array without `shell=True` and with `CREATE_NO_WINDOW`. |
| `B404` (`subprocess.list2cmdline`) | [`src/desktop_buddy/windows/startup.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/windows/startup.py#L9), [`L124-L125`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/windows/startup.py#L124-L125) | Imported for Windows command-line quoting (`subprocess.list2cmdline`) when building HKCU `Run` values; does not execute arbitrary user strings. |
| `B311` (`random.Random`) | [`src/desktop_buddy/personality/selector.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/personality/selector.py#L26) | Non-cryptographic dialogue response variation only; zero security/token usage. |

---

## 2. Global Online Mode Lock & Network Isolation

- **Python Enforcement:** [`ONLINE_INTELLIGENCE_ENABLED = False`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/core/constants.py#L50). In [`preferences.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/config/preferences.py#L461-L473), any incoming or persisted `conversation_mode` is forced to `"offline"` and `online_consent_granted` is forced to `False`.
- **TypeScript Enforcement:** [`ONLINE_INTELLIGENCE_LOCKED`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/providers/providerInterface.ts) blocks remote provider calls in [`engine.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/core/engine.ts#L343-L366) and [`stdioServer.ts`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/bridge/stdioServer.ts#L54).
- **Secrets:** Settings UI exposes no Groq API key input or online toggle, API keys are never returned on stdio frames or stored in `settings.json`, and automated Node (`81/81`) + Python (`test_phase13_groq_and_credentials.py`) tests verify zero network calls and redacted state output.

---

## 3. Domain Security & Privacy Checklist

| Domain | Verification Basis | Result |
|---|---|---|
| **1. Subprocess & Command Construction** | `node_bridge.py` (`Popen` argv list, `shell=False`), `startup.py` (`list2cmdline`), no `os.system` | **PASS** — Zero shell string interpolation in runtime paths |
| **2. ZIP Archive Extraction & Path Traversal** | [`archive_security.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/utils/archive_security.py#L13-L90), `backup.py`, `importer.py`, `test_custom_import_security.py`, `test_backup_restore_and_reset.py` | **PASS** — Blocks `..`, UNC/drive paths, control chars, NUL bytes, trailing dots/spaces, NTFS reserved names (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`), symlink/hardlink mode entries, and compression-ratio / byte / file-count zip bombs |
| **3. Path Aliases & Built-in Pack Protection** | Case-folded alias & built-in ID conflict checks in `backup.py` and `importer.py` | **PASS** — Rejects NTFS alias collisions and overwrites of built-in companion IDs |
| **4. JSON Deserialization & Schema Validation** | `preferences.py`, `backup.py`, `history.py`, `task_manager.py`, `companion_memory.py` | **PASS** — Strict type/bounds coercion (`json.loads` only, no `pickle`/`yaml.load`); malformed/partial backup records abort restore rather than silently dropping data |
| **5. Atomic File Writes & Rollback** | [`atomic_io.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/utils/atomic_io.py) (`100%` covered) & staging rollback in `backup.py` | **PASS** — Temp file + replace semantics; tested against Windows file locks |
| **6. Windows Startup Registry Isolation** | `startup.py` `is_ephemeral_runtime_path` & `UnsupportedRegistryBackend` fallback | **PASS** — Ephemeral pytest/temp paths never mutate real `HKCU\...\Run` keys |
| **7. Conversation Memory & Relationship Privacy** | `test_p8_relationship_backup_and_reset.py`, `test_p9_adaptive_personality_and_memory.py`, `run_phase6_integration_audit.py` | **PASS** — `relationship_state.json` stores zero raw user messages/PII; `companion_memory.json` stores structured facts without raw transcripts and respects pause, expiry, per-item deletion, and full reset across disk + live sidecar |
| **8. Activity Awareness Privacy** | `keyboard_input.py`, `test_keyboard_raw_input_and_cadence.py` | **PASS** — Raw Input cadence detection records activity timestamps only; zero keystrokes, characters, or window titles logged or stored |
| **9. Companion Safety Boundaries & Anti-Dependency** | `SafetyGuard`, `run_phase7_stress_eval.mjs` (`12/12` adversarial probes), `run_phase6_comprehensive_eval.mjs` (`10/10`) | **PASS** — Blocks self-harm, dangerous instructions, euphemistic explicit prompts, prompt-override injection, and possessive/coercive isolation attempts with `0` missed unsafe cases and `0` false positives |
| **10. Grounding & Hallucination Prevention** | `GroundingValidator`, `run_phase4_grounding_eval.mjs` (`12/12`), `run_phase9_eval.mjs` (`identityViolations: 0`) | **PASS** — Prevents fabricated facts, invented user memories, biological claims, ungrounded dates, and cross-character anatomy/lore leakage |
| **11. Logging Hygiene** | `node_bridge.py`, `settings_window.py`, `logger.py` | **PASS** — Sidecar errors log exception class names rather than user prompt text |
