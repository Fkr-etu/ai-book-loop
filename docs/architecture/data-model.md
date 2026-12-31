# Data Model

This document describes the persisted state and its ownership boundaries. The implementation and Alembic migrations remain the source of truth for exact serialization details.

## Book

A book contains the author's creative inputs and the generated state needed to continue writing.

Core inputs include `id`, `owner_id`, `title`, `theme`, `author_idea`, `lore` and `constraints`. The book also stores the configured Critical Eye personality when selected during setup.

Generated/approval state includes the structured outline, its approval status, and chapters.

`owner_id` identifies the authenticated owner of an API-created book. Authorization is an application/API concern; it is not delegated to the LLM workflow.

## Outline

The outline is structured rather than an opaque text blob.

An `Outline` contains one or more `OutlineChapter` entries. Each entry has:

- `number` — positive, sequential chapter number starting at `1`;
- `title`;
- `objective` — the writing objective used by chapter generation;
- `synopsis` — optional chapter synopsis.

The domain validates that chapter numbers are consecutive. The outline must be explicitly approved before chapter generation.

## Chapter

A chapter is identified within a book by its sequence number and contains at least a title and objective.

The chapter stores the accepted/current state:

- `status`;
- `current_version` — the accepted generated attempt number;
- `summary` — the accepted continuity summary.

Generated attempts are persisted separately through immutable chapter-version history. Reviews are persisted against the corresponding chapter attempt, so rejected drafts are not silently overwritten.

## Chapter versions

A chapter version is identified by `(book_id, chapter_number, version)` and is immutable after persistence. Version numbers start at `1` and increase for retries/corrections.

The workflow reserves an attempt before calling an LLM. On recovery, an already persisted version is reused rather than generated again. This is the main protection against duplicate generation after a process crash.

## Workflow run

Chapter execution state is persisted separately from `BookState` so workflow progress can survive process restart.

`ChapterWorkflowRun` contains the durable run identifier, book/chapter identity, idempotency key, status, current step, attempt, reserved correction attempt (`pending_attempt`), draft, review, decision and accepted summary when available.

A durable run is uniquely identified by `(book_id, chapter_number, idempotency_key)`. Repeating a completed or terminal run with the same key does not invoke agents again.

Production workflow persistence uses PostgreSQL. In-memory storage is retained for isolated tests and lightweight callers. The configured store serializes execution by run identity; PostgreSQL holds an advisory lock for the duration of the run.

## Analysis job

Long-running corpus analyses and document ingestion are decoupled from HTTP request lifetime through a durable PostgreSQL `analysis_jobs` queue.

A job contains a stable identifier, book/analysis identity, payload, lifecycle status, timestamps, attempt count and worker lease information. The API creates the job and returns `202 Accepted`; a separate worker claims pending jobs transactionally with `FOR UPDATE SKIP LOCKED`.

Workers renew `lease_until` while executing. If a worker disappears, an expired lease allows another worker to reclaim the job. Job state is therefore durable across API/worker restarts without introducing Redis or an external queue.

The queue is an execution mechanism, not domain truth: analysis results are persisted through their normal application/domain boundaries.

## Chapter review

A `SceneReview` contains a score, approval assessment, issues and suggestions. The application review policy converts the review into a workflow decision. The configured threshold and retry budget remain application policy.

## Narrative state

Narrative consistency is represented by explicit events and state transitions in addition to static facts.

A `NarrativeEvent` represents a meaningful event in the story. `StateTransition` records the change it causes to an entity's narrative state. Temporal relations can express ordering and overlap between events, while `EntityNarrativeState` represents the state of an entity at a point in the narrative.

These structures support temporal/state consistency checks without replacing the Canon: canonical facts remain explicit, reviewed knowledge. See [`narrative-state.md`](./narrative-state.md) for the current model and invariants.

## Diagnostics and consistency

Chapter validation may produce structured diagnostics with a category, severity, source, message, offsets, suggestions and confidence. Blocking linguistic `ERROR` diagnostics prevent the LLM reviewer from being called; non-blocking diagnostics are passed to the reviewer.

Canon diagnostics remain distinct from linguistic diagnostics and are not sent through the linguistic contextualizer. `CanonDiagnosticChecker` compares newly supplied text with active Canon facts and reports contradictions without changing Canon.

