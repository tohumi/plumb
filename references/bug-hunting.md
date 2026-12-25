# Invariant-directed bug hunting

For `/plumb bug`, `/plumb stress` or an explicit combined request. Rank by production reachability, consequence and silent-failure risk. Bound CPU, memory, time and side effects. Never inject faults into the user's checkout, live services, signing or publishing.

## Choose a transition

Write `setup → trigger → observer → independent oracle`. Use the native runtime. Select experiments that can falsify a specific contract, not a target input count.

| Risk | Probe |
| --- | --- |
| Re-entrancy | Pause inside a supported callback. Nest a call with conflicting options, including a throw. Compare outer output, trace and subsequent calls. |
| Streaming | Split mid-UTF-8, escape, delimiter, growth/limit boundary and EOF. Append a valid sentinel where allowed; check framing, truncation and recovery. |
| State desync | Explore 2–3 keys with insert, update, delete-last, double-delete, clear and bulk load. After every step compare **all** public views and ordering to a rebuilding model. |
| Retention | Keep the newest root observably live while replacing generations at fixed cardinality. Inspect post-GC retaining paths; release that root as control. Cycles or allocation stacks alone don't prove retention. |
| Algorithmic blowup | Generate absent, valid-late and almost-valid closers; vary length and nesting independently. Count comparisons/rescans beyond required output. A timing ratio isn't a complexity proof. |
| Spec rules | Vary one rule per pair. Check acceptance, errors and positions against an independent reference. Compare explicit types and floating sign bits: ordinary equality can merge booleans with integers or signed zeros. |
| Concurrency | Force legal `read → invalidate → publish` interleavings with barriers, not sleeps. Check pending operations, real-time precedence and the promised consistency model. Use native race/UB tools; run Clang ASan/UBSan and TSan in **separate builds**. |

## Pipeline probes

Use the [frozen obligation matrix](multipliers.md#pipeline-proof-gate). On a disposable, unprivileged, nonpublishing workflow, fail one required shard, omit another, remove a native helper, crash a background smoke process and force timeout/cancellation. Verify the **required gate** cannot go green, not just that a step failed. Exercise legitimate skips and fork permissions without secrets. Change a cache input, restore stale outputs and compare a cold rebuild; inspect the next normal run for leaked state. Report untested events explicitly.

## Validate and minimize

1. Instrument a transition hit. On a disposable copy inject a plausible fault (miss invalidation, drop sentinel, clobber shared state, flip a boundary). Require the oracle to detect **that fault**. A surviving mutant invalidates that negative result; a killed one does not prove completeness.
2. Restore the original. Mutate histories while preserving reachability. On stateful paths always probe `valid state → interruption/rejection → immediate result → known-good operation → compare all promised state to a fresh model`.
3. Shrink the witness without changing the violated invariant. Replay deterministic failures twice from clean state; for races retain the forced schedule and report reproducibility. If authorized, fix the root cause and add a native contract test that fails before and passes after.
4. Report `invariant | reached | oracle validated | result | minimized witness`, plus untested high-risk transitions. Separate existing bugs from optimization regressions.
