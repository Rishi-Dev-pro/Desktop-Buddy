/**
 * Verified conceptual knowledge catalog across Programming, Web Development,
 * Computer Science fundamentals, and Developer Workflow (Phase 15.1 Part H).
 * Strictly conceptual & version-safe: zero invented APIs or fake runtime inspection.
 */

export interface OfflineTechnicalTopic {
  id: string;
  domain: "programming" | "web" | "cs" | "workflow";
  parentTopic?: string;
  label: string;
  pattern: RegExp;
  brief: string;
  detailed: string;
  stepByStep: string;
  codeExample?: string;
}

export const OFFLINE_KNOWLEDGE_CATALOG: readonly OfflineTechnicalTopic[] = [
  // Multi-concept comparisons FIRST so specific queries match before single-topic rules
  {
    id: "typescript_interface_vs_type",
    domain: "programming",
    parentTopic: "typescript",
    label: "TypeScript interfaces vs type aliases",
    pattern:
      /\b(?:interface|interfaces)\b[\s\S]{0,60}\b(?:type|types|type\s+alias(?:es)?)\b|\b(?:type|types)\b[\s\S]{0,60}\b(?:interface|interfaces)\b/i,
    brief:
      "In TypeScript, both `interface` and `type` describe object shapes structurally: `interface` supports declaration merging and `extends` on objects, while `type` can also define unions, intersections, tuples, and primitives.",
    detailed:
      "Use `interface` when defining extensible object contracts (especially public APIs that benefit from `extends` or declaration merging). Use `type` whenever you need union types (`string | number`), tuple types, mapped types, or aliases for primitives.",
    stepByStep:
      "1. Pick `interface` for extensible object contracts. 2. Pick `type` for unions (`'ok' | 'err'`), tuples, or utility transformations. 3. Either works cleanly under structural typing.",
    codeExample: "interface User { id: string; }\ntype Role = 'admin' | 'member';",
  },
  {
    id: "python_generators_async",
    domain: "programming",
    parentTopic: "python",
    label: "Python generators vs async/await",
    pattern:
      /\b(?:generator|generators|yield)\b[\s\S]{0,60}\b(?:async|await|coroutine|asyncio)\b|\b(?:async|await)\b[\s\S]{0,60}\b(?:generator|yield)\b/i,
    brief:
      "Python generators (`yield`) produce lazy values on demand when pulled by a caller, whereas `async`/`await` defines coroutines scheduled by an event loop to overlap waiting on non-blocking I/O.",
    detailed:
      "A Python generator pauses at `yield` and returns control straight to its caller to stream values lazily without materializing a full list. An `async def` coroutine pauses at `await` so an event loop such as `asyncio` can run other tasks concurrently while I/O settles.",
    stepByStep:
      "1. Use `yield` when producing a sequence lazily one element at a time. 2. Use `async def` + `await` when waiting on concurrent network or file I/O. 3. Use `async for` only for async generators.",
    codeExample: "def count_up(n):\n  for i in range(n): yield i\nasync def fetch(): return await io_call()",
  },
  {
    id: "javascript_equality",
    domain: "programming",
    parentTopic: "javascript",
    label: "JavaScript == vs ===",
    pattern: /\b(?:===|==)\b|\bstrict\s+equality\b|\bloose\s+equality\b/i,
    brief:
      "In JavaScript, `===` compares value and type strictly with no type coercion, while `==` performs implicit coercion first (so `'0' == 0` is true, `'0' === 0` is false).",
    detailed:
      "Prefer `===` and `!==` by default so mixed types (`0 == ''`, `null == undefined`) never trigger surprising implicit conversions during comparisons.",
    stepByStep:
      "1. Use `===` / `!==` as your default equality check. 2. Normalize values explicitly (`Number(x)`, `String(x)`) before comparing.",
    codeExample: "'5' == 5   // true (coerced)\n'5' === 5  // false (strict)",
  },
  {
    id: "typescript_interfaces",
    domain: "programming",
    parentTopic: "typescript",
    label: "TypeScript interfaces",
    pattern: /\b(?:typescript\s+)?interfaces?\b/i,
    brief:
      "A TypeScript `interface` defines a named contract of required and optional properties/methods checked structurally at compile time and erased at runtime.",
    detailed:
      "Interfaces check object compatibility by shape: any value possessing the matching fields satisfies the interface. You can refine contracts with `readonly`, optional (`?`), and `extends` inheritance.",
    stepByStep:
      "1. Declare `interface Name { prop: Type }`. 2. Mark optional keys with `?` and immutable fields with `readonly`. 3. Extend shared fields with `interface Admin extends User`.",
    codeExample: "interface Task { readonly id: number; title: string; done?: boolean; }",
  },
  {
    id: "typescript_types",
    domain: "programming",
    parentTopic: "typescript",
    label: "TypeScript type system",
    pattern: /\btypescript\b|\btype\s+narrowing\b|\bstructural\s+typing\b|\bgenerics?\b/i,
    brief:
      "TypeScript adds static structural type checking on top of JavaScript at compile time—catching shape, null, and union mismatches early—and compiles away completely before runtime.",
    detailed:
      "TypeScript validates shapes structurally, refines unions through control-flow narrowing (`typeof`, `in`, discriminated fields), and removes type annotations at emit time with zero runtime overhead.",
    stepByStep:
      "1. Annotate function parameters and return types. 2. Model states with discriminated unions. 3. Narrow union cases cleanly with `typeof` or `switch`.",
    codeExample: "type Status = { kind: 'ok'; data: string } | { kind: 'err'; msg: string };",
  },
  {
    id: "python_list_comprehensions",
    domain: "programming",
    parentTopic: "python",
    label: "Python list comprehensions",
    pattern: /\blist\s+comprehensions?\b|\bcomprehension\b/i,
    brief:
      "A Python list comprehension (`[expr for x in items if cond]`) builds a filtered or transformed list concisely in one expression; replace `[]` with `()` for a lazy generator expression.",
    detailed:
      "List comprehensions combine iteration, transformation, and optional `if` filtering cleanly without manual `.append()` boilerplate. Keep nested loops shallow so readability stays clear.",
    stepByStep:
      "1. Put the output expression first (`x * 2`). 2. Write the loop (`for x in nums`). 3. Add an optional trailing filter (`if x > 0`).",
    codeExample: "evens_sq = [x * x for x in range(10) if x % 2 == 0]",
  },
  {
    id: "python_decorators",
    domain: "programming",
    parentTopic: "python",
    label: "Python decorators",
    pattern: /\bpython\s+decorators?\b|\bdecorators?\b/i,
    brief:
      "A Python decorator (`@wrap`) passes a function or class into a wrapper function at definition time to add cross-cutting behavior like timing, logging, or caching cleanly.",
    detailed:
      "Using `@dec` above `def fn()` runs `fn = dec(fn)`. Pairing the inner wrapper with `functools.wraps(fn)` preserves the original function's name and docstring.",
    stepByStep:
      "1. Accept `fn` in an outer function. 2. Define a `@wraps(fn)` inner wrapper using `*args, **kwargs`. 3. Return the wrapper and apply `@decorator`.",
    codeExample: "def log(fn):\n  def wrap(*a, **k): return fn(*a, **k)\n  return wrap",
  },
  {
    id: "python_generators",
    domain: "programming",
    parentTopic: "python",
    label: "Python generators",
    pattern: /\bpython\b[\s\S]{0,40}\b(?:generators?|yield)\b|\bhow do(?:es)?\s+generators?\s+work\b/i,
    brief:
      "A Python generator uses `yield` to return one value lazily at a time while preserving local execution state across `next()` calls until `StopIteration`.",
    detailed:
      "Calling a generator function returns an iterator immediately without running its body. Each `next()` resumes from the last `yield`, ideal for streaming large datasets with tiny memory.",
    stepByStep:
      "1. Replace `return list` with `yield item` in a loop. 2. Consume lazily via `for x in gen()` or `next()`. 3. Memory stays O(1).",
    codeExample: "def squares(n):\n  for i in range(n): yield i * i",
  },
  {
    id: "react_useeffect",
    domain: "web",
    parentTopic: "react",
    label: "React useEffect & cleanup",
    pattern: /\buseeffect\b|\breact\s+hooks?\b|\bcleanup\s+function\b/i,
    brief:
      "In React, `useEffect` synchronizes a component with external side effects (timers, subscriptions, DOM listeners) after render, and returning a cleanup function prevents leaks before the effect re-runs or unmounts.",
    detailed:
      "`useEffect(fn, deps)` runs after commit whenever values in `deps` change. If `fn` registers a timer, event listener, or subscription, the returned cleanup runs right before the next effect run and on unmount—keeping state clean under StrictMode.",
    stepByStep:
      "1. List every reactive value read inside `useEffect` in the dependency array. 2. Register the listener/timer inside the callback. 3. Return `() => cleanup()` to clear timers or unsubscribe.",
    codeExample: "useEffect(() => { const id = setInterval(tick, 1000); return () => clearInterval(id); }, []);",
  },
  {
    id: "react_basics",
    domain: "web",
    parentTopic: "react",
    label: "React components, props & state",
    pattern: /\breact\b|\bprops\s+vs\s+state\b|\busestate\b/i,
    brief:
      "React builds UI from pure components where read-only `props` flow down from parents and local mutable `useState` triggers re-renders cleanly on state updates.",
    detailed:
      "Keep state minimal and derive computed values during render rather than duplicating them. Update arrays and objects immutably (`[...prev, item]`) so React reliably detects changes.",
    stepByStep:
      "1. Pass configuration inputs as `props`. 2. Hold interactive component data in `useState`. 3. Derive display values directly during render instead of syncing extra effects.",
    codeExample: "const [count, setCount] = useState(0);\nreturn <button onClick={() => setCount(c => c + 1)}>{count}</button>;",
  },
  {
    id: "css_layout",
    domain: "web",
    parentTopic: "css",
    label: "CSS Flexbox vs Grid",
    pattern: /\bflexbox\b|\bcss\s+grid\b|\bflexbox\s+vs\s+grid\b|\bcss\b/i,
    brief:
      "CSS Flexbox handles one-dimensional alignment along a row or column cleanly, while CSS Grid coordinates two-dimensional rows and columns together.",
    detailed:
      "Use Flexbox for navbars, toolbars, and wrapping chips where items size dynamically along one axis; use Grid when rows and columns must align across both dimensions simultaneously.",
    stepByStep:
      "1. Pick `display: flex` for single-axis bars/cards. 2. Pick `display: grid` with `grid-template-columns` for structured 2D layouts.",
    codeExample: ".grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }",
  },
  {
    id: "html_semantics",
    domain: "web",
    parentTopic: "html",
    label: "Semantic HTML",
    pattern: /\bsemantic\s+html\b|\bhtml\b/i,
    brief:
      "Semantic HTML uses meaningful tags (`<header>`, `<nav>`, `<main>`, `<button>`, `<article>`) so browsers, keyboard navigation, and screen readers understand page structure accurately.",
    detailed:
      "Prefer native elements (`<button>` instead of `<div onClick>`) because they provide built-in focusability, Enter/Space activation, and ARIA roles automatically.",
    stepByStep:
      "1. Structure landmarks (`<main>`, `<nav>`). 2. Use `<button>` for actions and `<a href>` for navigation. 3. Pair form inputs with `<label for>`.",
    codeExample: "<main><article><h1>Title</h1><button type=\"button\">Save</button></article></main>",
  },
  {
    id: "node_express",
    domain: "web",
    parentTopic: "node",
    label: "Node.js & Express middleware",
    pattern: /\bexpress\b|\bmiddleware\b|\bnode\.?js\b/i,
    brief:
      "Node.js handles concurrent I/O through a single-threaded non-blocking event loop, and Express processes HTTP requests sequentially through composable `(req, res, next)` middleware functions.",
    detailed:
      "Each Express middleware can inspect/enrich `req`, terminate with `res.json(...)`, or call `next(err)` to pass control—keep CPU-heavy work off the event loop so all requests stay responsive.",
    stepByStep:
      "1. Register cross-cutting middleware (`json()`, auth) first. 2. Handle route logic and send status/JSON. 3. Centralize errors in 4-arg `(err, req, res, next)` middleware.",
    codeExample: "app.use((req, res, next) => { req.t0 = Date.now(); next(); });",
  },
  {
    id: "auth_security",
    domain: "web",
    parentTopic: "auth",
    label: "Authentication: passwords, sessions & JWT",
    pattern: /\b(?:jwt|oauth|session\s+cookie|password\s+hashing|authentication)\b/i,
    brief:
      "Never store plaintext passwords—hash with salted slow KDFs (`Argon2id` or `bcrypt`); server sessions simplify revocation, while signed JWTs stay stateless across services if kept short-lived.",
    detailed:
      "Deliver session identifiers via `HttpOnly`, `Secure`, `SameSite` cookies to protect against XSS token theft, enforce CSRF tokens on cookie-authenticated mutations, and verify signature/exp/issuer strictly on JWTs.",
    stepByStep:
      "1. Hash passwords with Argon2id/bcrypt. 2. Store tokens in `HttpOnly; Secure` cookies. 3. Keep access tokens short-lived and verify authorization per route.",
  },
  {
    id: "algo_binary_search",
    domain: "cs",
    parentTopic: "algorithms",
    label: "Binary search",
    pattern: /\bbinary\s+search\b/i,
    brief:
      "Binary search finds a target in a sorted sequence in `O(log n)` time by checking the middle element and discarding half of the remaining search range on every comparison.",
    detailed:
      "Because binary search halves `[lo, hi]` each iteration, even 1,000,000 sorted elements take at most ~20 comparisons. Ensure the array is sorted monotonically and compute `mid = lo + Math.floor((hi - lo) / 2)` (or `(lo + hi) // 2` in Python).",
    stepByStep:
      "1. Verify input is sorted. 2. Set `lo = 0`, `hi = len - 1`. 3. While `lo <= hi`, check `mid`: return match, move `lo = mid + 1` if smaller, or `hi = mid - 1` if larger.",
    codeExample: "while lo <= hi:\n  mid = (lo + hi) // 2\n  if a[mid] == x: return mid\n  lo, hi = (mid + 1, hi) if a[mid] < x else (lo, mid - 1)",
  },
  {
    id: "algo_bfs_dfs",
    domain: "cs",
    parentTopic: "algorithms",
    label: "BFS vs DFS & sorting",
    pattern: /\b(?:bfs|dfs|breadth[\s-]first|depth[\s-]first|quicksort|mergesort|merge\s+sort)\b/i,
    brief:
      "BFS explores a graph level by level using a queue (finding shortest unweighted paths), whereas DFS dives along one branch via a stack or recursion; Merge Sort guarantees `O(n log n)` stability cleanly.",
    detailed:
      "Use BFS when shortest hop distance matters; use DFS for topological ordering, cycle checks, or full branch exploration—remembering a `visited` set avoids infinite graph loops.",
    stepByStep:
      "1. Pick a queue (`deque`) for BFS or stack/recursion for DFS. 2. Mark nodes visited on enqueue/entry. 3. Stop when target matches or frontier empties.",
  },
  {
    id: "data_structures",
    domain: "cs",
    parentTopic: "data_structures",
    label: "Core data structures",
    pattern: /\b(?:hash\s*map|hash\s*table|linked\s+list|binary\s+tree|heap|priority\s+queue|stack\s+vs\s+queue|data\s+structures?)\b/i,
    brief:
      "Arrays offer `O(1)` indexed reads, hash maps give average `O(1)` key lookup, stacks (`LIFO`) & queues (`FIFO`) manage ordered work, and heaps extract min/max elements in `O(log n)`.",
    detailed:
      "Choose structures by access pattern: contiguous arrays/slices maximize CPU cache locality; hash maps trade ordering for fast lookup; trees and heaps maintain sorted or priority order incrementally.",
    stepByStep:
      "1. Need fast key lookup -> Hash Map. 2. Need dynamic min/max -> Heap. 3. Need FIFO ordering -> Queue/Deque.",
  },
  {
    id: "cpp_raii",
    domain: "programming",
    parentTopic: "cpp",
    label: "C++ RAII & smart pointers",
    pattern: /\braii\b|\bunique_ptr\b|\bshared_ptr\b|\bc\+\+\b|\bpointers?\s+vs\s+references?\b/i,
    brief:
      "In C++, RAII ties resource lifetimes (heap memory, file handles, locks) to object scope so destructors clean up automatically; prefer `std::unique_ptr` for single ownership and `&` references for non-null aliases.",
    detailed:
      "Manual `new`/`delete` leaks cleanly on early returns or exceptions. RAII wrappers (`std::unique_ptr`, `std::lock_guard`, `std::vector`) acquire in constructors and release deterministically when leaving scope.",
    stepByStep:
      "1. Own heap objects via `std::make_unique<T>()`. 2. Pass non-owning parameters as `const T&`. 3. Let destructors free resources at scope exit.",
    codeExample: "auto ptr = std::make_unique<int>(42); // freed cleanly on scope exit",
  },
  {
    id: "c_memory",
    domain: "programming",
    parentTopic: "c",
    label: "C pointers & stack vs heap",
    pattern: /\bmalloc\b|\bfree\b|\bstack\s+vs\s+heap\b|\b(?:in\s+)?c\s+pointers?\b/i,
    brief:
      "In C, the stack holds automatic scope-bound frames in LIFO order, while the heap (`malloc`/`calloc`) allocates variable-lifetime memory manually until you call `free` once.",
    detailed:
      "Always pair every successful `malloc`/`calloc` with one `free`, check for `NULL` returns, and avoid dereferencing pointers past `free` or outside bounds.",
    stepByStep:
      "1. Allocate sized bytes (`malloc(n * sizeof *p)`). 2. Check `if (!p)`. 3. `free(p); p = NULL;` once finished.",
    codeExample: "int *arr = malloc(n * sizeof *arr);\nif (arr) { /* use */ free(arr); arr = NULL; }",
  },
  {
    id: "java_oop",
    domain: "programming",
    parentTopic: "java",
    label: "Java OOP & interfaces",
    pattern: /\bjava\b|\babstract\s+class\b|\bcomposition\s+vs\s+inheritance\b|\boop\b|\bpolymorphism\b/i,
    brief:
      "OOP structures programs around cohesive state and behavior: interfaces define capability contracts, abstract classes share partial base implementation, and composition is usually more flexible than deep inheritance.",
    detailed:
      "Prefer composing small focused collaborators over rigid multi-level class hierarchies so classes remain decoupled, easy to mock in tests, and resilient to requirement changes.",
    stepByStep:
      "1. Model capabilities via interfaces. 2. Favor composition (`has-a`) over deep inheritance (`is-a`). 3. Depend on abstractions at module seams.",
  },
  {
    id: "php_basics",
    domain: "programming",
    parentTopic: "php",
    label: "PHP types & safe database queries",
    pattern: /\bphp\b|\bpdo\b|\bprepared\s+statements?\b/i,
    brief:
      "Modern PHP enables strict type checking (`declare(strict_types=1);`) at file top, uses Composer for autoloading, and prevents SQL injection by passing parameters via PDO prepared statements.",
    detailed:
      "Because PHP processes each request cleanly from scratch unless running a persistent worker, isolate database calls behind parameterized PDO statements rather than interpolating user strings.",
    stepByStep:
      "1. Enable `strict_types=1`. 2. Bind query parameters with `$stmt = $pdo->prepare(...)`. 3. Validate untrusted input at request boundaries.",
    codeExample: "$stmt = $pdo->prepare('SELECT id FROM users WHERE email = ?'); $stmt->execute([$email]);",
  },
  {
    id: "os_concurrency_net",
    domain: "cs",
    parentTopic: "systems",
    label: "OS threads, concurrency & networking",
    pattern: /\b(?:process(?:es)?\s+vs\s+threads?|deadlock|race\s+condition|mutex|tcp\s+vs\s+udp|\bdns\b|virtual\s+memory)\b/i,
    brief:
      "Processes isolate memory space safely, while threads share memory (requiring locks or channels to avoid race conditions and deadlocks); in networking, TCP ensures ordered reliable delivery while UDP favors low-latency packets.",
    detailed:
      "Acquiring multiple locks in consistent global order prevents circular deadlock; DNS translates human domain names into IP addresses before TCP/TLS establishes an encrypted connection.",
    stepByStep:
      "1. Keep shared mutable state minimal. 2. Guard shared writes with single locks or message queues. 3. Use timeouts cleanly across network I/O.",
  },
  {
    id: "big_o",
    domain: "cs",
    parentTopic: "complexity",
    label: "Big-O complexity",
    pattern: /\bbig[\s-]?o\b|\btime\s+complexity\b|\bspace\s+complexity\b/i,
    brief:
      "Big-O notation bounds how time or memory grows with input size `n`: `O(1)` hash lookup, `O(log n)` binary search, `O(n)` single pass, `O(n log n)` sorting, and `O(n^2)` nested pairs.",
    detailed:
      "Drop constant factors and smaller terms (`3n + 10` is `O(n)`) so you focus on how an algorithm scales when `n` grows 100x larger.",
    stepByStep:
      "1. Count loops nested over input size `n`. 2. Notice halving steps (`O(log n)`). 3. Account for extra data structures in space complexity.",
  },
  {
    id: "rust_macro",
    domain: "programming",
    parentTopic: "rust",
    label: "Rust macros",
    pattern: /\brust\s+macros?\b|\bmacro_rules\b|\bprocedural\s+macro|\bwhat(?:'s| is)\s+a?\s*macro\b/i,
    brief:
      "A Rust macro generates code at compile time from syntax patterns (`macro_rules!` or procedural token streams) rather than running like a normal runtime function call.",
    detailed:
      "Rust macros expand syntax before type checking—enabling variadic syntax (`vec!`, `println!`) or compile-time traits (`#[derive(Debug)]`).",
    stepByStep:
      "1. Match syntax patterns inside `macro_rules!`. 2. Emit valid Rust tokens. 3. Compiler type-checks the expanded output cleanly.",
    codeExample: "macro_rules! say { ($e:expr) => { println!(\"{}\", $e); }; }",
  },
  {
    id: "rust_ownership",
    domain: "programming",
    parentTopic: "rust",
    label: "Rust ownership & borrow checker",
    pattern: /\bborrow\s+checker\b|\b(?:rust\s+)?ownership\b|\blifetimes?\b/i,
    brief:
      "Rust ownership gives every value a single owner freed at scope exit, while the borrow checker enforces at compile time either shared reads (`&T`) or one exclusive mutable reference (`&mut T`).",
    detailed:
      "Enforcing aliasing + mutability exclusivity at compile time prevents use-after-free and data races without a runtime garbage collector.",
    stepByStep:
      "1. Pass `&T` when functions only read data. 2. Pass `&mut T` when mutating in place. 3. Move or clone only when transferring ownership.",
    codeExample: "fn len(s: &String) -> usize { s.len() } // borrows without taking ownership",
  },
  {
    id: "closure",
    domain: "programming",
    parentTopic: "javascript",
    label: "Closures",
    pattern: /\bclosures?\b/i,
    brief:
      "A closure bundles an inline function together with variables captured from its surrounding lexical scope so it can keep reading or updating them later.",
    detailed:
      "Even after the enclosing factory function returns, the returned closure retains live access to its captured bindings—useful for private state, counters, and callbacks.",
    stepByStep:
      "1. Declare state in an outer function. 2. Return an inner function reading/updating it. 3. Each outer call gets its own independent closure scope.",
    codeExample: "const makeCounter = (n = 0) => () => ++n;",
  },
  {
    id: "async_await",
    domain: "programming",
    parentTopic: "javascript",
    label: "async / await & Promises",
    pattern: /\b(?:async|await|promises?|event\s+loop|coroutines?)\b/i,
    brief:
      "`async`/`await` suspends a function cleanly at non-blocking I/O without freezing the thread, letting the runtime schedule other work until the Promise or Future settles.",
    detailed:
      "Handle rejections cleanly with `try/catch`, and start independent I/O calls concurrently via `Promise.all` / `asyncio.gather` instead of awaiting sequentially when order does not depend on each prior result.",
    stepByStep:
      "1. Mark the function `async`. 2. Wrap `await` calls in `try/catch`. 3. Batch independent tasks concurrently.",
    codeExample: "const [a, b] = await Promise.all([fetchA(), fetchB()]);",
  },
  {
    id: "git_workflow",
    domain: "workflow",
    parentTopic: "git",
    label: "Git merge, rebase, reset & revert",
    pattern: /\bgit\b[\s\S]{0,45}\b(?:merge|rebase|reset|revert)\b|\bmerge\s+vs\.?\s+rebase\b/i,
    brief:
      "`git merge` keeps exact branch history with a merge commit while `git rebase` replays local commits linearly; use `git revert` on shared branches (creates an inverse commit) instead of `reset`.",
    detailed:
      "Never rewrite pushed commits on shared branches (`rebase` or `reset --hard` alters hashes); keep `git rebase` for clean local branch preparation before merging.",
    stepByStep:
      "1. Merge to preserve exact shared history. 2. Rebase only unpushed local commits. 3. Use `git revert <sha>` to undo commits safely in shared repos.",
    codeExample: "git revert HEAD  # safe undo commit without rewriting history",
  },
  {
    id: "sql_indexes_acid",
    domain: "web",
    parentTopic: "sql",
    label: "SQL indexes, joins & ACID",
    pattern: /\b(?:sql|database|postgres|sqlite)\b[\s\S]{0,45}\b(?:index|indexes|indices|join|query|acid|transaction)\b|\bhow do(?:es)?\s+(?:a\s+)?(?:db|database|sql)\s+index\b/i,
    brief:
      "SQL B-tree indexes accelerate filtered `WHERE` and `JOIN` reads without full table scans at the cost of extra write/storage overhead; ACID transactions ensure all-or-nothing atomic commits.",
    detailed:
      "Check query plans before indexing every column blindly, put selective filter columns first in composite indexes, and wrap multi-row invariant updates inside explicit transactions.",
    stepByStep:
      "1. Index frequent `WHERE` / `JOIN` keys. 2. Keep multi-step updates inside `BEGIN ... COMMIT`. 3. Avoid unnecessary write-heavy redundant indexes.",
    codeExample: "CREATE INDEX idx_orders_user_id ON orders(user_id);",
  },
  {
    id: "http_rest",
    domain: "web",
    parentTopic: "http",
    label: "HTTP & REST",
    pattern: /\b(?:http|rest\s+api|restful|status\s+codes?|idempoten)\b/i,
    brief:
      "HTTP/REST uses stateless methods (`GET` safe read, `PUT`/`DELETE` idempotent updates, `POST` create) and standard status codes (`2xx` success, `4xx` client errors, `5xx` server failures).",
    detailed:
      "Design clear resource endpoints paired with accurate status semantics (`201 Created`, `400 Bad Request`, `404 Not Found`, `409 Conflict`) so clients retry safely without duplicating actions.",
    stepByStep:
      "1. Keep `GET` read-only and cacheable. 2. Return `4xx` on validation/auth failures cleanly. 3. Use idempotent keys or `PUT` when retries matter.",
  },
  {
    id: "testing_debugging_arch",
    domain: "workflow",
    parentTopic: "workflow",
    label: "Debugging, testing & clean architecture",
    pattern:
      /\b(?:how (?:should i|do i|to)\s+debug|debugging\s+(?:strategy|steps|approach)|unit\s+vs\s+integration|testing\s+pyramid|dependency\s+injection|repository\s+pattern|separation\s+of\s+concerns|lockfile|package\.json|semver)\b/i,
    brief:
      "Reproduce failures minimally first, lock the bug down with a fast unit/integration test, separate domain logic from storage behind clean interfaces, and pin builds via lockfiles.",
    detailed:
      "Isolate symptoms to one failing input, inspect real state rather than guessing, test observable behavior at module seams (`unit` fast + `integration` real boundary), and fix root causes rather than patching callers.",
    stepByStep:
      "1. Reproduce deterministically. 2. Write a failing regression test. 3. Fix root cause cleanly and re-run suite.",
  },
  {
    id: "javascript_basics",
    domain: "programming",
    parentTopic: "javascript",
    label: "JavaScript core concepts",
    pattern: /\bjavascript\b|\bhoisting\b|\blet\s+vs\s+const\b/i,
    brief:
      "JavaScript is dynamically typed with first-class functions, lexical closures, block-scoped `const`/`let`, and an event loop handling asynchronous callbacks and Promises cleanly.",
    detailed:
      "Default to `const` (reassigning only with `let`, avoiding `var` function-hoisting surprises), use strict equality `===`, and keep async control flow clean with `async`/`await`.",
    stepByStep:
      "1. Prefer `const` by default. 2. Use `===` over `==`. 3. Handle async boundaries with `async`/`await` + `try/catch`.",
    codeExample: "const nums = [1, 2, 3].map(x => x * 2);",
  },
  {
    id: "python_general",
    domain: "programming",
    parentTopic: "python",
    label: "Python best practices",
    pattern: /\b(?:learn\s+)?python\b|\bmutable\s+default/i,
    brief:
      "Python favors readable dynamic code with clear indentation, rich iterators/generators, context managers (`with`) for safe resource cleanup, and type hints (`def f(x: int) -> str`) checked statically.",
    detailed:
      "Watch out for mutable default arguments (`def f(items=None):`) because defaults evaluate once at function definition; use `with` blocks so files and locks close reliably.",
    stepByStep:
      "1. Use `items=None` instead of `items=[]` defaults. 2. Open files/locks via `with`. 3. Add type hints on public functions.",
    codeExample: "def add_item(x, items=None):\n  out = [] if items is None else list(items)\n  out.append(x); return out",
  },
];
