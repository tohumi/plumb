# Plumb v7.3.0

A coding-agent skill for runtime, memory, test, build and CI performance, invariant-directed bug hunting and dead-code audits.

```sh
npx skills add tohumi/plumb
```

Or point your agent at [SKILL.md](SKILL.md). Arguments are prompts:

- `/plumb` — triage callers, count `work/output` multipliers across `N, 2N, 4N`, preflight and freeze guards, remove work and confirm the exact patch (with a capability-aware [blind challenge](references/verification.md#blind-challenge) on high-risk or disputed changes). For CI, prove equivalent checks and rank by gate seconds recoverable before changing the job graph.
- `/plumb cost` — [challenge a layer](references/multipliers.md#layer-ablation) against a direct path. Simplicity breaks ties only among eligible alternatives.
- `/plumb bug` or `/plumb stress` — [target and validate risky transitions](references/bug-hunting.md) (including spec validators and fast/SIMD/fallback path parity).
- `/plumb prune` — [prove unreachability](references/prune.md). Audit by default.
- `/plumb report` — [summarize project decisions, local measurements and agent marks](references/report.md). The shareable preview omits decisions, dates and ratios.

## Project memory

Ask Plumb to “remember why we kept the direct path for tiny requests.” It saves one reviewable Markdown record under `.plumb/decisions/` only when asked. Files can travel with the project through normal Git review. Plumb never stages or publishes them.

On later tasks the agent [looks up relevant decisions](references/memory.md) and checks their files, symbols, callers, dependencies and tests. The initial answer contains at most three hints and 1,200 characters. Changed assumptions and competing decisions trigger review. A user can also ask Plumb to rescore a saved native suite against the original local evidence.

Memory works with telemetry off and Python's standard library alone. Python symbols use the built-in AST. When available, the optional `ast-grep` CLI can track [definitions in other languages](references/memory.md#symbol-tracking), including Rust, Go, TypeScript and C++. Plumb keeps a whole-file fallback for teammates without the tool. There is no automatic installation, background service or persistent search database.

## Optional local history

History is off by default. To opt in, set `PLUMB_TELEMETRY_DIR` to a private absolute directory outside your repository and evidence directories in the environment that runs Plumb. For example, run `export PLUMB_TELEMETRY_DIR="$HOME/.local/state/plumb"` before starting the agent. Unset it to stop recording. Local history alone never sends anything. The share preview stays offline.

## Optional aggregate sharing

**Off by default.** Ask `/plumb report` to enable or disable voluntary sharing. With [separate consent](references/report.md#voluntary-sharing) and the default private history path above, every eight new events send one 41-byte HTTPS packet to `metrics.tohumi.com`. It contains a protocol version, release line and counts of verdicts and modes. No identifier, source, project data, exact speedup or prior history is included.

Cloudflare processes the connection IP and timing. The Worker could access the IP but does not read or store it. The [collector](analytics/README.md) stores daily totals, pruned to 90 days on each successful batch. Small groups may be distinctive. For full network privacy, leave sharing off.

See the [delivery plan](ROADMAP.md) for release checks and upcoming evaluation work.

## Evidence

The [Python 3 standard-library filter](scripts/plumb-ab.py) preflights suite sizing (`--preflight PLAN.json [--q DECIMAL]`), verifies multi-case native suites (`--suite PLAN.json` with optional per-case `blocks_by_case` and primary `min_save_ns`), consumes randomized native ABBA/BAAB blocks, or launches two trusted commands. Read the [experiment and exit contract](references/verification.md#decision-contract) first. Confirmation requires explicit `--blocks N --parity` (or `--suite PLAN.json`), independent evidence and agreement across orders. No unverified or inconclusive guard passes. Local stage gains do not establish a [remote CI win](references/verification.md#remote-ci).

`PASS` concerns one timing margin for one patch. It does not certify behavior, the full patch, or the skill release. A release comparison needs independent randomized matched sessions on held-out projects against both no skill and the previous release, with unchanged submissions, regressions, no-ops, failures and costs reported. No release advantage is claimed here.
