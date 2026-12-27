# Local Plumb reports

Resolve `$PLUMB` to the installed skill directory. For `/plumb report`, run `python3 -B "$PLUMB/scripts/plumb_report.py"` from the project root and show the Markdown. If recording is off, explain how to opt in. Never enable it on the user's behalf or infer missing history.

Project decision counts work independently of telemetry. They reflect the current worktree. Stale evidence, file fallback and possible duplicates overlap the status counts. File fallback counts decisions saved with at least one unresolved optional symbol. When asked about a specific decision, use [targeted lookup](memory.md#recall). Reporting never saves, approves or replays anything. The share preview skips project memory entirely.

For a shareable summary, append `--share` to the same invocation. Show the exact output for review. It contains counts by version, check and verdict or agent mode. It omits dates and speedups. Even small counts can be identifying. The command only prints locally. Sending the preview requires a separate user request and destination.

For a PR draft, combine the current task's verified results with its scope, checks and remaining risks. Keep unrelated history out. Never attribute the last local measurement to a specific patch without separate evidence.

## Recording

- Opt in with `PLUMB_TELEMETRY_DIR` set to a private absolute directory outside the repository and any evidence directory. Keep it local and unsynced. Never populate it from repository settings. Unset the variable to stop. The user can remove `events.jsonl` there to clear history. There is no automatic expiry.
- `plumb-ab.py` records one result for a scored primary, guard or suite invocation, including replays. Suites count once across all cases. Exploratory scores count as insufficient evidence. Planning, invalid invocations and reports are excluded. Do not mark a task that ran the timing filter.
- For a completed task without the timing filter, if opted in, run `python3 -B "$PLUMB/scripts/plumb_report.py" --mark MODE` once. Choose the requested mode from `performance`, `cost`, `bug`, `stress` or `prune`. Use `performance` for plain Plumb. Skip cancelled tasks and ambiguous modes. Marks describe activity only. A missing mark is unknown.
- Each line stores schema, Plumb version, UTC day, source and mode. Measurements add a verdict and optionally the primary speedup for a passing primary or accepted suite. Guard passes certify a margin only. The history excludes prompts, paths, identifiers, digests, raw samples, commands and reasons.

The report covers all retained records. A timing decision describes its declared gates only. Never add the two sources to estimate users, completed tasks or adopted changes.
