# Verification: estimate first, confirm once

## Freeze the experiment

Pilot realistic workloads and A/A controls to diagnose noise, order effects and sample size. Freeze the candidate, baseline, operations, shapes, absolute saving, relative margins, order tolerance, block count, independent unit and analysis **before fresh data**. Don't pool shapes, append until green, reroll schedules or select the best confirmation. One primary **and all** fixed guards must pass; searching for any winner is a different multiple-testing problem.

Use the native runtime, identical inputs within each block, reset state, warm the JIT symmetrically, batch above clock noise and consume every result. Compare types, values, errors, effects, order and post-failure state independently. A digest checks agreement, not correctness. Record paired absolute savings and resource use separately; neither is gated by the ratio filter. For service tails use scheduled open-loop arrivals and include queueing, drops and timeouts, not a closed-loop median.

## Native blocks

Randomize each block independently by fair coin. A = original, B = candidate. Emit execution-order **ns/op** and a deterministic digest of consumed results for every slot, e.g.:

```text
ABBA 1032:7af2 511:7af2 507:7af2 1028:7af2
BAAB 508:98cc 1037:98cc 1029:98cc 515:98cc
```

Use the [filter](../scripts/plumb-ab.py) after the producer succeeds. Example Bash, with `PLUMB` the installed skill and `EVIDENCE` a fresh private directory; persist the plan, raw blocks, commands and seeds there. Use the **same predeclared count** in the harness and filter:

```bash
node bench.mjs primary 8 > "$EVIDENCE/primary.blocks" &&
  python3 "$PLUMB/scripts/plumb-ab.py" --stdin --blocks 8 --parity --min-win 5 --json < "$EVIDENCE/primary.blocks"
```

Repeat for each guard with its own data and `--guard --max-regress 5`. If piping, require every stage's exit status. Tokens: positive decimal times `1e-32..1e32`, digest `[A-Za-z0-9_.+-]{1,128}`, all four equal per block. Use full result hashes in practice. Blank lines and whitespace-separated `#` comments are ignored. Don't concatenate unrelated sessions or reorder raw samples.

## Decision contract

- **Both `--blocks N` and `--parity` are required for confirmation.** Otherwise timings are exploratory. Counts 1–10000; default α=.05. Predeclare finite decimal margins in percent. `--json` emits one object including `verdict` and `reason`, even on errors. Exit 0 = PASS; 1 = PARITY_MISMATCH or CONFIRMED_REGRESSION; 2 = INVALID; 3 = INSUFFICIENT_EVIDENCE. Only 0 passes a timing gate.
- Per block compute `R = A1*A2/(B1*B2)` (squared speedup). Report `S = exp(median(log(R)/2))` and `100*(1/S-1)` latency change, not a ratio of pooled slot medians. Negative change means faster. ABBA/BAAB cancels linear position drift **in log time**, not cache priming, curvature or process effects.
- For sorted `R` and one-based ranks take the largest `k` with `sum(comb(N,i), i=0..k-1) <= alpha * 2^N`. Lower and upper are `sqrt(R[k])` and `sqrt(R[N-k+1])`, **separate one-sided** bounds. Given independent blocks with a common population median, coverage is at least one minus that binomial tail; no symmetry needed. Correlated iterations in one process aren't independent replicates. If process variation dominates, use independent process-level blocks. No filter can infer independence or honest randomization from text.
- At N=8, α=.05, k=2: 7/8 must strictly clear the margin (96.484375% one-sided coverage floor). Power is only 50.3% if each block clears it with probability .8, before order checks. N=4 has no finite bound at this α. Choose N from pilot noise and the smallest useful effect.
- For fractional saving `p` or tolerated increase `g`, require lower **strictly above** `1/(1-p)` or `1/(1+g)` respectively. Upper strictly below `1/(1+g)` indicates regression in either mode. Compare squared ratios and binomial tails exactly; ties stay in N and favor neither side. `margin_counts` uses the selected goal, not 1×. JSON thresholds and α are rational strings; displayed estimates and endpoints are approximate.
- **Order veto:** both orders must occur, both order medians must clear the same strict decision boundary, and `100*(larger/smaller - 1)` must not exceed `--max-order-gap` (default 5%). Otherwise withhold the verdict. This is a conservative diagnostic, not proof of no bias. Sparse splits or suspicious A/A results warrant investigation, not seed selection.

## Fresh processes

```bash
python3 "$PLUMB/scripts/plumb-ab.py" './before-wrapper' './after-wrapper' --blocks 8 --parity --timeout 60
```

Two POSIX-quoted argv strings, **no shell**. Each trusted wrapper runs in a fresh empty working directory; use absolute input paths. Propagate child failures, wait for all work, keep logs separate and emit a nonempty deterministic result or artifact manifest on stdout (≤1 MiB). Stdin and stderr go to null. Capture is timed, SHA-256 comparison is not. Exclude expensive validation from the timing via a separate parity study when it changes the operation; don't certify silent, unverified output. Timeout defaults to 300 s per slot. Supervise descendants in the wrapper, especially on Windows.

Fresh process ≠ cold caches. Use equivalent per-arm snapshots for cold, warm and incremental states; isolate dependency stores, build trees and daemons. Default zero warmup pairs; requested warmups also check parity. Save the generated seed; `--seed` is for replay, not shopping. Eight blocks cost 32 launches plus two per warmup pair.

## Counterfactuals

Measure untouched `O` and sham `S` (real work with replay plumbing). Randomize replicated conditions, preserve downstream consumption and quantify `S-O` and replay overhead. For suspected interactions replay X, Y and both: paired elapsed gains `Gx=S-Rx`, `Gy=S-Ry`, `Gxy=S-Rxy`, interaction `Gxy-Gx-Gy`. Use times, not ratios. Residual time estimates this intervention, not an attainable speed or a mathematical lower bound.

For controlled work counters at four corners with `N0 < N1` and `K0 < K1 <= N0`, compute `(W11-W10-W01+W00)/((N1-N0)*(K1-K0))`. Additive main effects cancel. Nonzero means interaction here, not waste or proof of `O(NK)`; zero doesn't prove separability. Repeat on other rectangles and compare required output.

## Remote CI

Apply the [pipeline proof gate](multipliers.md#pipeline-proof-gate). Combine workflow definitions, runner capacity and real job/step timestamps (`gh run view <id> --json jobs`). For each matrix cell/job, `ready = max(release, predecessor finishes)`, `finish = ready + queue/wait + elapsed`. Include approvals, setup, transfers and post-actions once. Measure **last required conclusion on the evaluated SHA minus event time** across workflows, per run, then summarize; don't combine marginal percentiles.

A precedence-only longest path ignores scarce runners, concurrency groups, `max-parallel`, stragglers and contention. Recompute the schedule after each cut. Two parallel 4-minute builds plus 6-minute tests finish in 10 minutes; sharing a build behind a 2-minute transfer barrier takes 12. For caches include validation, transfer and save in `hit_rate*hit_cost + (1-hit_rate)*miss_cost`, then assess gate impact.

Interleave matched source snapshots on comparable remote runners. Record OS/image, event, attempt and cache state; separate cold, warm, incremental, docs-only and full builds. Report successful gate latency alongside queue time, first actionable failure, retries, flakes, cancellations, runner-minutes and charges. Never discard censored runs silently. Local stage measurements are projections, not remote wins.
