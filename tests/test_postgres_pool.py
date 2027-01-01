from __future__ import annotations

import json
import logging
import os
import threading

import pytest
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import PoolTimeout

from book_loop.domain.models import BookState
from book_loop.infrastructure.database.postgres import (
    PostgresBookRepository,
    PostgresWorkflowRunStore,
    _PostgresConnectionAdapter,
    _normalize_postgres_url,
    _reset_pooled_connection,
    create_pool,
)


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL integration tests")


def _book(book_id: str) -> BookState:
    return BookState(id=book_id, title=book_id, theme="Test", author_idea="Pool test")


def test_concurrent_transactions_are_isolated_between_threads() -> None:
    """ADR-0011: no shared connection or mutable transaction depth across threads."""
    repository = PostgresBookRepository(DATABASE_URL)  # type: ignore[arg-type]
    try:
        inside_a = threading.Event()
        inside_b = threading.Event()
        errors: list[Exception] = []

        def rollback_branch() -> None:
            try:
                with repository.transaction():
                    repository.save(_book("pool-tx-a"))
                    inside_a.set()
                    assert inside_b.wait(timeout=10)
                    raise RuntimeError("rollback branch")
            except RuntimeError:
                pass
            except Exception as exc:  # pragma: no cover - failure diagnostics
                errors.append(exc)

        def commit_branch() -> None:
            try:
                assert inside_a.wait(timeout=10)
                with repository.transaction():
                    repository.save(_book("pool-tx-b"))
                    inside_b.set()
            except Exception as exc:  # pragma: no cover - failure diagnostics
                errors.append(exc)

        thread_a = threading.Thread(target=rollback_branch)
        thread_b = threading.Thread(target=commit_branch)
        thread_a.start()
        thread_b.start()
        thread_a.join(timeout=30)
        thread_b.join(timeout=30)

        assert not errors
        assert not thread_a.is_alive() and not thread_b.is_alive()
        with pytest.raises(KeyError):
            repository.get("pool-tx-a")
        assert repository.get("pool-tx-b").id == "pool-tx-b"
    finally:
        repository._connection.execute("DELETE FROM books WHERE id IN ('pool-tx-a', 'pool-tx-b')")
        repository._connection.close()


def test_nested_transaction_uses_savepoints() -> None:
    """ADR-0011: nested units of work roll back independently on one connection."""
    repository = PostgresBookRepository(DATABASE_URL)  # type: ignore[arg-type]
    try:
        with repository.transaction():
            repository.save(_book("pool-nested-outer"))
            with pytest.raises(RuntimeError, match="inner"):
                with repository.transaction():
                    repository.save(_book("pool-nested-inner"))
                    raise RuntimeError("inner")

        assert repository.get("pool-nested-outer").id == "pool-nested-outer"
        with pytest.raises(KeyError):
            repository.get("pool-nested-inner")
    finally:
        repository._connection.execute("DELETE FROM books WHERE id IN ('pool-nested-outer', 'pool-nested-inner')")
        repository._connection.close()


def test_workflow_lock_is_released_when_the_block_raises() -> None:
    """ADR-0011: a failed locked block cannot leak its session advisory lock."""
    store = PostgresWorkflowRunStore(DATABASE_URL)  # type: ignore[arg-type]
    key = "chapter-workflow:pool-lock-book:1:pool-lock-request"
    try:
        with pytest.raises(RuntimeError, match="boom"):
            with store.lock(book_id="pool-lock-book", chapter_number=1, idempotency_key="pool-lock-request"):
                raise RuntimeError("boom")

        with store._connection.pool.connection() as connection:
            row = connection.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS acquired", (key,)
            ).fetchone()
            assert row["acquired"] is True
            connection.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (key,))
            connection.commit()
    finally:
        store._connection.close()


def test_pool_reset_releases_leaked_session_locks() -> None:
    """ADR-0011: the checkin reset hook rolls back and unlocks leaked state.

    The pool runs the hook on its worker thread, so the hook is exercised
    directly here; a fresh independent session must be able to take the lock.
    """
    adapter = _PostgresConnectionAdapter(DATABASE_URL)  # type: ignore[arg-type]
    key = "pool-reset-leaked-lock"
    try:
        with adapter.pool.connection() as connection:
            connection.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (key,)).fetchone()
            connection.commit()
            _reset_pooled_connection(connection)

        with psycopg.connect(_normalize_postgres_url(DATABASE_URL), row_factory=dict_row, autocommit=True) as other:  # type: ignore[arg-type]
            row = other.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS acquired", (key,)
            ).fetchone()
            assert row["acquired"] is True
            other.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (key,))
    finally:
        adapter.close()


def test_pool_bounds_concurrent_connections() -> None:
    """ADR-0011: the pool never exceeds max_size and fails fast on exhaustion."""
    adapter = _PostgresConnectionAdapter(DATABASE_URL, min_size=1, max_size=2, timeout=0.5)  # type: ignore[arg-type]
    try:
        with adapter.pool.connection():
            with adapter.pool.connection():
                with pytest.raises(PoolTimeout):
                    with adapter.pool.connection():
                        pass
    finally:
        adapter.close()


def test_pool_timeout_metrics_are_counted_and_exported(caplog) -> None:
    pool = create_pool(
        DATABASE_URL,
        min_size=1,
        max_size=1,
        timeout=0.05,
        metrics_interval_seconds=3600,
    )
    try:
        with pool.connection():
            with caplog.at_level(logging.INFO, logger="book_loop.database.pool"):
                with pytest.raises(PoolTimeout):
                    with pool.connection():
                        pass

        snapshot = pool.metrics.snapshot()
        assert snapshot["timeouts_total"] == 1
        assert snapshot["requests_total"] >= 2
        assert snapshot["queued_requests_total"] >= 1
        assert snapshot["wait_time_ms_total"] >= 0
        events = [
            json.loads(record.msg)
            for record in caplog.records
            if record.name == "book_loop.database.pool" and record.msg.startswith("{")
        ]
        assert any(
            event["event"] == "postgres_pool_timeout" and event["timeouts_total"] == 1
            for event in events
        )
    finally:
        pool.close()
