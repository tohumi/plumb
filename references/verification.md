# Verification: estimate first, confirm once

## Freeze the experiment

Pilot native callers and A/A. Freeze baseline, exact candidate, workloads, absolute saving, relative margins, resources, order tolerance, independent unit, block counts and analysis **before fresh data**. Require one primary **and all** guards. No pooling, rerolls, extra looks or picking a winner.

**Suite sizing:** map `changed exposure → plausible harm → cheapest discriminating case`. Verify the harness enters every changed path and mode/table arm; include tiny, zero-benefit and zero-reuse guards for fast paths, caches or deduplicating kernels. Start with 2–4 distinct timing guards, never cap obligations. Cover opposite and independent risks; share a case only with demonstrated reach and sensitivity. Keep broad untimed correctness and exploratory screens separate. Pilot A/A and disposable A/B across the real independent units (process-block, reset-block or host-block — record how independent histories were obtained). Run `--preflight PLAN.json --q 0.90` before fresh data to check attainable sign ranks, total slot cost (`4·ΣNᵢ`), missing-order probability (`2^(1−Nᵢ)`) and sign-only multi-guard sensitivity (note: actual whole-suite pass rate is lower after order-gap veto and two-way A/A controls). Allocate fewer fixed blocks to strong primaries and more to tight guards via `blocks_by_case` when budgets are tight — freeze every `Nᵢ` before confirmation data. If the full suite won’t fit budget, narrow the **edit** before lock, not the evidence. Keep every required guard; never drop a losing case.

**Guard the history:** freeze engine, starting state, partition and horizon. For streams compare one contiguous call vs realistic chunks of identical bytes. For JIT/state screen early and late windows on each relevant schedule with matched histories. Count complete operations, not calls. Guard both supported schedules. Sign or margin flip? Separate code warmup from state growth; confirm affected exposures separately in fresh processes, timing inside each child. Never pick the best warmup.

Match inputs within blocks, freeze input bytes outside edited files, reset state, batch above clock noise without changing exposure, consume every result. Verify outputs and effects independently; parity isn’t correctness. Check paired absolute savings and resources separately.

## Native blocks

Randomize each block independently by fair coin. A = original, B = candidate. Emit execution-order **ns/op** and a deterministic digest of consumed results for every slot, e.g.:

```text
ABBA 1032:7af2 511:7af2 507:7af2 1028:7af2
BAAB 508:98cc 1037:98cc 1029:98cc 515:98cc
```

After producer success use the [filter](../scripts/plumb-ab.py). Bash: `PLUMB` = skill, `EVIDENCE` = private scratch. Save plan, preflight, blocks, commands and seeds outside production.

Recommended multi-case confirmation (`--preflight` first, then `--suite PLAN.json`; keep logs and verdict JSON **outside** the suite directory; optional `blocks_by_case` and `min_save_ns` are strict v1 extensions):

```text
{"version":1,"run":"r1","original":"tree-a","candidate":"tree-b",
 "harness":"bench-v1","blocks":18,"blocks_by_case":{"main":8},
 "alpha":"0.05","min_win":"5","min_save_ns":"200",
 "max_regress":"5","max_order_gap":"5",
 "primary":"main","guards":["tiny","opposite"],"aa":["control"]}
python3 "$PLUMB/scripts/plumb-ab.py" --preflight PLAN.json --q 0.90 --json
h=$(shasum -a 256 PLAN.json | cut -d' ' -f1)
for id in main tiny opposite control; do printf '# plumb-suite-v1 %s %s\n' "$h" "$id" > "$id.blocks"; done
python3 "$PLUMB/scripts/plumb-ab.py" --suite PLAN.json --json
```

Single-case diagnostic / confirmation (`--stdin` requires `--blocks N --parity`; add `--guard --max-regress 5` for guards or `--min-save-ns` for primary):

```bash
node bench.mjs primary 8 > "$EVIDENCE/primary.blocks" &&
  python3 "$PLUMB/scripts/plumb-ab.py" --stdin --blocks 8 --parity --min-win 5 --json < "$EVIDENCE/primary.blocks"
```

Check every pipeline exit. Decimal times `1e-32..1e32`; four equal full result hashes per block (`[A-Za-z0-9_.+-]{1,128}`); case files bounded at 16 MiB. Blank lines and whitespace-separated `#` comments ignored. Never reorder or splice sessions.

## Decision contract

