from __future__ import annotations

from book_loop.application.adapters.domain import AcademicThesisDomainAdapter, BookDomainAdapter
from book_loop.application.use_cases.ingest_document import IngestDocument
from book_loop.domain.domain_profile import (
    ACADEMIC_THESIS_DOMAIN_PROFILE,
    BOOK_DOMAIN_PROFILE,
    TECHNICAL_DOCUMENTATION_DOMAIN_PROFILE,
    DomainProfile,
)
from book_loop.domain.models import DocumentChunk, ExtractedAssertion
from book_loop.domain.predicate_semantics import (
    PredicateExclusivity,
    PredicateKind,
    PredicateSemantics,
    PredicateSemanticsRegistry,
)
from book_loop.infrastructure.llm.assertion_extractor import (
    ExtractedAssertions,
    LLMAssertionExtractor,
)

LEGACY_BOOK_PROMPT = (
    "Extract factual assertions from the supplied source chunk. "
    "Only extract facts explicitly supported by the text. "
    "For each assertion provide the exact statement, subject, predicate, object and confidence. "
    "The statement must be an exact contiguous excerpt from the supplied source chunk; "
    "do not paraphrase it. Do not infer facts that are not supported by the source. "
    "Prefer a small set of high-value assertions and keep statements concise. "
    "Return no more than 12 assertions. "
    "Use a concise semantic predicate such as age, lives_in, occupation, parent_of, "
    "spouse_of, located_in, created_by or belongs_to when applicable."
)


class CapturingProvider:
    def __init__(self) -> None:
        self.system_prompt: str | None = None

    def generate_structured(self, *, system_prompt, user_prompt, schema, thinking_level="medium", max_output_tokens=None):
        self.system_prompt = system_prompt
        return ExtractedAssertions(assertions=[])


def captured_prompt(profile: DomainProfile | None) -> str:
    provider = CapturingProvider()
    extractor = LLMAssertionExtractor(provider, domain_profile=profile)
    extractor.extract(
        chunk=DocumentChunk(
            id="chunk-1", source_document_id="source-1", content="x",
            sequence=0, start_offset=0, end_offset=1,
        )
    )
    assert provider.system_prompt is not None
    return provider.system_prompt


class FakeRepository:
    def __init__(self) -> None:
        self.sources = []
        self.chunks = []
        self.assertions = []
        self.evidence = []

    def find_source_by_hash(self, *, book_id: str, content_hash: str):
        return next((s for s in self.sources if s.book_id == book_id and s.content_hash == content_hash), None)

    def save_source(self, source): self.sources.append(source)
    def save_chunk(self, chunk): self.chunks.append(chunk)
    def save_assertion(self, assertion): self.assertions.append(assertion)
    def save_evidence(self, evidence): self.evidence.append(evidence)
    def list_assertions(self, *, book_id: str): return self.assertions


class FakeExtractor:
    def extract(self, *, chunk: DocumentChunk):
        return [ExtractedAssertion(
            statement="Alice is 32 years old", subject="Alice", predicate="age", object="32",
            confidence=0.95, start_offset=0, end_offset=21,
        )]


class RecordingTemporalStore:
    def __init__(self) -> None:
        self.saved = []

    def save_temporal_scope(self, *, assertion_id: str, scope) -> None:
        self.saved.append((assertion_id, scope))


def ingest_with_temporal_store(adapter) -> RecordingTemporalStore:
    store = RecordingTemporalStore()
    IngestDocument(
        repository=FakeRepository(),
        extractor=FakeExtractor(),
        temporal_context_store=store,
        domain_adapter=adapter,
    ).execute(
        book_id="book-1",
        name="chapter.txt",
        source_type="approved_chapter",
        content="Alice is 32 years old.",
        metadata={"chapter_number": "3"},
    )
    return store


def test_book_prompt_is_byte_identical_to_legacy() -> None:
    assert LLMAssertionExtractor.SYSTEM_PROMPT == LEGACY_BOOK_PROMPT
    assert captured_prompt(None) == LEGACY_BOOK_PROMPT
    assert captured_prompt(BOOK_DOMAIN_PROFILE) == LEGACY_BOOK_PROMPT


def test_academic_profile_prompt_uses_declared_predicates_only() -> None:
    prompt = captured_prompt(ACADEMIC_THESIS_DOMAIN_PROFILE)

    assert "Academic thesis" in prompt
    assert "Thesis corpus" in prompt
    assert "Academic claim" in prompt
    assert "Use only these declared predicates:" in prompt
    assert "has_doi" in prompt
    assert "has_pmid" in prompt
    assert "published_on" in prompt
    assert "If no declared predicate fits, do not extract that fact." in prompt
    assert "Do not use narrative predicates" in prompt
    assert "Use a concise semantic predicate such as age" not in prompt


def test_documentation_profile_prompt_uses_documentation_predicates() -> None:
    prompt = captured_prompt(TECHNICAL_DOCUMENTATION_DOMAIN_PROFILE)

    assert "Technical documentation" in prompt
    assert "Use only these declared predicates:" in prompt
    assert "has_version" in prompt
    assert "effective_from" in prompt
    assert "depends_on" in prompt
    assert "Use a concise semantic predicate such as age" not in prompt


def test_custom_permissive_profile_prefers_declared_predicates() -> None:
    profile = DomainProfile(
        key="legal-contract",
        label="Legal contract",
        project_label="Contract corpus",
        claim_label="Contractual claim",
        canon_meaning="Clause approved for this contract",
        conflict_meaning="Potential contractual inconsistency",
        reviewer_label="Legal reviewer",
        predicate_semantics=PredicateSemanticsRegistry(
            include_defaults=False,
            allow_unknown=True,
            overrides={
                "has_clause": PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE),
            },
        ),
    )

    prompt = captured_prompt(profile)

    assert "Prefer these declared predicates when applicable: has_clause." in prompt
    assert "If no declared predicate fits, use a concise snake_case predicate." in prompt
    assert "Use only these declared predicates" not in prompt


def test_restricted_profile_without_predicates_forbids_unsupported_facts() -> None:
    profile = DomainProfile(
        key="empty-domain",
        label="Empty domain",
        project_label="Empty corpus",
        claim_label="Claim",
        canon_meaning="Approved claim",
        conflict_meaning="Potential inconsistency",
        reviewer_label="Reviewer",
        predicate_semantics=PredicateSemanticsRegistry(include_defaults=False, allow_unknown=False),
    )

    prompt = captured_prompt(profile)

    assert "Use only these declared predicates" not in prompt
    assert "If no declared predicate fits, do not extract that fact." in prompt


def test_predicate_registry_exposes_declared_predicates() -> None:
    registry = PredicateSemanticsRegistry(include_defaults=False, allow_unknown=False, overrides={
        "has_doi": PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE),
        "supports": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
    })

    assert registry.declared_predicates() == ("has_doi", "supports")
    assert registry.allow_unknown is False
    assert BOOK_DOMAIN_PROFILE.predicate_semantics.allow_unknown is True


def test_ingest_document_skips_temporal_context_for_non_narrative_domain() -> None:
    store = ingest_with_temporal_store(AcademicThesisDomainAdapter())

    assert store.saved == []


def test_ingest_document_keeps_temporal_context_for_book_domain() -> None:
    store = ingest_with_temporal_store(BookDomainAdapter())

    assert len(store.saved) == 1
    _, scope = store.saved[0]
    assert scope.position == 3


def test_ingest_document_without_adapter_preserves_legacy_temporal_behavior() -> None:
    store = ingest_with_temporal_store(None)

    assert len(store.saved) == 1
