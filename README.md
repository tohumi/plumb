# Plumb v6.5.1

A coding-agent skill for runtime, test, build and CI performance, invariant-directed bug hunting and dead-code audits.

```sh
npx skills add tohumi/plumb
```

Or point your agent at [SKILL.md](SKILL.md). Arguments are prompts:

- `/plumb` — triage callers, freeze the workload and guards, remove work, confirm the exact patch (with a capability-aware [blind challenge](references/verification.md#blind-challenge) on high-risk or disputed changes). For CI, prove equivalent checks before changing the job graph.
- `/plumb cost` — [challenge a layer](references/multipliers.md#layer-ablation) against a direct path. Simplicity breaks ties only among eligible alternatives.
- `/plumb bug` or `/plumb stress` — [target and validate risky transitions](references/bug-hunting.md) (including spec validators and fast/SIMD/fallback path parity).
- `/plumb prune` — [prove unreachability](references/prune.md). Audit by default.

## Evidence

The [Python 3 standard-library filter](scripts/plumb-ab.py) consumes randomized native ABBA/BAAB blocks, verifies multi-case native suites (`--suite PLAN.json`), or launches two trusted commands. Read the [experiment and exit contract](references/verification.md#decision-contract) first. Confirmation requires explicit `--blocks N --parity` (or `--suite PLAN.json`), independent evidence and agreement across orders. No unverified or inconclusive guard passes. Local stage gains do not establish a [remote CI win](references/verification.md#remote-ci).

`PASS` concerns one timing margin for one patch. It does not certify behavior, the full patch, or the skill release. A release comparison needs independent randomized matched sessions on held-out projects against both no skill and the previous release, with unchanged submissions, regressions, no-ops, failures and costs reported. No release advantage is claimed here.
