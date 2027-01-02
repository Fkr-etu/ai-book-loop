# Corpus Consistency Engine

## Product intent

Book Loop protects the coherence of a long-lived book corpus. The system detects and explains possible contradictions; the author remains the decision-maker.

> **L'IA propose, l'auteur décide.**

The consistency engine is therefore a **detection and explanation layer**, not an autonomous truth engine. It may surface a conflict, but it must not silently choose which statement is true or mutate Canon.

## Current architecture

```text
             DomainProfile / DomainAdapter
                                  |
                                  v
                         UnifiedConsistencyEngine
                                  |
              +-------------------+------------------------------+
              |          |                |        |       |     |
       Assertion       Timeline       Temporal  Relation  Causal  Character/World
       detector        detector       relation  +Boolean  detector   detectors
              |          |                |        |       |     |
        DetectConflicts |                |        |       |     |
              |          +----------------+--------+-------+-----+
              |                           |
              +---------------------------+
                          |
                  ConsistencyIssue

New chapter text
      |
      v
CanonDiagnosticChecker
      |
Assertion extraction + active Canon
      |
Assertion ↔ Canon
```

The unified engine combines persisted assertion conflicts with the detectors selected by the active domain adapter. Book selects the deterministic narrative detectors; core academic and documentation adapters select only assertion consistency. The existing chapter-validation path remains distinct: **do not implement a second Canon-vs-text detector.** If that capability is exposed through the unified engine later, adapt the existing `CanonDiagnosticChecker` behind the shared detector contract.

## Existing implementations

### `DetectConflicts`

Location: `book_loop/application/use_cases/detect_conflicts.py`

Responsibility: detect contradictions between persisted assertions in one book.

Candidate pairs are indexed by normalized subject and predicate before classification, avoiding comparisons between unrelated assertions. `classify_pair()` then applies the shared object, predicate-semantics, temporal and epistemic rules; only eligible candidates are persisted as conflicts. Unknown predicates remain conservative.

### `AssertionConsistencyDetector`

Location: `book_loop/application/use_cases/assertion_consistency_detector.py`

Responsibility: adapt the existing persisted `DetectConflicts` behavior to the shared consistency-detector contract and project conflicts into `ConsistencyIssue` objects.

### `TimelineConsistencyDetector`

Location: `book_loop/application/use_cases/timeline_consistency_detector.py`

Responsibility: detect explicit impossible birth/death chronology.

Current rule:

- accepted/proposed/deferred assertions are considered;
- birth predicates include `birth`, `born`, `birth_date`, `date_of_birth`;
- death predicates include `death`, `died`, `death_date`, `date_of_death`;
- explicit four-digit years are preferred;
- when the optional NLP extra is installed, `dateparser` can normalize explicit calendar expressions such as `12 mars 1985`;
- relative expressions such as `demain` are ignored because the detector has no narrative reference date;
- a finding is raised only when birth year is strictly later than death year.

This detector is intentionally narrow. It does not infer chronology from arbitrary prose or assume that two events are contradictory merely because they concern the same character.

### `TemporalRelationConsistencyDetector`

Location: `book_loop/application/use_cases/temporal_relation_consistency_detector.py`

Responsibility: detect explicit contradictions between ordered narrative events or states.

Current rule set is intentionally small:

- `before` / `precedes` establish a directed temporal order;
- `after` / `follows` are normalized to the equivalent `before` relation;
- `not_before` / `does_not_precede` explicitly negate an order;
- a finding is raised when two active assertions impose opposite orders, or when an asserted order is explicitly negated.

The detector operates only on explicit assertion predicates. It does not infer event chronology from prose, dates, or narrative context.

### `InverseRelationConsistencyDetector`

Location: `book_loop/application/use_cases/inverse_relation_consistency_detector.py`

Responsibility: detect explicit inverse-role contradictions for the same ordered subject/target pair.

Current rule set is deliberately conservative:

