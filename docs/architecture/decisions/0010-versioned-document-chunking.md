# ADR-0010: Versioned Document Chunking

- Status: Accepted
- Date: 2026-12-31

## Context

The La Parure benchmark exposed a critical evidence loss: with the legacy 1,800-character chunker, the dialogue proving Forestier's loan was split between offsets 1780 and 1848 at a boundary of 1799. Only 14 of 15 reference invariants could be extracted.

Changing the algorithm unconditionally would also change persisted chunk IDs. Reprocessing an existing source through `process_by_hash` could then fail to recognize its existing assertions and duplicate extraction work.

## Decision

Persist a `chunker_version` in `SourceDocument.metadata` for every newly ingested source.

Version 2 selects the first double-newline paragraph boundary at or after the midpoint of the current chunk window. If no such boundary exists, it falls back to the legacy latest-newline-or-space boundary. This keeps the following dialogue exchange together without overlapping chunks or duplicating extraction.

Sources without `chunker_version` are legacy version 1. `process_by_hash` must keep using the legacy algorithm for them so their persisted chunk IDs and assertion associations remain stable. Any future incompatible chunking change requires a new version rather than a silent reinterpretation of existing sources.

## Consequences

### Positive

- The La Parure loan evidence remains inside one chunk and all 15 reference invariants can be ingested.
- Existing sources retain their legacy chunk layout and idempotency behavior.
- The chunking algorithm is explicit persisted state rather than an implicit code-version dependency.
- No overlapping chunks or duplicate evidence are introduced.

### Negative
- New and legacy sources can have different chunk layouts for identical text.
- Version 2 does not guarantee that every semantic block larger than the chunk window remains intact.
- Changing `chunk_size` still requires the same care as before; the version records the algorithm, not every possible input parameter.

## Rejected alternatives

- **Unconditionally replacing the legacy algorithm**: risks changing persisted chunk IDs and duplicating assertions during reprocessing.
- **Overlapping chunks**: can extract the same fact repeatedly and complicates evidence identity and idempotency.
- **Using larger chunks only in the benchmark**: hides the production evidence-loss case instead of resolving it.
