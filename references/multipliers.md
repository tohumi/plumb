# Finding removable work

Measure caller time, counts and bytes. Profile one resource per run in isolated scratch builds. Fewer instructions, cycles, allocations or deopts **never waive a wall-time gate**.

## Multiplier taxonomy

Hold useful output fixed and vary one axis (`N, 2N, 4N`). Check slope `b1 = log₂(W(2N)/W(N))`, `b2 = log₂(W(4N)/W(2N))` (constant startup hides growth; shift the range and randomize size order). For separable elapsed share `f` sped up `r`×, best case is `1/(1-f+f/r)` — even deleting 30% of elapsed time yields at most 1.43×.

| Multiplier (measure work / useful) | Isolate axis | First removal to try | Required counterexample |
| --- | --- | --- | --- |
| Visits, passes, comparisons per result | Unrelated state `N`, depth `D`, queries `Q` | Fuse with mandatory pass, cursor, early group proof, touched-only reset | Dense hits, mixed group, all-miss, malformed/UTF-8 split, overflow, required callbacks |
| Plans, parses, lookups per distinct key | Fixed `Q`; vary distinct keys `K=1..Q`, writes `W` | Resolve once per stable scope before indexing or caching | `K=Q`, single query (`Q=1`), writes, cold CLI, tenant/options, negative lookup, stale state |
| Objects and allocated/copied bytes per output byte | Payload length, fan-out, lifetime, chunks | Direct writer, span/view, pre-size, drop intermediate representation | Tiny, alias/mutate, sparse/getter, reused backing buffer, pinned large owner, mid-write error |
| Syscalls, round trips, queries per transaction | Rows at fixed output, RTT, fetch size | Bulk call, prepared statement, join, coalesced I/O | Ordering, locks, isolation, partial failure, cancellation, sparse page, spills |
| Blocked critical ns per op; retries per commit | Skew, independent keys, concurrency, fixed arrivals | One writer per output, move work out of lock, bounded handoff | Single-thread, one hot key, fairness, cancellation, false sharing, queue blowup |
| Rebuilds, fixture starts, transfers per change | No-op, leaf, shared header/module, clean, miss | Narrow invalidation, hoist safe setup, duration-balanced shards | Changed generator/toolchain, missing helper, dirty incremental state, platform matrix |

- **Indexing & caching threshold:** over one realistic lifetime, add an index or cache only if `Q × (scan − lookup) > build + W × update + invalidation` in common time units plus required saving (a fresh CLI rebuilding per run may have `Q=1`).
- **Memory as a first-class objective:** freeze metric and phase — allocated bytes/op (churn), high-water RSS/working set across the full process tree (capacity), or live bytes after quiescence over fixed-cardinality replacement cycles (retention). For a memory target prove a useful resource drop plus time non-inferiority; never convert bytes into invented ns.
- **Bundled edits:** if combined edits reverse a gain, compare original, X, Y and both on the caller (`T11 − T10 − T01 + T00 > 0` indicates extra joint cost). Confirm the final bundle.

## Worked example — NDJSON fragmentation

