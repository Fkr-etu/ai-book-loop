from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.audit_livre1_consistency import AuditRepository, InMemoryTemporalStore
from scripts.consistency_benchmark import GoldLabel
from book_loop.application.services.retrieval import CanonicalRetriever
from book_loop.application.services.retrieval_evaluation import RetrievalEvaluationCase, RetrievalEvaluator
from book_loop.application.use_cases.detect_conflicts import DetectConflicts
from book_loop.application.use_cases.ingest_document import IngestDocument
from book_loop.application.use_cases.review_assertion import ReviewAssertion
from book_loop.domain.models import (
    AssertionStatus,
    Conflict,
    ConflictStatus,
    DocumentChunk,
    ExtractedAssertion,
    ReviewDecision,
    ReviewDecisionType,
)

BOOK_ID = "la-parure-benchmark"
FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "stories" / "la-parure"


class StoryRepository(AuditRepository):
    def __init__(self) -> None:
        super().__init__([], [], [], [], [])
        self.review_decisions: list[ReviewDecision] = []
        self.canonical_facts = []

    def _belongs_to_book(self, source_document_id: str, book_id: str) -> bool:
        return any(
            source.id == source_document_id and source.book_id == book_id
            for source in self.sources
        )

    def list_assertions(self, *, book_id: str):
        return [
            assertion for assertion in self.assertions
            if self._belongs_to_book(assertion.source_document_id, book_id)
        ]

    def list_evidence(self, *, book_id: str):
        return [
            evidence for evidence in self.evidence
            if self._belongs_to_book(evidence.source_document_id, book_id)
        ]

    def list_conflicts(self, *, book_id: str) -> list[Conflict]:
        return [
            conflict for conflict in self.conflicts
            if isinstance(conflict, Conflict) and conflict.book_id == book_id
        ]

    def resolve_conflict(
        self,
        left_assertion_id: str,
        right_assertion_id: str,
        resolution_assertion_id: str,
    ) -> None:
        pair = sorted((left_assertion_id, right_assertion_id))
        for conflict in self.list_conflicts(book_id=BOOK_ID):
            if sorted((conflict.left_assertion_id, conflict.right_assertion_id)) == pair:
                conflict.status = ConflictStatus.RESOLVED
                conflict.resolution_assertion_id = resolution_assertion_id

    def save_review_decision(self, decision: ReviewDecision) -> None:
        self.review_decisions.append(decision)

    def list_review_decisions(self, *, assertion_id: str) -> list[ReviewDecision]:
        return [
            decision for decision in self.review_decisions
            if decision.assertion_id == assertion_id
        ]

    def next_canonical_version(self, *, book_id: str, subject: str, predicate: str) -> int:
        versions = [
            fact.version for fact in self.canonical_facts
            if fact.book_id == book_id and fact.subject == subject and fact.predicate == predicate
        ]
        return max(versions, default=0) + 1

    def deactivate_canonical_facts(self, *, book_id: str, subject: str, predicate: str) -> None:
        for fact in self.canonical_facts:
            if fact.book_id == book_id and fact.subject == subject and fact.predicate == predicate:
                fact.active = False

    def save_canonical_fact(self, fact) -> None:
        self.canonical_facts.append(fact)

    def list_active_canonical_facts(self, *, book_id: str):
        return [
            fact for fact in self.canonical_facts
            if fact.book_id == book_id and fact.active
        ]

    def list_canonical_fact_history(self, *, book_id: str, subject: str, predicate: str):
        return sorted(
            (
                fact for fact in self.canonical_facts
                if fact.book_id == book_id and fact.subject == subject and fact.predicate == predicate
            ),
            key=lambda fact: fact.version,
        )

    def set_assertion_status(self, assertion_id: str, status: AssertionStatus) -> None:
        assertion = next(
            (item for item in self.assertions if item.id == assertion_id),
            None,
        )
        if assertion is None:
            raise KeyError(assertion_id)
        assertion.status = status


class ReferenceExtractor:
    def __init__(self, reference: dict[str, Any], *, include_synthetic: bool = False) -> None:
        self._items = list(reference["invariants"])
        if include_synthetic:
            self._items.extend(
                case for case in reference["conflict_cases"] if case["synthetic"]
            )
        self.calls = 0

    def extract(self, *, chunk: DocumentChunk) -> list[ExtractedAssertion]:
        self.calls += 1
        extracted = []
        for item in self._items:
            excerpt = item["evidence"]
            start = chunk.content.find(excerpt)
            if start < 0:
                continue
            if chunk.content.find(excerpt, start + 1) >= 0:
                raise AssertionError(f"Ambiguous reference evidence: {excerpt}")
            extracted.append(ExtractedAssertion(
                statement=item["statement"],
                subject=item["subject"],
                predicate=item["predicate"],
                object=item["object"],
                confidence=0.99,
                start_offset=start,
                end_offset=start + len(excerpt),
            ))
        return extracted


