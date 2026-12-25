# Verification: estimate first, confirm once

## Freeze the experiment

Pilot native callers and A/A. Freeze baseline, exact candidate, workloads, absolute saving, relative margins, resources, order tolerance, independent unit, block count and analysis **before fresh data**. Require one primary **and all** guards. No pooling, rerolls, extra looks or picking a winner.

**Suite sizing:** map `changed exposure → plausible harm → cheapest discriminating case`. Verify the harness enters every changed path and mode/table arm; include a zero-reuse guard for deduplicating or caching kernels. Start with 2–4 distinct timing guards, never cap obligations. Cover tiny/no-benefit, opposite and independent risks; share a case only with demonstrated reach and sensitivity. Keep broad untimed correctness and exploratory screens separate. Pilot A/A and disposable A/B across independent units. Size slots without changing history; choose fixed `N` for the whole decision including order and controls (e.g., at α=.05: `N=8` needs `7/8`, `N=12` needs `10/12`, `N=16` needs `12/16`, `N=18` needs `13/18`; with 13 guards at q=.90 each, `N=12` clears all 13 only ~22% vs ~92% at `N=18`). If it won’t fit budget, narrow the **edit** before lock, not the evidence. Keep every required guard; never drop a losing case.

**Guard the history:** freeze engine, starting state, partition and horizon. For streams compare one contiguous call vs realistic chunks of identical bytes. For JIT/state screen early and late windows on each relevant schedule with matched histories. Count complete operations, not calls. Guard both supported schedules. Sign or margin flip? Separate code warmup from state growth; confirm affected exposures separately in fresh processes, timing inside each child. Never pick the best warmup.

Match inputs within blocks, freeze input bytes outside edited files, reset state, batch above clock noise without changing exposure, consume every result. Verify outputs and effects independently; parity isn’t correctness. Check paired absolute savings and resources separately. For tails schedule open-loop arrivals; include queues, drops and timeouts.

## Native blocks

Randomize each block independently by fair coin. A = original, B = candidate. Emit execution-order **ns/op** and a deterministic digest of consumed results for every slot, e.g.:

```text
ABBA 1032:7af2 511:7af2 507:7af2 1028:7af2
BAAB 508:98cc 1037:98cc 1029:98cc 515:98cc
```

After producer success use the [filter](../scripts/plumb-ab.py). Bash: `PLUMB` = skill, `EVIDENCE` = private scratch. Save plan, blocks, commands and seeds; use the same fixed count:

```bash
node bench.mjs primary 8 > "$EVIDENCE/primary.blocks" &&
  python3 "$PLUMB/scripts/plumb-ab.py" --stdin --blocks 8 --parity --min-win 5 --json < "$EVIDENCE/primary.blocks"
```

Repeat per guard with separate data and `--guard --max-regress 5`. Check every pipeline exit. Decimal times `1e-32..1e32`; four equal full result hashes per block (`[A-Za-z0-9_.+-]{1,128}`). Blank lines and whitespace-separated `#` comments ignored. Never reorder or splice sessions.

Minimal `--suite PLAN.json` + header example (illustrative `N`; replace identities; keep logs and verdict JSON **outside** the suite directory; no `cases` or `plan_sha256` input keys):

```text
{"version":1,"run":"r1","original":"tree-a","candidate":"tree-b",
 "harness":"bench-v1","blocks":16,"alpha":"0.05","min_win":"5",
 "max_regress":"5","max_order_gap":"5",
 "primary":"main","guards":["tiny","opposite"],"aa":["control"]}
h=$(shasum -a 256 PLAN.json | cut -d' ' -f1)
for id in main tiny opposite control; do printf '# plumb-suite-v1 %s %s\n' "$h" "$id" > "$id.blocks"; done
```

## Decision contract

