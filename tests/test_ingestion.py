from __future__ import annotations

import hashlib

import pytest

from book_loop.application.use_cases.ingest_document import IngestDocument
from book_loop.domain.models import Assertion, DocumentChunk, Evidence, ExtractedAssertion, SourceDocument
from book_loop.infrastructure.llm.assertion_extractor import ExtractedAssertionDraft, ExtractedAssertions, LLMAssertionExtractor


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
    def __init__(self, assertions=None) -> None:
        self.assertions = assertions or []
        self.calls = 0

    def extract(self, *, chunk: DocumentChunk):
        self.calls += 1
        return self.assertions


def test_ingests_document_with_traceable_evidence():
    repository = FakeRepository()
    extractor = FakeExtractor([
        ExtractedAssertion(
            statement="Alice is 32 years old", subject="Alice", predicate="age", object="32",
            confidence=0.95, start_offset=0, end_offset=21,
        )
    ])
    result = IngestDocument(repository=repository, extractor=extractor, chunk_size=100).execute(
        book_id="book-1", name="notes.txt", source_type="text", content="Alice is 32 years old."
    )
    assert result.already_ingested is False
    assert len(result.chunks) == len(result.assertions) == len(result.evidence) == 1
    assert result.assertions[0].status.value == "proposed"
    assert result.assertions[0].evidence_id == result.evidence[0].id
    assert result.evidence[0].excerpt == "Alice is 32 years old"


def test_ingestion_is_idempotent_by_content_hash():
    repository = FakeRepository()
    extractor = FakeExtractor()
    use_case = IngestDocument(repository=repository, extractor=extractor)
    content = "The castle stands on the hill."
    first = use_case.execute(book_id="book-1", name="a.txt", source_type="text", content=content)
    second = use_case.execute(book_id="book-1", name="a.txt", source_type="text", content=content)
    assert first.source_document.content_hash == hashlib.sha256(content.encode()).hexdigest()
    assert second.already_ingested is True
    assert second.source_document.id == first.source_document.id
    assert extractor.calls == 1


def test_empty_document_is_rejected():
    with pytest.raises(ValueError, match="must not be empty"):
        IngestDocument(repository=FakeRepository(), extractor=FakeExtractor()).execute(
            book_id="book-1", name="empty.txt", source_type="text", content="  \n  "
        )


def test_invalid_extractor_offsets_are_rejected():
    extractor = FakeExtractor([ExtractedAssertion(
        statement="bad", subject="x", predicate="y", object="z", confidence=0.5,
        start_offset=0, end_offset=999,
    )])
    with pytest.raises(ValueError, match="exceeds chunk length"):
        IngestDocument(repository=FakeRepository(), extractor=extractor).execute(
            book_id="book-1", name="a.txt", source_type="text", content="short"
        )


def _dialogue_content() -> tuple[str, str]:
    exchange = "— Peux-tu me prêter cela ?\n\n— Mais oui, certainement."
    content = f"{'A' * 30}\n\n{exchange}\n\n{'Z' * 30}"
    return content, exchange


def test_chunker_v2_preserves_dialogue_exchange() -> None:
    content, exchange = _dialogue_content()

    result = IngestDocument(
        repository=FakeRepository(),
        extractor=FakeExtractor(),
        chunk_size=60,
    ).execute(
        book_id="book-1",
        name="dialogue",
        source_type="text",
        content=content,
        metadata={"chapter_number": "3"},
    )

    assert result.source_document.metadata == {
        "chapter_number": "3",
        "chunker_version": "2",
    }
    assert any(exchange in chunk.content for chunk in result.chunks)


def test_existing_source_without_chunker_version_uses_legacy_boundaries() -> None:
    content, exchange = _dialogue_content()
    source = SourceDocument(
        id="legacy-source",
        book_id="book-1",
        name="legacy",
        source_type="text",
        content=content,
        content_hash="a" * 64,
        metadata={},
    )
    repository = FakeRepository()
    repository.sources.append(source)

    result = IngestDocument(
        repository=repository,
        extractor=FakeExtractor(),
        chunk_size=60,
    ).process_by_hash(book_id="book-1", content_hash="a" * 64)

    assert result.source_document.metadata == {}
    assert all(exchange not in chunk.content for chunk in result.chunks)


