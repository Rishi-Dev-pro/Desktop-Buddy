# Phase 15.1 — Conceptual Offline Knowledge & Grounding Safeguards

## 1. Expanded Verified Conceptual Catalog (`response/offlineKnowledgeTopics.ts`, `response/offlineKnowledge.ts`)

`OFFLINE_KNOWLEDGE_CATALOG` covers conceptual, version-safe explanations and concise code patterns across four domains without fabricating APIs, local repository files, or runtime output:

1. **Programming Languages & Paradigms**:
   - TypeScript (`typescript_types`, `typescript_interfaces`, `typescript_interface_vs_type`)
   - Python (`python_generators_async`, `python_list_comprehensions`, `python_decorators`, `python_generators`, `python_general`)
   - JavaScript (`javascript_equality`, `closure`, `async_await`, `javascript_basics`)
   - Rust (`rust_macro`, `rust_ownership`)
   - C++ & C (`cpp_raii`, `c_memory`)
   - Java / OOP (`java_oop`) and PHP (`php_basics`)
2. **Web Development**:
   - React (`react_useeffect`, `react_basics`), CSS (`css_layout`), Semantic HTML (`html_semantics`), Node/Express (`node_express`), Authentication security (`auth_security`), SQL & ACID (`sql_indexes_acid`), HTTP/REST (`http_rest`)
3. **Computer Science Fundamentals**:
   - Binary search (`algo_binary_search`), BFS/DFS & sorting (`algo_bfs_dfs`), Core Data Structures (`data_structures`), OS Concurrency & Networking (`os_concurrency_net`), Big-O Complexity (`big_o`)
4. **Engineering Workflow**:
   - Git merge/rebase/reset/revert (`git_workflow`), Debugging & clean architecture (`testing_debugging_arch`)

## 2. Format Adaptation & Thread-Aware Lookup

- Supports five formats via `formatConceptAnswer(topic, format)`: `brief`, `standard`, `step_by_step`, `example`, and `code_only`.
- `characterVoiceRealizer.ts` preserves multi-sentence code examples (`cap = Math.max(preserveExampleCap, ...)` with `preserveExampleCap = 4`) when `explanationFormat` is `example`, `code_only`, or `step_by_step` so trailing `Example:` blocks are never truncated.
- Pure thread continuations (`"Now compare it with types."`, `"Give me a small example."`, `"Show an example briefly."`, `"Just give me the code."`) resolve via `ActiveConversationThread` even when pronouns replace explicit keywords.

## 3. Conceptual-Only Guardrails (No Personal-Memory Hijacking)

- `resolveOfflineTechnicalConcept()` and `DialoguePlanner` block encyclopedia lookup on personal memory recall (`"Remind me what I was learning again?"`, `"What programming language did I say I was learning?"`), explicit switches (`"Actually I switched from Python to Rust"`), and ambiguous project references (`"How is that project looking?"`).
- `detectExternalOrLiveLimit()` refuses to guess live weather, live stock/crypto prices, breaking news, or sports scores while exempting software project names such as `"weather project"` and `"weather app"`.
