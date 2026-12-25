# Finding removable work

Measure the integrated caller before and after. Record counts and bytes as well as elapsed time; profile separately from confirmation. A flat CPU profile does not diagnose the cause.

## Native starting points

| Stack | Target a representative operation |
| --- | --- |
| Go | `go test -run '^$' -bench '^BenchmarkParse$' -benchmem -cpuprofile cpu.out -memprofile mem.out ./parser` (substitute **one** package/benchmark); `go tool pprof -top -cum cpu.out`, `go tool pprof -top -alloc_objects mem.out`. Inspect escapes with `go build -gcflags=-m`. |
| JS / TS | `node --cpu-prof bench.mjs`, `node --heap-prof bench.mjs`; check JIT/deopts separately with `--trace-deopt`. A heap-used delta isn't allocation volume. |
| Python | `python3 -m cProfile -s cumtime bench.py`; compare `tottime`; `tracemalloc` snapshots describe surviving traced allocations, not all churn. |
| Rust / C / C++ | Profile optimized builds with symbols via `perf record -g` / `samply`; inspect allocation stacks via `dhat` / `heaptrack`. Don't time instrumented builds as production. |
| SQL | `EXPLAIN (ANALYZE, BUFFERS)` **executes** the query: use a disposable snapshot. Count calls, rows visited, reads, spills and materialization. |

## Runtime patterns

- **Repeated passes:** record feature presence while already visiting inputs. Skip only if absence proves the pass has no effects; update flags when earlier passes create features. Fuse passes only if read/write order and intermediate observations permit it.
- **Dispatch and scanning:** use a cursor, bulk plain runs and a first-byte candidate set with a full fallback. Check Unicode, malformed input and boundary semantics. JS sticky regexes change anchoring and `lastIndex`, not internal backtracking. Isolate re-entrant state. Benchmark long plain input as well as dense matches.
- **Representation:** remove intermediate generic trees or formatting; try typed spans, flat backing stores, pre-sizing or geometric growth. Preserve nil vs empty, ownership, aliasing, overflow and lifetime. A tiny view can pin a huge buffer. JS getters, proxies, subclasses and sparse arrays make read order observable; prototype checks aren't proof.
- **Multiplicative work:** sweep `N, 2N, 4N, 8N`, then vary state size and touched subset independently. Count rescans vs required output; use [controlled rectangles](verification.md#counterfactuals). Try a per-frame failed-search index or one lookup table per batch; measure the crossover, including construction and tiny cases.
- **Boundary tax:** batch DB/HTTP/IPC or worker dispatch by shared setup. Preserve result ordering, missing values, isolation, cancellation and partial-failure behavior. Verify skewed batches don't strand a slow worker.

## Layer ablation

Bypass the cache, worker pool, index or abstraction at the caller. Compare with a competent direct path across realistic sizes, hit rates, writes, misses and contention. Include setup, invalidation, queueing, GC and peak/retained memory. Bound entries **and** bytes; key every output dimension including tenant, permissions, locale and options. Prefer deleting a layer that creates the defects it has to repair, **only if** [COST and final confirmation](../SKILL.md#4-cost-eligibility-before-simplicity) still pass.

## Pipeline proof gate

Before editing, freeze `event + evaluated SHA | required check/source | OS/arch/runtime | test IDs and assertions | artifacts | trust level`. Map script chains and the actual `needs`/matrix graph, including reusable workflows. Apply the [closed-world rule](prune.md) to every proposed deletion. Unknown consumers or equivalence gaps mean **keep the work**.

1. **Statuses:** distinguish a filtered workflow (required check can stay pending) from a skipped job (can count as success). Preserve stable unique required names and expected source across ruleset migrations. Include `merge_group` when queued. A required aggregator must run after failures (`if: always()`), depend directly on each obligation or verified sub-gate and explicitly reject missing, failed, canceled or unexpected skips. Check the expected matrix cells, not just a green parent. Audit `continue-on-error`, `fail-fast` and default success conditions. Never let the candidate decide its own coverage unchecked.
2. **Scope:** affected-only requires complete event-specific base/head history and transitive consumers. PR and push diffs differ; path lists can truncate. Include deletions, renames, shared config, workflows, lockfiles, generators and toolchains. Ambiguity → full run. Prove behavior on docs-only, mixed, large-diff, fork and merge-queue events.
3. **Platform and setup:** collapse a duplicate only after proving equivalent inputs, effects and outputs. Check case, line endings, paths, permissions, symlinks, optional dependencies, native loading and shell differences. Install hooks may generate types/assets. Never omit a platform contract or skip lifecycle scripts based on a job label.
4. **Parallelism:** compare executed test-ID **multisets per configuration**, skip/xfail status, coverage merge and assertions. Reject missing or empty shards. Balance by duration, cap nested workers and isolate ports, state and temp paths. Require bounded readiness, explicit child waits, exit propagation and cleanup. Bash `pipefail` doesn't supervise background children or PowerShell native exits.
5. **Artifacts:** build once only for compatible consumers. Bind artifact identity to trusted producer, SHA, target and configuration. Verify contents, executable modes, hidden files, signatures, native loading and installed-package smoke after transfer. ZIP can strip modes. Compare the clean generated tree including staged and untracked files, not just `git diff`.
6. **Caches:** separate dependency downloads from executable outputs. Include relevant source/generated inputs, patches, flags, location, compiler/SDK, OS, arch, ABI and lockfile. Reject missing key inputs (`hashFiles` can be empty); a prefix restore is not an exact hit. Verify cold miss, exact hit, stale/partial restore and invalidation. Never cache credentials or indiscriminate tool homes.
7. **Trust and cancellation:** keep tokens minimal, isolate fork PRs, pin trusted actions and never execute untrusted PR code or artifacts in privileged follow-ups. Scope concurrency by workflow and PR/ref; cancel only superseded, interruptible work, never signing/publishing. Test cleanup and the next clean run.

Run [negative probes](bug-hunting.md#pipeline-probes) in isolated nonpublishing runs and [measure the remote gate](verification.md#remote-ci). A faster green icon without equivalent obligations is a failure.
