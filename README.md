# plumb

Performance engineering rules for coding agents. Works with any language.

When you ask a coding agent to make code faster, it often adds caches, indexes, or rewrites without checking if they are needed. Sometimes the right fix is a 5-line change, sometimes it is deleting an old cache, and sometimes the code is already fast enough and should not be touched.

This skill makes the agent measure first and pick the simplest change that meets the target:

1. Measure the whole operation under real conditions.
2. If it already meets the budget, stop. Check if you can remove existing complexity instead.
3. If it misses the budget, try small, boring fixes first and measure again.
4. Only add caches, indexes, or concurrency if the remaining gap is worth the upkeep.
5. Verify behavior against the original code and report the diff size next to the numbers.

## Install

Clone it into your agent's skills folder:

```sh
git clone https://github.com/tohumi/plumb.git ~/.agents/skills/plumb
```

Or install it with the Skills CLI:

```sh
npx skills add tohumi/plumb
```

## Files

- [SKILL.md](SKILL.md) — Core 5-stage protocol (~10 KB): budgets, stop gate, subtraction rules, verification, and three depth levels (`Quick Pass`, `Standard Investigation`, `Deep Architecture Review`).
- [references/measurement-and-diagnosis.md](references/measurement-and-diagnosis.md) — Paired A/B and A/A benchmarks, decoupled confirmation, noise and quantization tables, open-loop tails, env hygiene, and source papers.
- [references/architecture-patterns.md](references/architecture-patterns.md) — Single-threaded COST checks, workload-shape controls, conditional patterns, runtime diagnostics, and common language traps.
- [references/adversarial-audit.md](references/adversarial-audit.md) — Fresh-context review checklist: keep/remove decisions, semantic disagreements, agent-specific traps, derived-index checks, and memory-retention tests.
- [references/delegation-and-worksheets.md](references/delegation-and-worksheets.md) — Lower-bound 10-resource worksheet, Amdahl rules, and subagent prompt templates (loaded only when needed).

## License

MIT
