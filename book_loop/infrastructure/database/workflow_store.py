from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

from book_loop.domain.workflow import ChapterWorkflowRun


class InMemoryWorkflowRunStore:
    """Non-durable workflow store for isolated tests and lightweight callers."""

    def __init__(self) -> None:
        self.runs: dict[tuple[str, int, str], ChapterWorkflowRun] = {}
        self._locks: dict[tuple[str, int, str], Lock] = {}
        self._locks_guard = Lock()

    def _lock_for(self, key: tuple[str, int, str]) -> Lock:
        with self._locks_guard:
            return self._locks.setdefault(key, Lock())

    @contextmanager
    def lock(self, *, book_id: str, chapter_number: int, idempotency_key: str) -> Iterator[None]:
        with self._lock_for((book_id, chapter_number, idempotency_key)):
            yield

    def get_or_create(self, *, book_id: str, chapter_number: int, idempotency_key: str) -> ChapterWorkflowRun:
        key = (book_id, chapter_number, idempotency_key)
        run = self.runs.get(key)
        if run is None:
            run = ChapterWorkflowRun(id=str(uuid.uuid4()), book_id=book_id, chapter_number=chapter_number, idempotency_key=idempotency_key)
            self.runs[key] = run
        return run.model_copy(deep=True)

    def get(self, run_id: str) -> ChapterWorkflowRun:
        for run in self.runs.values():
            if run.id == run_id:
                return run.model_copy(deep=True)
        raise KeyError(run_id)

    def latest(self, *, book_id: str, chapter_number: int) -> ChapterWorkflowRun | None:
        candidates = [run for run in self.runs.values() if run.book_id == book_id and run.chapter_number == chapter_number]
        if not candidates:
            return None
        return max(candidates, key=lambda run: run.id)

    def save(self, run: ChapterWorkflowRun) -> None:
        self.runs[(run.book_id, run.chapter_number, run.idempotency_key)] = run.model_copy(deep=True)
