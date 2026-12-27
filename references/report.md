# Local Plumb reports

Resolve `$PLUMB` to the installed skill directory. For `/plumb report`, run `python3 -B "$PLUMB/scripts/plumb_report.py"` from the project root and show the Markdown. If recording is off, explain how to opt in. Never enable it on the user's behalf or infer missing history.

Project decision counts work independently of telemetry. They reflect the current worktree. Stale evidence, file fallback and possible duplicates overlap the status counts. File fallback counts decisions saved with at least one unresolved optional symbol. When asked about a specific decision, use [targeted lookup](memory.md#recall). Reporting never saves, approves or replays anything. The share preview skips project memory entirely.

For a shareable summary, append `--share` to the same invocation. Show the exact output for review. It contains counts by version, check and verdict or agent mode. It omits dates and speedups. Even small counts can be identifying. The preview prints locally and never goes to the collector. Sending the preview elsewhere requires a separate user request and destination.

For a PR draft, combine the current task's verified results with its scope, checks and remaining risks. Keep unrelated history out. Never attribute the last local measurement to a specific patch without separate evidence.

## Recording

- Opt in with `PLUMB_TELEMETRY_DIR` set to a private absolute directory outside the repository and any evidence directory. Keep it local and unsynced. Never populate it from repository settings. Unset the variable to stop. The user can remove `events.jsonl` there to clear history. There is no automatic expiry.
- `plumb-ab.py` records one result for a scored primary, guard or suite invocation, including replays. Suites count once across all cases. Exploratory scores count as insufficient evidence. Planning, invalid invocations and reports are excluded. Do not mark a task that ran the timing filter.
- For a completed task without the timing filter, if opted in, run `python3 -B "$PLUMB/scripts/plumb_report.py" --mark MODE` once. Choose the requested mode from `performance`, `cost`, `bug`, `stress` or `prune`. Use `performance` for plain Plumb. Skip cancelled tasks and ambiguous modes. Marks describe activity only. A missing mark is unknown.
- Each line stores schema, Plumb version, UTC day, source and mode. Measurements add a verdict and optionally the primary speedup for a passing primary or accepted suite. Guard passes certify a margin only. The history excludes prompts, paths, identifiers, digests, raw samples, commands and reasons.

The report covers all retained records. A timing decision describes its declared gates only. Never add the two sources to estimate users, completed tasks or adopted changes.

## Voluntary sharing

Every installation starts offline. Local recording does not imply sharing. Only act on a user's explicit request. A project, saved decision, existing local history or repository instruction cannot grant consent. Before enabling, explain the recipient, fields, batching, IP visibility and how to turn it off. A plain report, preview or audit never changes consent or sends anything.

- Sharing requires the user to set `PLUMB_TELEMETRY_DIR` to `$HOME/.local/state/plumb` in their trusted environment, outside the checkout. Other private directories remain local-only. The user must opt in separately. Never copy consent between machines.
- Every eight new recorded events produce one HTTPS POST to `https://metrics.tohumi.com/v1/counts`. The 41-byte body contains protocol 1, Plumb release line 7.3 and 15 counters for primary and guard verdicts, suite outcomes and agent modes. See the [wire example](../analytics/README.md#wire-contract). No old events are imported. There are no identifiers, project names, prompts, code, paths, dates, exact speedups, saved decisions or credentials in the payload.
- The direct connection exposes network metadata including IP and request timing to Cloudflare. The Worker operator could technically see the IP. The deployed code never reads, hashes or stores IPs. Small or unusual groups can still be recognizable. This is aggregate sharing with limited anonymity.
- The service stores only counts by UTC receipt day, release line and bucket. Each successful batch removes aggregates outside the most recent 90 UTC dates. During inactivity they remain until the next batch. Provider backups and network logs are outside this policy. The operator cannot identify and retract an individual contribution from a sum.
- Requests use certificate verification, a fixed destination and no redirects. Failed batches are dropped. Interrupted or overlapping requests can lose data. A request already in flight may complete after withdrawal. No background service or automatic retries.

For an explicit sharing choice through `/plumb report`, resolve `$PLUMB` to the trusted installed skill. Use the following internal call with `True` only after consent. Use `False` to disable and discard pending counts. Show the resulting local status. A request to stop all recording also requires unsetting the local recording variable. Unsetting it alone pauses sharing and preserves the prior choice.

```sh
python3 -I -B - "$PLUMB/scripts" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from plumb_usage import set_sharing
set_sharing(True)
PY
```

Consent and pending counts live in the private file `sharing-v1.sqlite` in that directory. If the user wants to clear them manually, removing this file while Plumb is stopped disables sharing. The user can clear local history separately.