- **Single-case confirmation requires `--blocks N --parity`.** Otherwise timings are exploratory. Counts 1–10000; default α=.05. Predeclare finite decimal margins in percent. `--json` emits one object including `verdict` and `reason`, even on errors. Exit 0 = PASS; 1 = PARITY_MISMATCH or CONFIRMED_REGRESSION; 2 = INVALID; 3 = INSUFFICIENT_EVIDENCE. Only 0 passes a timing gate.
- **Native speed suite (`--suite PLAN.json`):** freeze expected IDs before fresh data; lock tree/harness IDs, run ID and plan SHA-256 before collecting `<id>.blocks` (first line `# plumb-suite-v1 <plan-sha256> <case-id>`). Requires fixed `blocks` and parity on primary + all guards (plus symmetric equivalence on optional `aa`). Require producer success, matching plan/run, exit 0 and `ACCEPT`; check absolute benefit, correctness, resources and required controls separately. Anything missing or gray blocks delivery (`REJECT`, exit 1/2/3).
- Per block compute `R = A1*A2/(B1*B2)` (squared speedup). Report `S = exp(median(log(R)/2))` and `100*(1/S-1)` latency change, not a ratio of pooled slot medians. Negative change means faster. ABBA/BAAB cancels linear position drift **in log time**, not cache priming, curvature or process effects.
- For sorted `R` and one-based ranks take the largest `k` with `sum(comb(N,i), i=0..k-1) <= alpha * 2^N`. Lower and upper are `sqrt(R[k])` and `sqrt(R[N-k+1])`, **separate one-sided** bounds. Given independent blocks with a common population median, coverage is at least one minus that binomial tail; no symmetry needed. Correlated iterations in one process aren't independent replicates. If process variation dominates, use independent process-level blocks. No filter can infer independence or honest randomization from text.
- At N=8, α=.05, k=2: 7/8 must strictly clear the margin (96.484375% one-sided coverage floor). Power is only 50.3% if each block clears it with probability .8, before order checks. N=4 has no finite bound at this α. Choose N from pilot noise and the smallest useful effect.
- For fractional saving `p` or tolerated increase `g`, require lower **strictly above** `1/(1-p)` or `1/(1+g)` respectively. Upper strictly below `1/(1+g)` indicates regression in either mode. Compare squared ratios and binomial tails exactly; ties stay in N and favor neither side. `margin_counts` uses the selected goal, not 1×. JSON thresholds and α are rational strings; displayed estimates and endpoints are approximate.
- **Order veto:** both orders required; each median must strictly clear the decision boundary. Let `lo,hi` be order speedups. If `100*(hi/lo-1)` exceeds `--max-order-gap` (default 5%), also require `lo²/hi > target` for PASS or `hi²/lo < reg` for regression (exact squared comparisons). Investigate sparse splits and suspicious A/A; never shop seeds.

## Fresh processes

```bash
python3 "$PLUMB/scripts/plumb-ab.py" './before-wrapper' './after-wrapper' --blocks 8 --parity --timeout 60
```

Two POSIX-quoted argv strings, **no shell**. Each trusted wrapper runs in a fresh empty working directory; use absolute input paths. Propagate child failures, wait for all work, keep logs separate and emit a nonempty deterministic result or artifact manifest on stdout (≤1 MiB). Stdin and stderr go to null. Capture is timed, SHA-256 comparison is not. Exclude expensive validation from the timing via a separate parity study when it changes the operation; don't certify silent, unverified output. Timeout defaults to 300 s per slot. Supervise descendants in the wrapper, especially on Windows.

Fresh process ≠ cold caches. Use equivalent per-arm snapshots for cold, warm and incremental states; isolate dependency stores, build trees and daemons. Default zero warmup pairs; requested warmups also check parity. Save the generated seed; `--seed` is for replay, not shopping. Eight blocks cost 32 launches plus two per warmup pair.

## Counterfactuals

Measure untouched `O` and sham `S` (real work with replay plumbing). Randomize replicated conditions, preserve downstream consumption and quantify `S-O` and replay overhead. For suspected interactions replay X, Y and both: paired elapsed gains `Gx=S-Rx`, `Gy=S-Ry`, `Gxy=S-Rxy`, interaction `Gxy-Gx-Gy`. Use times, not ratios. Residual time estimates this intervention, not an attainable speed or a mathematical lower bound.

