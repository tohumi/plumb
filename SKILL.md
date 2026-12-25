---
name: plumb
description: Improve runtime, test, build and CI performance without sacrificing behavior or coverage. Measure the caller, remove work, protect competing paths and prune complexity. Hunt stateful bugs or audit dead code on request.
license: MIT
metadata:
  version: "6.5.1"
---

# Plumb — remove work, not obligations

Audit requests never authorize edits. `/plumb` arguments are prompts, not shell flags. Use native tools; read only needed references:

- **Performance:** loop below. For CI, run the [pipeline proof gate](references/multipliers.md#pipeline-proof-gate) **before** proposing cuts.
- **`/plumb cost`:** Steps 1, 4, 6; remove only if requested (parity + non-inferiority).
- **`/plumb bug` / `/plumb stress`:** [invariant-directed experiments](references/bug-hunting.md); keep bug fixes separately reviewable.
- **`/plumb prune`:** [prove unreachability](references/prune.md); audit by default.

## 1. Freeze the decision

Save exact starting tree (incl. user files), rev, env, inputs and checks in `mktemp -d /tmp/plumb-XXXXXX`. **Fewer calls?** Freeze promises, not work counts. Check docs, tests and callers. Preserve data, errors, order, transactions and hook effects. Before dropping a top lead over counts, probe one legal effect or a narrower path. **Broad scope?** Before edits or review, scan independent callers: use × elapsed, repeated work, cheapest disproof, proof cost. Compare the top two opportunities within budget; mark gaps. Honor a named target; else freeze a representative public caller before candidate timings. Synthetic wins don’t qualify.

Freeze primary, metric, absolute/relative saving, resource ceilings and guard margins (alternatives, adverse, cold/miss, writes). **Every fast path or hot layout/frame edit needs a tiny caller and zero-benefit guard** (one case may cover both). For streams/JIT/state [guard history](references/verification.md#freeze-the-experiment); separate stress from traffic.

**Before edits write `Review: risk | mode | probe`.** Touch parser/lexer/VM rules, state/layout, cache/index, callbacks, I/O/errors, concurrency, API, CI gates or authority? Require [blind challenge](references/verification.md#blind-challenge): dispatch fresh `reviewer` when permitted (send public obligations, not guesses, to P0); else `self-check` with reason + disproof. `routine` only for local pure shortcuts with invariant + oracle. Reclassify before scope grows.

Set time/spend caps; reserve max(final third, review + checks + confirm). **A screened win banks a checkpoint, not a stop.**

## 2. Trace the work

**Find the multiplier.** Count `useful result | actual work | why repeated` at caller and shared boundaries. **Flat profile?** Hold the answer fixed; grow unrelated state or calls. Which visits, bytes or waits grow? Compare a direct path; charge moved/deferred work where it lands. A measured rate isn’t a hard floor. Delete a pass, conversion or setup before accelerating it; test the cheapest [alternative](references/multipliers.md).

Separable share `f` sped up `r`× gives `1/(1-f+f/r)`. CPU samples ≠ elapsed share. **Counters diagnose; never waive wall-time gates.**

## 3. Probe before generalizing

Probe real inputs; [skip/replay with a sham](references/verification.md#counterfactuals) before costly rewrites. Check output, caller time and counts; bank feasible patches in scratch.

**Before lock**, recheck remaining work on that caller. If repeated cost still buys a [material cut](references/verification.md#counterfactuals) within budget, test the cheapest structural alternative. Two distinct misses retire that mechanism; allow one material pivot before lock only if original reserve stays intact. Stop on hard target, no credible cut, or reserve; name the stop.

## 4. COST: eligibility before simplicity

Try removing the mechanism first; compare a competent direct path. Screen each cut vs original and best checkpoint on frozen shapes (setup, invalidation, contention, retained RAM). If effects reverse, [isolate interacting edits](references/verification.md#counterfactuals).

Minimize machinery only among candidates passing correctness, required benefit, every guard and resource limit. Drop losing ops; never average away a loss.

## 5. Protect touched invariants

**Buy a witness.** Force one high-loss legal boundary or failure, then an ordinary call. Check values, types, errors, order, effects and state against independent expectations on both trees. Start with native fixtures/options. Name the decision each probe changes; stop when the next adds no distinct prediction. No unexplained diffs. Report unrelated defects separately; authorized fixes need a red-before/green-after test.

## 6. Confirm the exact submission

Lock all changes incl. new files. [P1 if triggered](references/verification.md#blind-challenge): check tool access; send the paired probe brief. Relock after repair; replay failing case + adjacent control, repeat affected checks (new high-risk behavior needs independent delta review or withdrawal). [Confirm](references/verification.md) once vs original on fresh data (primary + **all** guards; `--suite` for native blocks). Repeat unchanged checks; CI needs equivalent obligations + remote evidence. Missing, failed or gray gate ends this attempt — withdraw only your patch; no waiver, reroll or salvaged subset.

Report **`Review: risk | actual isolation/reason | witness → verdict | gaps`**, work removed, COST cuts, absolute/relative results, bounds, guards, correctness, full diff stats and phase time/calls/cost if available. Keep commands, seeds, hashes and raw evidence outside production; delete disposable builds/harnesses.
