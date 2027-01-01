# ADR 0014 — Domain adapters around the shared Canon engine

- Status: Accepted
- Date: 2027-01-01

## Context

The Canon engine already owns source documents, assertions, evidence, conflicts, review decisions and canonical facts. The first product experience is a book workflow, but the same review-driven consistency problem appears in academic corpora and technical documentation.

Building a separate consistency pipeline for each theme would duplicate provenance, approval and deduplication rules. Conversely, running every narrative detector for every corpus would apply book-specific rules such as character states and narrative time to unrelated domains.

The product priority is therefore the shared core, with domain adaptation around it rather than independent vertical engines.

## Decision

This extends ADR 001; its Canon approval, provenance and audit invariants remain authoritative.

Introduce two complementary contracts:

1. `DomainProfile` describes a theme's vocabulary, reviewer role, meaning of approved Canon, meaning of a conflict and predicate-semantics registry.
2. `DomainAdapter` selects the detector set and determines whether narrative temporal context applies.

`AnalyzeConsistency` composes the selected adapter with the existing assertion detector and `UnifiedConsistencyEngine`. `BookDomainAdapter` is the default and preserves the previous detector order, predicate behavior and temporal-context usage.

The initial registry contains:

- `book` — the existing narrative detector set and predicate semantics;
- `academic-thesis` — core assertion consistency only, declared academic predicates and no narrative temporal context;
- `technical-documentation` — core assertion consistency only, declared documentation predicates and no narrative temporal context.

`PredicateSemanticsRegistry` now supports isolated overrides, optional default semantics and an `allow_unknown` policy. Restricted adapters analyze only their declared predicates. Custom adapters can extend `CoreDomainAdapter` and override detector construction without changing the Canon lifecycle.

The composition root exposes the registry through `Container.analyze_consistency(domain=...)`. Existing API and worker calls omit the argument and therefore remain on `book`.

## Scope boundary

This ADR covers the application-level consistency extension point only. It does not introduce academic or documentation project aggregates, persistence migrations, API selection, frontend experiences, PDF ingestion, bibliographic exports or clinical decision support.

The existing `book_id` identifier remains unchanged for compatibility. A future corpus-level persistence generalization requires separate evidence and its own ADR.

For academic profiles, Canon means approved for the specific project after human review, never scientifically or clinically true. Scientific divergence must not automatically be relabeled as a contradiction.

## Invariants

- Evidence and provenance remain mandatory for canonical knowledge.
- Detection never promotes assertions or resolves conflicts autonomously.
- Human review remains the authority for Canon changes.
- Existing Book behavior remains the default and is covered by regression tests.
- Domain adapters compose existing detectors; they do not create parallel consistency pipelines.
- Non-narrative adapters do not inherit narrative detectors, narrative temporal context or undeclared predicates.

## Consequences

### Positive

- New themes can reuse extraction, evidence, review, Canon and issue deduplication.
- Domain isolation is explicit and testable instead of relying on prompt instructions.
- Book remains a compatible first adapter rather than being rewritten into a generic product.
- Custom themes have a small extension point for future domain-specific detectors.

### Negative / trade-offs

- Profiles and adapters add a new architectural concept that must remain small and documented.
- Restricted predicate sets can miss conflicts until domain semantics are deliberately extended.
- Application-level adaptation does not yet solve corpus identity, persistence or API generalization.
- Poorly designed adapters could still produce false positives; each domain needs its own evaluation set.

## Rejected alternatives

- **Separate vertical consistency engines**: duplicates evidence, approval and deduplication behavior.
- **One universal detector set**: leaks narrative assumptions into academic and documentation corpora.
- **A generic knowledge-graph rewrite**: exceeds the demonstrated need and obscures the existing Canon boundary.
- **Treating every academic difference as a contradiction**: ignores comparability, methodology and scientific disagreement.

## Validation

`tests/test_domain_adapters.py` covers the built-in registry, custom profiles, Book compatibility, academic predicate isolation, documentation semantics and the prohibition on narrative temporal context for core adapters. Existing Book consistency and Canon tests remain the regression suite.
