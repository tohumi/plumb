# Independent Adversarial Audit Reference

Run this audit on high-risk, derived-index or cross-cutting optimizations using a **fresh read-only context** (distinct from the author) and **fresh post-integration profiles**.

## Audit Mandate

1. Read the full diff (`baseline -> integrated revision`) alongside the behavioral contract and equivalence oracle.
2. Trace every modified representation through producers, dispatch, persistence, caches and consumers.
3. Check the **Agent-Specific Audit Traps**, **Derived-Index Mutation Checklist** and **Nine Failure Dimensions** below.
4. For every suspected defect, construct the **smallest failing input, edit sequence, or concurrency interleaving**. Report exact `file:line`, trigger, user/runtime impact and minimal correction. Separate verified findings from open questions. Speed is not evidence of correctness.
5. Give a separate **keep/remove verdict** even if the diff is correct. Do not label maintenance cost a correctness defect.

## Self-Inflicted Complexity

- Which measured budget fails without the layer? Compare against the simplest correct path **after** cheap fixes (and a competent single-threaded baseline for parallelism/sharding), not just the old revision. Include call frequency, absolute end-to-end delta, noise, diff size and ongoing obligations.
- Which parity bugs, invalidation exceptions or lifetime tests exist only because of the new representation? Trace them to the layer. If removing it preserves the oracle and meets budget, recommend deletion over another patch. If evidence is missing, request the smallest comparison, not a more elaborate implementation.
- Identify business rules and guarantees that must survive removal. Keep tests for those behaviors. If the layer is necessary, require the applicable checks below; deleting tests alone never simplifies the design.

---

## Semantic Disagreement Branch

Existing unit suites frequently stay green while a differential oracle catches observable divergence (for example, removing a memoization decorator turns an incidental `TypeError` on a type-compatible but unhashable input into normal output). When the oracle disagrees with baseline behavior:

1. **Minimize:** reduce the divergence to the smallest standalone reproducer.
2. **Classify:** label whether baseline behavior is a **documented contract** or an **incidental implementation artifact**.
3. **Halt transparent-change claims:** do not ship a behavior change disguised as a transparent optimization, and do not automatically codify an accidental exception as permanent policy.
4. **Escalate separately:** hand the reproducer to the API owner to resolve the intended contract change in its own change, independent of the performance decision.

---

## Agent-Specific Audit Traps

Empirical studies of AI coding agents show recurring failure modes that ordinary unit tests miss. Explicitly verify each:

| Trap | What to check | Audit action |
| --- | --- | --- |
| **Static-only complexity claims** | Speedups argued from Big-O ("`O(n²) → O(n)`") or code reading without runnable timings | Reject the speedup claim until measured end to end on representative inputs |
| **Workload overfitting** | Hardcoded shapes, lengths, types, magic thresholds or branches tailored only to benchmark fixtures | Test on unseen/varied input shapes and sizes outside the tuning set |
| **Cross-run caching & harness loopholes** | Memoization leaking across supposedly independent benchmark trials, stack/harness introspection, or patched timers | Inspect cache reset boundaries and evaluator/timer integrity across fresh processes |
| **Blocking → async rewrite bugs** | Ordering regressions, dropped/reordered errors, swallowed cancellations or unfair starvation in async conversions | Trace error propagation, cancellation and interleavings exhaustively; treat as high-risk |
| **Sweeping consolidations & microbench blind spots** | Merging many modules/services at once, or relying only on microbenchmarks that miss query-plan flips or downstream stalls | Require full build/startup verification and end-to-end workload/plan checks |

---

## Derived-Index Mutation Checklist

Whenever a change introduces or modifies a derived index (e.g. adjacency lists, reverse maps, secondary lookups), verify all five items:

1. **Mutator inventory:** enumerate every write callsite (`insert`, `update`, `remove`, `clear`, `swap`, bulk load, deserialization) and confirm each updates every derived structure.
2. **Delete-last → empty transition:** remove the final entry of a bucket/group and verify no dangling empty containers, stale counts or ghost keys remain.
3. **Self-loops, duplicates & parallel keys:** test entries referencing the same owner twice or multiple entries sharing endpoints/keys; deleting one must not remove or double-mutate the other.
4. **Remove-then-requery & idempotency:** delete an entry, immediately query every indexed view, and delete the same key a second time.
5. **Per-mutation canonical oracle:** compare canonicalized semantic projections against the unindexed reference **after each mutation step**, not only at the end.

---

## Nine Failure Dimensions

Evaluate every dimension applicable to the change:

| Dimension | Adversarial cases to construct |
| --- | --- |
| **Incremental correctness** | Empty -> nonempty -> empty transitions; last item removed from a group; duplicate input keys; deletion; rename; reordered input; global metadata/voting flips across groups; archived/inactive references |
| **Ownership & lifetime** | Shared backing storage across mixed lifetimes; cycles reachable from live roots (or in ref-counted runtimes); retained pooled buffers; leaked file/DB/socket handles; unbounded cache cardinality |
| **Concurrency** | Simultaneous first-use of lazy initializers across locales/keys; stale readers on superseded snapshots; context cancellation mid-compute; invalidation racing with computation; failed publication rollback |
| **Stateful & distributed systems** | Duplicate or out-of-order delivery; retries under partial failure; transaction rollback; lost updates; concurrent writers; consumer dispatch mismatches |
| **Representation & limits** | Integer overflow/narrowing; sparse or negative IDs; page/word/cap boundaries (`N - 1`, `N`, `N + 1`); malformed/invalid UTF-8; locale and Unicode case/boundary semantics |
| **Cache correctness** | Cross-tenant or cross-auth leakage; missing key dimension (locale, query, `Vary`, version); scheduled/time-based expiry; eviction races; negative caching; cold-cache stampedes |
| **Build & pipeline parity** | Missing transitive dependency; deleted source leaving stale artifact; corrupted/stale cache entry; concurrent builders; mid-flight interruption; clean-build vs incremental output diff |
| **Frontend & SSR** | HTML/URL/JSON escaping drift; SSR vs client hydration mismatch; out-of-order async responses overwriting newer state; event-ordering regressions; repeated forced layout |
| **Operational behavior** | Overload and slow dependencies; backpressure; bounded queues; recovery from cold/corrupt state; forward/backward rollback compatibility with schema changes |

---

## Semantic Equivalence Oracle (Not Blind Deep-Equal)

Compare **observable semantic projections** between the candidate and the reference (cold build / unoptimized path), never raw pointer graphs:
- Pointer identity, allocator slab layout, internal row/dense IDs, unordered map traversal order (when unspecified), lazy memoization state and build timestamps may legitimately differ.
- Observable outputs must match: sorted item IDs (including contractual tie-breaks), search/filter results and counts, facets/aggregates (including cleared zero-count states), rendered bytes/escaped strings, write/error boundaries, HTTP status/headers/cache validators, error classes, and side effects.
- Where snapshots promise immutability, compare the prior snapshot's semantic projections before and after an incremental update.

---

## Sound Memory-Retention & Lifecycle Test Recipes

Naive GC tests often pass falsely because the compiler drops the newest generation before collection runs, or because probing only a top-level root misses retained child buffers.

### Rules for any retention test
1. **Keep the newest generation live** across collection and assertions. Use the runtime's liveness barrier or an observable read after the last probe.
2. **Probe both superseded owners and representative child allocations** whose survival would prove a leak, excluding intentionally shared objects.
3. **Include a positive control** checking final observable behavior against the reference implementation so dead-code elimination cannot optimize the state away.
4. **Distinguish memory metrics:** live reachable bytes vs allocator-reserved capacity vs fragmentation vs eventual reclamation. Track retained heap growth across increasing generation counts (`N`, `2N`, `4N`) at fixed logical cardinality where supported.

### Adversarial sequences for shared generations

Use each sequence that matches the retained design. Run long enough to distinguish sustained growth from delayed reclamation.

1. **Alternating connected-entity mutations:**
   - Start with `current = buildInitial()`.
   - Alternate mutations across connected entities (`A -> B -> A -> B`) that share groups/indexes, keeping only `current` reachable.
   - Verify superseded generations and obsolete group/index allocations become reclaimable while `current` stays live.
2. **Mixed-lifetime backing storage (long-lived + growing key):**
   - Each generation inserts a new permanent small key and mutates one growing key. Account for the expected increase in live data.
   - Probe early backing allocations of the growing key.
   - Confirm permanent survival of the unique keys does **not** pin superseded backing storage of the growing key.

### Runtime caveats
- **Tracing collectors:** weak references do not promise immediate reclamation. Probe distinct allocations, not tiny objects packed into shared blocks. Pair probes across collection cycles with live-heap trends.
- **Deterministic ownership:** hold only weak probes to superseded entries. After the last strong owner releases them, verify that probes cannot reacquire them. Keep the current generation live past the assertions.
- **Timing:** use comparable production settings for final measurements of all paths. Separate cold starts from warmed samples so compilation and CPU frequency changes do not bias comparisons.

## Canonical References

- Peng et al., *How Do Agents Perform Code Optimization?* (2025) — [arXiv:2512.21757](https://arxiv.org/html/2512.21757v1); Peng, Calvo et al., *How Do Coding Agents Optimize Software and Report Performance Validation?* (2026) — [arXiv:2610.03969](https://arxiv.org/html/2610.03969v1).
- *OAK-Forge: Measuring and Mitigating Verdict Errors in AI-Infrastructure Agents* (2026) — [arXiv:2612.09760](https://arxiv.org/html/2612.09760v1).
- *SWE-fficiency* (2025) — [arXiv:2511.06090](https://arxiv.org/html/2511.06090v3).
- *Benchmarking Coding Agents for System-Level Performance Optimization* (2026) — [arXiv:2610.29695](https://arxiv.org/html/2610.29695).
- *From Code Changes to Slowdowns: Performance Regressions in Open-Source Database Kernels* (2026) — [arXiv:2611.36905](https://arxiv.org/html/2611.36905v1).
