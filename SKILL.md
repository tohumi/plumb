---
name: plumb
description: Systems-level performance engineering and invariant-directed bug hunting in any language — runtime hot paths, test suites, and CI/build pipelines. Make work disappear (10x-100x push via target budgets, competing whole-operation architectures, and executable counterfactuals), prove which work disappeared, and surgically prune complexity via mandatory COST subtraction. Hunt high-severity production and pipeline bugs using invariant-directed native execution, validated oracles, and post-failure state probes.
license: MIT
metadata:
  version: "6.1.0"
---

# Plumb — Make Work Disappear, Then Delete the Machinery

**Core principle:**
> **Make work disappear. Prove which work disappeared. Then make the machinery that eliminated it as small as possible.**

Do not polish a slow loop for +15%. Use the target repo's **native runtime and native tools** (`go test -bench/-fuzz/-race`, `pprof`, `node --cpu-prof/--trace-deopt`, `cProfile`/`tracemalloc`/`hypothesis`, `perf`/`samply`/`miri`, `EXPLAIN ANALYZE`). For exact statistical confirmation, pipe randomized native blocks straight into the tiny zero-dependency filter [`scripts/plumb-ab.py`](scripts/plumb-ab.py) (`node bench.mjs | python3 <skill_dir>/scripts/plumb-ab.py --stdin`).