def test_legacy_reprocessing_preserves_chunk_ids_and_assertion_associations() -> None:
    content, _ = _dialogue_content()
    source = SourceDocument(
        id="legacy-source",
        book_id="book-1",
        name="legacy",
        source_type="text",
        content=content,
        content_hash="a" * 64,
        metadata={},
    )
    expected_chunks = [
        ("da7dc506-50eb-543f-8025-af2dce659743", 0, 58, 0),
        ("b8763753-652e-5b4d-a66e-ae89795320cf", 60, 117, 1),
    ]
    repository = FakeRepository()
    repository.sources.append(source)
    persisted_assertions = []
    persisted_evidence = []

    for chunk_id, start_offset, end_offset, sequence in expected_chunks:
        chunk = DocumentChunk(
            id=chunk_id,
            source_document_id=source.id,
            content=content[start_offset:end_offset].strip(),
            sequence=sequence,
            start_offset=start_offset,
            end_offset=end_offset,
        )
        repository.chunks.append(chunk)
        assertion = Assertion(
            id=f"legacy-assertion-{sequence}",
            source_document_id=source.id,
            chunk_id=chunk.id,
            statement=chunk.content,
            subject="Legacy",
            predicate="sequence",
            object=str(sequence),
            confidence=1.0,
            evidence_id=f"legacy-evidence-{sequence}",
        )
        evidence = Evidence(
            id=f"legacy-evidence-{sequence}",
            assertion_id=assertion.id,
            source_document_id=source.id,
            chunk_id=chunk.id,
            start_offset=start_offset,
            end_offset=end_offset,
            excerpt=chunk.content,
        )
        repository.save_assertion(assertion)
        repository.save_evidence(evidence)
        persisted_assertions.append(assertion)
        persisted_evidence.append(evidence)

    extractor = FakeExtractor()
    result = IngestDocument(
        repository=repository,
        extractor=extractor,
        chunk_size=60,
    ).process_by_hash(book_id="book-1", content_hash="a" * 64)

    assert [
        (chunk.id, chunk.start_offset, chunk.end_offset, chunk.sequence)
        for chunk in result.chunks
    ] == expected_chunks
    assert {
        (assertion.id, assertion.chunk_id, assertion.evidence_id)
        for assertion in result.assertions
    } == {
        (assertion.id, assertion.chunk_id, assertion.evidence_id)
        for assertion in persisted_assertions
    }
    assert repository.assertions == persisted_assertions
    assert repository.evidence == persisted_evidence
    assert extractor.calls == 0


def test_llm_assertion_extractor_derives_provenance_from_source():
    class FakeProvider:
        def __init__(self) -> None:
            self.schema = None

        def generate_structured(self, *, system_prompt, user_prompt, schema, thinking_level="medium", max_output_tokens=None):
            del system_prompt, user_prompt, thinking_level, max_output_tokens
            self.schema = schema
            return ExtractedAssertions(assertions=[ExtractedAssertionDraft(
                statement="Alice lives in Marseille.", subject="Alice", predicate="lives_in",
                object="Marseille", confidence=0.99,
            )])

    provider = FakeProvider()
    extractor = LLMAssertionExtractor(provider)
    result = extractor.extract(
        chunk=DocumentChunk(
            id="chunk-1", source_document_id="source-1", content="Alice lives in Marseille.",
            sequence=0, start_offset=0, end_offset=25,
        )
    )

    assert provider.schema is ExtractedAssertions
    assert result[0].object == "Marseille"
    assert result[0].start_offset == 0
    assert result[0].end_offset == len("Alice lives in Marseille.")


def test_llm_assertion_extractor_drops_statement_not_present_in_source():
    class FakeProvider:
        def generate_structured(self, *, system_prompt, user_prompt, schema, thinking_level="medium", max_output_tokens=None):
            del system_prompt, user_prompt, thinking_level, max_output_tokens
            return ExtractedAssertions(assertions=[ExtractedAssertionDraft(
                statement="Alice lives in Paris.", subject="Alice", predicate="lives_in",
                object="Paris", confidence=0.99,
            )])

    extractor = LLMAssertionExtractor(FakeProvider())
    result = extractor.extract(
        chunk=DocumentChunk(
            id="chunk-1", source_document_id="source-1", content="Alice lives in Marseille.",
            sequence=0, start_offset=0, end_offset=25,
        )
    )

    assert result == []


def test_llm_assertion_extractor_drops_ambiguous_repeated_statement():
    class FakeProvider:
        def generate_structured(self, *, system_prompt, user_prompt, schema, thinking_level="medium", max_output_tokens=None):
            del system_prompt, user_prompt, thinking_level, max_output_tokens
            return ExtractedAssertions(assertions=[ExtractedAssertionDraft(
                statement="Alice lives in Marseille.", subject="Alice", predicate="lives_in",
                object="Marseille", confidence=0.99,
            )])

    extractor = LLMAssertionExtractor(FakeProvider())
    result = extractor.extract(
        chunk=DocumentChunk(
            id="chunk-1", source_document_id="source-1",
            content="Alice lives in Marseille. Bob agrees. Alice lives in Marseille.",
            sequence=0, start_offset=0, end_offset=63,
        )
    )

    assert result == []
