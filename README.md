# Plumb (v6.1) — Make Work Disappear, Then Delete the Machinery

**Systems-level performance engineering and invariant-directed bug hunting in any language — runtime code, test suites, and CI/build pipelines.**

> **Make work disappear. Prove which work disappeared. Then make the machinery that eliminated it as small as possible.**

## Install & Use

```sh
npx skills add tohumi/plumb
```
*(Or clone directly into `~/.agents/skills/plumb` / `.claude/skills/plumb`.)*

Run `/plumb` (or point your coding agent at `SKILL.md`) on a hot path, slow test suite, or slow CI/build pipeline, or use focused routes:
- `/plumb` — full 6-step architectural speedup + bug-hunting loop
- `/plumb bug` / `/plumb stress` — invariant-directed native bug hunting & post-failure probes
- `/plumb cost` — audit or delete an existing cache, index, or parallel layer
- `/plumb prune` — safe dead-code removal

## What Makes Plumb v6.1 Different

1. **Target Budgets (`T10`, `T100`) + Work Ledger + Zoom One Level Up:** stop polishing a 40% leaf (mathematically capped at 1.67× by Amdahl's law). Count roundtrips, passes, copies, allocations, duplicate builds, and serial CI stages — and look one level *above* the bottleneck for whole bundles of work that disappear together.
2. **Three Competing Architectures Before Touching a Leaf:** always contrast *Eliminate work* vs *Change representation / topology* vs *Change lifetime / granularity* before coding.
3. **Executable Counterfactuals First:** prove with a disposable sham-controlled stub/skip prototype whether removing the suspected bundle actually reaches `T10` before generalizing.
4. **Mandatory Post-Win COST Subtraction & Whole-Codebase Blast Radius:** after the fastest correct checkpoint, ablate every new cache/index/overlay against the direct implementation (`D` vs `N` vs `G`), prefer shorter-than-original diffs, and reject local speedups that spread fragile invariants across the codebase.
5. **Invariant-Directed Bug Hunting + Validated Oracles + Universal Post-Failure Probe:** target exact transitions where assumptions temporarily turn false, prove the oracle catches a planted fault, and always test whether a normal call breaks *after* an error/interruption — including CI cache-poisoning, path-filter deadlocks, and silent-fallback traps.
6. **One Tiny Zero-Dependency UNIX Statistical Filter (`scripts/plumb-ab.py`):** zero bloat, zero JSON manifests, zero IPC protocols. Agents write native loops in Go/JS/Rust/Python and pipe `ABBA/BAAB` blocks straight into `| plumb-ab.py --stdin` for exact one-sided binomial sign bounds, per-slot digest parity, and order-bias checks (plus a cold-process 1-liner mode for CLIs & build/test stages).

## Files
- [`SKILL.md`](SKILL.md) — Core 6-step loop & routes (`/plumb`, `/plumb bug`, `/plumb stress`, `/plumb cost`, `/plumb prune`).
- [`scripts/plumb-ab.py`](scripts/plumb-ab.py) — Zero-dependency exact `ABBA/BAAB` UNIX filter & cold-process benchmarker.
- [`references/multipliers.md`](references/multipliers.md) — Whole-operation architectural multipliers (runtime + CI/build critical-path DAGs), native profiler 1-liners, and language traps.
- [`references/bug-hunting.md`](references/bug-hunting.md) — Invariant-directed native attacks, oracle validation, post-failure probe, CI traps, and evidence table.
- [`references/verification.md`](references/verification.md) — `plumb-ab.py` usage, sham + 2×2 counterfactuals, CI critical-path verification, and 4-line native $H_{NK}$ checks.
- [`references/prune.md`](references/prune.md) — Safe dead-code removal route.
