# Technical Roadmap — January 2027

- **Status:** in progress; T0 and T1 are complete, T2 is in progress, and unchecked items are not implemented capabilities.
- **Baseline:** `main` at `2ab1b68` and the January 2027 technical audit.
- **Reconciliation baseline:** `main` at `cee4c82`, before this documentation PR; it includes PR #291 (VPS/Caddy and Mistral cost routing) and PR #292 (SDK retry ownership).
- **Hosting target:** the merged Docker Compose/Caddy stack on a low-cost VPS, with Oracle free tier as the intended target. Legacy GCP/Cloud Run material remains rollback history and must be reviewed before reuse.
- **Next session:** reconcile the provider/hosting documents and close the E2E P0 criteria, then continue T2 with operation idempotency and telemetry before any automatic backoff.
- **Product sequencing:** [Product Roadmap](../product/roadmap.md) remains authoritative for product validation and market expansion.
- **Live providers:** no real-provider call is authorized by this document. Each live experiment requires a named provider, model and maximum budget.

This roadmap sequences the engineering work required to protect author trust, Canon integrity, reliability and unit economics. It does not reorder the product validation gates.

## Delivery contract

Every workstream must be delivered through small, reviewable PRs that:

1. start from current `main` and inspect existing callers, ports, persistence and tests;
2. reuse an existing abstraction before introducing a new one;
3. keep deterministic business rules in Python and Canon changes behind explicit review;
4. use fake providers in normal CI and keep live-provider experiments opt-in and budgeted;
5. include focused tests, regression tests, metrics before/after, documentation and a rollback or migration plan;
6. update or supersede an ADR when the architectural decision changes, without rewriting ADR history;
7. merge only when full CI is green.

Priorities express dependency order, not calendar commitments.

## Sequence at a glance

| ID | Priority | Outcome | Decision gate |
|---|---|---|---|
| E2E | P0 | Trustworthy real-API Playwright CI | Workflow and test correction only; no ADR or live provider |
| T0 | P0 | Isolated transactions and bounded PostgreSQL connections | [ADR-0011](../architecture/decisions/0011-postgresql-connection-ownership.md) — Accepted |
| T1 | P0 | Application security, sessions and billing reliability | [ADR-0013](../architecture/decisions/0013-opaque-revocable-server-side-sessions.md) — Accepted; ADR-006 remains valid |
| T2 | P0 | Selective, observable and idempotent LLM reliability | ADR-0002 remains valid; idempotency precedes backoff; new ADR if a managed router is adopted |
| T3 | P1 | Stable narrative entity identity | [ADR-0012](../architecture/decisions/0012-narrative-entity-identity.md) — Proposed, accept after design spike |
| T4 | P1 | Measurable retrieval and chunking improvements | ADR-0010 remains valid; new ADR/version for incompatible changes |
| T5 | P1 | End-to-end telemetry and contamination-aware evaluation | Live-pilot budget and human reference approval |
| T6 | P2 | Durable workflow and queue simplification | Parity spike; supersede ADR-0003 or ADR-0009 only if replaced |
| T7 | P2 | Frontend and hosting maturity | Oracle VPS/Caddy hosting ADR and page-level evidence; no global migration by default |

## Immediate E2E correction — trustworthy real-API CI

### What

Restore the real-API Playwright job as a reliable CI gate. The January 2027 audit found a failed test reported as a successful job because `continue-on-error` was paired with a `conclusion == 'failure'` condition. Several real-API specs are also skipped in zero-cost CI and are not selected by the real-API job.

### How

1. Propagate Playwright failures using the step `outcome`, or remove `continue-on-error`; print backend logs and retain Playwright diagnostics whenever the real-API test fails.
2. Replace stale placeholder selectors, including the registration password field, with stable role, label or test-ID selectors. Align test names with the journeys they actually exercise.
3. Run every spec gated by `NEXT_PUBLIC_USE_REAL_API=true` in the real-API job instead of selecting only `real-api.spec.ts`. Keep the fake provider and review the zero-cost skip list so required coverage cannot silently disappear.

### Exit criteria

- [ ] An intentionally failing real-API test fails the CI job and produces backend and Playwright diagnostics.
- [ ] Every real-API spec executes in the real-API job; no required spec exists only as a zero-cost skip.
- [ ] Registration and author journeys pass against the current UI using stable selectors.
- [ ] Normal CI still makes no live-provider call.

All four E2E criteria remain open at the reconciliation baseline. Schedule them before further T2 retry implementation so later reliability work has a trustworthy CI gate.

