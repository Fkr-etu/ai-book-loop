from __future__ import annotations

import os

import pytest

from book_loop.application.use_cases.get_knowledge_summaries import GetKnowledgeSummaries
from book_loop.domain.models import Assertion, AssertionStatus, BookState, CanonicalFact, KnowledgeSummary, SourceDocument
from book_loop.infrastructure.database.postgres import PostgresBookRepository

DATABASE_URL = os.getenv("DATABASE_URL")


class FakeBookRepository:
    def __init__(self, books: list[BookState]) -> None:
        self.books = books

    def list_books_for_owner(self, owner_id: str) -> list[BookState]:
        return [book for book in self.books if book.owner_id == owner_id]


class FakeKnowledgeRepository:
    def __init__(self, summaries: dict[str, KnowledgeSummary]) -> None:
        self.summaries = summaries

    def get_knowledge_summary(self, *, book_id: str) -> KnowledgeSummary:
        return self.summaries.get(book_id, KnowledgeSummary(book_id=book_id))


def book(book_id: str, owner_id: str = "owner-1") -> BookState:
    return BookState(id=book_id, owner_id=owner_id, title=book_id, theme="Theme", author_idea="Idea")


def test_summaries_cover_only_the_owner_projects_in_order() -> None:
    books = [book("b1"), book("b2"), book("b3", owner_id="other-owner")]
    summaries = {
        "b1": KnowledgeSummary(book_id="b1", source_documents=2, assertions=5, proposed_assertions=3, canonical_facts=1),
        "b2": KnowledgeSummary(book_id="b2", source_documents=1, assertions=4, proposed_assertions=0, canonical_facts=2),
    }
    use_case = GetKnowledgeSummaries(book_repository=FakeBookRepository(books), knowledge_repository=FakeKnowledgeRepository(summaries))

    result = use_case.execute(owner_id="owner-1")

    assert [summary.book_id for summary in result] == ["b1", "b2"]
    assert result[0].proposed_assertions == 3
    assert result[1].canonical_facts == 2


def test_summary_defaults_to_zero_counts_for_projects_without_knowledge() -> None:
    use_case = GetKnowledgeSummaries(book_repository=FakeBookRepository([book("b1")]), knowledge_repository=FakeKnowledgeRepository({}))

    result = use_case.execute(owner_id="owner-1")

    assert result == [KnowledgeSummary(book_id="b1")]
    assert result[0].assertions == 0


def test_knowledge_summary_rejects_negative_counts() -> None:
    with pytest.raises(ValueError):
        KnowledgeSummary(book_id="b1", assertions=-1)


@pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL integration tests")
def test_postgres_knowledge_summary_counts_sources_assertions_and_active_facts() -> None:
    repository = PostgresBookRepository(DATABASE_URL)  # type: ignore[arg-type]
    book_id = "pg-summary-book"

    def cleanup() -> None:
        connection = repository._connection
        connection.execute("DELETE FROM canonical_facts WHERE book_id = %s", (book_id,))
        connection.execute("DELETE FROM assertions WHERE source_document_id IN (SELECT id FROM source_documents WHERE book_id = %s)", (book_id,))
        connection.execute("DELETE FROM evidence WHERE source_document_id IN (SELECT id FROM source_documents WHERE book_id = %s)", (book_id,))
        connection.execute("DELETE FROM document_chunks WHERE source_document_id IN (SELECT id FROM source_documents WHERE book_id = %s)", (book_id,))
        connection.execute("DELETE FROM source_documents WHERE book_id = %s", (book_id,))
        connection.commit()

    try:
        cleanup()
        for index in range(2):
            repository.save_source(SourceDocument(
                id=f"pg-summary-source-{index}", book_id=book_id, name=f"source-{index}", source_type="markdown",
                content=f"Content {index}", content_hash=str(index + 1) * 64, metadata={}, version=1,
            ))
        for index, status in enumerate((AssertionStatus.PROPOSED, AssertionStatus.PROPOSED, AssertionStatus.ACCEPTED)):
            repository.save_assertion(Assertion(
                id=f"pg-summary-assertion-{index}", source_document_id="pg-summary-source-0", chunk_id=f"pg-summary-chunk-{index}",
                statement=f"Statement {index}", subject="study-1", predicate="has_outcome", object=f"object-{index}",
                confidence=0.9, status=status, evidence_id=f"pg-summary-evidence-{index}",
            ))
        for index, active in enumerate((True, False)):
            repository.save_canonical_fact(CanonicalFact(
                id=f"pg-summary-fact-{index}", book_id=book_id, assertion_id=f"pg-summary-assertion-{index}",
                statement=f"Fact {index}", subject="study-1", predicate="has_population", object=f"object-{index}",
                decision_id=f"pg-summary-decision-{index}", version=index + 1, active=active,
            ))

        summary = repository.get_knowledge_summary(book_id=book_id)

        assert summary.source_documents == 2
        assert summary.assertions == 3
        assert summary.proposed_assertions == 2
        assert summary.canonical_facts == 1
    finally:
        cleanup()
        repository.close()
