# Operating Plumb counts

The collector accepts only HTTPS POST requests at `https://metrics.tohumi.com/v1/counts`. The dashboard and read API require both Cloudflare Access and Worker authorization. D1 access is restricted to the Worker binding and authorized Cloudflare accounts. The user-facing [consent and data inventory](../references/report.md#voluntary-sharing) is part of the release contract.

## Live dashboard

Open [metrics.tohumi.com](https://metrics.tohumi.com). The root redirects to `/dashboard`. Access prompts for the allowed owner's email code and independent WebAuthn authentication. Enroll a biometric authenticator or a hardware key at first login. Keep a second registered security key available for recovery. The sign-out link uses Cloudflare Access logout, which can also end other Access sessions.

The visible tab requests the latest 90 UTC days from `/dashboard/api` every 15 seconds. Filters select the last 7, 30 or 90 days. Only received counts appear, including repeat runs and excluding synthetic packets. No participant identities are available. Dates describe receipt of groups of eight. There are no browser-side snapshots, external chart libraries or analytics trackers.

### Access policy and deployment checks

1. Reserve the self-hosted application for `metrics.tohumi.com/dashboard` and all descendants. Leave `POST /v1/counts` outside Access. Require exactly one Allow policy for the verified owner email, email PIN as the sole identity provider and independent MFA with only biometrics and security keys. Set both sessions to 30 minutes, enable HttpOnly, binding and path-scoped cookies, and disable WARP authentication and the launcher listing. Keep MFA requirements for other applications unchanged.
2. Check the [Access MFA policy](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/mfa-requirements/) and the application's audience before deployment. Set the build inputs from trusted account data. `ACCESS_ISSUER` is the HTTPS team URL without a trailing slash. `ACCESS_AUD` is the app audience. `OWNER_DIGEST` is the SHA-256 hex digest of the lowercase UTF-8 owner address. Keep these values out of version control. The digest is an extra identity check and cannot replace [signed assertion verification](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/).
3. Verify signed-out requests for the page, assets and API go to Access, the owner can enroll and open the dashboard, and ingestion still accepts synthetic batches. Check that no alternative public Worker hostname exists. Access handles authentication and its audit trail separately from the counter database.
4. On owner change revoke existing sessions and update both policy and Worker inputs together. If the login configuration fails, retain the Access gate and roll back to the collector-only Worker until repaired.

## Optional private snapshot

With an authenticated Cloudflare CLI profile named `plumb` that can query D1, run this from the repository root. Set `PLUMB_CF_PROFILE` to select a different profile.

```sh
umask 077
python3 -I -B analytics/dashboard.py > "$HOME/plumb-usage.html"
```

Open that file locally. Regenerate to refresh. The snapshot contains daily series for up to 90 UTC dates, no scripts from other origins and no credentials. Keep it private. The SQL excludes synthetic batches. Empty intervals can mean no consents, few events, failed deliveries or rate limiting. The dashboard cannot distinguish those cases.

## Wire contract

Protocol 1 uses a fixed 41-byte JSON array. The synthetic series uses 42 bytes. The sender and tests freeze this example.

```json
[1,"7.3",[1,0,0,0,0,0,0,0,0,0,0,0,7,0,0]]
```

The first four slots count primary PASS, CONFIRMED_REGRESSION, PARITY_MISMATCH and INSUFFICIENT_EVIDENCE. The next four have the same order for guards. Then come suite ACCEPT and REJECT, followed by agent marks for performance, cost, bug, stress and prune. The version is a release line. Require a sum of eight. For synthetic checks only, replace `7.3` with `test`. Every other shape is rejected. The Worker uses a single shared rate-limit key per Cloudflare location and UTC receipt dates. The limit is approximate and can drop legitimate batches. There is no per-person tracking, authentication of submissions or protection against fabricated counts. Never use this data for billing or quality comparisons.

A successful D1 batch increments only nonzero buckets and removes rows older than 90 UTC dates. During inactivity old aggregates remain until the next successful write. For retirement, stop ingestion, review retention and remove expired data with the account owner. Provider backups and network processing have their own lifetimes.

## Build, check and operate

Run `node --test analytics/worker.test.mjs` with Node 24+ and `python3 -B scripts/plumb-ab.test.py`. For a separate deployment choose a hostname under your control and update the client allowlist, Worker origin, rate-limit namespace, database and privacy notice together. The production build uses cf Build Output v1 and no package install.

1. Confirm the target account and available hostname. Create the dedicated D1 database `plumb-counts` once. Apply [schema.sql](schema.sql) with `cf d1 query`. Use the D1 UUID as `PLUMB_D1_ID` at build time alongside the three Access inputs above.
2. In `analytics/`, run `node build.mjs` and `cf deploy --prebuilt --dry-run` with the intended Workers profile. Confirm the database, domain, shared rate limit and disabled logging. Never commit build output.
3. After approval, run `cf deploy --prebuilt` with the same profile. Verify with `cf workers get plumb-counts` that observability, Logpush, preview URLs and workers.dev are disabled and there are no tail consumers. Keep request logging and live tail off. Verify a synthetic submission returns 204 and query the test series privately. Test a malformed body and a read request.
4. If collection must stop, serve a fixed 503 response before any database access on the same controlled hostname or revert to a reviewed version with collection disabled. Retain control of the hostname while old clients exist. The client never follows redirects or retries. Do not repurpose this domain.

Reference material includes [Worker logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/), [rate limiting](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/) and [network headers](https://developers.cloudflare.com/fundamentals/reference/http-headers/).
