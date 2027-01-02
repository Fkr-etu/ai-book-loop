# Testing

## Principles

Tests should validate behavior at the appropriate boundary and remain deterministic.

## LLM tests

Do not call Gemini or another live provider from the normal test suite. Use deterministic fakes for application and workflow tests.

## What to test

- **Python Backend Tests (`tests/`):**
  - Domain invariants and state transitions.
  - Use cases with fake repositories/providers.
  - Workflow behavior, including linting, linguistic validation, review decisions, retries, correction, summaries and terminal `needs_review` outcomes.
  - Workflow idempotency and restart/recovery semantics.
  - PostgreSQL-specific persistence and concurrency/invariant behavior in the dedicated PostgreSQL integration workflow.
  - Canon extraction, conflict detection and explicit review-to-Canon transitions.
  - CLI parsing and command behavior without requiring external services.
  - Run with: `uv run --extra dev pytest`

- **Frontend E2E Tests (`web/tests/`):**
  - Page rendering across the currently implemented routes.
  - Form interactions, character creation, lore additions, setup wizard steps, and Linter validation.
  - Visual verification and automated screenshot captures.
  - Run with: `cd web && npm run test:e2e`

## Workflow recovery test matrix

At minimum, chapter workflow tests should cover:

1. **Normal accept** — version persisted, review persisted, summary persisted and chapter approved.
2. **Retry/correction** — each correction creates a new immutable version and clears the previous review decision before re-review.
3. **Retry exhaustion** — the run becomes `needs_review` without an accepted summary.
4. **Duplicate request** — the same idempotency key does not call agents twice after completion.
5. **Crash after version persistence** — a new workflow instance reuses the persisted version rather than invoking Writer again.
6. **Crash during a later step** — the run resumes from its last committed checkpoint.
7. **Explicit idempotency key** — repeated calls with the same key address the same workflow run.
8. **New generation** — once the accepted `current_version` advances, the default key changes so a deliberate later generation can create a new run/version.

The recovery tests should use the real isolated workflow store configured by the application when validating persistence across workflow instances. In-memory stores are appropriate for focused unit tests.

## Known recovery limitation

The current workflow persists review data and workflow-run checkpoints as separate writes. A process crash between those writes can cause the Reviewer to be called again on resume. This is a known reliability gap and should be closed by an atomic transaction or a durable review lookup/idempotency constraint before stronger exactly-once expectations are made.

Duplicate execution is serialized by the configured `WorkflowRunStore` lock. PostgreSQL uses an advisory lock for the full run identity across processes; the in-memory store serializes isolated local callers. This coordinates execution but does not guarantee exactly-once external LLM invocation.

## PostgreSQL connection lifecycle

The FastAPI lifespan closes its `Container`, which closes all six PostgreSQL-backed resources. Tests also track every connection opened through `psycopg.connect` and close them after each test, including connections from directly constructed repositories and partially initialized containers. Use `with TestClient(create_app(container)) as client:` when a test needs to verify shutdown behavior explicitly.

## PostgreSQL load and legacy reprocessing

`tests/test_postgres_load.py` reads the API and worker concurrency from `cloudbuild.yaml`, adds one concurrent worker heartbeat connection, and holds that many transactions open simultaneously. It asserts the pool maximum, PostgreSQL `max_connections` headroom, zero waiting requests and zero acquisition timeouts while the connections are held. Run it with a PostgreSQL `DATABASE_URL` using `uv run --extra dev pytest tests/test_postgres_load.py`.

`tests/test_ingestion.py::test_legacy_reprocessing_preserves_chunk_ids_and_assertion_associations` seeds a source without `chunker_version`, its legacy chunks and their persisted assertions/evidence. Reprocessing must retain the exact chunk IDs and assertion/evidence associations without calling the extractor again. Run the focused regression with `uv run --extra dev pytest tests/test_ingestion.py`.

## Authentication session regressions

`tests/test_auth_sessions.py` covers hash-only persistence, unique opaque tokens, the exact expiration boundary, idempotent revocation, copied cookie and Bearer replay after logout, independent sessions, current-plan reloads and rejection of correctly signed legacy JWTs. Run it with the isolated PostgreSQL test database: `pytest tests/test_auth_sessions.py`.

`tests/test_password_change.py` covers revoke-all across independent sessions, old/new password login, wrong-current and compromised-new rejection, and a forced revocation failure proving that both the hash update and revocation roll back. Run it with `pytest tests/test_password_change.py`.

