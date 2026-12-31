# Document ingestion

The document ingestion engine implements the first stage of ADR 001's canonical knowledge lifecycle.

```text
SourceDocument -> chunks -> extraction -> Assertions -> Evidence
```

Ingestion output is deliberately non-canonical. Assertions start with `proposed` status and require a later review/approval workflow before they can contribute to Canon.

## Boundaries

- `IngestDocument` is the application use case.
- `AssertionExtractor` is an application-facing port.
- `LLMAssertionExtractor` is an infrastructure adapter around the existing `LLMProvider` port.
- `KnowledgeRepository` persists source documents, chunks, assertions, and evidence.
- PostgreSQL is the current persistence implementation; the schema is additive and keeps source material and provenance auditable.

## Invariants

- Source content is normalized and identified by a SHA-256 content hash.
- Re-ingesting the same `(book_id, content_hash)` is idempotent and does not call the extractor again.
- Every assertion has evidence pointing to a source document and chunk.
- Extractor confidence is bounded to `[0, 1]`.
- Evidence offsets are validated deterministically in Python.
- Contradictory assertions are stored independently; ingestion never resolves conflicts.
- No ingestion operation promotes an assertion to Canon.

## Chunk versioning

New sources persist `chunker_version: "2"` in `SourceDocument.metadata`. Version 2 chooses the first double-newline boundary at or after the midpoint of the chunk window, then falls back to the legacy latest-newline-or-space boundary when no paragraph boundary is available.

Sources without this metadata are legacy version 1. `process_by_hash` retains the legacy algorithm for them so persisted chunk IDs and existing assertion associations remain stable. Future incompatible algorithms require a new version; see [ADR-0010](./decisions/0010-versioned-document-chunking.md).

## Retrieval

No vector index is required by ingestion. Relational persistence remains the source of truth; semantic retrieval can be added later as an optimization without changing the ingestion contract.
