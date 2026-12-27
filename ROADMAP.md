# Plumb delivery plan

Use this file across sessions. Each row has one owner at a time. Before starting, pull the latest status, claim one ready row and record its base commit. Keep work in the listed paths. Before handing off, replace the status with the evidence, remaining blocker and next action. Check the release against the actual remote commit. Never attach user data, credentials or account identifiers here.

## 7.3 · Voluntary usage analytics first

Base `v7.2.0`. The coordinator owns shared documentation and release metadata. Client and collector can proceed independently once A1 is frozen. A production deployment needs separate owner approval.

| ID | Work and owner | Depends on | Acceptance evidence | Status |
| --- | --- | --- | --- | --- |
| A1 | Privacy contract · coordinator · references | — | Data inventory, consent, network visibility, retention, threat limits and deletion documented | Ready |
| A2 | Receiver · service agent · analytics/ | A1 | Strict small requests, rejection tests, atomic counters, no raw event table or public reads, bounded write load | Waiting |
| A3 | Sender · client agent · scripts/ | A1 | Off by default, local history alone stays offline, no backfill, no identifiers, no redirects, failure preserves verdicts | Waiting |
| A4 | Author view · tooling agent · analytics/ | A2 | Account-only aggregate view with separate sources, synthetic data excluded, no user estimates | Waiting |
| A5 | Independent checks · verification agent · tests | A2–A4 | Cross-language payload fixture, disabled network, invalid input, concurrent writes, retention and consent withdrawal tests | Waiting |
| A6 | Production · operator | A5 + deployment approval | Confirm endpoint ownership, logs, rate limits and aggregate-only storage. Submit a synthetic batch and verify the private view. Document rollback | Waiting |
| A7 | Release · coordinator | A5 | Verify package with and without ast-grep, prior local-only behavior, installation, remote commit and tag. Link operational status | Waiting |

## Next decisions

| ID | Candidate milestone | Evidence needed before expanding | Status |
| --- | --- | --- | --- |
| B1 | 7.4 · Evaluate Plumb | Compare the same held-out tasks with and without the skill. Track regressions, correct refusals, time and tokens. Count inconclusive results | Backlog |
| B2 | 7.5 · Plumb Bench | Publish licensed reproducible tasks with independent checks and a hidden evaluation split. Include cases where no change wins | Backlog |
| C1 | 8.x · Engineering tradeoffs | Calibrate estimates of review effort and operational cost against observed outcomes on multiple projects | Backlog |
| C2 | 9.x · Project priorities | Rank candidate changes by expected value and uncertainty. Compare rankings with maintainer decisions before automating any work | Backlog |
| C3 | 10.0 · Portable decisions | Reproduce the same evaluation across agents using project-native checks, explicit assumptions and auditable evidence | Backlog |

Usage counts describe participating installations' activity. They cannot establish quality, unique users, adoption or causality. Use B1 for quality claims.
