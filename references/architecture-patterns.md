# Conditional Architecture & Build-Pipeline Patterns

**The [Stage 1 and 3 gates](../SKILL.md) come first.** A workload match is not permission to redesign. Most real-world performance wins come from removing redundant or uncoordinated work (including repeated sanitization/normalization on already-validated internal data once all public entry points are proven to enforce the invariant). Measure cheap fixes first. If the simple path meets the contract, stop. Otherwise apply **Use when** and **Avoid when** only to the remaining bottleneck.

## Before adding or keeping a layer

Compare the same inputs, edit sequence, concurrency and caller boundary with and without the layer. Start cold, then replay realistic reuse. Include setup, misses, invalidation, reclamation, tail latency and peak memory. Preserve domain rules and publication guarantees in both paths.

- **Single-threaded / unsharded COST check:** before adopting or keeping parallelism, sharding or distributed coordination, benchmark against a competent single-threaded / unsharded implementation (**COST** — Configuration that Outperforms a Single Thread). Complex parallel systems routinely need many cores just to match one clean thread.
- **Workload-shape controls:** alongside each primary fixture, include at least one adverse shape and one bypass/control shape (holding other dimensions fixed and stating what stayed fixed) so a fast path's crossover and blind spots are visible.

| Layer under review | Simpler control | Workload-shape control to vary | Cost the layer must repay |
| --- | --- | --- | --- |
| Incremental overlay or sharded snapshot | Full rebuild and atomic swap | Edit fraction `k/N`, skew, overlapping generations | Comparison, copying, stale generations, parity checks |
| Cache or secondary index | Direct computation or scan | Cold/unique vs. repeated inputs, hit density, suffix reuse after edits | Key completeness, storage, expiry and update fan-out |
| Parallel or distributed pipeline | Competent single-threaded serial path (COST) | Concurrency, task granularity, critical-path share | Scheduling, coordination, cancellation and peak live state |
| Packed layout or custom parser / fast path | Standard collection or library parser | Plain-run vs. escaped/malformed input, reachable fraction vs. domain size | Width limits, fallback paths and semantic drift |

Remove the layer when the control meets all budgets and passes the oracle. If a difference is lost in noise near a limit, improve the measurement rather than infer a win. If the control misses, require a material gain over it before accepting the extra maintenance.

---

## 1. Build Systems & Incremental Pipelines

- **Source of truth:** map `source inputs -> generators -> artifacts -> manifests/packages -> consumers`. Give every generated artifact one authoritative source and one writer. Eliminate manually synchronized copies when derivation is possible.
- **Dependency completeness:** a cache key must capture every input capable of changing output: source content, transitive dependencies, generator versions, compiler flags, target platform, relevant environment variables and schema versions. Never rely on timestamps alone. Never leak secrets into cache keys or diagnostic logs.
- **Determinism:** control traversal order, locale, timestamps, random seeds, machine-specific paths and undeclared filesystem/network inputs whenever reproducibility or cache sharing matters.
- **Incremental parity:** test no-op, single-leaf edit, shared-dependency edit, deletion, rename, toolchain change and clean build. Verify consumer-visible output matches a clean build from the same final inputs and confirm obsolete outputs are removed.
- **Atomic publication:** build into owned staging locations; validate completeness before switching a manifest, symlink, version pointer or deployment reference. Preserve the previous known-good output on failure and serialize concurrent writers to shared targets.
- **Resource-bounded concurrency:** size total process + nested-worker concurrency from effective CPU quota/cpuset, usable memory, storage I/O, DB connection budgets and external rate limits — not bare host core count.
  - Memory ceiling: with usable memory `M`, reserved headroom `R`, and measured incremental peak per worker `W`, memory permits at most `floor((M - R) / W)` workers.
  - Combine memory, CPU (distinguishing compute-bound vs I/O-bound work), I/O and connection ceilings; budget nested workers rather than letting each subprocess claim the full quota.
