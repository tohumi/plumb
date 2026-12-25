# Structural Performance Multipliers & Language Traps (v6.1)

Use this playbook during **Steps 2–4** of `/plumb` to turn cosmetic +15% tweaks into **2×–10× structural wins** without breaking observable behavior.

---

## 0. Fast Native Profiling Recipes (First 60 Seconds)

Always profile realistic caller workloads AND inspect allocations before editing:

| Stack | CPU Profile | Allocation / Escape Profile | Special Weapon |
| --- | --- | --- | --- |
| **Go** | `go test -bench=. -benchmem -cpuprofile=cpu.out ./... && go tool pprof -top -cum cpu.out` | `go test -bench=. -benchmem -memprofile=mem.out ./... && go tool pprof -top -alloc_objects mem.out` | `go build -gcflags=-m` (heap escapes!), `go test -race ./...` |
| **JS / TS / V8** | `node --cpu-prof --cpu-prof-dir=/tmp/prof bench.mjs` | `node --heap-prof bench.mjs` or `process.memoryUsage().heapUsed` | `node --trace-deopt` (megamorphic/deopt traps!) |
| **Python** | `python3 -m cProfile -s tottime bench.py \| head -35` (and `-s cumtime`) | `tracemalloc` (surviving traced blocks; run in fresh process!) | `dis.dis(fn)` (bytecode/attribute lookup tax) |
| **Rust** | `cargo bench` + `samply record -- target/release/bin` | `dhat` crate / `/usr/bin/time -l` (macOS) | `cargo clippy -- -W clippy::perf`, `cargo miri test` |
| **C / C++** | `sample <pid> 3` (macOS) / `perf record -g && perf report` (Linux) | `heaptrack` / `valgrind --tool=massif` / ASan+UBSan | `-fsanitize=thread` |
| **SQL / PG** | `EXPLAIN (ANALYZE, BUFFERS) <query>` (disposable snapshot only!) | Check `Seq Scan`, `Rows Removed by Filter`, `shared read`, `External Merge` | `pg_stat_statements` (`calls × mean_exec_time`) |
| **CI / Build / Test** | `gh run view <id> --json jobs` (step wall times & critical path!), `tsc --extendedDiagnostics`, `cargo build --timings` | `go test -json` / `pytest --durations=25` / test-file timings; count duplicate installs & rebuilds | Compare `max(parallel jobs)` vs `sum(steps)` — only cuts on the **critical path** shrink CI wall time! |

> **Never trust a leaf profile alone.** If the hottest function is only 15% of total time (flat profile across 10 functions), **zoom UP** to the caller/pipeline: flat profiles are the #1 signature of **Pass Multiplication**, **Allocation Obesity**, or **Per-Element Dispatch Tax**!

---

## 1. Pass Multiplication → Presence-Gate Skipping & Pass Fusion

**Symptom:** A parser, formatter, linter, compiler, or ETL pipeline runs 5–25 sequential passes over the same token list / AST / records, and 70–90% of passes scan every item only to find 0 matches.

**How to get 2×–5×:**
1. **Presence Bitmask / Kind-Set Gate ($O(1)$ skip):** while building the token list / AST / batch (you already visit every item once!), set a bitmask or `seen` flags for rare constructs (`CASE`, `:=`, `::`, comments, brackets, escapes, overrides, quotes). Before running pass $P$, check `if (mask & PASS_P_BITS) == 0 { continue }` — **0 traversal cost for absent features!**
2. **Pass Fusion:** merge 3–6 adjacent passes that read the same array into a single switch/dispatch loop (cuts cache misses, iterator/generator overhead, and intermediate array allocations).
3. **Avoid Re-Scanning Unchanged Subtrees:** maintain dirty flags or bottom-up flags instead of walking the entire tree top-down on every rewrite.

**Trap:** Pass B may depend on structures created by Pass A (e.g. grouping parentheses before grouping `AS` aliases). Preserve exact pass ordering semantics and update presence flags when an earlier pass mutates tokens!

---

## 2. Per-Element Dispatch & Regex Tax → Jump Tables & Cursor Scanning

**Symptom:** A tokenizer, lexer, router, or line parser runs 8–15 `RegExp.exec()` / `re.match()` calls or `src = src.slice(n)` copies on every token/character.

**How to get 2×–8×:**
1. **First-Byte / `charCode` Jump Table:** inspect `b = src.charCodeAt(pos)` (or `src[pos]`):
   - Plain ASCII letters/digits/whitespace often CANNOT trigger 80% of grammar rules (blockquotes, HTML tags, fences, lists, headings, escapes, delimiters). Jump straight to the 1–2 legal rules!
   - Replace per-char loops with **bulk run scanning** (`indexOf`, `strings.IndexByte`, 256-byte ASCII lookup table `[256]uint8` or `Uint8Array(256)`).