- `parent_of` / `parent` are inverse to `child_of` / `child`;
- `older_than` / `older` are inverse to `younger_than` / `younger`;
- only assertions with the same subject and target are compared;
- the detector flags only the impossible same-orientation combination, while the correctly oriented inverse representation remains valid.

It does not infer relationship semantics, family structure, age, or historical state from prose.

### `BooleanContradictionConsistencyDetector`

Location: `book_loop/application/use_cases/boolean_contradiction_consistency_detector.py`

Responsibility: detect explicit positive/negative contradictions for a small, closed predicate vocabulary.

Current rule set:

- `is` is inverse to `is_not`;
- `has` is inverse to `does_not_have`;
- `can` is inverse to `cannot`;
- subject and object are normalized before comparison;
- empty normalized subject/object values are ignored;
- rejected assertions are ignored;
- duplicate pairs are deduplicated through the detector's stable issue IDs.

This detector is intentionally explicit. It does not infer negation from prose and does not treat arbitrary predicates as boolean.

### `CausalRelationConsistencyDetector`

Location: `book_loop/application/use_cases/causal_relation_consistency_detector.py`

Responsibility: detect explicit causal assertions that conflict with temporal ordering or an explicit negative causal assertion.

Current rule set is deliberately precision-first:

- causal predicates include `causes`, `caused`, `caused_by`, `leads_to`, and `results_in`;
- explicit `before` / `precedes` relations are used only to detect a causal pair whose effect is asserted before its cause;
- explicit negative causal predicates include `does_not_cause`, `doesnt_cause`, and `not_cause`;
- positive and negative causal assertions for the same normalized pair are contradictory;
- rejected assertions are ignored and evidence is preserved in the resulting `ConsistencyIssue`.

The detector never infers causality merely because one event precedes another. It only checks explicit causal assertions already represented in the knowledge layer.

### `CharacterContinuityDetector`

Location: `book_loop/application/use_cases/character_continuity_detector.py`

Responsibility: detect explicit mutually exclusive character states.

Current rule set is deliberately small: alive/dead and married/single. Both sides must carry an explicit affirmative value. This avoids treating historical or negated prose as a current state.

### `WorldContinuityDetector`

Location: `book_loop/application/use_cases/world_continuity_detector.py`

Responsibility: detect explicit positive/negative relations for the same subject and target.

Current rules cover relations such as `contains` vs `does_not_contain`, `has` vs `does_not_have`, and `located_in` vs `not_located_in`. The target is normalized before comparison, but no semantic equivalence is inferred.

### `CanonDiagnosticChecker`

Location: `book_loop/application/services/canon_validation.py`

Responsibility: compare assertions extracted from **new chapter text** with the book's active `CanonicalFact` records and emit `Diagnostic` objects for contradictions.

This checker remains the source of truth for the existing chapter-validation path. It reuses `classify_pair()` with the shared predicate semantics and no temporal store: multi-valued and action/event predicates are not automatic contradictions, while unknown and temporal predicates remain conservative because new text has no inferred story position. Future consistency-engine integration should compose or adapt it rather than copy its comparison logic. The current checker accepts French (`fr` and `fr-fr`).

### `UnifiedConsistencyEngine`

Location: `book_loop/application/use_cases/consistency_engine.py`

Responsibility: compose registered detectors and deduplicate their `ConsistencyIssue` results by stable issue ID and unordered assertion pair. The first projection wins, preserving persisted conflict status and review history; distinct assertion pairs remain distinct.

Narrative detectors are read-only projections. `AssertionConsistencyDetector` persists conflicts through `DetectConflicts`; no detector mutates Canon.

### `AnalyzeConsistency`

Location: `book_loop/application/use_cases/analyze_consistency.py`

Responsibility: application entry point for consistency analysis. It applies the selected `DomainAdapter`, builds the assertion detector with that profile's predicate semantics and runs the adapter-selected detectors through `UnifiedConsistencyEngine`. The default is `BookDomainAdapter`, preserving the existing API and detector behavior.

