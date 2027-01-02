# ADR 0015 — Domain persistence and API exposure

- Status: Accepted
- Date: 2027-01-01
- Extends: [ADR 0014](./0014-domain-adapters.md)

## Context

ADR 0014 introduced domain profiles and adapters at the application level, but explicitly deferred API selection, persistence and frontend experiences. The domain adapter registry existed only as a container-level extension point: every HTTP and worker path defaulted to `book`, and there was no way to persist which domain a project belongs to.

To make domain adapters usable end-to-end, each project must carry its domain identity, the API must expose domain selection and profile metadata, and the consistency pipeline (synchronous and asynchronous) must honor the project's domain.

## Decision

1. `BookState` gains a `domain: str = "book"` field. Books are persisted as a JSON blob, so existing rows remain valid and default to `book`. No migration is required.
2. `CreateBook` accepts a `domain` parameter, normalizes it (strip + casefold) and validates it against the `DomainAdapterRegistry` when one is provided. The container always passes the registry.
3. `POST /api/books` accepts `domain` in its payload (default `"book"`). Unknown domains are rejected with HTTP 400.
4. `GET /api/domains` lists available domain profiles (key, label, project label, claim label, canon meaning, conflict meaning, reviewer label) for authenticated users.
5. `GET /api/books/{book_id}/consistency/issues` reads `book.domain` and passes it to `container.analyze_consistency(domain=...)`.
6. The analysis worker reads the book before running consistency analysis and passes `book.domain` to `container.analyze_consistency(domain=...)`.
7. `UpdateBook` treats `domain` as immutable: the domain is a deliberate creation-time choice that determines which detectors run over existing data.
8. The frontend exposes a domain selector at project creation and threads `domain` through its API client and types.

## Scope boundary

The `book_id` identifier and the `books` table remain unchanged, consistent with ADR 0014. This ADR does not introduce corpus-level persistence generalization, per-domain project aggregates, or dedicated frontend products for non-book domains. The setup wizard remains the single creation flow; the domain selector reuses the existing `DomainProfile` metadata.

## Invariants

- All ADR 0014 invariants remain in force (evidence, provenance, human review authority, Book as default).
- Existing books without a `domain` field behave exactly as before (`domain="book"`).
- Domain isolation is preserved: non-narrative adapters never inherit narrative detectors or temporal context.
- Domain cannot be changed after creation through `UpdateBook`.

## Consequences

### Positive

- Domain adapters are now usable end-to-end: create a project with a domain, run consistency analysis with the correct detector set.
- API consumers can discover available domains and their semantics through `GET /api/domains`.
- The worker honors the project's domain for asynchronous analysis, closing the gap between sync and async paths.

### Negative / trade-offs

- `BookState` carries a domain string that must stay in sync with the adapter registry; unknown domains fail at creation time but legacy data is not re-validated.
- Domain immutability means reclassifying a project requires creating a new one.
- The frontend setup wizard is book-centric; non-book domains reuse book-oriented vocabulary in the UI until dedicated UX is validated (per Phase 3A exit criteria).

## Validation

`tests/test_domain_threading.py` covers domain defaults, creation with domain, normalization, unknown-domain rejection, immutability on update, and preservation across unrelated updates. `tests/test_domain_adapters.py` remains the regression suite for adapter behavior.