`tests/test_password_policy.py` covers 15–128 code-point boundaries, NFC Unicode and spaces, the absence of composition rules and compromised/repetitive password screening. `tests/test_password_migration.py` verifies explicit Argon2id parameters, legacy costs and Argon2i, one-time migration of legacy parameters and raw non-NFC Unicode hashes, no repeated rehash and no update after a failed login. Run both with `pytest tests/test_password_policy.py tests/test_password_migration.py`.

The real-API Playwright spec `web/tests/auth-session.spec.ts` also copies the session cookie into a second browser context and proves that the copy receives 401 after logout, verifies that a password change revokes two independent browser sessions, and covers compromised-password rejection plus registration/login with a decomposed Unicode passphrase. Apply `alembic upgrade head` before running either integration path.

The real-API CI job sets `AUTH_LOGIN_RATE_LIMIT`, `AUTH_LOGIN_IP_RATE_LIMIT` and `AUTH_REGISTER_RATE_LIMIT` to 100 because every journey shares one client IP and would otherwise consume the production default quota across specs. This is test-only isolation; `tests/test_auth_security.py` retains the focused low-limit throttling assertions and production configuration is unchanged.

## Stripe billing regressions

`tests/test_stripe_billing.py` uses a deterministic Stripe fake to prove that customer, Checkout and portal retries reuse their idempotency keys, a new intent receives a new key, invalid signatures are rejected, duplicate deliveries are ignored, processing failures remain retryable and out-of-order events cannot replace newer entitlement state. `tests/test_stripe_billing_postgres.py` verifies the same deduplication, rollback and stale-event guarantees against PostgreSQL. Run them with `pytest tests/test_stripe_billing.py tests/test_stripe_billing_postgres.py` and an isolated `DATABASE_URL` after `alembic upgrade head`.

`web/tests/billing-idempotency.spec.ts` verifies that the browser client reuses Checkout and portal keys after a network failure and rotates them after success. Run it with `npx playwright test tests/billing-idempotency.spec.ts` from `web/`; it mocks `fetch` and makes no Stripe or LLM call.

## Content Security Policy regressions

`web/tests/csp.spec.ts` verifies production headers without `unsafe-eval`, fresh per-request nonces, matching server HTML and JSON-LD nonces, zero normal-journey violations, and detection of a deliberately unnonced network-served script. The nonce report-only scope is initially `/`; trusted runtime chunks inserted through `strict-dynamic` are not expected to carry individual nonces. Run a production build and then `npx playwright test tests/csp.spec.ts` from `web/`.

## Source-grounded story benchmark

The _La Parure_ fixture separates deterministic harness validation from opt-in real-provider quality evaluation. Run the fake-provider harness with `uv run --no-sync pytest tests/test_ingestion.py tests/test_la_parure_benchmark.py`. Human reference review and explicit budget approval are required before any live pilot; see [La Parure story benchmark](../benchmarks/la-parure.md).

## Test selection strategy

The default is to run the full suite on every pull request, and that remains the merge gate. The reasoning is deliberate:

- **Backend:** the full `pytest` suite takes about a minute in CI. The Canon engine, domain adapters and persistence are shared across every domain, so most backend changes are cross-cutting; path-based filtering would miss regressions. Focused runs such as `pytest tests/test_domain_extraction.py` are for local iteration, not for gating.
- **Frontend lint/build:** always run in full; they are fast and catch type errors across route trees.
- **E2E:** this is the expensive surface (two jobs). Specs are organized one file per module or journey, and specs that mock API routes run deterministically in both the zero-cost and real-API jobs. Targeted local runs use the spec path directly, for example `npm run test:e2e:thesis` or `npx playwright test tests/thesis-workspace.spec.ts`.

If E2E duration becomes a proven bottleneck, the approved direction is an **additional** path-filtered fast-feedback job (running only the specs of the modules touched by a PR), never a replacement for the full-suite gate: the technical roadmap requires every real-API spec to execute in the real-API job, and isolated modules must not silently lose coverage. Measure job durations before changing the gate, and record any change in the technical roadmap.

## CI

The GitHub Actions pipeline is the required gate before merging. It separates concerns:

- the main CI workflow runs backend tests plus frontend lint/build and both frontend E2E suites;
- the dedicated PostgreSQL integration workflow owns PostgreSQL-specific persistence/concurrency tests.

A local passing test run is useful, but a failing CI pipeline means the change is not complete.

## Regression discipline

When a CI failure reveals a bug, fix the underlying behavior or test contract rather than weakening the assertion solely to make the pipeline green.