## T0 — PostgreSQL connection and transaction ownership

### What

Eliminate shared transaction state between FastAPI threads and worker threads while bounding the number of PostgreSQL connections. Preserve idempotency, advisory-lock correctness and legacy chunk reprocessing.

### How

1. Inventory every repository caller and mark each transaction boundary, including nested transactions and advisory-lock lifetime.
2. Introduce a `psycopg_pool.ConnectionPool` owned by the composition root, with configurable `min_size`, `max_size` and timeout. Add the required pool dependency explicitly.
3. Refactor one vertical slice first, then the remaining repositories. Borrow a connection for one unit of work instead of sharing a long-lived connection between threads.
4. Replace the shared `_transaction_depth` mechanism with connection-local transaction ownership. Use savepoints only where nested behavior is required and tested.
5. Keep a session advisory lock on the same borrowed connection for its full lifetime. Prefer transaction-level advisory locks where the business invariant allows them. Defer PgBouncer until session-feature compatibility is proven.
6. Close pools in FastAPI lifespan, worker shutdown and heartbeat cleanup. Export pool active/idle/wait/timeout metrics.

### Exit criteria

- [x] Concurrent rollback in one thread cannot poison or commit another thread's transaction.
- [x] Nested transactions and lock release on exceptions have focused tests.
- [x] A load test at the configured Cloud Run concurrency stays below the pool and server limits, with no `too many clients` error.
- [x] Worker and heartbeat shutdown leave no application-owned connection open.
- [x] Legacy source reprocessing keeps its previous chunk IDs and assertion associations.
- [x] Pool wait time, active connections and timeouts are visible in a dashboard or structured metrics.

## T1 — Application security and billing reliability

### What

Close the concrete security gaps found in the audit without changing the product's authentication or billing boundaries.

### How

1. Remove `unsafe-eval` from the production CSP. Introduce nonce- or hash-based script policy incrementally, starting in report-only mode and checking Playwright for violations.
2. Compare opaque server-side sessions with revocable JWT sessions in a short design spike. Record the choice in a new ADR before implementation.
3. For the chosen session mechanism, cover `iss`/`aud`/`exp` where applicable, key rotation, logout, password change, stolen-token replay and privilege changes.
4. Align password rules with current NIST direction: long passphrases, Unicode support and compromised-password screening instead of mandatory character mixtures. Document Argon2id parameters and the migration path for existing hashes.
5. Add Stripe idempotency keys to customer, checkout and portal creation calls. Retain signature verification and event-ID deduplication, and add out-of-order event tests.
6. Document provider-independent secret rotation and forwarded-proxy trust. Before reusing or replacing the current deployment, pin immutable secret versions or read-only volume mounts and restrict forwarded headers to the actual proxy CIDRs; track infrastructure-specific enforcement separately.

### Exit criteria

- [x] Production CSP has no `unsafe-eval`; inline-script exceptions are explicit and tested.
- [x] A copied session cannot be reused after the required revocation event.
- [x] Password-policy and Argon2id tests cover long Unicode passphrases and legacy hashes.
- [x] Retried Stripe API calls cannot create duplicate customers or checkout sessions.
- [x] Signature, duplicate and out-of-order webhook tests pass.
- [x] Secret rotation and proxy-trust runbooks are documented; no secret appears in the repository.

The documentation PR is accepted as complete by the product owner. The local current-tree scan found no high-confidence secrets; exhaustive Git-history certification and GitHub Secret Scanning were unavailable. Infrastructure-specific enforcement remains a prerequisite for the target Oracle deployment.

## T2 — LLM routing and retry reliability

### What

Prevent duplicate or hidden model calls while preserving the provider-independent port and fake-based tests.

### Current progress

- PR #290 is merged: provider failures have shared categories, fallback is limited to retryable errors, and `LLMSchemaError` preserves the structured-output `ValueError` contract.
- PR #292 is merged: Gemini SDK retries are disabled with `attempts=1`, the router performs no in-place retry, and an initial provider capability matrix exists.
- PR #291 is merged: current defaults route writer/corrector to Gemini 3.5 Flash, cheap tasks to Mistral Small and review/grill to Mistral Large through the OpenAI-compatible adapter. Capability tests and the LiteLLM comparison must use this cost/routing baseline.
- Documentation follow-up remains open: `docs/architecture/llm-router.md` still shows Gemini 3.6 examples and omits Mistral from its supported adapters and capability matrix. Reconcile it with `Settings` before treating the matrix as the current contract.

### How

