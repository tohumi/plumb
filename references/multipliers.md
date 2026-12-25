# Finding removable work

Measure caller time, counts and bytes. Profile separately. Fewer instructions, cycles, allocations or deopts **never waive a wall-time gate**.

## Native starting points

| Stack | Target a representative operation |
| --- | --- |
| Go | `go test -run '^$' -bench '^BenchmarkParse$' -benchmem -cpuprofile cpu.out -memprofile mem.out ./parser` (substitute **one** package/benchmark); `go tool pprof -top -cum cpu.out`, `go tool pprof -top -alloc_objects mem.out`. Inspect escapes with `go build -gcflags=-m`. |
| JS / TS | `node --cpu-prof bench.mjs`, `--heap-prof`. On [history flips](verification.md#freeze-the-experiment) trace separately: `node --trace-opt --trace-deopt bench.mjs`; align tier/OSR events with both time series. Off-path edits can matter. |
| Python | `python3 -m cProfile -s cumtime bench.py`; compare `tottime`; `tracemalloc` snapshots describe surviving traced allocations, not all churn. |
| Rust / C / C++ | Profile optimized builds with symbols via `perf record -g` / `samply`; inspect allocation stacks via `dhat` / `heaptrack`. Don't time instrumented builds as production. |
| SQL | `EXPLAIN (ANALYZE, BUFFERS)` **executes** the query: use a disposable snapshot. Count calls, rows visited, reads, spills and materialization. |

## Runtime patterns

| Signal | Cheapest experiment | What can defeat it |
| --- | --- | --- |
| Reset scales with capacity | Represent the default implicitly; touch only changed entries | Dense writes, stale generations, first read, eventual flush |
| Most groups are uniform | Prove skip/all at group level; exact fallback for mixed groups | Classification cost, boundary errors, all-mixed input |
| Workers contend over independent outputs | Give each output one writer; measure handoff and merge | Skew, ordering, cancellation, reuse before readers finish |
| Calls greatly outnumber distinct plans | Resolve once per stable scope before considering a shared cache | Changed options, callbacks, invalidation, memory and cold misses |

- **Passes & scanning:** record presence on a required pass; skip only if absence proves no effects. Try cursors, bulk runs or first-byte filters with fallback. Check long misses, dense hits, Unicode, malformed and boundary cases. Sticky JS regexes change anchoring and `lastIndex`, not backtracking. Isolate re-entry.
- **Representation:** delete intermediates; try spans, packed storage or pre-sizing. Check ownership, nil/empty, aliasing, overflow, retention, getters/proxies and sparse inputs. Guard tiny and no-benefit callers. If bundled edits reverse a gain, compare original, X, Y and both on that caller; positive `T11−T10−T01+T00` means extra joint cost. Confirm the bundle.
- **Multiplier & indexing:** vary total vs touched state or calls vs distinct plans [independently](verification.md#counterfactuals). Sweep `N, 2N, 4N` on suspected growth. Over one realistic lifetime, add an index only if `Q × (scan − lookup) > build + W × update + invalidation` in common time units plus required saving (a fresh CLI rebuilding per run may have `Q=1`).
- **Boundaries:** batch shared DB/HTTP/IPC or worker setup. Preserve order, missing values, isolation, cancellation and partial failure. Check skew.

## Layer ablation

Skip the cache, worker pool, index or abstraction at the caller. Compare with a competent direct path across realistic sizes, hit rates, writes, misses and contention. Include setup, invalidation, queueing, GC and peak/retained memory. Bound entries **and** bytes; key every output dimension including tenant, permissions, locale and options. Prefer deleting a layer that creates the defects it has to repair, **only if** [COST and final confirmation](../SKILL.md#4-cost-eligibility-before-simplicity) still pass.

## Pipeline proof gate

Before editing, freeze `event + evaluated SHA | required check/source | OS/arch/runtime | test IDs and assertions | artifacts | input/producer provenance | effective permissions and sensitive resources`. Map script chains and the actual `needs`/matrix graph, including reusable workflows. Apply the [closed-world rule](prune.md) to every proposed deletion. Unknown consumers or equivalence gaps mean **keep the work**.

1. **Statuses:** distinguish a filtered workflow (required check can stay pending) from a skipped job (can count as success). Preserve stable unique required names and expected source across ruleset migrations. Include `merge_group` when queued. A required aggregator must run after failures (`if: always()`), depend directly on each obligation or verified sub-gate and explicitly reject missing, failed, canceled or unexpected skips. Check the expected matrix cells, not just a green parent. Audit `continue-on-error`, `fail-fast` and default success conditions. Never let the candidate decide its own coverage unchecked.
2. **Scope:** affected-only requires complete event-specific base/head history and transitive consumers. PR and push diffs differ; path lists can truncate. Include deletions, renames, shared config, workflows, lockfiles, generators and toolchains. Ambiguity → full run. Prove behavior on docs-only, mixed, large-diff, fork and merge-queue events.
3. **Platform and setup:** collapse a duplicate only after proving equivalent inputs, effects and outputs. Check case, line endings, paths, permissions, symlinks, optional dependencies, native loading and shell differences. Install hooks may generate types/assets. Never omit a platform contract or skip lifecycle scripts based on a job label.
4. **Parallelism:** compare executed test-ID **multisets per configuration**, skip/xfail status, coverage merge and assertions. Reject missing or empty shards. Balance by duration, cap nested workers and isolate ports, state and temp paths. Require bounded readiness, explicit child waits, exit propagation and cleanup. Bash `pipefail` doesn't supervise background children or PowerShell native exits.
5. **Artifacts:** build once only for compatible consumers. Bind to an authorized, verified producer, source SHA, target and configuration. Verify contents, executable modes, hidden files, signatures, native loading and installed-package smoke after transfer. ZIP can strip modes. Compare the clean generated tree including staged and untracked files, not just `git diff`.
6. **Caches:** separate dependency downloads from executable outputs. Include relevant source/generated inputs, patches, flags, location, compiler/SDK, OS, arch, ABI and lockfile. Reject missing key inputs (`hashFiles` can be empty); a prefix restore is not an exact hit. Verify cold miss, exact hit, stale/partial restore and invalidation. Never cache login state, sensitive env vars or indiscriminate tool homes.
7. **Provenance and cancellation:** pin reviewed actions to full SHAs. Isolate PR code and artifacts from jobs with sensitive env vars, elevated access, internal runners or shared release state, including follow-ups. Scope concurrency by workflow and PR/ref; cancel only superseded, interruptible work, never signing/publishing. Test cleanup and the next clean run.

Run [negative probes](bug-hunting.md#pipeline-probes) in isolated nonpublishing runs and [measure the remote gate](verification.md#remote-ci). A faster green icon without equivalent obligations is a failure.
