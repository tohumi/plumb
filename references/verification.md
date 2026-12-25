# Honest Native Verification & Counterfactuals (v6.1)

Own the native measurement loop in Go, JS/TS, Python, or Rust — pipe randomized `ABBA / BAAB` blocks straight into [`scripts/plumb-ab.py`](../scripts/plumb-ab.py) for exact statistical inference without JSON manifests or IPC boilerplate.

---

## 1. Using `scripts/plumb-ab.py` (Zero-Dependency UNIX Filter)

### Mode A: Native In-Process Pipe (`--stdin`, Recommended)
Your native benchmark owns JIT warmup, inner-loop batching (≥ 5–20 ms per slot), identical inputs across slots, state reset, and independent fair-coin randomization of `ABBA` vs `BAAB`. Emit **one complete randomized block per line** (`ns/op`, positive finite) with optional `:digest` parity per slot:

```text
ABBA 1032:7af2 511:7af2 507:7af2 1028:7af2
BAAB 508:7af2 1037:7af2 1029:7af2 515:7af2
```

Pipe directly into `plumb-ab.py`:
```sh
# Primary workload (requires 5%+ latency reduction at exact one-sided alpha=0.05)
node bench.mjs primary | tee /tmp/primary.blocks | python3 <skill_dir>/scripts/plumb-ab.py --stdin --blocks 8 --min-win 5

# Guard workload (tiny / adverse: requires lower bound > 1 / 1.05, NOT > 0.95!)
node bench.mjs tiny    | python3 <skill_dir>/scripts/plumb-ab.py --stdin --blocks 8 --guard --max-regress 5
```

- **Why raw `A 100` / `B 80` streams are rejected:** unpaired streams cannot separate treatment from warmup, thermal drift, or cache carryover, and grouping them afterward does not retroactively randomize them.
- **Exact math:** for block $b$, $D_b = \frac{1}{2} \sum_{j=1}^4 (\mathbb{1}[A_j]-\mathbb{1}[B_j]) \ln t_j$. Sorting $D_{(1)} \le \dots \le D_{(n)}$, `plumb-ab.py` computes the exact binomial sign-test index $k = \max\{j : \sum_{i=0}^{j-1}\binom{n}{i}/2^n \le \alpha\}$. At $n=8, \alpha=0.05$, $k=2 \Rightarrow \exp(D_{(2)})$ is the exact **96.48% one-sided lower bound** for the common median speedup (zero symmetry assumption!).
- **Exit codes:** `0` = `PASS`, `1` = `CONFIRMED_REGRESSION` / `PARITY_MISMATCH`, `2` = `INVALID`, `3` = `INSUFFICIENT_EVIDENCE`.
- **Order-bias check:** `plumb-ab.py` prints `ABBA` and `BAAB` medians separately — large disagreement signals carryover or GC/cache contamination.

### Mode B: Cold-Process 1-Liner & CI/Build Pipelines
For CLIs, compilers, build scripts, or cold-start tests (explicitly labeled `COLD PROCESS`, never confused with in-process steady state):
```sh
python3 <skill_dir>/scripts/plumb-ab.py "./bin_orig input" "./bin_new input" --blocks 8 --parity
```
For **multi-minute CI workflows** where 8 remote ABBA blocks are impractical:
1. Extract real baseline job & step durations from CI logs (`gh run view <id> --json jobs`) and compute the **critical-path wall time** (`max` across parallel jobs, `sum` along the longest serial chain).
2. Benchmark every locally runnable hot stage (`test`, `typecheck`, `build`, `package`) using `plumb-ab.py` cold-process mode (`--blocks 4`–`8`, checking output/artifact parity!).
3. Verify on **both cold-cache and warm-cache** paths that zero test cases, typechecks, security/secret checks, or packaging assertions were silently skipped or weakened, and that required status checks still fire on path-filtered PRs.

---

## 2. Executable Counterfactuals (Before Building General Machinery)

### A. Sham + 2×2 Factorial Counterfactual
Before committing to a rewrite of Stage $X$ or Stage $Y$, run a disposable counterfactual on **real ordinary inputs**:
- **`O`:** untouched pipeline.
- **`S00` (Sham):** identical hook/plumbing as replay, still computes real $X$ and $Y$. Verify `S00 − O` is negligible before trusting attribution!
- **`R10` / `R01` / `R11`:** replay recorded output for $X$, $Y$, and BOTH together (keeping downstream output consumption intact!).
- Within each block: $G_X = T(S_{00})-T(R_{10})$, $G_Y = T(S_{00})-T(R_{01})$, $G_{XY} = T(S_{00})-T(R_{11})$, interaction **$I = G_{XY} - G_X - G_Y$**.
- **Target budget check:** if residual $T(R) > T_{10}$, that cut alone cannot achieve 10× — widen scope or cut an interacting bundle together (e.g., parallel 100 ms + 98 ms branches show $G_X=2, G_Y=0$, but $G_{XY}=90, I=+88\text{ ms}$!).

### B. 2-Axis Mixed Finite Difference ($H_{NK}$, 4 Lines Inside Your Native Harness)
On deterministic work counters (visits, comparisons, copied bytes, SQL calls) over 4 corners $(N_0,K_0), (N_0,K_1), (N_1,K_0), (N_1,K_1)$ with $K \le N$:
```python
H = (W11 - W10 - W01 + W00) / ((N1 - N0) * (K1 - K0))
```
- Cancels arbitrary additive $f(N)+g(K)$ main effects.
- **Honest interpretation:** nonzero $H$ proves an **interaction** between axes over that rectangle — it does **not** alone prove exact $O(NK)$ ($N^2K$, $NK^2$, or thresholds also give nonzero $H$). Always repeat across rectangles and compare `H_work` against `H_useful_output`.

---

## 3. Discipline & Scope Boundaries

- **Separate ordinary workloads from synthetic DoS fixes:** never claim a 500× speedup on a crafted bomb as an ordinary-workload win.
- **Predeclare block count (`--blocks 8`):** never append blocks until a noisy result turns green; use fresh confirmation data after selecting the final candidate.
- **Open-loop vs. closed-loop:** closed-loop loops hide queueing tails (Coordinated Omission). Scope single-caller latency explicitly; use open-loop arrivals for p95/p99 service SLOs.
- **Memory & allocations:** use native alloc profilers (`-benchmem`, `pprof -alloc_objects`, `tracemalloc`, heap snapshots) — never rely on cumulative `RUSAGE_CHILDREN` RSS.
