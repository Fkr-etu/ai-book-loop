# ADR-0012: Stable Narrative Entity Identity Before Graph Retrieval

- Status: Proposed
- Date: 2027-01-01

## Context

Assertions currently compare normalized subject/predicate strings. That is useful for deterministic candidate generation, but it does not by itself establish that two mentions refer to the same narrative entity.

_La Parure_ exposes the problem clearly: Mathilde, Mme Loisel and « elle » refer to one person, while the original necklace and its replacement are distinct objects with different values and history. Merging by label would create false Canon; keeping every mention separate would fragment retrieval and conflict detection.

GraphRAG and knowledge-graph builders can improve multi-hop retrieval, but they also perform entity resolution. Adopting a graph before defining identity and review semantics would move ambiguity into less auditable infrastructure.

## Proposed decision

Introduce stable narrative entity identity as an additive Canon primitive before graph-based retrieval:

1. A `NarrativeEntity` has a stable ID, book, type, canonical label, aliases and provenance. Initial types are limited to demonstrated needs such as character, object and location.
2. Assertions receive nullable subject/object entity links during migration. Original subject/object text and evidence remain unchanged for audit and backfill.
3. Exact alias rules generate merge candidates deterministically. LLM output may propose additional candidates but cannot approve a merge or split.
4. Entity merge, split and replacement relations require explicit review. Replacement links distinct entities; it does not rewrite their history.
5. Temporal validity remains in narrative events and temporal scopes rather than repeatedly mutating entity labels.
6. Any graph is a derived read model over approved Canon, never the authoritative store.

The initial migration must be additive, incremental, idempotent and reversible. Unmatched records remain visible for review instead of being force-matched.

## Acceptance criteria for moving to Accepted

- The T3 design spike documents the minimal schema, migration and review workflow.
- _La Parure_ alias cases resolve to one approved person while original and replacement necklaces remain distinct.
- Existing assertion IDs, evidence, conflicts and review history survive migration.
- Replaying backfill creates no duplicate entity or Canon fact.
- Alias-based retrieval improves without merging distinct objects or bypassing review.
- Rollback leaves the previous Canon behavior available.

## Consequences if accepted

### Positive

- Conflict detection and retrieval can use identity rather than surface strings alone.
- Entity merges and splits become auditable review decisions.
- Temporal replacement and evolution become representable without destructive updates.
- A later graph projection has a reliable identity foundation.

### Negative / trade-offs

- Entity modeling, backfill and review add domain and migration work.
- Poorly scoped entity types could recreate a generic knowledge-management product prematurely.
- Probabilistic candidate generation can increase review volume and must be bounded.
- Existing text-only assertions may require a long coexistence period during backfill.

## Rejected alternatives

- **Merging by normalized label only**: confuses aliases, homonyms and objects that change over time.
- **Autonomous LLM entity resolution**: removes human accountability from Canon changes.
- **Making a graph the source of truth**: obscures provenance, approval and rollback.
- **A full RDF/knowledge-graph rewrite now**: exceeds the evidence needed by the current Book workflow.

## Implementation gate

T3 of the [Technical Roadmap](../../development/technical-roadmap.md) must complete the design spike and move this ADR to Accepted before schema implementation. ADR 001's Canon approval and provenance invariants remain authoritative.

References: [Microsoft GraphRAG](https://microsoft.github.io/graphrag/), [Neo4j Knowledge Graph Builder](https://neo4j.com/docs/neo4j-graphrag-python/current/user_guide_kg_builder.html), [`La Parure` reference fixture](../../../tests/fixtures/stories/la-parure/reference.json).