- **Failure tests:** interrupt a build mid-flight, inject a missing or stale cache entry, fail one parallel branch and run simultaneous builds where supported. A cache miss must affect only latency, never correctness.

---

## 2. Separating Identity From Snapshot Indexes (Copy-on-Write / Versioned State)

- **Use when:** read-heavy workloads need lock-free concurrent reads across atomic publications while sparse edits touch a small fraction of entities.
- **Avoid when:** writes are frequent/dense, state is small enough to rebuild inside budget, or transactional/locked in-place updates show no measured reader contention.
- **Required invariants:** published snapshots are never mutated; shared immutable entities carry no pointers into mutable or snapshot-owned index lists that would expand invalidation or pin obsolete generations through live roots; cloned entities rebind all internal sub-pointers onto the new copy.
- **Cost model:** sharing can avoid copying `N - k` untouched entities, not necessarily scanning them. Charge for change detection, copied indexes, extra lookups and overlapping generations.
- **Verification:** alternating A/B mutation retention test with live-root guard; semantic projection parity against cold build; concurrent reader/publisher stress test.

---

## 3. Exact Warm Reuse & Selective Index / Sort Patching

- **Use when:** full-input reloads often see unchanged data, or sparse edits leave most sorted views and aggregates untouched.
- **Avoid when:** input comparison costs more than rebuilding, or most edits invalidate global orderings/aggregates.
- **Required invariants:**
  - *Exact reuse:* full-input comparison is typically `O(N)` even though reusing the validated graph is `O(1)`; a digest/version skips rescanning only when complete, trusted and cheaper to maintain. Handle duplicate input keys consistently with the cold path (reject reuse or normalize identically).
  - *Sort patching:* preserve the exact reference ordering contract (use an immutable-ID tie-break only when the contract defines it; stable input order may be observable). Update untouched sort columns by pointer substitution without re-sorting; merge modified subsets (`O(N + k log k)`) only on changed columns.
- **Cost model:** compare `O(N)` comparison + selective merge against cold build over actual edit sizes `k`.
- **Verification:** differential tests for `k = 0`, `k = 1`, `k` at fallback threshold, `k` above threshold, duplicate keys, empty transitions and tied sort keys.

---

## 4. Sharded Persistent Indexes & Independent Backing Storage

- **Use when:** sparse edits mutate a tiny subset of a large key-value index and copying the whole map/array dominates write cost.
- **Avoid when:** key cardinality is small, edits hit most keys (dense updates), or read-path shard lookup overhead hurts read latency more than writes matter.
- **Required invariants:** share untouched shards read-only; copy touched shards before mutation. Separate backing storage when long-lived entries would pin obsolete data across generations. Intern only immutable payloads with identical content.
- **Cost model:** for `k` independent uniform touched keys across `S` shards, expected touched shards are `S × (1 - (1 - 1/S)^k)`. Choose `S` from measured key skew and copy cost, not a fixed constant.
- **Verification:** growing-key + long-lived-key retention test across many generations; differential parity against cold index across page/cap boundaries.

---

## 5. Lazy Materialization & Bounded Caches

- **Use when:** deferring unused work fixes startup or memory cost. Cache results only if measured reuse also justifies retention; rare use alone favors computing on demand.
- **Avoid when:** first-hit p99 latency is unacceptable, cold thundering herds (stampedes) degrade tail latency, workloads are write-heavy or short-TTL with low reuse, or retry/error semantics on lazy failure are unsafe.
- **Eviction & contention:** prefer simple low-contention FIFO / multi-queue FIFO structures (e.g. S3-FIFO, no lock promotion on hits) and TTL-aware sizing over lock-heavy LRU/LFU when concurrent hit contention dominates.
- **Required invariants:** keys cover tenant, authorization, locale, version, content negotiation, freshness and other output dimensions. Bound entries and bytes. Never duplicate live synchronization state when copying data or let memoization pin obsolete snapshots indefinitely.
- **Cost model:** shifts cost from startup/publish to first read; weigh startup/RAM savings against first-hit latency, synchronization overhead and steady-state cache footprint.
- **Verification:** concurrent first-hit stress test across locales/keys; cache-key isolation tests (auth/locale/version); eviction and expiry tests; cold-cache vs. warm-cache workload shapes.