## Routes
Open only the reference the task needs (`/plumb` arguments are prompts, not shell flags):
- **Default (`/plumb` or open perf + bug request)** → run the **6-Step Loop** below. Open [multipliers.md](references/multipliers.md) for whole-operation architectural patterns & language traps.
- **Adversarial bug, DoS, race, or leak hunt (`/plumb bug` / `/plumb stress`)** → [bug-hunting.md](references/bug-hunting.md).
- **Audit or remove a cache, index, or parallel layer (`/plumb cost`)** → Step 4 below + [multipliers.md](references/multipliers.md#7-cost-subtraction--layer-ablation-plumb-cost).
- **Safe dead-code removal (`/plumb prune`)** → [prune.md](references/prune.md).
- Audit-only requests never authorize edits.

---

## The 6-Step Loop (Default `/plumb`)

### 1. FREEZE, TARGET BUDGET & WORK LEDGER
1. Start at the **real public operation** callers pay for. Freeze the **exact original** in a unique scratch dir (`mktemp -d /tmp/plumb-XXXXXX`) and run the unchanged upstream tests (`-race`/types/lint).
2. Measure baseline `T_base` on realistic ordinary workloads, then set explicit architectural budgets BEFORE reading leaf helpers:
   - **`T10 = T_base / 10`** (requires removing **≥ 90%** of work) and **`T100 = T_base / 100`** (requires removing **≥ 99%**).
3. Build a **Work Ledger** for the real public operation (or CI/build critical path):
   `useful result | actual work | minimum required work | reason for excess`
   Count roundtrips, processes/subprocesses, full-state scans/passes, bytes copied, objects allocated, intermediate representations, and repeated setup (or duplicate builds, redundant cross-OS runs, serial DAG stages, and cold installs/rebuilds in CI).
4. **Trace ONE LEVEL ABOVE & ACROSS THE WHOLE CODEBASE:** *Who requested this work? Why this often? Why at this granularity? What other callers, mutators, caches, previews, or error paths share this state?* Never optimize a module in isolation — an isolated win that spreads fragile invariants across unrelated packages is a net loss.
   - By Amdahl's law ($S = 1 / ((1-p) + p/r)$), optimizing a single 40%-CPU leaf is **capped at 1.67×**. Search for **bundles of work that disappear together**, not the single hottest function.

### 2. THREE COMPETING ARCHITECTURES (Before Touching a Leaf)
Before optimizing any leaf, write down **three genuinely distinct architectures** spanning different axes:

| Axis | Mandatory Question | Real Examples |
| --- | --- | --- |
| **1. Eliminate work** | Can the entire operation, pass, or boundary disappear? | Collapse 11 turns → 1; skip empty passes via presence bitmask; bypass intermediate AST/map; stop CI jobs rebuilding the same bundle/typecheck 3× or running OS-agnostic tests on every OS |
| **2. Change representation** | What if the data layout or execution topology matched the consumer's access pattern? | Pointer graph → packed `uint32`-offset flat arrays; regex chain → first-byte jump-table scanner; serial CI mega-job → critical-path DAG with parallel verification & artifact reuse |
| **3. Change lifetime / granularity** | Why recompute this now, per item, across the entire state? | Pre-warmed in-RAM daemon; content-addressed cache; ABI/lockfile-keyed CI toolchain & native-build caches; `concurrency: cancel-in-progress`; narrow affected-only fast path |

State for each: **which counted work disappears**, what replaces it, and what **new correctness obligations** it creates. Three variations of making the same loop faster do NOT qualify.

### 3. EXECUTABLE COUNTERFACTUAL → THIN SLICE → ITERATE
1. **Prove the ceiling BEFORE building general machinery:** build the smallest disposable stub/skip/replay prototype removing the suspected work bundle on **real ordinary inputs**, keeping downstream output consumption intact, and compare residual end-to-end time against a **sham control** ([verification.md](references/verification.md)).
   - If `residual > T10`, this cut **alone cannot reach 10×** — zoom outward or eliminate interacting stages together (check parallel branches via a 2×2 counterfactual!).
2. **Build the cheapest semantically valid thin slice** of the winning architecture and verify parity + speedup BEFORE generalizing.
3. Checkpoint `best.patch` in scratch, re-profile **absolute** per-op cost (`ns/op`, `allocs/op`, `B/op`), and attack the next largest disappearing work bundle until the remaining work is demonstrably near its irreducible floor.

### 4. MANDATORY POST-WIN COST SUBTRACTION (Shipping Gate)
Even after a massive speedup, **challenge every new** index, cache, overlay, abstraction, special case, and synchronization path before shipping:
1. Compare:
   - **`D`** = competent direct implementation
   - **`N`** = direct implementation + narrow winning mechanism
   - **`G`** = generalized optimized architecture
2. Ablate mechanisms individually and in interacting groups — including construction, invalidation, writes, misses, cold start, contention, and retained memory at realistic workload frequencies.
3. **Whole-codebase cost & shorter-than-original priority:**
   - **Prefer deleting code, layers, and indirection over adding fast paths.** A net-negative or minimal diff within 5% of the fastest checkpoint always beats a sprawling rewrite.
   - **Check codebase-wide blast radius:** if a speedup forces new invariants, mutator hooks, special cases, or leaky assumptions across other modules/callers, reject it even if its isolated benchmark looks impressive. Every retained mechanism must justify its codebase-wide upkeep.

### 5. INVARIANT-DIRECTED BUG HUNT & VALIDATED ORACLE PROOF
A million random inputs that never enter a risky state prove nothing. Hunt bugs where **implementation assumptions can temporarily turn false** ([bug-hunting.md](references/bug-hunting.md)):
1. **Map high-risk transitions:** `SETUP → TRIGGER → OBSERVER → INDEPENDENT ORACLE` across re-entrancy (nested calls + throwing callbacks), chunk/stream boundaries (with trailing sentinel record), 2–3 key stateful desync across ALL public views, GC retention (live newest root), grammar near-match DoS (absent / valid-late / almost-valid closers), spec rule pairs, and native concurrency barriers (`read → invalidate → publish`).
2. **Validate the oracle before trusting it:** confirm the harness actually hits the target transition, then on a **disposable copy** plant the corresponding plausible defect and require the oracle to catch it. Restore original and explore.
3. **Run the Universal Post-Failure Probe:**
   `establish valid state → unusual op / interruption / rejection / throwing callback → observe immediate result → perform known-good ordinary op → compare ALL promised state against an independent model`.
4. **Verify optimization parity:** run native differential fuzzing against the frozen original across repo fixtures, mutated boundaries, and option combinations. Zero unexplained diffs; never disguise a behavior change as a transparent optimization.
5. Shrink any confirmed bug preserving the exact violated invariant, replay **twice from clean state**, fix root cause, and add a focused native regression test.

### 6. HONEST CONFIRMATION & CLEAN HANDOFF
1. Run an in-process native benchmark emitting randomized `ABBA / BAAB` blocks with per-slot result digests (`ABBA t1:dig t2:dig t3:dig t4:dig`), piped directly into [`scripts/plumb-ab.py`](scripts/plumb-ab.py):
   ```sh
   <native_bench> | python3 <skill_dir>/scripts/plumb-ab.py --stdin --blocks 8 --min-win 5
   ```
   Test **3 separate shapes** (ordinary primary, tiny/bypass `--guard`, adverse/escaped `--guard`). For a 5% guard, require `lower_bound > 1/1.05` (exact 96.48% one-sided sign bound on 8 blocks). Score ordinary workloads separately from synthetic DoS fixes! For multi-minute CI/build pipelines, benchmark local hot stages with `plumb-ab.py` cold-process mode, compute critical-path wall time (`max` parallel jobs / `sum` serial steps) from real CI step timings, and verify zero weakened gates or dropped required checks ([verification.md](references/verification.md)).
2. Run unchanged upstream tests (`-race`/types/lint). Delete all scratch files and temp harnesses. Keep only minimal production diffs + focused bug regression tests.
3. **Report:** Work Ledger & architectures compared, counterfactual results, what COST subtraction cut vs kept, ordinary vs pathological speedups (with `plumb-ab.py` bounds & `allocs/B/op`), compact **Invariant Evidence Table** (`Invariant | reached | oracle validated | result | witness`), untested high-risk transitions, diff stats, and exact replay commands.
