# Canon Assertion Extraction

## Purpose

Approved chapter versions are the boundary between manuscript content accepted by the author and proposed knowledge. The extraction stage turns that content into traceable assertions and evidence without promoting anything to Canon.

## Flow

```text
Approved Chapter Version
        |
        v
ExtractChapterAssertions
        |
        v
IngestDocument
        |
        +--> SourceDocument (approved_chapter)
        +--> DocumentChunk
        +--> Assertion (proposed)
        +--> Evidence
                     |
                     v
             consistency detection
                     |
              human review
                     |
                CanonicalFact
```

`ExtractChapterAssertions` is therefore an ingestion/provenance stage, not a consistency detector and not a Canon promotion mechanism.

## Invariants

- Only chapters with status `approved` may enter this flow.
- The selected persisted chapter version is the source of truth for extraction.
- Assertions remain `proposed` after extraction.
- Every assertion has evidence pointing to its source document, chunk and character offsets.
- Re-ingesting the same chapter version is idempotent through the source content hash.
- No `CanonicalFact` is created by this stage.
- Detection may identify competing assertions, but detection never selects the canonical value.

## Consistency boundary

The persisted assertion/conflict path and the author-facing consistency path are separate responsibilities:

- `DetectConflicts` compares persisted assertions and records evidence-backed `Conflict` entities.
- `CanonDiagnosticChecker` compares newly supplied text with active `CanonicalFact` records and emits diagnostics for the validation surface.
- The unified consistency layer composes detector implementations into the shared `ConsistencyIssue` contract.

These mechanisms may share assertion extraction and knowledge persistence, but they must not silently promote proposed assertions or invent canonical truth.

## Boundary

`ExtractChapterAssertions` is an application use case. It reuses `IngestDocument`, so the Canon boundary remains explicit: extraction creates proposed knowledge only. Conflict detection, consistency projection and human review are subsequent stages.

## Domain-aware extraction

Extraction honors the project's domain, resolved by the composition root from `BookState.domain` (see [ADR 0016](./decisions/0016-domain-aware-extraction.md)):

- `LLMAssertionExtractor` receives the selected `DomainProfile` at construction and builds its system prompt from the profile's vocabulary (`label`, `project_label`, `claim_label`) and declared predicates. Restricted profiles (`allow_unknown=False`) instruct the model to use only declared predicates and skip unsupported facts; permissive profiles prefer declared predicates but allow concise snake_case fallbacks.
- The Book prompt is byte-identical to the legacy narrative prompt; `domain=None` and the `book` profile both preserve it exactly.
- Narrative temporal scopes (`chapter_number` metadata → `STORY_POINT`) are persisted only when the selected adapter declares `uses_temporal_context`. Non-narrative adapters never write narrative temporal context, mirroring the detector isolation of ADR 0014.
- `CanonDiagnosticChecker` receives the profile's predicate semantics and a domain-aware extractor through the same wiring.