2. **Index Cursor `(src, pos)` Instead of `src.slice()`:** slicing strings/buffers on every token creates thousands of slice headers (and breaks V8/regex optimizations). Use sticky regex `/.../y` with `re.lastIndex = pos`, or direct byte-index scanning!
3. **Fast-Path Plain Text + Lazy Regex Fallback:** for strings/tables/labels/escapes with no backslash/quote/special char (`!s.includes('\\')`, `bytes.IndexByte(b, '\\') < 0`), skip the regex/char-by-char unescaper completely!
4. **Hoist & Linearize Regexes:** never compile inside loops; replace nested-quantifier backtracking regexes `(a+)+` with linear scans or sticky/index checks.

**Traps:**
- JS sticky `/y` and global `/g` regexes mutate `.lastIndex` — always set `re.lastIndex = pos` immediately before calling `.exec()`/`.test()`, and never share across re-entrant calls without saving/restoring!
- Verify exact Unicode vs ASCII semantics: `\s` in JS includes NBSP (`\u00a0`), BOM (`\ufeff`), line/paragraph separators; UTF-8 multi-byte chars in Go/Rust; case folding (`ß`, `İ`).

---

## 3. Representation & Allocation Obesity → Flattening, Arenas & Zero-Copy

**Symptom:** `pprof -alloc_objects` / `tracemalloc` / heap profile shows hundreds or thousands of small objects, throwaway slices, intermediate `map[string]any` trees, or per-item strings allocated per call.

**How to get 2×–5×:**
1. **Eliminate Intermediate Generic Representations:** if a decoder builds `tokens → generic AST/map[string]any → reflect into struct`, bypass or compress the middle representation (decode directly from flat token/span stream, or avoid allocating `MetaData`/key-path `[]string` copies when unneeded).
2. **Flat Arenas / Parallel Slices (SoA):** instead of allocating 500 tiny `[]string` key paths or linked AST nodes individually, append into one pre-sized backing slice and store `(offset, len)` spans!
3. **Reuse Scratch Buffers & Pre-Size Outputs:** `make([]T, 0, est)`, `strings.Builder` with `Grow`, `Vec::with_capacity`, amortized doubling `Buffer` (never `Buffer.concat([rem, chunk])` per chunk!).
4. **Kill Hidden Heap Escapes (Go) & Intermediate Chains (JS/Python):**
   - Go: run `go build -gcflags=-m` on hot packages! Avoid `fmt.Sprintf`, `interface{}`/`any` boxing, closures capturing loop vars, `strings.Split` (use `strings.Cut` / `IndexByte`).
   - JS/TS: fuse `.map().filter().reduce()` chains into one `for (let i = 0; i < n; i++)` loop; keep object shapes monomorphic (same property init order, avoid `delete obj.prop`).
   - Python: use `__slots__` on high-volume data objects; avoid creating throwaway wrapper lists/generators in tight loops; bind hot methods/globals to local variables (`_append = out.append`); push bulk work into C built-ins (`str.translate`, `"".join`, `re.finditer`, `bisect`, `set`).

**Traps:**
- **Go:** `nil` slice vs empty `[]T{}` marshals differently in JSON (`null` vs `[]`); returning a sub-slice of a giant buffer pins the entire buffer in RAM; 2-index sub-slice `append` aliases parent backing array!
- **JS/TS:** NEVER return a shared mutable buffer/object or mutate caller-owned inputs! Guard fast-paths against subclasses (`obj.constructor === Expected` or `Object.getPrototypeOf(obj) === Expected.prototype`) and `Proxy`/getter read order!

---

## 4. Hidden Quadratic & Multiplicative Work ($O(N^2)$, $O(N \cdot K)$)

**Symptom:** Normal tiny benchmarks look fine, OR a single-axis sweep looks linear, while realistic larger inputs or adversarial patterns explode.

**Check BOTH:**
- **1-axis scaling:** `N, 2N, 4N, 8N` on lists, strings, nesting, unmatched delimiters, chunked streams.
- **2-axis scaling ($N \times K$):** hold one axis fixed and vary total state $N$ × affected/changed subset $K$ (`messages × subscribers`, `chunks × line_length`, `parents × lookups`, `openers × closers`, `dirty_items × total_index`).

**Structural fixes:**
- Unmatched delimiter/opener rescans (parsers/Markdown/SQL): precompute a single-pass closer/hopeless-position table per frame (lazy-allocated ONLY after the first failed scan so normal inputs pay 0 overhead!).
- Repeated buffer/string concat on streams: doubling-capacity buffer + length cursor (turns $O(N^2)$ `Buffer.concat` into $O(N)$!).
- Linear lookup inside loop (`.includes`, `.indexOf`, `x in list`, `slices.Contains`): build `Set`/`Map` once outside the loop — **with a small-$N$ linear fast path (`n <= 8`)** so tiny inputs never regress!
- N+1 DB / HTTP / IPC: batch (`WHERE id = ANY($1)` / `IN` / `JOIN` / DataLoader) preserving exact ordering, null/missing semantics, and transaction isolation.

