from __future__ import annotations

import pytest

from book_loop.application.adapters.domain import (
    AcademicThesisDomainAdapter,
    BookDomainAdapter,
    CoreDomainAdapter,
    TechnicalDocumentationDomainAdapter,
    create_default_domain_adapter_registry,
)
from book_loop.application.ports.domain_adapter import DomainAdapterRegistry
from book_loop.application.use_cases.analyze_consistency import AnalyzeConsistency
from book_loop.domain.domain_profile import DomainProfile
from book_loop.domain.models import Assertion, AssertionStatus, Evidence
from book_loop.domain.predicate_semantics import PredicateSemanticsRegistry


class FakeKnowledgeRepository:
    def __init__(self) -> None:
        self.assertions: list[Assertion] = []
        self.evidence: list[Evidence] = []
        self.conflicts = []

    def list_assertions(self, *, book_id: str):
        return self.assertions

    def list_evidence(self, *, book_id: str):
        return self.evidence

    def list_conflicts(self, *, book_id: str):
        return self.conflicts

    def save_conflict(self, conflict):
        self.conflicts.append(conflict)


class ExplodingTemporalStore:
    def get_temporal_scope(self, *, assertion_id: str):
        raise AssertionError("Core domain adapters must not use narrative temporal context")


def assertion(assertion_id: str, subject: str, predicate: str, object_value: str) -> Assertion:
    return Assertion(
        id=assertion_id,
        source_document_id=f"source-{assertion_id}",
        chunk_id=f"chunk-{assertion_id}",
        statement=f"{subject} {predicate} {object_value}",
        subject=subject,
        predicate=predicate,
        object=object_value,
        confidence=0.95,
        status=AssertionStatus.PROPOSED,
        evidence_id=f"evidence-{assertion_id}",
    )


def evidence(assertion_id: str) -> Evidence:
    excerpt = f"Evidence for {assertion_id}"
    return Evidence(
        id=f"evidence-{assertion_id}",
        assertion_id=assertion_id,
        source_document_id=f"source-{assertion_id}",
        chunk_id=f"chunk-{assertion_id}",
        start_offset=0,
        end_offset=len(excerpt),
        excerpt=excerpt,
    )


def repository_with(*assertions: Assertion) -> FakeKnowledgeRepository:
    repository = FakeKnowledgeRepository()
    repository.assertions = list(assertions)
    repository.evidence = [evidence(item.id) for item in assertions]
    return repository


def test_default_registry_exposes_three_domain_adapters() -> None:
    registry = create_default_domain_adapter_registry()

    assert registry.keys() == ("academic-thesis", "book", "technical-documentation")
    assert registry.get(" BOOK ").profile.key == "book"
    assert registry.get("academic-thesis").profile.reviewer_label == "Researcher"
    assert registry.get("technical-documentation").profile.reviewer_label == "Documentation owner"


def test_registry_rejects_duplicates_and_unknown_domains() -> None:
    adapter = BookDomainAdapter()
    registry = DomainAdapterRegistry((adapter,))

    with pytest.raises(ValueError, match="already registered"):
        registry.register(adapter)
    with pytest.raises(KeyError, match="Unknown domain adapter"):
        registry.get("unknown")


def test_registry_accepts_custom_domain_profiles() -> None:
    profile = DomainProfile(
        key="legal-contract",
        label="Legal contract",
        project_label="Contract corpus",
        claim_label="Contractual claim",
        canon_meaning="Clause approved for this contract",
        conflict_meaning="Potential contractual inconsistency",
        reviewer_label="Legal reviewer",
        predicate_semantics=PredicateSemanticsRegistry(include_defaults=False, allow_unknown=False),
    )
    registry = DomainAdapterRegistry((CoreDomainAdapter(profile),))

    assert registry.keys() == ("legal-contract",)
    assert registry.get("legal-contract").uses_temporal_context is False


def test_book_adapter_preserves_narrative_temporal_context() -> None:
    adapter = BookDomainAdapter()

    assert adapter.profile.key == "book"
    assert adapter.uses_temporal_context is True
    assert adapter.profile.predicate_semantics.allows("previously_unknown_predicate") is True


def test_analyze_consistency_defaults_to_book_adapter() -> None:
    use_case = AnalyzeConsistency(FakeKnowledgeRepository())

    assert use_case.domain_adapter.profile.key == "book"
    assert use_case.domain_adapter.uses_temporal_context is True


def test_academic_adapter_detects_declared_exclusive_claim_without_narrative_time() -> None:
    repository = repository_with(
        assertion("a1", "study-1", "has_doi", "10.1000/first"),
        assertion("a2", "study-1", "has_doi", "10.1000/second"),
    )
    use_case = AnalyzeConsistency(
        repository,
        temporal_context_store=ExplodingTemporalStore(),
        domain_adapter=AcademicThesisDomainAdapter(),
    )

    issues = use_case.execute(book_id="thesis-1")

    assert len(issues) == 1
    assert issues[0].rule_id == "ASSERTION_SUBJECT_PREDICATE_CONFLICT"
    assert issues[0].left_evidence
    assert issues[0].right_evidence


def test_academic_adapter_ignores_multi_valued_and_narrative_claims() -> None:
    repository = repository_with(
        assertion("a1", "study-1", "supports", "outcome-a"),
        assertion("a2", "study-1", "supports", "outcome-b"),
        assertion("a3", "Alice", "alive", "true"),
        assertion("a4", "Alice", "dead", "true"),
    )

    issues = AnalyzeConsistency(
        repository,
        domain_adapter=AcademicThesisDomainAdapter(),
    ).execute(book_id="thesis-1")

    assert issues == []
    assert repository.conflicts == []


def test_documentation_adapter_uses_its_own_predicate_semantics() -> None:
    adapter = TechnicalDocumentationDomainAdapter()
    repository = repository_with(
        assertion("a1", "rule-1", "requires", "control-a"),
        assertion("a2", "rule-1", "requires", "control-b"),
        assertion("a3", "rule-2", "has_version", "1"),
        assertion("a4", "rule-2", "has_version", "2"),
    )

    issues = AnalyzeConsistency(repository, domain_adapter=adapter).execute(book_id="docs-1")

    assert adapter.uses_temporal_context is False
    assert len(issues) == 1
    assert issues[0].left_assertion_id == "a3"
    assert issues[0].right_assertion_id == "a4"