`list_existing()` remains a read-only projection of persisted assertion conflicts.

### Domain profiles and adapters

Locations:

- `book_loop/domain/domain_profile.py`;
- `book_loop/application/ports/domain_adapter.py`;
- `book_loop/application/adapters/domain.py`.

`DomainProfile` defines the theme's vocabulary, reviewer role, Canon meaning, conflict meaning and predicate semantics. `DomainAdapter` selects detectors and determines whether narrative temporal context applies. `DomainAdapterRegistry` registers built-in and custom adapters by profile key.

`BookDomainAdapter` retains the narrative detector set and temporal context. `AcademicThesisDomainAdapter` and `TechnicalDocumentationDomainAdapter` extend `CoreDomainAdapter`: they use only the assertion detector, reject undeclared predicates and do not consume narrative temporal context. Custom themes can extend `CoreDomainAdapter` and override detector construction.

Each project persists its domain on `BookState.domain` (default `"book"`, set at creation, immutable afterward). `GET /api/domains` exposes available profiles, and both HTTP and worker consistency paths honor `book.domain`. This does not add corpus-level persistence generalization or clinical/scientific truth decisions. See [ADR 0014](./decisions/0014-domain-adapters.md) and [ADR 0015](./decisions/0015-domain-persistence-and-api.md).

## NLP enrichment

The optional `nlp` extra includes `spacy` and `dateparser`. spaCy remains an infrastructure adapter for linguistic signals; it is not the source of truth for consistency. `dateparser` is used conservatively by the timeline detector to normalize explicit calendar expressions while deliberately ignoring relative dates without a narrative reference date.

The NLP layer must remain optional: importing the core application must not require a spaCy model or date parser installation. Consistency behavior should degrade to explicit-year matching when the optional date parser is unavailable.

## Identity, evidence and idempotency

Narrative detector findings use deterministic UUID5 identities derived from the book, detector rule, and assertion pair. Re-running a detector therefore returns the same issue ID for the same pair. During fusion, the engine also suppresses duplicate projections of the same unordered assertion pair and never returns the same issue ID twice.

Every finding projects both assertion statements and their available evidence excerpts into the shared `ConsistencyIssue` contract. Missing evidence does not cause a detector to invent provenance.

Rejected assertions are ignored by the narrative detectors. No detector creates a new Canon fact, resolves a conflict, or changes assertion status.

## Precision-first strategy

The engine should optimize for **useful precision before broad recall**. A flood of weak consistency warnings is worse than a smaller set of evidence-backed issues.

The current progression is:

1. deterministic assertion conflicts;
2. deterministic narrative invariants with explicit predicates;
3. deterministic temporal and relationship constraints;
4. deterministic explicit boolean contradictions;
5. deterministic explicit causal/temporal constraints;
6. existing Canon-vs-new-text diagnostics integrated without duplication;
7. semantic/NLI/LLM-assisted detection where deterministic rules cannot express the relation;
8. incremental and asynchronous analysis when corpus size requires it.

LLM-assisted detection must expose evidence, confidence, and provenance and must remain a proposal. It must not become an implicit approval mechanism.

## Detector contract

A consistency detector should:

- accept a book identifier and inspect authoritative persisted state as needed;
- return the shared `ConsistencyIssue` contract;
- have one clearly defined detection responsibility;
- preserve provenance/evidence references;
- use stable identities;
- avoid mutating Canon;
- be independently testable;
- be composable by `UnifiedConsistencyEngine`.

The engine owns **composition and deduplication**. A detector owns **its detection rule**. Canon review owns **the truth/approval decision**.

## What the engine does not do

The consistency engine does not:

- decide which conflicting assertion is true;
- silently rewrite manuscript text;
- silently promote extracted knowledge to Canon;
- replace human review;
- treat embeddings or an LLM as the source of truth;
- duplicate existing validation rules merely to expose them through another surface;
- apply narrative detectors or narrative time to core academic/documentation adapters;
- treat project-approved academic claims as scientific or clinical truth.