Use the same 4,096-byte record, including its newline, for every run. Prepare equal chunks before measuring. In the [CanvasTTY comparison](https://github.com/tohumi/plumb/issues/1), count bytes copied inside the reader via `Buffer.concat`, `Buffer.from(Buffer)` and `Buffer.copy`. Verify the full 4,095-byte output on both revisions before comparing counts.

| Chunks | Baseline bytes copied | Candidate bytes copied | Bytes saved |
| ---: | ---: | ---: | ---: |
| 1 | 0 | 0 | 0 |
| 2 | 6,144 | 6,143 | 1 |
| 128 | 524,256 | 8,159 | 516,097 |

With two chunks the baseline copies 2,048 bytes and then concatenates 4,096. The candidate saves just the newline. At 128 chunks, growing a buffer avoids repeatedly copying the accumulated prefix. Report the saving for heavily fragmented records and keep the one- and two-chunk controls. Elapsed time still needs separate measurement.

## Native starting points

| Stack | Representative command (isolated scratch build) | Read / distrust |
| --- | --- | --- |
| Rust | `CARGO_PROFILE_RELEASE_DEBUG=line-tables-only cargo build --release`; `samply record ./target/release/app input`; Criterion `--profile-time 5`. | Repeated `Vec` growth, `clone`/`format`/`collect`, reparse, drops. Don't time instrumented builds as production; Callgrind counts simulated work, not caches/wall. |
| C / C++ | Optimized build with `-g` (and frame pointers where available): `perf record -F 99 -g --call-graph fp -- ./app input`; `perf report --stdio`; `heaptrack` separately. | Inclusive call sites, `memcpy`, allocator, dispatch, lock waits. Check lost samples and counter multiplexing (`time-running` vs `enabled`). |
| Go | `go test -run '^$' -bench '^BenchmarkParse$' -benchtime=3s -benchmem -cpuprofile cpu.out -memprofile mem.out ./pkg`; `go tool pprof -top -cum cpu.out` and `-alloc_objects` / `-alloc_space` / `-inuse_space`; `go build -gcflags=-m`. | Isolate one package; separate allocation count, churn bytes and live survivors; inspect mutex/block profiles separately. |
| Python | `py-spy record --rate 99 -o cpu.svg -- python3 bench.py`; fallback `python3 -m cProfile -s cumtime bench.py`; separate `python3 -X tracemalloc=10` snapshots. | `cProfile` distorts short Python calls; `tracemalloc` diffs show survivors, not all churn; include GC if production pays it. |
| JS / TS | `node --cpu-prof --cpu-prof-interval=1000 bench.mjs`; `--heap-prof` separately; `--trace-opt --trace-deopt --trace-gc` on [history flips](verification.md#freeze-the-experiment). | Align tiering/deopt, GC and shape changes with early/late series; heap profiles miss some external buffers. |
| SQL / SQLite | SQLite: `EXPLAIN QUERY PLAN ...` plus `.stats on` / `.scanstats on` on matched params. Postgres: `EXPLAIN (ANALYZE, BUFFERS) ...` on a disposable snapshot. | `EQP` shows plan, not visits (`TEMP B-TREE` and nested loops signal extra work); `ANALYZE` executes. Count round trips, rows read/returned, spills and commits. |

## Layer ablation

Skip the cache, worker pool, index or abstraction at the caller. Compare with a competent direct path across realistic sizes, hit rates, writes, misses and contention. Include setup, invalidation, queueing, GC and peak/retained memory. Bound entries **and** bytes; key every output dimension including tenant, permissions, locale and options. Prefer deleting a layer that creates the defects it has to repair, **only if** [COST and final confirmation](../SKILL.md#4-cost-eligibility-before-simplicity) still pass.

## Pipeline proof gate

Before editing, freeze `event + evaluated SHA | required check/source | OS/arch/runtime | test IDs and assertions | artifacts | input/producer provenance | effective permissions and sensitive resources`. Map script chains and the actual `needs`/matrix graph, including reusable workflows. Apply the [closed-world rule](prune.md) to every proposed deletion. Unknown consumers or equivalence gaps mean **keep the work**.

- **Rank cuts by gate seconds recoverable (`T_gate − T'_gate`), not slow-job seconds:** backtrack from the last required job through binding parents to release; halving a slow job stops paying as soon as a parallel branch takes over. With scarce runners, replay ready jobs against finite pool capacity — sharing a build behind a transfer barrier can win on 1 runner and lose on 2.
- **Cache break-even:** compare no-cache `C` to `h·H + (1−h)·M` (same seconds/dollars; `H` includes lookup/restore/decompress/validation/residual work/post; `M` includes lookup/clean work/archive/upload/eviction/post). For `M > H`, require `h > (M − C) / (M − H)`. Model fallback prefix restore as a separate state, not an exact hit; post-save steps still hold the runner.

1. **Statuses:** distinguish a filtered workflow (required check can stay pending) from a skipped job (can count as success). Preserve stable unique required names and expected source across ruleset migrations. Include `merge_group` when queued. A required aggregator must run after failures (`if: always()`), depend directly on each obligation or verified sub-gate and explicitly reject missing, failed, canceled or unexpected skips. Check the expected matrix cells, not just a green parent. Audit `continue-on-error`, `fail-fast` and default success conditions. Never let the candidate decide its own coverage unchecked.
2. **Scope:** affected-only requires complete event-specific base/head history and transitive consumers. PR and push diffs differ; path lists can truncate. Include deletions, renames, shared config, workflows, lockfiles, generators and toolchains. Ambiguity → full run. Prove behavior on docs-only, mixed, large-diff, fork and merge-queue events.
3. **Platform and setup:** collapse a duplicate only after proving equivalent inputs, effects and outputs. Check case, line endings, paths, permissions, symlinks, optional dependencies, native loading and shell differences. Install hooks may generate types/assets. Never omit a platform contract or skip lifecycle scripts based on a job label.
4. **Parallelism:** compare executed test-ID **multisets per configuration**, skip/xfail status, coverage merge and assertions. Reject missing or empty shards. Balance by duration (longest indivisible fixture group to lightest shard), cap nested workers and isolate ports, state and temp paths. Require bounded readiness, explicit child waits, exit propagation and cleanup. Bash `pipefail` doesn't supervise background children or PowerShell native exits.
5. **Artifacts:** build once only for compatible consumers. Bind to an authorized, verified producer, source SHA, target and configuration. Verify contents, executable modes, hidden files, signatures, native loading and installed-package smoke after transfer. ZIP can strip modes. Compare the clean generated tree including staged and untracked files, not just `git diff`.
6. **Caches:** separate dependency downloads from executable outputs. Include relevant source/generated inputs, patches, flags, location, compiler/SDK, OS, arch, ABI and lockfile. Reject missing key inputs (`hashFiles` can be empty); a prefix restore is not an exact hit. Verify cold miss, exact hit, stale/partial restore and invalidation. Never cache login state, sensitive env vars or indiscriminate tool homes.
7. **Provenance and cancellation:** pin reviewed actions to full SHAs. Isolate PR code and artifacts from jobs with sensitive env vars, elevated access, internal runners or shared release state, including follow-ups. Scope concurrency by workflow and PR/ref; cancel only superseded, interruptible work, never signing/publishing. Test cleanup and the next clean run.

Run [negative probes](bug-hunting.md#pipeline-probes) in isolated nonpublishing runs and [measure the remote gate](verification.md#remote-ci). A faster green icon without equivalent obligations is a failure.