For controlled work counters at four corners with `N0 < N1` and `K0 < K1 <= N0`, compute `(W11-W10-W01+W00)/((N1-N0)*(K1-K0))`. Additive main effects cancel. Nonzero means interaction here, not waste or proof of `O(NK)`; zero doesn't prove separability. Repeat on other rectangles and compare required output.

**Material cut:** name remaining repeated work, plausible net caller saving and probe cost. Before eligibility bridge the shortfall; after it beat a separate incremental hurdle (default: larger of 5% of current time, absolute floor and pilot noise) or simplify. Rank by saving per added cost including guards. One leaf try per mechanism; then test a different cause or stop. Count only material feasible gains as progress. Record the stop reason.

## Remote CI

Apply the [pipeline proof gate](multipliers.md#pipeline-proof-gate). Combine workflow definitions, runner capacity and real job/step timestamps (`gh run view <id> --json jobs`). For each matrix cell/job, `ready = max(release, predecessor finishes)`, `finish = ready + queue/wait + elapsed`. Include approvals, setup, transfers and post-actions once. Measure **last required conclusion on the evaluated SHA minus event time** across workflows, per run, then summarize; don't combine marginal percentiles.

A precedence-only longest path ignores scarce runners, concurrency groups, `max-parallel`, stragglers and contention. Recompute the schedule after each cut. Two parallel 4-minute builds plus 6-minute tests finish in 10 minutes; sharing a build behind a 2-minute transfer barrier takes 12. For caches include validation, transfer and save in `hit_rate*hit_cost + (1-hit_rate)*miss_cost`, then assess gate impact.

Interleave matched source snapshots on comparable remote runners. Record OS/image, event, attempt and cache state; separate cold, warm, incremental, docs-only and full builds. Report successful gate latency alongside queue time, first actionable failure, retries, flakes, cancellations, runner-minutes and charges. Never discard censored runs silently. Local stage measurements are projections, not remote wins.

## Blind challenge

Step 1 risks → P0 + P1. Already edited when risk, disputed evidence or post-COST reversal surfaces → P1 only. No reviewer for routine tweaks. Use fresh reviewers (e.g. `task` with `agent: reviewer`) when allowed, never a transcript watcher. Reserve confirmation first; ≤20% total spend, two contacts max. Builder alone edits. Bind messages to exact snapshots:

- **P0 before edits:** send `original | neutral task | public obligations | gates | budget` only. No plan, guesses or history. Request ≤3 legal probes: `source | trigger | expected | replay | reach/sensitivity`. Settle requirements and lock probes; seal cases only with enforced isolation.
- **P1 at lock — capability-aware dispatch:** Use an allowed fresh execution-capable reviewer if available; otherwise obtain an independent prediction and runnable probe, have Builder replay both snapshots, label who executed each probe and withhold any required independent-execution claim. Include in the message: *"Inspect full diff incl. new files before results; verify what ships builds. Predict the strongest legal observable difference. If host policy permits, you are explicitly authorized to execute one bounded native probe on both locked trees using `<tool>` and write only in `<scratch>/p1` (include P0 cases where possible). Edit neither tree. Return `obligation/source | tree IDs | probe + command | reached | expected | A/B observations + exits | verdict | gaps`, or the exact blocker and a checkable trace. Then audit raw pilots, A/A, selection, omissions and CI obligations. No design votes or quota."*
- **Resolve:** Missing execution receipt without blocker → incomplete. Record who actually ran each probe (Builder replay ≠ independent execution). Builder must replay disputed observations on both trees before dismissal, even if citing a frozen exclusion. No replay → withhold disputed claim. `REFUTED` legal witness/proof → reject; `UNSUPPORTED` missing gate → withhold; `NOT_FALSIFIED` no extra objection, never a waiver; `LEAD` speculation only, nonblocking. After `REFUTED`, allow one repair before confirmation: relock, replay the exact failing case plus an adjacent negative control, repeat affected checks; new high-risk behavior requires independent delta review or withdrawal. No evidence transfer across edits or retry after failed confirmation.
- **Report:** `sealed`, `preblind/open`, `post-only` (note same model), `self-check` or `routine`. If blocked by host or budget, record why, write the strongest legal disproof before editing (before results if late), then run it. Missing record → review unsupported; self-check never satisfies required independence.
