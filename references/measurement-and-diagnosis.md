# Measurement & Diagnosis

Use the smallest experiment that could change the decision. The [stop gate](../SKILL.md) applies even when a faster variant exists. Numerical examples below are illustrative, not thresholds.

## Benchmark & Statistical Validation Protocol

1. **Define the decision first.** Fix the caller boundary, workload mix, budget (or predeclared no-SLO resource metric, minimum worthwhile absolute gain and regression guard), and sampling plan. Never accept static Big-O or code-reading arguments as speedup evidence; require runnable measurements on the complete operation.
2. **Direct adjacent-stage pairing.** For staged changes (`original → simple → candidate`), run direct paired `A/B` comparisons for each claimed increment (`simple → candidate`), never subtract medians from separate `original → simple` and `original → candidate` runs.
3. **Separate observations from independent repeats.** An action can be the latency unit, but dependent steps inside one process are not independent runs. Replay the full sequence from restored state per fresh process. Estimate uncertainty via hierarchical non-parametric resampling over whole independent pairs (never pooled dependent steps), reporting per-workload absolute deltas rather than one opaque aggregate ratio or percentage-sorted noise.
4. **Separate cold and warm — verify warmup convergence.** Measure first use from a defined reset when callers pay for it; never average first use into steady state. Never assume a fixed warmup count settled: JIT/VM benchmarks frequently fail to reach steady state or diverge across process forks. Inspect iteration trajectories across multiple fresh launches and report non-convergence explicitly.
5. **Control drift, code layout and environment bias.** Match builds, flags, environment and cache policy. Alternate `AB`/`BA` order within pairs and run a symmetric **A/A** (two identical binaries/trees under the exact same `AB`/`BA` schedule) to diagnose natural variation and order drift. Tight CIs do **not** rule out systematic bias from object link order, code alignment or environment size (±8–10% shifts in native code). Include an **untouched-path control** to observe layout shift floor, and distrust small (<5–10%) compiled-code deltas unless confirmed across builds or randomized layouts.
6. **Decoupled final confirmation (defeat winner's curse).** Iterating over `k` candidate edits or tuning thresholds and reporting the winner on the *same* benchmark run creates severe selection bias. Confirm the final winner on a **fresh, decoupled confirmation run** (ideally on varied/held-out input shapes not used during tuning) with an explicit non-inferiority guard, and verify timer/harness integrity.
7. **Open-loop vs. closed-loop concurrency (Coordinated Omission).** Closed-loop load loops wait for each operation to finish before issuing the next, implicitly backing off during stalls and underreporting queueing tails by orders of magnitude. For service p95/p99 tail budgets, use an open-loop arrival generator; otherwise explicitly scope claims to uncontended single-caller latency.
8. **Time clean runs.** Profile separately to locate work (instrumenting profilers and high-frequency interpreted profilers can distort totals 2–3×; even low-overhead sampling profilers belong in separate runs — use profiles for relative shares only). Verify the scenario reproduces without instrumentation; never compare profiled and clean timings.
9. **Judge paired differences and tail support.** Compute whole-pair resampling CIs and report: `runs × steps, warmup, paired run-median diff [min, max], sign count, whole-pair bootstrap CI, A/A paired range, per-run p95/p99 median (nearest rank ceil(p × n)) with dependence caveat`. With few runs (e.g. `n < 20`), nearest-rank p95/p99 picks the maximum — report descriptive range and slow cases, not a stable tail estimate. If uncertainty spans zero, withhold the win; if it spans the worthwhile threshold, the case is unresolved.

**Noise example.** Across 12 independent pairs, A/A run-median differences range from −0.4 to +0.5 ms. A/B differences change sign; the median saving is 0.2 ms and the whole-pair interval spans zero. The smallest useful saving is 1 ms. Verdict: **indistinguishable from noise**. Keep A; this does not prove equality.

## A/A, Quantization & Drift Decision Table

A/A spread is a diagnostic, not a confidence interval or automatic pass/fail gate. Use this table when controls misbehave:

| Observed signal | What it means | Required action |
| --- | --- | --- |
| **Biased A/A** (paired interval excludes zero or order-skewed) | First/second-run thermal, JIT, cache or host drift | Fix reset/warmup and rerun a fresh symmetric `AB`/`BA` block before trusting A/B |
| **Wide A/A extrema overlap a consistent A/B** (e.g. 16/16 pairs same sign) | Occasional A/A host outliers, not necessarily null signal | Compare paired medians, whole-pair bootstrap CI and separate `AB`/`BA` order medians — not raw min/max overlap |
| **AB and BA order medians disagree in sign** | Carryover or monotonic host drift | Do not claim a win; isolate state/load and rerun with longer cooldown or fresh processes |
| **High-drift baseline** (A/A spread nears worthwhile gain) | Host/frequency jitter swamps the signal | Increase runs/steps, stabilize host, or run **duet benchmarking** (A and B concurrently on the same shared CI/cloud host to cancel synchronized interference); withhold if unresolved |
| **Sub-tick quantization** (tied medians, `[0, 0]` bootstrap) | Operation duration is near clock resolution | Batch `M` equivalent operations (with equivalent reset state) per timer read; never read `[0, 0]` as proven equivalence |
| **Untouched-path control shifts** (e.g. +1–3% in native code) | Code layout, alignment or link-order floor | Treat that magnitude as systematic native noise floor; do not claim smaller gains without multi-build/layout confirmation |

## Environment, Harness & Workspace Hygiene

- **Neutralize hidden env multipliers:** record and pin or strip `NO_COLOR`, `FORCE_COLOR`, `CLICOLOR*`, `TERM`, `COLUMNS`/`LINES`, `LC_ALL`/locale, hash seed (e.g. `PYTHONHASHSEED=0`), GC/allocator flags, profiler/sanitizer flags, effective CPU/memory quota and host load.
- **Interpreted & managed-runtime dual-tree harnesses:** run each variant in a fresh subprocess to prevent module/JIT/cache cross-contamination; verify the imported module path (`__file__` / resolved path) so editable installs or working-directory imports do not shadow the baseline.
- **Workspace & diff separation:** keep temporary checkouts and harnesses inside the assigned workspace; ensure harnesses/fixtures do not break package discovery or test runners (e.g. isolated non-package directories). Report retained source diff separately from trial bypasses, generated artifacts, harness files and dependency substitutions. Report test suite targets vs. individual cases and skipped/ignored counts.

## Discriminating Experiments

If latency grows with update size, more data can mean more computation, copying or delivery. Pick a test where the hypotheses predict different results. Use substitutions only for diagnosis, then verify the real path.

| Suspected cost | Change only | Hold fixed | Look for |
| --- | --- | --- | --- |
| Excess traversal | Shape or placement of edits | Actual affected count, output bytes | Visited count and time track the enclosing area |
| Computing the result | Replay precomputed output at the producer boundary | Output bytes, copies, delivery | Time falls before handoff |
| Copying | Vary the number of identical buffer copies | Computed bytes, consumer calls | Time scales with bytes copied |
| Per-call overhead | Split the payload into more batches | Total bytes, destination, concurrency | Time tracks call count |
| Transfer or consumer | Substitute a local sink after the last copy | Producer work, bytes and batch count | Delay disappears downstream of the copy |
| Queueing | Sweep open-loop arrival rate | Request mix, worker count, service demand | Waiting rises while service time stays flat |

**Next step:** if replay barely helps but the local sink removes most delay, inspect delivery before rewriting computation. Vary batch count at fixed bytes to separate per-call costs from volume. Check that the sink still consumes the bytes and the producer did not skip work.

## Limited Observability → Allowed Claims

| Measured or observed | Allowed claim | Still unknown | Smallest resolving check |
| --- | --- | --- | --- |
| Code path and operation counts | Extra work for these inputs | Share of elapsed time | Time that stage on a representative trace |
| Isolated / microbenchmark | Operation cost under tested conditions | Caller-visible gain & plan/downstream regressions | Replay the complete operation end to end |
| Integration timing (serial) | Single-caller change on this path and hardware | Concurrent queueing tails, other loads/devices | Open-loop load test or target-device replay |
| Resource-only win (allocs/bytes) | Reduced allocation traffic on tested shapes | End-to-end latency, live RSS, GC pause impact | Measure live heap + latency on caller trace |
| User confirmation | Reported symptom disappeared in that scenario | Cause and magnitude | Paired replay of that scenario with timestamps |

**Example:** local computation and rendering fell from 22 to 17 ms, but frame intervals stayed near 67 ms. Report the local saving, not higher frame rate or lower input latency. Trace input through presentation to test the latter.

## Conflicting Metrics

| Observation | Next check, not a diagnosis |
| --- | --- |
| Median improves, p99 worsens | Check tail sample support, then align slow runs with rebuilds, collection pauses and queue waits. |
| Function speeds up, whole operation does not | Trace the critical path; check overlap, external waits and work shifted to first use. |
| Large inputs improve, small ones regress | Sweep input size and isolate fixed planning and dispatch costs. |
| CPU time falls, memory rises | Compare peak and retained bytes after repeated cycles; inspect cache lifetimes. |
| Throughput rises, request latency worsens | At equal open-loop arrival rates, separate batch formation and queue wait from service time. |

## Variable Workloads & Crossover

When no single simple strategy meets the contract, sweep a cheap predictor such as changed-item count `k` across typical and adverse inputs. Compare both paths on identical traces. Find where their cost ordering reverses, not just which wins on average.

**Example:** a rebuild costs 6 ms; patching costs `1 + 0.05 × k` ms including planning. They tie at `k = 100`. Test 99, 100 and 101 plus skewed and alternating workloads. Check both outputs against the same oracle, including transitions between paths.

Benchmark the switched implementation against each fixed strategy over the real mix. Charge for measuring `k`, dispatch, index upkeep and peak temporary storage. Reject switching if the crossover drifts, the net gain is noisy or too small, or one fixed path already meets all budgets.

## Conscious Rejection

A rare lookup has a 200 ms p95 budget. An existing cache improves typical-load p95 from 90 to 82 ms and peak-load p95 from 170 to 166 ms, both beyond noise. It retains 32 MiB and adds freshness rules, invalidation races and a recovery path. Direct lookup passes the oracle and all budgets. **Remove the cache** despite the real gain. Verify peak traffic without it; restoring it would require a cold refill and another freshness check.

## Canonical References

- Mytkowicz et al., *Producing Wrong Data Without Doing Anything Obviously Wrong!* (ASPLOS 2009) — [ACM DL](https://dl.acm.org/doi/10.1145/1508244.1508275); Curtsinger & Berger, *STABILIZER* (ASPLOS 2013) — [ACM DL](https://dl.acm.org/doi/10.1145/2451116.2451141).
- Barrett et al., *Virtual Machine Warmup Blows Hot and Cold* (OOPSLA 2017) — [arXiv:1602.00602](https://arxiv.org/abs/1602.00602); Traini et al., *Steady State in Java* (2022) — [arXiv:2209.15369](https://arxiv.org/html/2209.15369v2).
- Kalibera & Jones, *Quantifying Performance Changes with Effect Size Confidence Intervals* (ISMM 2013 / 2020) — [arXiv:2007.10899](https://arxiv.org/html/2007.10899v1); Hoefler & Belli, *Scientific Benchmarking of Parallel Computing Systems* (SC 2015) — [ACM DL](https://doi.org/10.1145/2807591.2807644).
- Bulej et al., *Duet Benchmarking* (ICPE 2020) — [arXiv:2001.05811](https://arxiv.org/html/2001.05811v2); Daly et al., *Performance Testing at MongoDB* (2021) — [arXiv:2101.10231](https://arxiv.org/html/2101.10231v2).
- Schroeder, Wierman & Harchol-Balter, *Open vs. Closed Workload Generators* (NSDI 2006) — [USENIX](https://www.usenix.org/legacy/events/nsdi06/tech/full_papers/schroeder/schroeder_html/index.html); Gil Tene, *How NOT to Measure Latency* (QCon 2012) — [Slides](https://qconsf.com/sf2012/dl/qcon-sanfran-2012/slides/GilTene_HowNotToMeasureLatency.pdf).
- *OAK-Forge: Measuring and Mitigating Verdict Errors in AI-Infrastructure Agents* (2026) — [arXiv:2612.09760](https://arxiv.org/html/2612.09760v1); *Are Performance-Optimization Benchmarks Reliably Measuring Coding Agents?* (2026) — [arXiv:2607.01211](https://arxiv.org/html/2607.01211).
