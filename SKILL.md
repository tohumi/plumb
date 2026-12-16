---
name: plumb
description: Performance engineering rules for coding agents. Diagnose bottlenecks and design or simplify data structures, services, database access, rendering and build pipelines in any language. Use for performance reviews, overengineering audits, removing unnecessary optimizations, architecture selection, latency, throughput, memory, startup, scaling, incremental computation, caching, concurrency and regression prevention.
license: MIT
metadata:
  version: "0.1.0"
---

# Systems Performance & Architecture Protocol

## Core Principles

1. **Optimize the complete operation, not its loudest function.** Prefer the simplest design that meets the contract, including no change or deletion.
2. **Treat targets as hypotheses.** Bound the plausible end-to-end gain before redesigning.
3. **Preserve observable behavior.** Keep ordering, errors, auth, durability, freshness and side effects intact; prove parity with an equivalence oracle.
4. **Separate isolated cost from concurrent reality.** A faster component does not justify a more complex system; never infer speedup from static Big-O or concurrent tails from serial loops.

## Investigation Depth

Choose the lightest route that covers the risk. Every route keeps the Stage 1 stop gate and Stage 5 checks.

- **Quick Pass** — Known local cost, unchanged contract: measure before/after end to end, verify behavior, stop.
- **Standard Investigation** — Coupled stages or competing hypotheses (or a Quick win that fails to reach the caller): representative workloads, discriminating experiments, integration checks.
- **Deep Architecture Review** — Before changing shared contracts, data models, ownership or concurrency: trace lifetimes and failure paths, require an independent audit, plan rollback.

---

## Stage 1 — Contract, History & Stop Gate

Record five facts before editing:
- **Operation:** caller boundary, expected result and call frequency.
- **Workload:** sizes, edit fraction, skew, concurrency, arrival rate and cache state.
- **Budget:** latency tails, throughput, peak/retained memory, startup/build or external limits.
- **Environment:** revision, compiler/runtime, flags, effective CPU/memory quota, host load. Neutralize hidden env multipliers (`NO_COLOR`, `TERM`, locale, hash seed, GC/profiler flags).
- **Oracle:** reference behavior, invariants, failure semantics and tolerances.

**Prior attempts:** check history (or `CHANGELOG`, comments, benchmark/parity scripts and disabled tests on shallow clones). Record: (1) what was tried and on which workload, (2) whether it was rejected for perf/correctness or dropped in an unrelated rewrite, (3) what changed.

### Proportionality & Stop Gate

- **Service with SLO — already in budget?** Measure end to end at real rates and sizes. If budgets hold, **do not escalate architecture** — stop, or run a Stage 3 simplification review.
- **Library without caller SLO:** record unknown call rate and mix; **forbid architectural redesign** unless a reproducible failure (OOM, timeout, superlinear blowup on supported inputs) requires it. Permit reversible Stage 3 subtraction or small stateless/local work removal (`original → simple`) against a predeclared metric, minimum worthwhile effect and regression guard. Never claim budget compliance without a real budget; retain existing layers provisionally if removal slows a supported shape; qualify non-production snapshots (e.g. test utilities only).
- **Boring wins first.** Try cheap local fixes first (reuse resources, batch calls, skip duplicate work/sanitization, defer unused allocations). Small 2–40 line fixes are first-class wins; ~50–150 lines is a scope heuristic, not a floor.
- **Recheck after each change.** Stop once in budget. Credit redesigns only for gain beyond the simple baseline (`redesign gain = simple − candidate`, never `original − candidate`).

For a remaining miss, build the lower-bound & Amdahl worksheet in [references/delegation-and-worksheets.md](references/delegation-and-worksheets.md).

---

## Stage 2 — Map Dependencies, Lifetimes & Execution

For Standard/Deep work, trace only the applicable graphs before selecting a structure:
1. **Dependency graph:** what becomes invalid when an input changes?
2. **Ownership graph:** what live roots, references or buffers keep objects/generations alive? Compare necessary vs. actual copied/retained closures. Only break cycles that expand invalidation, block reclamation or break safety.
3. **Execution graph:** trace serial dependencies, queues, fan-out, quotas and the true critical path.

---

## Stage 3 — Subtraction & Architecture Selection

**Apply these rules before any pattern in [references/architecture-patterns.md](references/architecture-patterns.md):**

