---
name: plumb
description: Improve runtime, test, build and CI performance without sacrificing behavior or coverage. Measure the caller, remove work, protect competing paths and prune complexity. Hunt stateful bugs or audit dead code on request.
license: MIT
metadata:
  version: "6.3.0"
---

# Plumb — remove work, not obligations

Audit requests never authorize edits. `/plumb` arguments are prompts, not shell flags. Use the project's native tools. Read only the relevant references:

- **Default performance task:** follow the loop below. For CI, start with the [pipeline proof gate](references/multipliers.md#pipeline-proof-gate) **before** proposing cuts.
- **`/plumb cost`:** audit a layer by running the same gates, especially Steps 1, 4 and 6. Remove it only when requested. For removal, require parity and non-inferiority, not a speed win.
- **`/plumb bug` or `/plumb stress`:** [invariant-directed experiments](references/bug-hunting.md). Include this route for an explicit combined request; keep bug fixes separately reviewable.
- **`/plumb prune`:** [prove unreachability](references/prune.md); audit by default.

## 1. Freeze the decision

Preserve the exact starting state, including user changes, in a unique scratch directory (`mktemp -d /tmp/plumb-XXXXXX`, never a fixed `/tmp` path). Record revision, inputs, environment and unchanged upstream checks on the original. Start at the **public operation** or event-to-required-check gate, not a leaf.

Before editing, freeze the primary workload, metric, meaningful **absolute and relative** saving, resource ceilings and guard margins. For **each changed operation**, cover ordinary alternatives and the complement of every fast path: e.g. long plain ASCII as well as colored replay, tiny/bypass, adverse, cold/miss and write paths where relevant. Don't average away a loss. Separate ordinary traffic from synthetic attacks.

For silent state, compatibility, CI-gate or trust risks, use a [blind challenge](references/verification.md#blind-challenge) before editing when available. Share obligations, not your plan. Otherwise prewrite the strongest disproof and label the isolation achieved.

Set an exploration time/tool-cost budget; reserve the final third for correctness and fresh confirmation. Stop searching at the first of: goal and guards met, no plausible remaining cut worth the absolute minimum, two consecutive unproductive probes, or budget reached. Budget expiry never waives a gate.

## 2. Trace the work

Measure the baseline and count `useful result | actual work | minimum needed | why repeated`. Trace one level up and across shared callers, mutators and error paths. Count passes, crossings, setup, copies, allocations or duplicate jobs. Ask: can the work disappear, can representation/topology change, or can lifetime/granularity change? Choose the cheapest credible alternative; see [patterns and traps](references/multipliers.md).

For a separable fraction `f` of **elapsed time** accelerated by `r` with unchanged remainder, speedup is `1 / (1-f+f/r)`. CPU samples are not that fraction. A 10× target means 90% less elapsed time, not necessarily 90% fewer operations.

## 3. Probe before generalizing

For an expensive rewrite, [estimate residual cost](references/verification.md#counterfactuals) with a disposable skip/replay and sham on real inputs. Build the smallest valid slice. Check output, integrated time and the counters expected to fall. Checkpoint feasible alternatives outside the checkout. Re-profile absolute costs only while Step 1 permits.

## 4. COST: eligibility before simplicity

Compare competent direct, narrow and generalized paths where they exist. Try removing the costly mechanism first; test interacting groups only when evidence suggests coupling. Screen each ablation against **both the original and the best feasible checkpoint** on the frozen shapes. Include construction, invalidation, contention, retained memory and cross-module obligations.

Only candidates meeting correctness, primary benefit, **every guard** and resource limits qualify. Among those, choose the least machinery. A smaller diff cannot excuse a regression. Drop a losing operation rather than subsidizing it with an unrelated win.

## 5. Protect touched invariants

Probe the riskiest affected transition with an independent expected result, including a normal operation after failure. Compare original and candidate on native fixtures, boundary mutations and options; check values, types, errors, order, effects and subsequent state. No unexplained differences. Report unrelated defects separately; don't silently change behavior. For authorized fixes, add a focused red-before/green-after contract test.

## 6. Confirm the exact submission

Lock the exact submission and [confirmation plan](references/verification.md). For high risk or disputed evidence, have a fresh verifier challenge the diff and raw results, not your rationale ([blind challenge](references/verification.md#blind-challenge)). Resolve by witness or frozen rule, never opinion. Confirm the exact final patch against the original on fresh data, separately for the primary and each guard. Run the unchanged checks again. For CI require remote gate evidence and unchanged obligations; local projections aren't wins. Missing, failed or inconclusive evidence blocks the claim. Revert only your losing changes or return a verified no-op; never retry until green.

Report work removed, COST decisions, absolute and relative results with bounds, guard outcomes, correctness evidence/gaps, diff stats and phase time/calls/charges when available. Retain reproducible commands, seeds, hashes and raw evidence outside production. Delete disposable builds and harnesses.
