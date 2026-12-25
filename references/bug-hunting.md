# Invariant-Directed Native Bug Hunting (v6.1)

Use this playbook for `/plumb bug`, `/plumb stress`, or **Step 5** of `/plumb`. A million random inputs that never reach the broken state prove nothing — target the exact transitions where **implementation assumptions can temporarily become false**, validate your oracle on a planted fault, and execute natively inside the repo's language.

---

## 1. Extract High-Risk Invariants First

Before writing any fuzzer, scan the target operation for state transitions where invariants can temporarily break (shared mutable buffers, cached tokenizers/indexes, chunk reassembly, error/cancel cleanup, generation swaps, spec edge cases) and rank by **production reachability × consequence × silent-failure risk**.

For every selected invariant, specify:
```text
SETUP → TRIGGER → OBSERVER → INDEPENDENT ORACLE
```

---

## 2. Targeted High-Yield Native Experiments

Run directly inside the repo's native runtime (`go test -fuzz/-race`, `node`, `pytest`/`hypothesis`, `cargo miri`, clang `-fsanitize=fuzzer,address,undefined,thread`):

| Failure Class | High-Yield Native Experiment |
| --- | --- |
| **Re-entrancy** | Pause an outer operation inside each supported user callback/hook/extension. Invoke a nested operation with conflicting options — including a **throwing callback**. Verify outer output, callback trace, AND subsequent fresh calls against the contract. |
| **Chunk / Stream Corruption** | Partition inputs right at state transitions: mid-UTF-8 multibyte, mid-escape (`\x1b[`), mid-delimiter, buffer-growth boundary, `maxLineBytes` boundary, EOF. **Append a valid sentinel record after the boundary** to catch silent drop or framing desync! |
| **State Desync** | Exhaust or fuzz short operation sequences (`insert`, `update`, `delete`, **delete-last**, `double-delete`, `clear`, `bulkLoad`) over **2–3 keys**. After **EVERY** step compare **ALL public views** (reverse indexes, counts, iteration order) against a dead-simple rebuilding model. |
| **GC Retention** | Keep the **newest generation explicitly live** via an observable read; repeatedly replace connected entities (`A→B→A→B`) at constant logical cardinality; inspect post-GC retaining paths (`pprof`/`tracemalloc`/heap snapshot). Release the newest root as a control. *(Cycles alone aren't leaks in tracing GCs — find the surviving root holding old generations!)* |
| **Algorithmic / DoS Blowup** | Build grammar-derived near-matches with **absent**, **valid-late**, and **almost-valid** closers (e.g. `*a `×N+`b*`, `:=` without `;`, 8 MB line in 8 KB chunks). Count rescanned bytes/comparisons separately from required output. *(>3.2× growth on doubling is a strong lead, not automatic proof — check output growth and thresholds.)* |
| **Spec Divergence** | Extract individual normative rules from the repo's spec/docs. Generate paired inputs differing in **one rule dimension** and compare typed values (`bool != int`, `-0.0 != +0.0`, `nil != []`), error positions, and acceptance against an independent reference. |
| **Concurrency** | Run native race/UB detectors (`go test -race`, TSan, `cargo miri`) AND force legal interleavings at `read → invalidate → publish` with **native barriers/channels** (never bare `sleep`). Check observable histories (including pending writes!) against legal sequential outcomes. |
| **CI / Build / Release** | Test **cold-cache vs warm-cache** clean builds, path-filtered PRs (verify required checks never deadlock), fork-PR permissions/secrets isolation, stale tracked/generated artifacts (`git diff --exit-code`), and fail-loud behavior when a required toolchain, native binary, or background smoke step crashes (`set -euo pipefail`, no silent `|| true` fallback). |

---

## 3. Universal Post-Failure Probe (Highest-ROI 5 Lines)

Many severe production bugs return the *correct* error — **the next normal call is where the silent corruption surfaces!** Run this on every stateful parser, cache, pool, reader, or store:

```text
1. establish valid state
2. perform unusual operation / interruption / rejection / throwing callback
3. observe immediate result (must match contract)
4. perform known-good ordinary operation
5. compare ALL promised state & outputs against an independent fresh model
```

---

## 4. Validate Every Oracle Before Trusting Green Results

Never "mentally check" an oracle:
1. Verify your harness **actually reaches** the suspected state transition (log/assert transition hit count > 0!).
2. On a **disposable copy** (never the user's checkout), inject the corresponding plausible defect (skip invalidation, drop sentinel, clobber shared field, flip boundary `<` to `<=`).
3. **Require the oracle to catch it.** If it stays green, fix the oracle before trusting any negative result.
4. Restore the original, mutate inputs/histories/interruption points while **preserving reachability** of the target transition, and shrink any failure preserving the **exact violated invariant**.
5. Replay the minimized witness **twice from clean state** and ship a focused native regression test (red before fix, green after fix).

---

## 5. Required Invariant Evidence Table

Replace vanity counts ("ran 1M inputs") with this compact table in your report, explicitly listing untested high-risk transitions:

```text
Invariant | transition reached | oracle validated | result | minimized witness
```

A million executions that never entered the relevant state count as **zero coverage** of that hypothesis.