---

## 5. Reflection, Formatting & Boundary Tax

**Symptom:** `reflect.Value`, `encoding/json`, `fmt.Sprintf`, `Object.entries`/spread, `copy.deepcopy`, or C/JS/DB crossings dominate inner loops.

**Structural fixes:**
- **Cache per-type plans:** compute struct field maps / tag lookups / encoders once per `reflect.Type` (into `sync.Map`), never re-inspect struct tags or call `strings.EqualFold` over all fields on every key!
- **Specialize hot types:** direct type-switch for `string`, `int64`, `float64`, `bool`, `map[string]any` before falling back to generic `reflect`.
- **Replace formatting/cloning:** `strconv.AppendInt`/`AppendFloat` over `fmt.Sprintf`; targeted shallow field copy over `JSON.parse(JSON.stringify)` / `copy.deepcopy`.

---

## 6. CI, Build & Test Pipelines (Critical-Path Multiplication)

**Symptom:** PRs wait 10–30 minutes for CI even on tiny diffs, or local builds/tests re-execute identical compilation, typechecking, native addon builds, and setup over and over.

**How to get 2×–10× on CI & build wall time without weakening a single check:**
1. **Kill Duplicate Work Inside & Across Jobs:**
   - Audit script chains (`test` → `typecheck` → `build` → `package`): packaging scripts frequently re-run `typecheck`, codegen, native helper builds, and bundling a 2nd or 3rd time inside the exact same job! Build once, pass immutable build outputs/artifacts (or expose a `--skip-build` / `package:only` step after an explicit `build` step).
   - **Never run OS-agnostic checks 3× across OS matrices:** run lint, typecheck, secret audits, and pure unit tests once on fast/cheap Linux; keep macOS/Windows runners focused strictly on OS-specific contracts, native helpers, signing/packaging, and platform smoke tests.
   - **Skip native `postinstall` rebuilds in jobs that never touch native addons:** use `--ignore-scripts` (or separate setup) for pure lint/JS/docs/sub-package jobs instead of compiling C++/Rust/node-pty from source on every runner.
   - Add `concurrency: { group: ..., cancel-in-progress: true }` on PR workflows so superseded pushes stop burning runner minutes.
2. **Collapse the Critical-Path DAG (Serial → Parallel):**
   - Map `max(parallel jobs)` and `sum(serial steps)` from real CI run logs — optimizing a 30s side job saves **0 seconds** of PR wait time!
   - Split monolithic `verify` jobs into fast parallel lanes (e.g. `typecheck+lint`, `unit tests`, `build+package → smoke`) so failures surface in 1–2 min instead of after a 12-min installer build.
   - Parallelize independent loops inside steps (cross-target `go vet`, independent workspace builds, test sharding/worker pools instead of spawning one fresh runtime per test file).
3. **Cache Expensive Immutable Setup (Content-Addressed):**
   - Cache lockfile-pinned dependency trees, native compiled addons (keyed by **OS + arch + runtime/Electron ABI + lockfile hash**!), Go/Rust/Python build caches (`GOCACHE`, `CARGO_HOME`/`sccache`, venv wheels), Playwright browsers, Android SDKs, and `tsc --incremental` (`tsbuildinfo`).
   - Prefer fast pre-packaged binaries or container layers over running `apt-get update` / `sdkmanager` / `pip install` cold on every run.

**CI Traps (Never trade correctness or security for speed!):**
- **Branch-protection deadlock:** path-filtering an entire required job leaves PRs stuck forever in `Waiting for status`. Keep the required job/aggregator always running and skip only internal expensive steps when untouched paths guarantee equivalence.
- **Stale cache / ABI poisoning:** omitting OS, arch, Node/Electron/compiler version, or patch files from a cache key silently serves broken binaries or hides clean-build failures. Always test a cold-cache run and preserve `git diff --exit-code` / checksum / determinism assertions.
- **Silent-pass smoke & security regressions:** never drop `set -euo pipefail`, secret audits, native-helper enforcement flags, or fork-PR isolation (`pull_request` vs `pull_request_target`) to shave seconds.

---

## 7. COST Subtraction & Layer Ablation (`/plumb cost`)

Before adding — or when auditing — any cache, secondary index, worker pool, or abstraction:
1. **Test deleting/bypassing it first** against the integrated caller path (including setup, invalidation, lock contention, GC, and peak RSS).
2. **COST rule:** a parallel/sharded/cached design MUST beat a competent single-threaded direct implementation across realistic hit rates, write ratios, and sizes `N`.
3. **Self-inflicted defect red flag:** if invalidation bugs, stale-read workarounds, or leak guards exist *only* because of an optimization layer, delete the layer instead of patching it.
4. **If a layer genuinely pays off:** prefer bounded low-contention caches (FIFO / S3-FIFO over lock-heavy LRU), include ALL output dimensions in keys (tenant/auth/locale/options), cap both entries and bytes, and verify break-even across the crossover axis.