1. **Test removal & COST baseline first.** Compare an existing overlay, cache, custom index or worker pool against a cold rebuild, direct computation, scan or single-threaded/unsharded baseline (**COST**). Delete the layer if the simpler path passes the oracle and fits all budgets.
2. **Cut accidental complexity, never domain rules.** Preserve business logic, auth, ordering, freshness and failure semantics.
3. **Frequency × perceptible gain vs. upkeep.** Weigh absolute caller-visible savings at real volume against new state, invariants, invalidation paths and tests. Rare human actions need perceptible savings, not a high percentage.
4. **Self-inflicted defect red flag.** Parity bugs, cascading invalidation guards or retention tests caused solely by an optimization trigger a rollback decision — default to removing the layer, not patching it.

**Only for a remaining miss:**

| Evidence | Start with | Escalate only when |
| --- | --- | --- |
| Small state, rare writes | Full rebuild & swap | Rebuild time or peak RAM misses budget |
| Frequent writes, cheap reads | Existing locks / transactions | Reader contention measurably degrades service |
| Read-heavy, sparse edits | Full snapshot rebuild | CoW beats rebuild after diff + reclamation cost |
| Dense edits / global deps | Batch or full rebuild | Incremental wins on actual edit mix |
| Existing DB authority | Query plan, standard indexes, batching | Remaining latency justifies a second index + sync |
| Small / infrequent lookup | Linear scan / standard collection | Query savings repay build + upkeep |
| Hot partitions / skew | Measure access distribution | Sharding lowers total copy or lock cost |
| Dense stable domains | Standard collections | Packing fixes measured RAM/locality within safe widths |
| Rare expensive output | Compute on demand | Memoization repays sync, first-hit tail & RAM |
| Repeated expensive requests | Compute directly, dedupe in-request | Bounded cache (prefer low-contention FIFO over lock-heavy LRU) pays off |

**Formulas:** `total work = reads×read_cost + writes×update_cost + rebuilds×build_cost + invalidation + reclamation`. Build a custom index only when `queries×(scan_cost − indexed_query_cost) > build_cost + writes×update_cost + invalidation_cost`.

**Verdict boundaries:** **Ship simple** = local work removal, staged local fast paths, or a local derived index passing break-even without changing caller contracts/representations. **Ship redesign** = changes contracts, exposed representations, ownership or concurrency.

---

## Stage 4 — Delegation (Optional)

When splitting work across subagents, keep one **Integration Owner** and use the read-only cost-model, narrow runtime, implementation and adversarial-auditor templates in [references/delegation-and-worksheets.md](references/delegation-and-worksheets.md).

---

## Stage 5 — Verification, Review & Handoff

- **Clean paired evidence:** match harness, inputs, flags and env; separate profiling from clean runs; run symmetric A/A controls and **direct adjacent-stage pairs** (`simple → candidate`) with whole-pair bootstrap CIs, AB/BA order splits and quantization checks. Confirm winners chosen across iterations on a **fresh, decoupled confirmation run** to defeat selection bias. Use open-loop load for service tails or scope claims to uncontended serial latency.
- **Limited observability:** report `measured → allowed claim → remaining uncertainty → smallest check to close it`.
- **Coverage & review:** test cold, steady-state, first-use, sparse/batch, unseen shapes and boundary limits. [Audit](references/adversarial-audit.md) high-risk, derived-index or cross-cutting diffs in a fresh context; halt transparent-optimization claims on any **semantic disagreement**.
- **Handoff:** report `original → simple → candidate` absolute deltas, noise, budget (or no-SLO qualification), upkeep delta, test targets vs. cases/skips, uncertainties and rollback path. Separate retained source diff (`+lines/−lines`, files) from trial bypasses, generated artifacts, harnesses and dependency substitutions.

## References
- [Measurement & diagnosis](references/measurement-and-diagnosis.md) — Paired benchmarks, decoupled confirmation, A/A & quantization table, warmup/layout bias, open-loop tails, env hygiene & citations.
- [Architecture patterns](references/architecture-patterns.md) — COST baseline, workload-shape controls, conditional patterns, runtime diagnostics & language traps.
- [Adversarial audit](references/adversarial-audit.md) — Removal review, semantic disagreement, agent traps, derived-index invariants, failure dimensions & retention tests.
- [Delegation & worksheets](references/delegation-and-worksheets.md) — Lower-bound 10-resource worksheet, Amdahl rules & Stage 4 specialist prompts.
