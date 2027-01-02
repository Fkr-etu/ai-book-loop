from __future__ import annotations

import pytest

from book_loop.application.adapters.domain import create_default_domain_adapter_registry
from book_loop.application.use_cases.create_book import CreateBook
from book_loop.application.use_cases.update_book import UpdateBook
from book_loop.domain.models import BookState


class FakeBookRepository:
    def __init__(self) -> None:
        self.books: dict[str, BookState] = {}

    def save(self, book: BookState) -> None:
        self.books[book.id] = book

    def get(self, book_id: str) -> BookState:
        return self.books[book_id]


def test_book_state_defaults_to_book_domain() -> None:
    book = BookState(id="b1", title="T", theme="Fantasy", author_idea="Idea")
    assert book.domain == "book"


def test_book_state_accepts_explicit_domain() -> None:
    book = BookState(id="b1", title="T", theme="Fantasy", author_idea="Idea", domain="academic-thesis")
    assert book.domain == "academic-thesis"


def test_create_book_persists_domain() -> None:
    repository = FakeBookRepository()
    use_case = CreateBook(repository, domain_adapters=create_default_domain_adapter_registry())

    book = use_case.execute(
        owner_id="owner-1",
        title="My Thesis",
        theme="Research",
        author_idea="Study",
        domain="academic-thesis",
    )

    assert book.domain == "academic-thesis"
    assert repository.get(book.id).domain == "academic-thesis"


def test_create_book_normalizes_domain_key() -> None:
    repository = FakeBookRepository()
    use_case = CreateBook(repository, domain_adapters=create_default_domain_adapter_registry())

    book = use_case.execute(
        owner_id="owner-1",
        title="My Docs",
        theme="Docs",
        author_idea="Document",
        domain="  Technical-Documentation ",
    )

    assert book.domain == "technical-documentation"


def test_create_book_rejects_unknown_domain() -> None:
    repository = FakeBookRepository()
    use_case = CreateBook(repository, domain_adapters=create_default_domain_adapter_registry())

    with pytest.raises(KeyError, match="Unknown domain adapter"):
        use_case.execute(
            owner_id="owner-1",
            title="My Book",
            theme="Fantasy",
            author_idea="Idea",
            domain="unknown-domain",
        )


def test_create_book_defaults_to_book_domain() -> None:
    repository = FakeBookRepository()
    use_case = CreateBook(repository, domain_adapters=create_default_domain_adapter_registry())

    book = use_case.execute(
        owner_id="owner-1",
        title="My Book",
        theme="Fantasy",
        author_idea="Idea",
    )

    assert book.domain == "book"


def test_create_book_without_registry_skips_validation() -> None:
    repository = FakeBookRepository()
    use_case = CreateBook(repository)

    book = use_case.execute(
        owner_id="owner-1",
        title="Custom",
        theme="Any",
        author_idea="Idea",
        domain="custom-domain",
    )

    assert book.domain == "custom-domain"


def test_update_book_rejects_domain_change() -> None:
    repository = FakeBookRepository()
    book = BookState(id="b1", owner_id="owner-1", title="T", theme="X", author_idea="Y", domain="book")
    repository.save(book)
    use_case = UpdateBook(repository)

    with pytest.raises(ValueError, match="immutable"):
        use_case.execute("b1", {"domain": "academic-thesis"})


def test_update_book_preserves_domain_on_other_updates() -> None:
    repository = FakeBookRepository()
    book = BookState(id="b1", owner_id="owner-1", title="T", theme="X", author_idea="Y", domain="academic-thesis")
    repository.save(book)
    use_case = UpdateBook(repository)

    updated = use_case.execute("b1", {"title": "New Title"})

    assert updated.title == "New Title"
    assert updated.domain == "academic-thesis"
