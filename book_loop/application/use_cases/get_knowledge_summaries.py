from __future__ import annotations

from book_loop.domain.models import KnowledgeSummary
from book_loop.domain.protocols import BookRepository, KnowledgeRepository


class GetKnowledgeSummaries:
    """Aggregate knowledge counters for every project owned by a user."""

    def __init__(self, *, book_repository: BookRepository, knowledge_repository: KnowledgeRepository) -> None:
        self._books = book_repository
        self._knowledge = knowledge_repository

    def execute(self, *, owner_id: str) -> list[KnowledgeSummary]:
        books = self._books.list_books_for_owner(owner_id)
        return [self._knowledge.get_knowledge_summary(book_id=book.id) for book in books]