---

## 6. Flat Pointer-Free Layouts, Pooling & Fast Scanners

### Flat / Packed Layouts
- **Use when:** profiling shows costly reference scanning or cache misses from nested collections.
- **Avoid when:** the domain grows with frequent mid-array inserts/deletes, or narrow numeric fields risk silent overflow.
- **Required invariants:** backing storage is genuinely reference-free if aiming to skip GC scanning; enforce explicit bounds/overflow checks and fallback paths above representation limits.
- **Verification:** boundary tests at `limit - 1`, `limit`, `limit + 1`; compare live bytes and collector CPU where applicable.

### Buffer / Object Pooling
- **Use when:** high-frequency temporary buffers cause measurable allocation/GC pressure and lifetimes are strictly scoped to one call.
- **Avoid when:** retained pool capacity inflates RSS more than GC savings justify, or pooled storage might escape to callers who can mutate or retain it.
- **Required invariants:** strict ownership transfer; cap maximum retained buffer size before returning to pool; never publish slices or result objects backed by pooled/shared memory if callers may mutate them.
- **Verification:** race/aliasing tests confirming returned buffers cannot corrupt published responses; RSS check under spiky payload sizes.

### Replacing Hot Regexes / Parsers
- **Use when:** parsing still dominates a hot path after reusing compiled patterns, avoiding repeated parses and trying standard library options. Check the engine's complexity guarantees before assuming backtracking.
- **Avoid when:** the pattern is cold, complex and maintainable only as a regex, or exact semantics cannot be proven equivalent.
- **Required invariants:** preserve the original engine's exact case-folding, word-boundary (ASCII `\b` vs Unicode), whitespace (`\s` vs NBSP), invalid-UTF-8 and replacement semantics.
- **Verification:** differential tests comparing new scanner against the original regex across ASCII, non-ASCII/extended Unicode, punctuation, NBSP, empty and malformed inputs.

---

## 7. Boundary Optimizations (Database, HTTP/SSR, Frontend)

- **Database & ORM access:** inspect actual execution plans (`EXPLAIN ANALYZE`), not guesses. Fix recurring antipatterns first: N+1 queries, redundant queries, over-fetching unused columns/rows, missing keyset pagination/indexes and inefficient in-app aggregation. Batch sequential round-trips before adding parallel reads; preserve snapshot semantics and size pools from measured waits and saturation.
- **Fan-out & distributed calls:** tail risk compounds sharply toward 1 with fan-out (`1 - (1 - p)^k`: 100 calls against a 1% slow outlier hit the tail ~63% of the time). Reduce fan-out, bound queues and trace the true causal critical path before optimizing leaf CPU.
- **HTTP & serialization:** avoid repeated parsing, encoding and copies before adding fast paths. Preserve exact escaping, routing, validators and content negotiation.
- **Frontend:** measure forced layouts and main-thread stalls. Skip redundant writes before scheduling work on a later frame; include the resulting delay to visible output.

---

## 8. Runtime Diagnostics

| Suspected cost | Measure | Distinguish from |
| --- | --- | --- |
| CPU | Sample stacks and count calls per operation | Blocked time, scheduler delay, throttling |
| Managed memory | Allocation rate, collector CPU, live roots and retained paths | Reserved heap capacity |
| Explicit ownership | Allocation profiles, owner counts and destruction latency | Fragmentation, deferred reclamation |
| Contention | Lock waits, queue depth, event-loop delay and worker utilization | Slow downstream calls |
| Storage | Actual plans, rows scanned vs. returned, spills and round-trips | Pool waits and decoding |
| Rendering | Input-to-paint trace, layout passes and blocking tasks | Work deferred beyond the timing boundary |

