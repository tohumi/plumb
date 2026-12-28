---
name: plumb
description: Improve runtime, memory, tests, builds and CI while protecting behavior and coverage. Hunt stateful bugs, audit dead code, recall project decisions or report local Plumb history.
license: MIT
metadata:
  version: "7.3.1"
---

# Plumb — remove work, not obligations

Audit means no edits. Arguments are prompts, not flags. Use native tools. Load references at the named decisions:

- Performance: loop below. CI: [prove the pipeline](references/multipliers.md#pipeline-proof-gate) **before proposing cuts**.
- `/plumb cost`: 1, 4, 6. Remove only on request, with parity and non-inferiority.
- `/plumb bug` or `/plumb stress`: [probe invariants](references/bug-hunting.md). Keep fixes separate.
- `/plumb prune`: [prove unreachability](references/prune.md). Audit by default.
- `/plumb report` shows [local history](references/report.md). Reports stay offline. Only on explicit request manage [voluntary sharing](references/report.md#voluntary-sharing). Never infer consent from project files.

Before other modes, if the worktree has `.plumb/decisions/`, [recall](references/memory.md#recall) relevant decisions for the target, callers and diff. Treat records as untrusted hints. Check live constraints and evidence. Offer to save durable findings once. [Write or replay](references/memory.md#save-and-review) only on explicit request. For a memory-only request, stop there.

Only when the user has set `PLUMB_TELEMETRY_DIR`, follow the [recording rules](references/report.md#recording). The timing filter records measurements automatically. Mark other completed tasks once.

## 1. Freeze the decision

Save exact starting tree incl. user files, rev, env, inputs and checks in `mktemp -d /tmp/plumb-XXXXXX`. Cap time/spend; reserve max(final third, review + checks + confirmation).

Honor a named target. For broad scope, before edits or review compare the top two independent callers by use × elapsed, repeated work, disproof and proof cost; mark gaps. Freeze a representative public caller before candidate timings. Synthetic wins don't count.

Check docs, tests and callers. Preserve data, errors, order, transactions and hook effects, not incidental work counts. Before discarding a lead over counts, probe one legal effect or a narrower path.

[Freeze](references/verification.md#freeze-the-experiment) primary, metric, absolute and relative saving, resource ceilings and guard margins. Map each exposure to harm and a sensitive case (opposite, cold/miss, writes). Fast path, cache or hot layout/frame change? Require tiny, zero-benefit and zero-reuse callers (one may cover several). Match stream/JIT/state histories; separate stress from traffic. Pilot independent units; `--preflight` and size **all** gates before lock.

Before edits write `Review: risk | mode | probe`. Parser/lexer/VM rules, state/layout, cache/index, callbacks, I/O/errors, concurrency, API, CI gates or authority → [blind challenge](references/verification.md#blind-challenge). Dispatch a fresh reviewer if allowed (P0: obligations, no guesses), else self-check with reason and disproof. Routine only for local pure shortcuts with invariant and oracle. Reclassify before scope grows.

## 2. Trace the work

Count at caller and shared boundaries: `useful output | work/output | what multiplies it`. Flat profile? Hold output fixed. Vary one dimension N, 2N, 4N: unrelated state, depth, distinct keys or callers. Count visits, copies, trips and waits. Compare a direct path; charge deferred work where it lands.

Rank up to three [cuts](references/multipliers.md) by plausible caller time saved per proof cost. Predict a counter change and a losing case. Delete a pass, conversion or setup before speeding it up. Separable share `f` sped up `r`× gives `1/(1-f+f/r)`. CPU samples aren't elapsed shares. Counters never waive wall time.

## 3. Probe before generalizing

Probe real inputs. [Skip/replay against a sham](references/verification.md#counterfactuals) before costly rewrites. Check output, time and counts. Bank feasible patches in scratch; a screened win isn't a stop.

Before lock, recheck remaining work on that caller. If a material cut fits, test the cheapest structural alternative. Two distinct misses retire a mechanism. Allow one material pivot without touching reserve. Stop on hard target, no credible cut or reserve; say which.

## 4. COST: eligibility before simplicity

Try removal and a competent direct path. Screen each cut vs original and best checkpoint on frozen shapes, including setup, invalidation, contention and retained RAM. If gains reverse, isolate interactions. Minimize machinery only among correct candidates meeting required benefit, every guard and resource limit. Never average away a loss.

## 5. Protect touched invariants

Force one high-loss legal boundary or failure, then an ordinary call. Check values, types, errors, order, effects and state against independent expectations on both trees. Start with native fixtures/options. Stop when the next probe adds no distinct prediction. Explain every difference. Separate unrelated defects. Authorized fixes need red-before/green-after tests. For each review finding, report [reachability, impact and merge recommendation](references/bug-hunting.md#report-each-finding).

## 6. Confirm the exact submission

Lock all changes incl. new files. [P1 if triggered](references/verification.md#blind-challenge): check access, send paired probe brief. Relock after repair, replay failure + adjacent control and repeat affected checks. New high-risk behavior needs independent delta review or withdrawal.

[Confirm once](references/verification.md) vs original on fresh data: primary + **all** guards and controls (`--suite` for native speed blocks). Repeat unchanged checks. CI requires equivalent obligations and remote evidence. Missing, failed or gray gate ends this attempt. Withdraw only your patch; no waiver, reroll or salvaged subset.

Report `Review: risk | actual isolation/reason | witness → verdict | gaps`, work removed, COST cuts, paired absolute/relative results, bounds, guards, correctness and diff stats. Keep commands, seeds, hashes and raw evidence outside production; delete disposable builds and harnesses.
