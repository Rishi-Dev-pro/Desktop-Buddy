# Desktop Buddy — Final Known Limitations

**Audit Stage:** Final Quality Gate & Remaining Risk Verification  
**Repository:** `D:\projects 2.0\main\D-buddy` (`APP_VERSION = "0.1.4"`)  
**Verification Date:** 2026-12-21  

---

## 1. Intentional Architectural & Product Boundaries

1. **Offline Mode Locked (`P0`):**
   - Online Groq integration is globally locked via [`ONLINE_INTELLIGENCE_ENABLED = False`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/core/constants.py#L50) and TypeScript [`ONLINE_INTELLIGENCE_LOCKED`](file:///d:/projects%202.0/main/D-buddy/personality_engine/src/providers/providerInterface.ts). Users cannot enable online mode or configure external API keys in UI or persisted settings. Consequently, [`tests/test_phase13_groq_and_credentials.py:205`](file:///d:/projects%202.0/main/D-buddy/tests/test_phase13_groq_and_credentials.py#L205) remains intentionally skipped (`290 passed, 1 skipped`).
2. **Deterministic Cue/Rule Engine (Not an LLM):**
   - The TypeScript personality engine uses deterministic clause parsing, cue-based intent recognition, structured multi-layer memory, dialogue planning, grounding validation, and repetition tracking. While tested across 500-turn stress scenarios and adversarial safety sets, it does not perform open-ended generative semantic reasoning.
3. **Node.js Sidecar vs. Frozen Windows Packaging:**
   - Frozen Windows executable packaging does not bundle a Node.js runtime. When the compiled TypeScript stdio entrypoint or `node` executable is unavailable, [`NodePersonalityBridge`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/personality/node_bridge.py) falls back cleanly to Python's `OfflineConversationEngine` (`python_offline_fallback`), with narrower adaptive/memory depth than the full TypeScript engine.

---

## 2. Accepted Static Analysis Findings

1. **Ruff (`92` findings remaining after cleanup):**
   - All genuine correctness risks (`RUF012`), blind exception handlers (`BLE001`), dead imports/locals (`F401`, `F841`), unused unpacking (`RUF059`), and stale suppressions (`RUF100`) were eliminated (`112 -> 92`). Remaining `29 I001`, `28 RUF046`, `15 UP017`, `7 SIM102`, `5 RUF022`, `2 SIM103`, `2 FURB192`, `1 PLR1730`, `1 SIM114`, `1 PIE810`, `1 SIM117` carry zero behavioural impact and are accepted to avoid gratuitous churn.
2. **mypy (`7` PySide6 stub findings across `6 / 80` files):**
   - Resolved all genuine contract bugs (`19 -> 7`, notably [`backup.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/config/backup.py#L633-L647) tuple signature and [`settings_window.py`](file:///d:/projects%202.0/main/D-buddy/src/desktop_buddy/ui/settings_window.py#L1534-L1543) `takeAt(0)` `None` guard). Remaining 7 findings arise from PySide6 stub gaps (`QByteArray` buffer conversion, `QCoreApplication.platformName()`, `object`-typed callback dispatch, and two unannotated `_drag_offset = None` attributes).
3. **Bandit (`10` Low-severity findings, `0` High / `0` Medium):**
   - Restricted exclusively to legitimate `subprocess` calls with explicit argument arrays (`shell=False`) in build/release scripts, Node sidecar launch (`node_bridge.py`), `list2cmdline` in `startup.py`, and non-cryptographic `random.Random()` in `selector.py`.

---

## 3. Coverage & Platform Verification Gaps

1. **Headless Offscreen Qt Environment:**
   - All GUI/lifecycle automated tests executed under `QT_QPA_PLATFORM=offscreen`. Live Win32 desktop rendering, multi-monitor DPI scaling, taskbar tray visibility, Windows toast delivery, audio playback, real typing cadence via `WM_INPUT`, and reboot startup execution require interactive Windows verification (see checklist in [`docs/FINAL_REGRESSION_REPORT.md`](file:///d:/projects%202.0/main/D-buddy/docs/FINAL_REGRESSION_REPORT.md#L38-L51)).
2. **Targeted Module Coverage Gaps (`88%` total across `14,077` statements):**
   - Lower-covered branches exist in platform-specific Win32 paths (`credentials.py` 69%, `startup.py` 71%, `single_instance.py` 77%), malformed-item coercion/edge pruning in `companion_memory.py` (70%), defensive OS error/spawn-failure handlers in `node_bridge.py` (75%), and defensive archive/reset I/O error branches (`backup.py` 78%, `data_reset.py` 76%).
3. **Uncommitted Working Tree State:**
   - Per project instructions, all Cycles 1–2 and Final Quality Gate changes remain uncommitted in the working tree for user review and release gating.