def load_corpus() -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    manifest = json.loads((FIXTURE_ROOT / "manifest.json").read_text(encoding="utf-8"))
    reference = json.loads((FIXTURE_ROOT / "reference.json").read_text(encoding="utf-8"))
    scenes = {
        scene["id"]: (FIXTURE_ROOT / scene["path"]).read_text(encoding="utf-8")
        for scene in manifest["scenes"]
    }
    return manifest, reference, scenes


def ingest_corpus(
    *,
    manifest: dict[str, Any],
    scenes: dict[str, str],
    repository: StoryRepository,
    extractor: ReferenceExtractor,
    temporal_store: InMemoryTemporalStore,
):
    ingestion = IngestDocument(
        repository=repository,
        extractor=extractor,
        chunk_size=1800,
        temporal_context_store=temporal_store,
    )
    results = []
    for scene in manifest["scenes"]:
        results.append(ingestion.execute(
            book_id=BOOK_ID,
            name=f"La Parure — {scene['title']}",
            source_type="benchmark_scene",
            content=scenes[scene["id"]],
            metadata={
                "scene_id": scene["id"],
                "chapter_number": str(scene["number"]),
                "chapter_version": "1",
            },
        ))
    return results


def test_manifest_hashes_and_scene_segmentation() -> None:
    manifest, _, scenes = load_corpus()

    assert manifest["source"]["oldid"] == "15482941"
    assert [scene["number"] for scene in manifest["scenes"]] == list(range(1, 8))
    assert len(scenes) == 7
    for scene in manifest["scenes"]:
        path = FIXTURE_ROOT / scene["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == scene["sha256"]
        content = scenes[scene["id"]]
        assert content.strip()
        assert "⁂" not in content
        assert "Récupérée de" not in content
        assert "Aller au contenu" not in content


def test_reference_evidence_and_conflict_labels_are_grounded() -> None:
    _, reference, scenes = load_corpus()
    invariants = reference["invariants"]
    invariant_ids = {item["id"] for item in invariants}

    assert len(invariants) == len(invariant_ids) == 15
    assert sum(item["critical"] for item in invariants) == 13
    assert "relecture humaine requise" in reference["annotation_status"]
    for item in invariants:
        locations = [
            scene_id for scene_id, content in scenes.items()
            if item["evidence"] in content
        ]
        assert locations == [item["scene_id"]], item["id"]
        assert scenes[item["scene_id"]].count(item["evidence"]) == 1

    cases = reference["conflict_cases"]
    assert {case["label"] for case in cases} == {label.value for label in GoldLabel}
    assert sum(case["synthetic"] for case in cases) == 1
    for case in cases:
        GoldLabel(case["label"])
        assert set(case.get("invariant_ids", [])) <= invariant_ids
        excerpts = case.get("evidence", [])
        if isinstance(excerpts, str):
            excerpts = [excerpts]
        for excerpt in excerpts:
            assert any(
                excerpt in scenes[scene_id]
                for scene_id in case["scene_ids"]
            ), case["id"]


def test_ingestion_preserves_provenance_and_is_idempotent() -> None:
    manifest, reference, scenes = load_corpus()
    repository = StoryRepository()
    temporal_store = InMemoryTemporalStore()
    extractor = ReferenceExtractor(reference)

    results = ingest_corpus(
        manifest=manifest,
        scenes=scenes,
        repository=repository,
        extractor=extractor,
        temporal_store=temporal_store,
    )

    assert len(results) == len(repository.sources) == 7
    assert all(not result.already_ingested for result in results)
    assert len(repository.assertions) == len(repository.evidence) == 15
    assert len(repository.chunks) >= 7
    assert extractor.calls == len(repository.chunks)
    assert repository.list_active_canonical_facts(book_id=BOOK_ID) == []
    assert all(
        assertion.status is AssertionStatus.PROPOSED
        for assertion in repository.assertions
    )

    assertions_by_statement = {
        assertion.statement: assertion for assertion in repository.assertions
    }
    assert set(assertions_by_statement) == {
        item["statement"] for item in reference["invariants"]
    }
    sources_by_id = {source.id: source for source in repository.sources}
    evidence_by_id = {evidence.id: evidence for evidence in repository.evidence}
    scene_numbers = {
        scene["id"]: scene["number"] for scene in manifest["scenes"]
    }
    for item in reference["invariants"]:
        assertion = assertions_by_statement[item["statement"]]
        evidence = evidence_by_id[assertion.evidence_id]
        source = sources_by_id[assertion.source_document_id]
        assert evidence.excerpt == item["evidence"]
        assert source.content[evidence.start_offset:evidence.end_offset] == item["evidence"]
        scope = temporal_store.get_temporal_scope(assertion_id=assertion.id)
        assert scope is not None
        assert scope.position == scene_numbers[source.metadata["scene_id"]]

    calls = extractor.calls
    replay = ingest_corpus(
        manifest=manifest,
        scenes=scenes,
        repository=repository,
        extractor=extractor,
        temporal_store=temporal_store,
    )
    assert all(result.already_ingested for result in replay)
    assert extractor.calls == calls
    assert len(repository.sources) == 7
    assert len(repository.assertions) == len(repository.evidence) == 15


def test_controlled_conflict_is_detected_then_resolved_by_explicit_review() -> None:
    manifest, reference, scenes = load_corpus()
    repository = StoryRepository()
    temporal_store = InMemoryTemporalStore()
    extractor = ReferenceExtractor(reference, include_synthetic=True)
    ingest_corpus(
        manifest=manifest,
        scenes=scenes,
        repository=repository,
        extractor=extractor,
        temporal_store=temporal_store,
    )

    genuine = next(
        assertion for assertion in repository.assertions
        if assertion.statement == "Les Loisel ont intégralement remboursé leur dette au bout de dix ans."
    )
    synthetic = next(
        assertion for assertion in repository.assertions
        if assertion.statement == "La dette des Loisel est toujours impayée après dix ans."
    )
    detector = DetectConflicts(repository, temporal_context_store=temporal_store)
    conflicts = detector.execute(book_id=BOOK_ID)

    assert len(conflicts) == 1
    assert {conflicts[0].left_assertion_id, conflicts[0].right_assertion_id} == {
        genuine.id,
        synthetic.id,
    }
    assert detector.execute(book_id=BOOK_ID)[0].id == conflicts[0].id
    assert len(repository.conflicts) == 1
    assert repository.list_active_canonical_facts(book_id=BOOK_ID) == []

    review = ReviewAssertion(repository).execute(
        book_id=BOOK_ID,
        assertion_id=genuine.id,
        decision=ReviewDecisionType.ACCEPT,
        reviewer_id="benchmark-reviewer",
        rationale="La citation source confirme le remboursement intégral.",
    )

    statuses = {
        assertion.id: assertion.status
        for assertion in repository.list_assertions(book_id=BOOK_ID)
    }
    assert statuses[genuine.id] is AssertionStatus.ACCEPTED
    assert statuses[synthetic.id] is AssertionStatus.REJECTED
    assert repository.list_conflicts(book_id=BOOK_ID)[0].status is ConflictStatus.RESOLVED
    assert detector.execute(book_id=BOOK_ID) == []
    facts = repository.list_active_canonical_facts(book_id=BOOK_ID)
    assert len(facts) == 1
    assert facts[0].decision_id == review.id
    assert facts[0].object == "intégralement remboursée"
    assert repository.list_review_decisions(assertion_id=synthetic.id)[0].decision is ReviewDecisionType.REJECT


def test_reference_queries_use_the_existing_retrieval_evaluator() -> None:
    manifest, reference, scenes = load_corpus()
    repository = StoryRepository()
    temporal_store = InMemoryTemporalStore()
    extractor = ReferenceExtractor(reference)
    ingest_corpus(
        manifest=manifest,
        scenes=scenes,
        repository=repository,
        extractor=extractor,
        temporal_store=temporal_store,
    )

    review = ReviewAssertion(repository)
    for assertion in repository.list_assertions(book_id=BOOK_ID):
        review.execute(
            book_id=BOOK_ID,
            assertion_id=assertion.id,
            decision=ReviewDecisionType.ACCEPT,
            reviewer_id="benchmark-reviewer",
            rationale="Fait de référence relu pour le test du harnais.",
        )

    facts = repository.list_active_canonical_facts(book_id=BOOK_ID)
    assert len(facts) == 15
    facts_by_statement = {fact.statement: fact for fact in facts}
    cases = [
        RetrievalEvaluationCase(
            query=item["query"],
            relevant_fact_keys=frozenset({
                (facts_by_statement[item["statement"]].id, 1),
            }),
        )
        for item in reference["invariants"]
    ]
    evaluator = RetrievalEvaluator(k=5)
    retriever = CanonicalRetriever(top_k=5)

    report = evaluator.evaluate(retriever, facts, cases)

    assert report.hit_rate_at_k == 1.0
    assert report.mean_recall_at_k == 1.0
    assert evaluator.evaluate(retriever, facts, cases) == report
    review_ids = {decision.id for decision in repository.review_decisions}
    assert all(fact.decision_id in review_ids for fact in facts)

    before = [fact.model_dump() for fact in facts]
    ingest_corpus(
        manifest=manifest,
        scenes=scenes,
        repository=repository,
        extractor=extractor,
        temporal_store=temporal_store,
    )
    assert [fact.model_dump() for fact in repository.list_active_canonical_facts(book_id=BOOK_ID)] == before