1. Classify provider failures into retryable transport/rate/server errors and non-retryable schema, content and business errors.
2. Take explicit ownership of SDK retries and document provider capabilities and idempotency support before enabling any automatic retry loop.
3. Attach an idempotency key to each logical operation and record target, fallback, latency, tokens, cost and failure category.
4. Add bounded backoff with jitter, cooldown and at most one configured fallback per logical operation only after the idempotency guard is in place.
5. Compare the hardened custom router with LiteLLM using the same fake-provider scenarios and the existing benchmark runner. Adopt a managed router only if it reduces operational code without hiding behavior.

### Exit criteria

- [ ] Timeout, 429 and 5xx follow the documented retry policy; schema/content errors never trigger fallback.
- [ ] A lost response cannot execute the same logical operation twice without an idempotency guard.
- [ ] Fallback use is visible in logs and metrics.
- [ ] Provider capability differences are explicit in configuration and tests.
- [ ] The custom-versus-managed comparison records quality, cost, latency and maintenance impact.

## T3 — Stable narrative entity identity

### What

Resolve aliases and object identity before introducing graph-based retrieval. Examples include Mathilde/Mme Loisel/elle and the original versus replacement necklace.

### How

1. Complete the ADR-0012 design spike and move it from Proposed to Accepted before schema work.
2. Add an additive narrative-entity model with stable ID, type, label, aliases and provenance. Add nullable entity links to assertions for backfill; retain original text for audit.
3. Generate merge candidates deterministically from exact aliases first. LLM output may only propose candidates; merge and split decisions require explicit review.
4. Represent replacement as a relation between distinct entities, not as a destructive merge. Keep temporal validity in narrative events/scopes.
5. Backfill incrementally and idempotently, with rollback and unmatched-record reporting.

### Exit criteria

- [ ] ADR-0012 is Accepted and the migration is additive and reversible.
- [ ] _La Parure_ alias and original/replacement cases pass without silent merges.
- [ ] Existing assertion IDs, evidence and review history remain intact.
- [ ] Replaying backfill creates no duplicate entity or Canon fact.
- [ ] Alias-based retrieval finds the same approved entity while distinct objects remain distinct.

## T4 — Retrieval and chunking quality

### What

Improve evidence recall and ranking through measured changes, not framework adoption.

### How

1. Freeze a baseline with the current lexical + embedding + RRF retriever on versioned datasets, including _La Parure_ and a private/held-out set.
2. Implement BM25 behind the existing retriever port and compare it with the current token-overlap lexical ranker using the existing `RetrievalEvaluator`.
3. Add an optional multilingual reranker adapter for the top-k candidates. Keep a deterministic fallback and measure quality, latency and cost.
4. Compare chunker v2 with scene-aware, token-aware and contextual variants using evidence recall and downstream retrieval metrics. Short documents may use full-context prompts with caching instead of RAG.
5. Introduce pgvector, late chunking or GraphRAG only after a measured bottleneck and a corresponding ADR. Any incompatible chunking algorithm receives a new `chunker_version`; legacy reprocessing remains unchanged.

### Exit criteria

- [ ] Baseline and candidate reports contain recall@k, MRR, latency and cost on the same dataset version.
- [ ] Critical reference queries do not regress and repeated deterministic evaluations are identical.
- [ ] Normal CI uses fake embedding/reranking providers; live comparisons are opt-in and budgeted.
- [ ] Every adopted algorithm or infrastructure change has an ADR and a rollback path.

## T5 — Telemetry and contamination-aware evaluation

### What

Make production behavior and model quality observable without exposing manuscripts, credentials or personal data.

### How

1. Propagate an OpenTelemetry `trace_id` through API, workflow, worker, repository and LLM calls. Add token, cost, latency and pool metrics with PII redaction.
2. Spike Langfuse or an equivalent LLM trace viewer behind an explicit data-privacy decision; do not capture prompts by default.
3. Obtain human approval of `tests/fixtures/stories/la-parure/reference.json`, then run the two-scene pilot with an approved provider, model and budget cap before considering the full corpus.
4. Add private or previously unpublished stories and record contamination risk. Public stories remain useful for harness regression, not proof of generalization.
5. Evaluate Ragas or Promptfoo only as complements to deterministic critical-invariant tests and human review.

### Exit criteria

- [ ] One request can be followed across API, workflow, worker and LLM with no sensitive payload in traces.
- [ ] Token, cost, latency and pool dashboards have documented owners and alert thresholds.
- [ ] The live-pilot report records dataset hash, code commit, model, prompts, settings, consumption and failures.
- [ ] The evaluation set includes held-out private material and a contamination statement.
- [ ] Normal CI performs no live-provider call.

