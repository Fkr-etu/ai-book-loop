# Secret rotation and forwarded-proxy trust runbook

This runbook is independent of the hosting provider. It defines the controls required before a production deployment or provider migration. It contains no credential values and does not certify that the current infrastructure already implements every control.

## 1. Secret rotation

### Inventory and ownership

Record the secret identifier, owning team, consuming workloads and current immutable version in the change record. Never record the secret value.

| Secret | Consumers | Rotation consideration |
| --- | --- | --- |
| `DATABASE_URL` | API, analysis worker, migration job | Rotate the database credential as well as the stored URL; include every workload and the migration role. |
| `GEMINI_API_KEY` and other enabled LLM provider keys | API and analysis worker | Create the replacement at the provider before changing the deployed version; perform only an approved, budgeted functional check. |
| `AUTH_SECRET_KEY` | Legacy JWT rollback only | Current opaque sessions do not use this key. If a legacy JWT deployment is active, plan the resulting logout and session revocation explicitly. |
| `STRIPE_SECRET_KEY` | Billing API | Roll or create the replacement in Stripe before deployment; verify billing reads without creating a charge. |
| `STRIPE_WEBHOOK_SECRET` | Billing webhook endpoint | Keep signature verification enabled and send a Stripe test event after deployment. |

Only inventory secrets that are actually configured. Provider price IDs, URLs and other non-secret configuration do not belong in the vault by default.

### Standard procedure

1. **Prepare** — identify every API, worker, migration and rollback consumer. Record the current immutable version so rollback does not depend on `latest`.
2. **Create the replacement** — generate a new value at the provider when required, then add a new version in the secret manager. Do not overwrite or delete the old version before the new deployment is healthy.
3. **Pin the deployment** — reference the new immutable version explicitly. Prefer a read-only volume mount with restrictive file permissions where the application supports it. Never use `latest` for a production rotation.
4. **Deploy every consumer** — roll out a new revision to all required workloads. Mounting a new file does not reload a running process; restart or deploy a new revision unless the application has an explicitly tested reload mechanism.
5. **Verify** — check health, logs and the affected business flow. Verify database connectivity, an approved provider operation, opaque-session login, billing reads or a signed webhook test as applicable. Never print the secret or a signed URL in logs or tickets.
6. **Roll back if needed** — redeploy the previous immutable version. If the old value is compromised, revoke it at the provider instead of restoring it.
7. **Retire the old version** — after the observation window and confirmation that no workload uses it, disable or destroy the old version according to the retention policy. For a compromise, revoke the old credential at its source as soon as the replacement is active.

The current application reads environment variables through `Settings`. A mounted file is not automatically consumed: the platform must inject it through a supported mechanism, or the composition root must be changed and tested. Do not assume that a volume mount alone provides rotation.

### Rotation-specific acceptance checks

- **Database** — API, worker and migration job can each connect with the new version; the old database credential no longer works after retirement.
- **LLM providers** — the approved minimal check succeeds and failures do not leak request headers or credentials. No unapproved live call is part of this runbook.
- **Opaque auth sessions** — login, logout, copied-token rejection and password-change revocation still pass; rotating the legacy `AUTH_SECRET_KEY` is not treated as an opaque-session revocation mechanism.
- **Stripe** — billing state remains readable, a portal request succeeds without creating a subscription, and a signed test webhook is accepted while an invalid signature is rejected.

## 2. Forwarded-proxy trust

### Required policy

`X-Forwarded-For` is client-supplied input until a trusted proxy appends to it. The left-most value is therefore not automatically the visitor.

1. Build an allowlist of the **actual immediate proxy IP addresses or CIDR ranges** for each deployment hop. Never use `*` or an entire public cloud range by default.
2. If the direct ASGI peer is not allowlisted, ignore all forwarded headers and use the direct peer address.
3. When the direct peer is trusted, evaluate the forwarded chain from right to left. Skip trusted proxy addresses and use the first untrusted address as the client.
4. If an entry is not a valid IP address, or no untrusted client can be established, fail closed to the direct peer rather than accepting an arbitrary rate-limit key.
5. Revalidate the allowlist after changing CDN, load balancer, reverse proxy, egress NAT or hosting provider. A proxy that overwrites rather than appends headers requires a separately reviewed rule.

The application and the ASGI/server proxy middleware must not apply conflicting trust rules. In particular, do not let server middleware rewrite the client from the left-most header while application code applies a different rule.

### Verification matrix

Run these tests in staging and against the target production topology without logging cookies, authorization headers or full forwarded headers.

| Scenario | Expected result |
| --- | --- |
| Untrusted direct peer sends a forged header | Header ignored; direct peer used. |
| One trusted proxy receives `forged, real-client` | `real-client` used; changing `forged` does not change the rate-limit bucket. |
| Two trusted proxies append to the chain | Trusted hops skipped from the right; the first untrusted client address used. |
| Direct client bypasses one expected proxy | No attacker-selected chain position is trusted; direct peer or first untrusted address used according to the allowlist. |
| Missing, empty or malformed header | Safe direct-peer fallback; no arbitrary string accepted as an IP key. |
| All forwarded entries are trusted proxies | Fail closed to the direct peer. |

Also verify that legitimate users do not all collapse into one frontend or load-balancer bucket. If they do, the proxy allowlist or topology is incomplete; do not widen it to `*` to hide the problem.

### Current repository gaps to resolve before reuse

- The legacy GCP `Dockerfile` currently starts Uvicorn with `--forwarded-allow-ips='*'`. Do not reuse that command in the target deployment.
- `book_loop/api/routes/auth.py` currently selects the right-most forwarded value without first validating the direct peer against a trusted-proxy allowlist. In a multi-proxy topology this can identify the frontend instead of the visitor.
- `cloudbuild.yaml` currently references some secret versions as `latest`. Pin immutable versions or use reviewed read-only mounts before reusing that pipeline.

These gaps are deliberately documented rather than hidden by this runbook. Infrastructure-specific enforcement remains a prerequisite for the next production target.

## 3. Repository hygiene and change evidence

- Scan tracked files and relevant history with a secret scanner that redacts findings. Review `.env` files, deployment manifests, CI variables, notebooks, screenshots and generated artifacts as well as source code.
- This runbook and its examples must contain placeholders only. Do not paste a finding into chat, a pull request or a ticket.
- If a real secret is found, remove it from the active configuration, rotate it at the provider and assess history removal. Deleting a file alone does not revoke the credential.
- Record the secret/version identifiers, affected workloads, validation evidence, rollback version and old-version retirement date in the operational change record. Record proxy CIDRs and topology changes separately from secret values.

## 4. Emergency rollback

- **Suspected leaked secret** — revoke the credential at its source, deploy the already-prepared replacement, then retire the exposed version. Do not roll back to the exposed value.
- **Active forwarded-header spoofing** — disable forwarded-header trust and fail closed to direct-peer rate limiting while preserving service availability. Restore service only with a reviewed proxy allowlist, never with `*`.
- **Failed rotation** — redeploy the previous immutable secret version only if it is still trustworthy, then investigate the failed consumer before retrying.