- **Preflight (`--preflight PLAN.json [--q DECIMAL]`):** parses the exact plan without reading `.blocks` or running commands. Exit 0 = `READY` (planning only, never delivery), 2 = `INVALID`, 3 = `INSUFFICIENT_EVIDENCE` (at least one case has no finite sign rank). With `--q`, reports `relative_sign_only` power under independence (`∏sᵢ`) and without between-case independence (`max(0, 1−Σ(1−sᵢ))`).
- **Single-case confirmation requires `--blocks N --parity`.** Otherwise timings are exploratory. Counts 1–10000; default α=.05. Predeclare finite decimal margins in percent. `--json` emits one object including `verdict` and `reason`, even on errors. Exit 0 = PASS; 1 = PARITY_MISMATCH or CONFIRMED_REGRESSION; 2 = INVALID; 3 = INSUFFICIENT_EVIDENCE. Only 0 passes a timing gate.
- **Native speed suite (`--suite PLAN.json`):** freeze expected IDs, per-case `blocks_by_case`, optional `min_save_ns`, run/tree/harness IDs and plan SHA-256 before collecting `<id>.blocks` (first line `# plumb-suite-v1 <plan-sha256> <case-id>`). Nonempty `aa` requires `max_regress > 0` (zero tolerance cannot show symmetric equivalence on one sample); `aa` may be omitted or `[]` (never `null`). Requires fixed `blocks` per case and parity on primary + all guards (plus symmetric equivalence on optional `aa`). Because delivery requires **all** gates (`∩ passᵢ`), intersection–union testing preserves `P(ship | any gate false) ≤ α` even with heterogeneous per-case fixed `Nᵢ` — no blanket Bonferroni penalty on delivery, though multi-guard power requires sizing `Nᵢ` via `--preflight`. Require producer success, matching plan/run, exit 0 and `ACCEPT`; check correctness, resources and external controls separately. Anything missing or gray blocks delivery (`REJECT`, exit 1/2/3; priority 1 > 2 > 3).
- Per block compute `R = A1*A2/(B1*B2)` (squared speedup) and paired absolute saving `D = (A1+A2−B1−B2)/2` in ns/op. Report `S = exp(median(log(R)/2))`, `100*(1/S-1)` latency change and paired `paired_save_ns`, not a ratio or difference of pooled slot medians. Negative latency change means faster. ABBA/BAAB cancels linear position drift **in log time**, not cache priming, curvature or process effects.
- For sorted `R` and one-based ranks take the largest `k` with `sum(comb(N,i), i=0..k-1) <= alpha * 2^N` (`need = N − k + 1`). Lower and upper are `sqrt(R[k])` and `sqrt(R[N-k+1])`, **separate one-sided** bounds. Given independent blocks with a common population median, coverage is at least one minus that binomial tail; no symmetry needed. Correlated iterations in one process aren't independent replicates (e.g. AR(1) ρ=0.6 can triple Type-I error). If process variation dominates, use independent process-level blocks. The filter emits advisory `dependence` diagnostics (`lag1_autocorr`, `margin_sign_runs`), which never certify independence.
- For fractional saving `p` or tolerated increase `g`, require lower **strictly above** `1/(1-p)` or `1/(1+g)` respectively. Upper strictly below `1/(1+g)` indicates regression in either mode. When optional `min_save_ns` is predeclared on primary, also require `D[k] > min_save_ns` and both order medians of `D` strictly above `min_save_ns` (preserving relative `CONFIRMED_REGRESSION` priority). Compare squared ratios, differences and binomial tails exactly; ties stay in N and favor neither side. `margin_counts` uses the selected goal, not 1×. JSON thresholds and α are rational strings; displayed estimates and endpoints are approximate.
- **Order veto:** both orders required; each median must strictly clear the decision boundary. Let `lo,hi` be order speedups. If `100*(hi/lo-1)` exceeds `--max-order-gap` (default 5%), also require `lo²/hi > target` for PASS or `hi²/lo < reg` for regression (exact squared comparisons; `order_status` reports `missing`, `within`, `penalized_clear` or `penalized_unclear`). Investigate sparse splits and suspicious A/A; never shop seeds.

## Tail latency (p95 / p99)

Never feed individual requests into `plumb-ab.py` as independent blocks. Schedule open-loop arrivals on a monotonic clock, record `scheduled_ns`, `completed_ns` and `outcome`, and measure `completed − scheduled` including queueing. Explicit drops/timeouts count as failures (`+∞` in loss-aware quantiles) plus separate availability; never trim stalls.