---

## 9. Concise Language & Runtime Traps

| Runtime | Recurring traps to verify |
| --- | --- |
| **C / C++ / Native** | Libc `sprintf`/`sscanf` dominate per-number loops vs. manual integer conversion/`strtod`, but byte-exact float contracts forbid custom formatters unless bit-identical; fixed stack buffers must keep arbitrary-length dynamic fallbacks; custom allocator hooks must stay balanced on injected failure paths; keep an untouched-path control for separate-binary layout shifts; separate sanitizer runs from clean timings. |
| **Rust** | `FnMut` closures cannot yield `&mut` borrows from captured `&mut` collections (keep default scan on cold `_mut` paths or write a custom iterator); `no_std` requires `alloc`; tightening trait-impl generic bounds (e.g. adding `Eq + Hash`) is a compile-time contract change; switching scan → derived index changes iteration order (canonicalize oracles); isolated disassembly can differ from monomorphized callers; use final release/LTO flags for clean timings. |
| **Go** | Iterator closures (`iter.Seq`), varargs slices and per-match maps/slices escape to heap in hot loops; drain lazy iterators and replay precomputed streams to isolate stages; compare write frames and error boundaries, not just final bytes; place benchmark fixtures under `testdata/` so they do not break `go test ./...` package discovery; separate allocation rate from retained live heap. |
| **Python / Interpreted** | Memoization decorators (`lru_cache`) hide cold/unique cost in repeated microbenchmarks, retain keys/results until eviction, and raise incidental `TypeError` on unhashable `Sequence` inputs (`list`); check partial/suffix reuse after edits; neutralize `NO_COLOR`/`FORCE_COLOR`/terminal env vars; assert resolved module paths (`__file__`) in dual-tree subprocess harnesses; instrumenting (`cProfile`) and high-frequency Python profilers (`pyinstrument`) can inflate totals 2–3× (relative shares only). |
| **JavaScript / V8** | Reassociating floating-point math can shift last-bit scores and tie order; never pool/share result objects returned directly to callers who may mutate them; hoist per-item option literals and `forEach` callbacks out of hot loops; typed-array OOB reads return `undefined`; isolate fresh-process startup/JIT variance from same-process carryover; report source diffs separately from rebuilt bundle artifacts (`dist/*`). |
| **DB / ORM** | Developer microbenchmarks rarely catch query-plan flips; verify real plans and row counts under production-like cardinality and skew, not empty tables. |

## Canonical References

- McSherry, Isard & Murray, *Scalability! But at what COST?* (USENIX HotOS 2015) — [PDF](https://files.usenix.org/s3fs-public/cdn/hotos15-paper-mcsherry.pdf).
- Curtsinger & Berger, *Coz: Finding Code that Counts with Causal Profiling* (ACM SOSP 2015) — [ACM DL](https://dl.acm.org/doi/10.1145/2815400.2815409).
- Yang et al., *FIFO Queues are All You Need for Cache Eviction (S3-FIFO)* (ACM SOSP 2023) — [ACM DL](https://dl.acm.org/doi/10.1145/3600006.3613147); *A Large-Scale Analysis of Hundreds of In-Memory Cache Clusters* (USENIX OSDI 2020) — [PDF](https://usenix.org/system/files/osdi20-yang.pdf).
- Dean & Barroso, *The Tail at Scale* (ACM CACM 2013) — [ACM DL](https://dl.acm.org/doi/fullHtml/10.1145/2408776.2408794).
- Jin et al., *Understanding and Detecting Real-World Performance Bugs* (ACM PLDI 2012) — [ACM DL](https://dl.acm.org/doi/10.1145/2254064.2254075).
- Yang et al., *How Not to Structure Your Database-Backed Web Applications* (ICSE 2018) — [NSF PAR](https://par.nsf.gov/biblio/10067547-how-structure-your-database-backed-web-applications-study-performance-bugs-wild).