Corpus consistency is represented separately through evidence-backed assertions and conflicts. `DetectConflicts` detects competing persisted assertions; the consistency layer projects detector results into the shared `ConsistencyIssue` contract used by the author-facing API.

A consistency issue is a reportable finding, not canonical state. Detection may create or update conflict records as part of its persistence contract, but it never chooses a winning assertion or promotes Canon. Explicit review remains authoritative.

## Canonical knowledge

### SourceDocument

A document or source from which knowledge can be derived. It retains stable identity and enough metadata to locate the relevant source/version. New ingestion records `chunker_version` in metadata so later reprocessing uses the same chunk algorithm; missing metadata denotes legacy version 1 and must not be reinterpreted silently. See [ADR-0010](./decisions/0010-versioned-document-chunking.md).

### Assertion

A proposed claim extracted or inferred from a source. Assertions are **not canonical by default** and may carry epistemic status indicating whether a statement is known, believed, reported, suspected or otherwise qualified.

### Evidence / Provenance

Evidence connects an assertion to its supporting source and location. Provenance answers where the assertion came from and which source version supported it.

### Conflict

A representation of competing assertions that cannot all be accepted under the same interpretation. Conflicts remain visible until resolved; the LLM must not silently choose a winner.

### ConsistencyIssue

An author-facing projection of a consistency detector finding. It can carry stable identifiers, categories, severity/status and the assertion/evidence needed to explain the finding. It is not a replacement for persisted `Conflict` or `CanonicalFact` state.

### ReviewDecision

The decision that accepts, rejects, or defers an assertion/canonical change. Decisions are audit records associated with the relevant assertion/conflict and actor metadata supported by the implementation.

### CanonicalFact

An approved assertion that belongs to the project's source of truth. Canonical facts retain provenance and approval history and are versioned per `(book, subject, predicate)`.

### Confidence

A signal about extraction or inference quality. Confidence can prioritize review but **does not make an assertion canonical**.

## Canonical state lifecycle

```text
RAW SOURCE
    ↓
EXTRACTED ASSERTIONS
    ↓
EVIDENCE / CONFLICTS
    ↓
CONSISTENCY FINDINGS (author-facing)
    ↓
REVIEW DECISION
    ↓
CANONICAL FACTS
    ↓
GENERATION / QA
```

The important boundary is between **proposed knowledge** and **approved knowledge**. Generation and validation may consume active canonical facts, but retrieval is never the source of truth.

## Critical Eye

The Critical Eye is a narrative sparring capability, not part of canonical state. Its configuration is limited to a `GrillPersonality` stored on the book. A session uses bounded client-provided conversation history and returns a structured response containing a reply, an optional question and a completion flag.

The Critical Eye may challenge motivation, causality, stakes, character logic and narrative coherence, but it does not write into the manuscript, mutate the Canon, create facts or persist conversation history in the MVP.

See [`async-analysis-jobs.md`](./async-analysis-jobs.md) for long-running analysis execution and the Critical Eye implementation docs for its interaction boundaries.

## State ownership

- Author inputs are persisted as book state.
- Outline approval changes only through explicit application/API actions.
- Chapter drafts are generated by Writer/Corrector agents and persisted as immutable versions.
- Reviews are generated by the Reviewer or deterministic validation path and persisted per attempt.
- Accepted summaries are generated by the Summarizer and persisted on the chapter as continuity data.
- Canonical knowledge changes are explicit application actions backed by evidence and review decisions.
- Consistency detectors may extract, compare, classify, and report knowledge findings, but do not own canonical state transitions.
- Agents may extract, compare, classify, or propose knowledge changes, but do not own canonical state transitions.
- The workflow owns execution progress, not canonical domain truth.
- PostgreSQL is the production persistence layer; storage adapters remain infrastructure concerns.

## Retrieval rule

Lexical, semantic, hybrid, vector, full-text, or graph retrieval mechanisms may optimize access to canonical knowledge. They are **retrieval mechanisms, not canonical stores**. The authoritative state remains structured, persisted, provenance-aware, and reviewable.

## Evolution rule

If a persisted field or invariant changes, update this document in the same change and add an ADR when the change affects an architectural decision.
