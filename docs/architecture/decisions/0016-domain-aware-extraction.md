# ADR 0016 — Domain-aware assertion extraction and temporal gating

- Status: Accepted
- Date: 2027-01-02
- Extends: [ADR 0014](./0014-domain-adapters.md), [ADR 0015](./0015-domain-persistence-and-api.md)

## Context

ADR 0015 threaded `BookState.domain` through the API, worker and frontend, so consistency *detection* honors the project's domain. Extraction did not: `LLMAssertionExtractor` used a single hardcoded narrative prompt (`age, lives_in, parent_of…`), and `IngestDocument` wrote narrative temporal scopes whenever a temporal store was present.

For restricted adapters (`academic-thesis`, `technical-documentation`, `allow_unknown=False`), this made the chain unusable in practice: extraction proposed narrative predicates that the adapter then filtered out, so consistency analysis always returned empty. Non-narrative projects also inherited narrative temporal context, contradicting ADR 0014's isolation invariant.

## Decision

1. `LLMAssertionExtractor` accepts an optional `domain_profile` at construction and builds its system prompt from the profile's vocabulary and declared predicates. The `AssertionExtractor` port is unchanged; domain resolution happens in the composition root, following the ADR 0015 pattern (`container.<use_case>(domain=...)`, callers pass `book.domain`).
2. The Book prompt remains byte-identical to the legacy prompt. `domain_profile=None` and the `book` profile both yield the exact legacy string, protected by a regression test.
3. Restricted profiles instruct the model to use only declared predicates and skip unsupported facts; permissive profiles prefer declared predicates and allow concise snake_case fallbacks. Domain prompts never include the narrative predicate guidance.
4. `IngestDocument`, `ExtractChapterAssertions` and `ApproveChapterAndSyncCanon` accept an optional `DomainAdapter`. Narrative temporal scopes are persisted, and `DetectConflicts` receives a temporal store, only when the adapter declares `uses_temporal_context`. Omitting the adapter preserves the legacy behavior (temporal enabled), so existing direct constructions are unaffected.
5. `CanonDiagnosticChecker` is wired with the profile's predicate semantics and a domain-aware extractor.
6. `PredicateSemanticsRegistry` exposes read-only `declared_predicates()` and `allow_unknown` accessors to support prompt construction without leaking mutable state.

## Scope boundary

This ADR covers extraction and temporal-context gating only. It does not introduce domain-specific chapter workflows, corpus-level persistence generalization, or autonomous Canon promotion. Detection, review and Canon invariants from ADR 001/0014 remain authoritative.

## Invariants

- Evidence and provenance remain mandatory; extraction still creates proposed knowledge only.
- Book behavior is unchanged: same prompt, same temporal scopes, same detector set.
- Non-narrative adapters never receive narrative predicate guidance or narrative temporal context.
- Detection never promotes assertions; human review remains the Canon authority.

## Consequences

### Positive

- Non-book domains now produce assertions their adapters can actually analyze; the domain chain is usable end-to-end.
- Domain isolation extends from detection to extraction and temporal persistence, closing the ADR 0014 gap.
- The port and all existing test fakes are untouched; the change is additive at construction and wiring level.

### Negative / trade-offs

- Prompt quality per domain is unvalidated until Phase 3A corpus experiments; declared predicate lists must be curated deliberately.
- Restricted prompts can reduce extraction recall if the declared predicate set is too narrow.
- Each new domain needs its prompt validated against a representative corpus before dedicated UX.

## Validation

`tests/test_domain_extraction.py` covers the byte-identical Book prompt anchor, academic/documentation/custom prompt content, restricted empty-predicate behavior, registry accessors, and temporal gating for book, non-narrative and legacy (no adapter) constructions. Existing ingestion, temporal persistence, Canon validation and _La Parure_ harness tests remain the regression suite.
