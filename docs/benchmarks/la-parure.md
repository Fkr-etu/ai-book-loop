# La Parure story benchmark

## Purpose

This benchmark evaluates two different things separately:

1. the Book Loop harness: ingestion, provenance, idempotency, conflict detection, explicit review and retrieval;
2. a real LLM provider: extraction quality, cost and latency on an existing short story.

A fake-provider success says nothing about real model quality. A real-provider result says nothing about harness correctness unless the harness gates pass first.

## Corpus and reference

The versioned corpus is [`tests/fixtures/stories/la-parure/`](../../tests/fixtures/stories/la-parure/). It contains seven scenes from the original French text of Maupassant's _La Parure_, with source metadata and SHA-256 hashes in `manifest.json`.

`reference.json` contains 15 invariants, 13 of them critical, with exact evidence and retrieval queries. Its conflict cases reuse the existing `contradiction`, `evolution`, `compatible` and `noise` labels. `controlled-debt-status` is synthetic and is not part of Maupassant's text.

The reference is an agent-assisted working annotation. **Human review is required before real-provider metrics can become quality gates.**

## Harness validation implemented

Run without a live provider:

```bash
uv run --no-sync pytest tests/test_ingestion.py tests/test_la_parure_benchmark.py
```

The tests cover:

- scene hashes and exact reference evidence;
- chunk provenance and source offsets;
- idempotent re-ingestion without new extractor calls;
- no Canon promotion during ingestion;
- one controlled conflict, its idempotent detection and its resolution through explicit review;
- retrieval metrics through the existing `RetrievalEvaluator`;
- chunker v2 behavior and legacy compatibility for existing sources.

The initial 1,800-character chunker split the loan evidence and produced only 14/15 invariants. Versioned chunker v2 fixes that case while preserving legacy processing for existing sources; see [ADR-0010](../architecture/decisions/0010-versioned-document-chunking.md) and [Document ingestion](../architecture/document-ingestion.md).

## Real-provider gate — not run yet

Before any live call, all of the following are required:

- human approval of `reference.json`;
- explicit approval of the provider, model and maximum budget;
- adaptation of the existing `scripts/audit_livre1_consistency.py` path to this manifest rather than a duplicate audit implementation.

The pilot starts with two scenes and stops unless responses are valid, evidence is usable and cost remains within the approved cap. Only then can the full corpus run. Model, prompts, code version, latency and consumption must be recorded.

The first full run establishes the precision/recall baseline. Thresholds must be fixed before subsequent comparisons. Absolute gates remain zero silent Canon mutations, valid evidence for every accepted fact, zero unresolved critical contradiction and zero duplicates on replay.

## Generation experiment — not run yet

After the ingestion baseline, the original text and ending can be hidden and a continuation generated from an amorcing and outline. Evaluation targets narrative coherence and established facts, not imitation of Maupassant's style.