## T6 — Durable workflow and queue simplification

### What

Reduce custom durability code only where a managed or standard implementation proves full behavioral parity.

### How

1. Build a parity matrix for `PostgresSaver` versus the current run store: pending attempts, version reservation, idempotency, advisory locks, restart recovery, Canon interactions and retention.
2. Spike PGMQ or Cloud Tasks only if queue operations create measured maintenance or scaling pain. Compare leasing, retries, dead letters, observability and rollback.
3. Add checkpoint retention/pruning and poison-message metrics regardless of the selected implementation.
4. Supersede ADR-0003 or ADR-0009 only if the corresponding orchestration or queue is actually replaced; otherwise retain the current implementation.

### Exit criteria

- [ ] Every parity-matrix row has an executable test or an explicit accepted difference.
- [ ] Crash, retry, duplicate-delivery and retention tests pass.
- [ ] Dead-letter and poison-message handling is observable.
- [ ] Any replacement has an ADR, migration plan and rollback test.

## T7 — Frontend and hosting maturity

### What

Mature the delivery platform without global frontend or infrastructure migrations. The current merged stack is Docker Compose with Caddy on a VPS, with Oracle free tier as the intended target; legacy GCP remains a rollback path until the migration is proven.

### How

1. Evaluate Cache Components only on public, cacheable pages; authenticated and Canon-authoritative pages remain dynamic by default.
2. Record the Oracle VPS/Caddy target, legacy GCP rollback boundary and required proxy/secret controls in a hosting ADR; reconcile the deployment guides and runbooks with `docker-compose.yml`.
3. Evaluate the database connection path for the target host, including the Cloud SQL Python connector only if GCP remains, and document security, latency and operational trade-offs.
4. Add SBOM generation, image provenance/signing and a pragmatic SLSA level based on deployment risk.
5. Exercise secret rotation, migration rollback and worker shutdown in a deployment drill on the target host.

### Exit criteria

- [ ] Cache behavior is correct for public pages and never serves private/Canon data across users.
- [ ] The target hosting and legacy rollback decision is recorded in an ADR and the deployment documentation matches the merged stack.
- [ ] The target database connectivity decision records security, latency and operational trade-offs.
- [ ] CI produces an SBOM and the release runbook covers image verification and rollback.
- [ ] Rotation, migration rollback and shutdown drills have recorded results on the target host.

## ADR maintenance

| ADR | Roadmap action |
|---|---|
| ADR-0002 — Configurable LLM Provider | Remains valid. PR #291 adds Mistral through the existing port; create a new ADR only if a managed router changes the boundary. |
| Hosting target | New ADR required in T7 for Oracle VPS/Caddy, the legacy GCP rollback boundary, proxy trust and secret controls. |
| ADR-0003 — Workflow Orchestration | Remains valid unless `PostgresSaver` or another orchestrator replaces the current path. |
| ADR-0006 — Stripe Billing Boundary | Remains valid; idempotency keys are implementation hardening, not a new billing boundary. |
| ADR-0009 — PostgreSQL Analysis Jobs | Remains valid unless PGMQ, Cloud Tasks or another queue replaces it. |
| ADR-0010 — Versioned Document Chunking | Remains valid. Do not edit history; add a new ADR/version for an incompatible algorithm. |
| ADR-0011 — PostgreSQL Connection Ownership | New, Accepted. T0 implements it. |
| ADR-0012 — Narrative Entity Identity | New, Proposed. T3 must complete the design spike and accept it before schema work. |
| [ADR-0013 — Opaque Revocable Server-Side Sessions](../architecture/decisions/0013-opaque-revocable-server-side-sessions.md) | Accepted through PR #283. T1 implements the revocation contract in small vertical slices. |

## Required PR evidence

Every implementation PR must link its workstream ID and include:

- the current `main` commit and the existing abstraction reused;
- implementation steps and migration/rollback plan;
- focused and regression test commands with results;
- before/after quality, latency and cost metrics where applicable;
- live-provider approval and consumption, or an explicit statement that no live call occurred;
- documentation and ADR links;
- full CI status and any remaining limitation.

## Explicit non-goals

- microservices, Kubernetes or Temporal adoption without a measured need;
- a vector database, GraphRAG or late chunking as a default architecture;
- LLM-controlled Canon promotion or autonomous entity merges;
- exactly-once claims for external LLM side effects;
- global Cache Components enablement;
- rewriting accepted ADRs to make them appear consistent with newer code.