- **Relative typical-window guard:** compute nearest-rank `sorted[ceil(p·m)−1]` per equal isolated open-loop window, pass four window summaries per randomized block into `plumb-ab.py`, and label the result as a window-quantile contrast (not a pooled request SLO).
- **Absolute request SLO (`Pr(L < T) > p`):** under independent requests, count `K` misses/failures (`≥ T`) and require `P(Bin(m, 1−p) ≤ K) ≤ α` (even `K=0` needs at least `ceil(log α / log p)` requests: 59 for p95, 299 for p99 at α=0.05). Under clustered failures use independent window/host replicates, not request-level binomial bounds.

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

Apply the [pipeline proof gate](multipliers.md#pipeline-proof-gate). Combine explicit workflow dependencies/required checks with real attempt-pinned timestamps (`gh run view <id> --attempt <n> --json jobs,databaseId,attempt,event,headSha,createdAt,startedAt,status,conclusion,workflowDatabaseId`; note `gh` omits `needs`, job creation time and runner labels — freeze dependencies and cache step names in an external sidecar, never infer edges from timestamp coincidence). Track three clocks separately: **PR feedback** (push/synchronize event to first actionable failure and to last required conclusion on that SHA), **merge queue** (enqueue to integration across `merge_group` SHA) and **throughput** (merged changes per runner-hour). Compute max over required jobs **per attempt/SHA first**, then quantiles across matched runs; never max marginal p95s.

For each job `j`, `ready = max(release_j, max finish_parent)`, `duration = finish − start`, residual wait `U = start − ready` (negative `U` signals bad edges/clocks; never clamp). Backtrack binding parents from the last required sink and re-solve `finish'` after each cut to rank by **gate seconds recoverable**. A precedence-only longest path ignores scarce runners, concurrency groups, `max-parallel`, stragglers and contention — remove endogenous queue from `U` before simulating pool limits.

Interleave matched source snapshots on comparable remote runners. Record OS/image, event, attempt and cache state; separate cold, warm, incremental, docs-only and full builds. Report successful gate latency alongside queue time, first actionable failure, retries, flakes, cancellations, runner-minutes and charges. Never discard censored runs silently. Local stage measurements are projections, not remote wins.

## Blind challenge

Step 1 risks → P0 + P1. Already edited when risk, disputed evidence or post-COST reversal surfaces → P1 only. No reviewer for routine tweaks. Use fresh reviewers (e.g. `task` with `agent: reviewer`) when allowed, never a transcript watcher. Reserve confirmation first; ≤20% total spend, two contacts max. Builder alone edits. Bind messages to exact snapshots:

- **P0 before edits:** send `original | neutral task | public obligations | gates | budget` only. No plan, guesses or history. Request ≤3 legal probes: `source | trigger | expected | replay | reach/sensitivity`. Settle requirements and lock probes; seal cases only with enforced isolation.
- **P1 at lock — capability-aware dispatch:** Use an allowed fresh execution-capable reviewer if available; otherwise obtain an independent prediction and runnable probe, have Builder replay both snapshots, label who executed each probe and withhold any required independent-execution claim. Include in the message: *"Inspect full diff incl. new files before results; verify what ships builds. Predict the strongest legal observable difference. If host policy permits, you are explicitly authorized to execute one bounded native probe on both locked trees using `<tool>` and write only in `<scratch>/p1` (include P0 cases where possible). Edit neither tree. Return `obligation/source | tree IDs | probe + command | reached | expected | A/B observations + exits | verdict | gaps`, or the exact blocker and a checkable trace. Then audit raw pilots, A/A, selection, omissions and CI obligations. No design votes or quota."*
- **Resolve:** Missing execution receipt without blocker → incomplete. Record who actually ran each probe (Builder replay ≠ independent execution). Builder must replay disputed observations on both trees before dismissal, even if citing a frozen exclusion. No replay → withhold disputed claim. `REFUTED` legal witness/proof → reject; `UNSUPPORTED` missing gate → withhold; `NOT_FALSIFIED` no extra objection, never a waiver; `LEAD` speculation only, nonblocking. After `REFUTED`, allow one repair before confirmation: relock, replay the exact failing case plus an adjacent negative control, repeat affected checks; new high-risk behavior requires independent delta review or withdrawal. No evidence transfer across edits or retry after failed confirmation.
- **Report:** `sealed`, `preblind/open`, `post-only` (note same model), `self-check` or `routine`. If blocked by host or budget, record why, write the strongest legal disproof before editing (before results if late), then run it. Missing record → review unsupported; self-check never satisfies required independence.
