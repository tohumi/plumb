# Invariant-directed bug hunting

For `/plumb bug`, `/plumb stress` or an explicit combined request. Rank by production reachability, consequence and silent-failure risk; verify reachability through advertised public capabilities, not crate internals alone. Bound CPU, memory, time and side effects. Never introduce test defects into the user's checkout, live services, signing or publishing.

## Choose a transition

Write `setup → trigger → observer → independent oracle`. Use the native runtime. Select experiments that can falsify a specific contract, not a target input count.

| Risk | Probe |
| --- | --- |
| Re-entrancy | Pause inside a supported callback. Nest a call with conflicting options, including a throw. Compare outer output, trace and subsequent calls. |
| Streaming | Split mid-UTF-8, escape, delimiter, growth/limit boundary and EOF. Append a valid sentinel where allowed; check framing, truncation and recovery. |
| State desync | Explore 2–3 keys with insert, update, delete-last, double-delete, clear and bulk load. After every step compare **all** public views and ordering to a rebuilding model. |
| Retention | Keep the newest root observably live while replacing generations at fixed cardinality. Inspect post-GC retaining paths; release that root as control. Cycles or allocation stacks alone don't prove retention. |
| Algorithmic blowup | Generate absent, valid-late and almost-valid closers; vary length and nesting independently. Count comparisons/rescans beyond required output. A timing ratio isn't a complexity proof. |
| Spec rules | Vary one rule per pair. Check acceptance, errors and positions against an independent reference; validate fixtures with native spec tools when present and verify conformance-suite exceptions before filing. Compare explicit types, floating sign bits and NaN payloads: ordinary equality or zero-weight arithmetic can merge booleans with integers, signed zeros or untyped integer bits. |
| Path parity | Drive identical or adjacent inputs through fast, SIMD, fallback and clipped paths and compare exact outputs or boundary invariants; uniform-path controls miss cross-path divergence. |
| Concurrency | Force legal `read → invalidate → publish` interleavings with barriers, not sleeps. Check pending operations, real-time precedence and the promised consistency model. Use native race/UB tools; run Clang ASan/UBSan and TSan in **separate builds**. |

## Streaming buffer ownership

Keep the returned buffers alive. Compare their bytes with an independent snapshot after each operation. In this [NDJSON example](https://github.com/tohumi/plumb/issues/1), push the prefix `"p"`, then a mutable buffer containing `"x\nz\n"`. Both readers return `["px", "z"]`. Replay from scratch for each check.

- **Reader reuse.** Push `"next"` and then `" line\n"` without touching the input. Both readers preserve the earlier lines.
- **Caller reuse.** Overwrite the input’s `z` with `Y` after return, without another push. The second line stays `"z"` on the baseline and becomes `"Y"` on the candidate. Omit the prefix as a control and both show `"Y"`.

Check the promised buffer lifetime and whether a caller reuses input while retaining output. A view can be intentional.

## Pipeline probes

Use the [frozen obligation matrix](multipliers.md#pipeline-proof-gate). Use only authorized disposable, isolated, nonpublishing runs without sensitive env vars. Verify a missing shard or native helper, a smoke child exiting nonzero, missing completion, timeout and cancellation cannot yield a successful required gate, not just that a step failed. Check permitted skips and the next clean run. Change a cache input, restore stale outputs and compare a cold rebuild; inspect the next normal run for leaked state. Report untested events explicitly.

## Validate and minimize

1. Instrument a transition hit. On a disposable copy seed a plausible defect (miss invalidation, drop sentinel, overwrite shared state, flip a boundary). Require the oracle to catch **that defect**. A surviving mutant invalidates that negative result; a killed one does not prove completeness.
2. Restore the original. Mutate histories while preserving reachability. On stateful paths always probe `valid state → interruption/rejection → immediate result → known-good operation → compare all promised state to a fresh model`.
3. Shrink the witness without changing the violated invariant. Compile and run drafted checks on a clean baseline before counting any defect. Replay deterministic failures twice from clean state; for races retain the forced schedule and report reproducibility. If authorized, fix the root cause across **all** sibling fast/SIMD/fallback paths and add a native contract test that fails before and passes after.
4. Separate request, acknowledgment and completion. Tag accepted work; check each terminal outcome, not just totals. Isolate hanging cases. Record `contract | reached state | independent expectation | failing replay | passing neighbor`; distinguish defects, documented limitations and open contract questions, plus untested high-risk transitions. Separate existing bugs from optimization regressions.

## Report each finding

Use `Observation → Reachability → Impact → Merge recommendation` beside each finding. Name the production caller or supported public operation that reaches it, or state the missing precondition. Distinguish confirmed regressions from open contract questions.

| Observation | Reachability | Impact | Merge recommendation |
| --- | --- | --- | --- |
| A late subscription survives the next failed delivery only on the candidate. | The supervisor can read buffered stdout after a service stops. | A stale subscriber remains registered. | Block until a test confirms cleanup in this order. |
| Overwriting the input changes a returned line after a split record. | No known caller overwrites that input while retaining the line. | Consumers expecting a snapshot could read changed bytes. | Clarify the ownership contract. Block if stable snapshots are promised. |
