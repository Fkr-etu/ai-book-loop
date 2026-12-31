from concurrent.futures import ThreadPoolExecutor
from threading import Event

from book_loop.agents.reviewer import ReviewerAgent
from book_loop.agents.summarizer import SummarizerAgent
from book_loop.agents.writer import WriterAgent
from book_loop.application.services.context import ContextBuilder
from book_loop.application.services.linter import ChapterLinter
from book_loop.domain.models import BookState, Chapter, Outline, SceneReview
from book_loop.domain.workflow import WorkflowStep
from book_loop.infrastructure.database.workflow_store import InMemoryWorkflowRunStore
from book_loop.workflow.chapter_graph import ChapterWorkflow


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def generate(self, *, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        prompt = system_prompt.casefold()
        if "review" in prompt:
            return '{"score": 8, "approved": true, "issues": [], "suggestions": []}'
        if "summarize" in prompt:
            return "Canonical chapter summary."
        return "A complete chapter draft."

    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema, thinking_level="medium", max_output_tokens=None):
        self.calls += 1
        return schema.model_validate({"score": 8, "approved": True, "issues": [], "suggestions": []})


class InMemoryRepository:
    def __init__(self, book):
        self.books = {book.id: book}
        self.versions = []
        self.reviews = []

    def save(self, book):
        self.books[book.id] = book

    def get(self, book_id):
        return self.books[book_id]

    def save_chapter_version(self, book_id, chapter_number, version, draft):
        if any(v[:3] == (book_id, chapter_number, version) for v in self.versions):
            raise ValueError("duplicate chapter version")
        self.versions.append((book_id, chapter_number, version, draft))

    def get_chapter_version(self, book_id, chapter_number, version):
        for stored_book_id, stored_chapter_number, stored_version, draft in reversed(self.versions):
            if (stored_book_id, stored_chapter_number, stored_version) == (book_id, chapter_number, version):
                return draft
        raise KeyError((book_id, chapter_number, version))

    def save_review(self, book_id, chapter_number, version, review):
        self.reviews.append((book_id, chapter_number, version, review))


def make_book():
    return BookState(
        id="recovery-book",
        title="Book",
        theme="Fantasy",
        author_idea="Idea",
        outline=Outline(chapters=[{"number": 1, "title": "Beginning", "objective": "Start"}]),
        outline_approved=True,
        chapters=[Chapter(id="c1", number=1, title="Beginning", objective="Start")],
    )


def make_workflow(book, repository, store):
    llm = FakeLLM()
    workflow = ChapterWorkflow(
        repository=repository,
        writer=WriterAgent(llm),
        reviewer=ReviewerAgent(llm),
        summarizer=SummarizerAgent(llm),
        context_builder=ContextBuilder(),
        linter=ChapterLinter(),
        workflow_store=store,
    )
    return workflow, llm


def test_same_idempotency_key_does_not_generate_twice():
    book = make_book()
    repository = InMemoryRepository(book)
    store = InMemoryWorkflowRunStore()
    workflow, llm = make_workflow(book, repository, store)

    first = workflow.run(book=book, chapter_number=1, idempotency_key="request-1")
    calls_after_first = llm.calls
    second = workflow.run(book=book, chapter_number=1, idempotency_key="request-1")

    assert first.summary == second.summary == "Canonical chapter summary."
    assert second.attempt == 1
    assert len(repository.versions) == 1
    assert len(repository.reviews) == 1
    assert llm.calls == calls_after_first


def test_checkpoint_can_be_resumed_by_a_new_workflow_instance():
    book = make_book()
    repository = InMemoryRepository(book)
    store = InMemoryWorkflowRunStore()
    workflow, _ = make_workflow(book, repository, store)

    # Simulate a process stopping after the durable chapter artifact was written.
    run = store.get_or_create(book_id=book.id, chapter_number=1, idempotency_key="request-2")
    run.attempt = 1
    store.save(run)
    repository.save_chapter_version(book.id, 1, 1, "Persisted draft before restart")

    restarted, llm = make_workflow(book, repository, store)
    result = restarted.run(book=book, chapter_number=1, idempotency_key="request-2")

    assert result.draft == "Persisted draft before restart"
    assert result.summary == "Canonical chapter summary."
    assert len(repository.versions) == 1
    assert llm.calls == 2  # reviewer + summarizer; the writer was not called after restart


def test_checkpoint_reuses_a_persisted_corrected_version() -> None:
    book = make_book()
    repository = InMemoryRepository(book)
    store = InMemoryWorkflowRunStore()
    run = store.get_or_create(book_id=book.id, chapter_number=1, idempotency_key="request-3")
    run.attempt = 1
    run.pending_attempt = 2
    run.draft = "Initial draft"
    run.step = WorkflowStep.CORRECT
    run.review = SceneReview(score=4, approved=False, issues=["Weak opening"], suggestions=[])
    run.decision = "retry"
    store.save(run)
    repository.save_chapter_version(book.id, 1, 1, "Initial draft")
    repository.save_chapter_version(book.id, 1, 2, "Persisted corrected draft")

    restarted, llm = make_workflow(book, repository, store)
    result = restarted.run(book=book, chapter_number=1, idempotency_key="request-3")

    assert result.draft == "Persisted corrected draft"
    assert result.attempt == 2
    assert result.summary == "Canonical chapter summary."
    assert len(repository.versions) == 2
    assert llm.calls == 2


def test_checkpoint_does_not_skip_a_reserved_correction_version() -> None:
    book = make_book()
    repository = InMemoryRepository(book)
    store = InMemoryWorkflowRunStore()
    run = store.get_or_create(book_id=book.id, chapter_number=1, idempotency_key="request-4")
    run.attempt = 1
    run.pending_attempt = 2
    run.draft = "Initial draft"
    run.step = WorkflowStep.CORRECT
    run.review = SceneReview(score=4, approved=False, issues=["Weak opening"], suggestions=[])
    run.decision = "retry"
    store.save(run)
    repository.save_chapter_version(book.id, 1, 1, "Initial draft")

    restarted, llm = make_workflow(book, repository, store)
    result = restarted.run(book=book, chapter_number=1, idempotency_key="request-4")

    assert result.attempt == 2
    assert [item[2] for item in repository.versions] == [1, 2]
    assert llm.calls == 3


def test_in_memory_lock_serializes_the_same_run_across_callers() -> None:
    store = InMemoryWorkflowRunStore()
    first_entered = Event()
    release_first = Event()
    second_acquired = Event()

    def first_caller() -> None:
        with store.lock(book_id="book", chapter_number=1, idempotency_key="shared"):
            first_entered.set()
            assert release_first.wait(timeout=2)

    def second_caller() -> None:
        assert first_entered.wait(timeout=2)
        with store.lock(book_id="book", chapter_number=1, idempotency_key="shared"):
            second_acquired.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(first_caller)
        assert first_entered.wait(timeout=2)
        second = pool.submit(second_caller)
        try:
            assert not second_acquired.wait(timeout=0.05)
        finally:
            release_first.set()
        assert second_acquired.wait(timeout=2)
        first.result(timeout=2)
        second.result(timeout=2)
