# Plumb delivery plan

Use this file across sessions. Each row has one owner at a time. Before starting, pull the latest status, claim one ready row and record its base commit. Keep work in the listed paths. Before handing off, replace the status with the evidence, remaining blocker and next action. Check the release against the actual remote commit. Never attach user data, credentials or account identifiers here.

## 7.3 · Voluntary usage analytics first

Base `v7.2.0`. The coordinator owns shared documentation and release metadata. Client and collector can proceed independently once A1 is frozen. A production deployment needs separate owner approval.

| ID | Work and owner | Depends on | Acceptance evidence | Status |
| --- | --- | --- | --- | --- |
| A1 | Privacy contract · coordinator · references | — | Data inventory, consent, network visibility, retention, threat limits and deletion documented | Done · [consent and fields](references/report.md#voluntary-sharing) |
| A2 | Receiver · service agent · analytics/ | A1 | Strict small requests, rejection tests, atomic counters, no raw event table or public reads, bounded write load | Done · [collector tests](analytics/worker.test.mjs) passed |
| A3 | Sender · client agent · scripts/ | A1 | Off by default, local history alone stays offline, no backfill, no identifiers, no redirects, failure preserves verdicts | Done · [sharing tests](scripts/plumb-ab.test.py) passed |
| A4 | Author view · tooling agent · analytics/ | A2 | Account-only aggregate view with separate sources, synthetic data excluded, no user estimates | Live · [owner dashboard](analytics/README.md#live-dashboard), 7/30/90 days |
| A5 | Independent checks · verification agent · tests | A2–A4 | Cross-language payload fixture, disabled network, invalid input, concurrent writes, retention and consent withdrawal tests | Done · 43 Python and 3 Worker tests. Offline fallback suite passed with 2 optional tests skipped |
| A6 | Production · operator | A5 + deployment approval | Confirm endpoint ownership, logs, rate limits and aggregate-only storage. Submit a synthetic batch and verify the private view. Document rollback | Live · [operation and rollback](analytics/README.md#build-check-and-operate). Two synthetic packets verified, no public reads |
| A7 | Release · coordinator | A5 | Verify package with and without ast-grep, prior local-only behavior, installation, remote commit and tag. Link operational status | Release · [v7.3.0](https://github.com/tohumi/plumb/tree/v7.3.0) · see verification below |

### Operational status

The [private dashboard](https://metrics.tohumi.com) polls every 15 seconds while visible. Access requires the owner email and WebAuthn. The collector accepts protocol 1 at `metrics.tohumi.com/v1/counts`. The deployment uses an isolated D1 database, no public read endpoint, no Worker logs, no traces and no Logpush. Two synthetic submissions produced 16 test counts excluded from the author dashboard. The private snapshot showed zero participant counts at release. Retention runs on ingestion. A scheduled trigger was unavailable for this account.

For the release check, run `python3 -B scripts/plumb-ab.test.py`, `node --test analytics/worker.test.mjs` and compare the extracted archive to the installed files. Verify the remote tag resolves to the release commit. No live user history is needed.

## Next decisions

| ID | Candidate milestone | Evidence needed before expanding | Status |
| --- | --- | --- | --- |
| B1 | 7.4 · Evaluate Plumb | Compare the same held-out tasks with and without the skill. Track regressions, correct refusals, time and tokens. Count inconclusive results | Backlog |
| B2 | 7.5 · Plumb Bench | Publish licensed reproducible tasks with independent checks and a hidden evaluation split. Include cases where no change wins | Backlog |
| C1 | 8.x · Engineering tradeoffs | Calibrate estimates of review effort and operational cost against observed outcomes on multiple projects | Backlog |
| C2 | 9.x · Project priorities | Rank candidate changes by expected value and uncertainty. Compare rankings with maintainer decisions before automating any work | Backlog |
| C3 | 10.0 · Portable decisions | Reproduce the same evaluation across agents using project-native checks, explicit assumptions and auditable evidence | Backlog |

Usage counts describe participating installations' activity. They cannot establish quality, unique users, adoption or causality. Use B1 for quality claims.
