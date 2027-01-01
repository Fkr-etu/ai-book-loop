from __future__ import annotations

import json
import logging
import threading
import time
import uuid
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from book_loop.domain.models import AssertionStatus, BookState, CanonicalFact, Conflict, DocumentChunk, Evidence, ReviewDecision, SceneReview, SourceDocument, SubscriptionPlan, User
from book_loop.domain.workflow import ChapterWorkflowRun
from book_loop.infrastructure.database.repository import BookRepositoryMixin
from book_loop.infrastructure.structured_logging import log_event


def _normalize_postgres_url(database_url: str) -> str:
    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return database_url


def _reset_pooled_connection(connection: psycopg.Connection) -> None:
    """Best-effort cleanup of a connection returned to the pool.

    The pool runs this hook on its worker thread at checkin: it rolls back any
    open transaction and releases session-level advisory locks so state leaked
    by a failed block cannot leak to a later borrower. The synchronous guarantee
    for workflow locks comes from PostgresWorkflowRunStore.lock() unlocking in
    its finally block on the same connection.
    """
    try:
        connection.rollback()
        connection.execute("SELECT pg_advisory_unlock_all()").fetchone()
        connection.commit()
    except Exception:
        connection.rollback()


class PoolMetrics:
    """Read and export the gauges and counters exposed by a connection pool."""

    def __init__(self, pool: ConnectionPool, *, interval_seconds: float = 60.0) -> None:
        self._pool = pool
        self._interval_seconds = max(0.0, interval_seconds)
        self._last_export_at: float | None = None
        self._timeouts_total = 0
        self._lock = threading.Lock()
        self._logger = logging.getLogger("book_loop.database.pool")

    def snapshot(self) -> dict[str, int]:
        stats = self._pool.get_stats()
        pool_size = stats.get("pool_size", 0)
        idle_connections = stats.get("pool_available", 0)
        with self._lock:
            timeouts_total = self._timeouts_total
        return {
            "pool_min_size": stats.get("pool_min", 0),
            "pool_max_size": stats.get("pool_max", 0),
            "pool_size": pool_size,
            "active_connections": max(0, pool_size - idle_connections),
            "idle_connections": idle_connections,
            "waiting_requests": stats.get("requests_waiting", 0),
            "requests_total": stats.get("requests_num", 0),
            "queued_requests_total": stats.get("requests_queued", 0),
            "wait_time_ms_total": stats.get("requests_wait_ms", 0),
            "request_errors_total": stats.get("requests_errors", 0),
            "timeouts_total": timeouts_total,
        }

    def export(self, *, force: bool = False, event: str = "postgres_pool_metrics") -> dict[str, int]:
        """Emit a snapshot when the configured export interval has elapsed."""
        now = time.monotonic()
        with self._lock:
            should_export = (
                force
                or self._last_export_at is None
                or now - self._last_export_at >= self._interval_seconds
            )
            if should_export:
                self._last_export_at = now
        snapshot = self.snapshot()
        if should_export:
            log_event(self._logger, logging.INFO, event, **snapshot)
        return snapshot

    def record_timeout(self) -> None:
        """Count and immediately export an acquisition timeout."""
        with self._lock:
            self._timeouts_total += 1
        self.export(force=True, event="postgres_pool_timeout")


class MonitoredConnectionPool(ConnectionPool):
    """Connection pool exporting metrics at acquisition and return boundaries."""

    def __init__(self, *args: Any, metrics_interval_seconds: float = 60.0, **kwargs: Any) -> None:
        self.metrics = PoolMetrics(self, interval_seconds=metrics_interval_seconds)
        super().__init__(*args, **kwargs)

    def getconn(self, timeout: float | None = None) -> psycopg.Connection:
        try:
            connection = super().getconn(timeout)
        except PoolTimeout:
            self.metrics.record_timeout()
            raise
        self.metrics.export()
        return connection

    def putconn(self, conn: psycopg.Connection) -> None:
        try:
            super().putconn(conn)
        finally:
            self.metrics.export()


_OWNED_POOLS: weakref.WeakSet[ConnectionPool] = weakref.WeakSet()
_OWNED_POOLS_LOCK = threading.Lock()


def create_pool(
    database_url: str,
    *,
    min_size: int = 1,
    max_size: int = 10,
    timeout: float = 30.0,
    metrics_interval_seconds: float = 60.0,
) -> MonitoredConnectionPool:
    """Create a bounded pool with clean-session reset and metrics export."""
    pool = MonitoredConnectionPool(
        _normalize_postgres_url(database_url),
        min_size=min_size,
        max_size=max_size,
        timeout=timeout,
        metrics_interval_seconds=metrics_interval_seconds,
        kwargs={"row_factory": dict_row},
        reset=_reset_pooled_connection,
    )
    with _OWNED_POOLS_LOCK:
        _OWNED_POOLS.add(pool)
    return pool


def close_owned_pools() -> None:
    """Close every live pool created from a URL (used by the test teardown)."""
    with _OWNED_POOLS_LOCK:
        pools = list(_OWNED_POOLS)
    for pool in pools:
        pool.close()


class _EagerResult:
    """Materialized statement result.

    Outside a pinned unit of work the borrowed connection returns to the pool
    as soon as the statement completes, so rows are fetched eagerly; the
    wrapper keeps the fetchone / fetchall / rowcount contract used by callers.
    """

    def __init__(self, rows: list[dict[str, Any]], rowcount: int) -> None:
        self._rows = rows
        self._rowcount = rowcount
        self._position = 0

    def fetchone(self) -> dict[str, Any] | None:
        if self._position >= len(self._rows):
            return None
        row = self._rows[self._position]
        self._position += 1
        return row

    def fetchall(self) -> list[dict[str, Any]]:
        remaining = self._rows[self._position:]
        self._position = len(self._rows)
        return remaining

    def __iter__(self) -> Iterator[dict[str, Any]]:
        return iter(self.fetchall())

    @property
    def rowcount(self) -> int:
        return self._rowcount


class _PostgresConnectionAdapter:
    """Pool-backed unit-of-work adapter (ADR-0011).

    Borrows connections from a bounded pool instead of holding one long-lived
    connection shared by concurrent callers. Outside an explicit unit of work
    each statement borrows a connection for the statement only (the pool
    commits on clean exit, preserving the legacy autocommit semantics).
    transaction() pins one connection for the whole block with connection-local
    commit/rollback; nested blocks map to native psycopg savepoints. The pinned
    connection lives in a ContextVar so concurrent threads and tasks never
    share transaction state.
    """

    def __init__(self, database_url: str | ConnectionPool, *, min_size: int = 1, max_size: int = 10, timeout: float = 30.0) -> None:
        if isinstance(database_url, ConnectionPool):
            self._pool = database_url
            self._owns_pool = False
        else:
            if not database_url.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
                raise ValueError("PostgreSQL DATABASE_URL required")
            self._pool = create_pool(database_url, min_size=min_size, max_size=max_size, timeout=timeout)
            self._owns_pool = True
        self._pinned: ContextVar[psycopg.Connection | None] = ContextVar("pinned_connection", default=None)

    @property
    def pool(self) -> ConnectionPool:
        return self._pool

    def _execute_on(self, connection: psycopg.Connection, sql: str, params: tuple[Any, ...]):
        sql = sql.replace("?", "%s")
        if "INSERT INTO workflow_runs" in sql and "ON CONFLICT" not in sql:
            sql += " ON CONFLICT DO NOTHING"
        if params:
            return connection.execute(sql, params)
        return connection.execute(sql)

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _EagerResult:
        connection = self._pinned.get()
        if connection is not None:
            cursor = self._execute_on(connection, sql, params)
        else:
            with self._pool.connection() as borrowed:
                cursor = self._execute_on(borrowed, sql, params)
        rows = cursor.fetchall() if cursor.description is not None else []
        rowcount = cursor.rowcount if cursor.rowcount >= 0 else len(rows)
        return _EagerResult(rows, rowcount)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        pinned = self._pinned.get()
        if pinned is not None:
            # Nested unit of work: native savepoint on the same connection.
            with pinned.transaction():
                yield
            return
        with self._pool.connection() as connection:
            token = self._pinned.set(connection)
            try:
                with connection.transaction():
                    yield
            finally:
                self._pinned.reset(token)

    def commit(self) -> None:
        """Legacy no-op: each statement commits when its unit of work ends."""

    def rollback(self) -> None:
        """Legacy no-op: each statement rolls back when its unit of work ends."""

    def close(self) -> None:
        if self._owns_pool:
            self._pool.close()


class PostgresBookRepository(BookRepositoryMixin):
    def __init__(self, database_url: str | ConnectionPool, *, min_size: int = 1, max_size: int = 10, timeout: float = 30.0) -> None:
        if isinstance(database_url, str) and not database_url.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
            raise ValueError("PostgresBookRepository requires a PostgreSQL DATABASE_URL")
        self._connection = _PostgresConnectionAdapter(database_url, min_size=min_size, max_size=max_size, timeout=timeout)
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS books (id TEXT PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS chapter_versions (id BIGSERIAL PRIMARY KEY, book_id TEXT NOT NULL, chapter_number INTEGER NOT NULL, version INTEGER NOT NULL, draft TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(book_id, chapter_number, version));
            CREATE TABLE IF NOT EXISTS reviews (id BIGSERIAL PRIMARY KEY, book_id TEXT NOT NULL, chapter_number INTEGER NOT NULL, version INTEGER NOT NULL, score DOUBLE PRECISION NOT NULL, approved BOOLEAN NOT NULL, issues TEXT NOT NULL, suggestions TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', plan TEXT NOT NULL DEFAULT 'free', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS source_documents (id TEXT PRIMARY KEY, book_id TEXT NOT NULL, name TEXT NOT NULL, source_type TEXT NOT NULL, content TEXT NOT NULL, content_hash TEXT NOT NULL, metadata TEXT NOT NULL, version INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(book_id, content_hash));
            CREATE TABLE IF NOT EXISTS document_chunks (id TEXT PRIMARY KEY, source_document_id TEXT NOT NULL, content TEXT NOT NULL, sequence INTEGER NOT NULL, start_offset INTEGER NOT NULL, end_offset INTEGER NOT NULL, metadata TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS assertions (id TEXT PRIMARY KEY, source_document_id TEXT NOT NULL, chunk_id TEXT NOT NULL, statement TEXT NOT NULL, subject TEXT NOT NULL, predicate TEXT NOT NULL, object TEXT NOT NULL, confidence DOUBLE PRECISION NOT NULL, status TEXT NOT NULL, evidence_id TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS evidence (id TEXT PRIMARY KEY, assertion_id TEXT NOT NULL, source_document_id TEXT NOT NULL, chunk_id TEXT NOT NULL, start_offset INTEGER NOT NULL, end_offset INTEGER NOT NULL, excerpt TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS conflicts (id TEXT PRIMARY KEY, book_id TEXT NOT NULL, left_assertion_id TEXT NOT NULL, right_assertion_id TEXT NOT NULL, status TEXT NOT NULL, resolution_assertion_id TEXT);
            CREATE TABLE IF NOT EXISTS review_decisions (id TEXT PRIMARY KEY, assertion_id TEXT NOT NULL, decision TEXT NOT NULL, reviewer_id TEXT, rationale TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS canonical_facts (id TEXT PRIMARY KEY, book_id TEXT NOT NULL, assertion_id TEXT NOT NULL, statement TEXT NOT NULL, subject TEXT NOT NULL, predicate TEXT NOT NULL, object TEXT NOT NULL, decision_id TEXT NOT NULL, version INTEGER NOT NULL, active BOOLEAN NOT NULL, previous_fact_id TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(book_id, subject, predicate, version));
            CREATE TABLE IF NOT EXISTS workflow_usage (user_id TEXT NOT NULL, period_start DATE NOT NULL, idempotency_key TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(user_id, period_start, idempotency_key));
            CREATE TABLE IF NOT EXISTS book_usage_identities (book_id TEXT PRIMARY KEY, identity TEXT NOT NULL UNIQUE, user_id TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS workflow_usage_scoped (quota_subject TEXT NOT NULL, period_start DATE NOT NULL, idempotency_key TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(quota_subject, period_start, idempotency_key));
            CREATE TABLE IF NOT EXISTS characters (id TEXT PRIMARY KEY, book_id TEXT NOT NULL, name TEXT NOT NULL, aliases TEXT NOT NULL, summary TEXT NOT NULL, attributes TEXT NOT NULL, status TEXT NOT NULL, assertion_ids TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS character_relations (id TEXT PRIMARY KEY, book_id TEXT NOT NULL, source_character_id TEXT NOT NULL, target_character_id TEXT NOT NULL, relation_type TEXT NOT NULL, status TEXT NOT NULL, assertion_ids TEXT NOT NULL, FOREIGN KEY(source_character_id) REFERENCES characters(id) ON DELETE CASCADE, FOREIGN KEY(target_character_id) REFERENCES characters(id) ON DELETE CASCADE);
            CREATE INDEX IF NOT EXISTS idx_characters_book ON characters(book_id);
            CREATE INDEX IF NOT EXISTS idx_character_relations_book ON character_relations(book_id);
        """)
        self._connection.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS plan TEXT NOT NULL DEFAULT 'free'")
        self._connection.execute("ALTER TABLE canonical_facts ADD COLUMN IF NOT EXISTS previous_fact_id TEXT")
        self._connection.execute("ALTER TABLE book_usage_identities ADD COLUMN IF NOT EXISTS user_id TEXT")
        self._connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_active_canonical_fact ON canonical_facts(book_id, subject, predicate) WHERE active = TRUE")
        self._connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_conflict_assertion_pair ON conflicts(left_assertion_id, right_assertion_id)")
        self._connection.commit()
    def close(self) -> None:
        self._connection.close()
    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._connection.transaction(): yield
    def lock_assertion(self, assertion_id: str) -> None:
        self._connection.execute("SELECT id FROM assertions WHERE id = ? FOR UPDATE", (assertion_id,)).fetchone()
    def count_books_for_owner(self, owner_id: str) -> int:
        row = self._connection.execute("SELECT COUNT(*) AS count FROM books WHERE data::jsonb ->> 'owner_id' = ?", (owner_id,)).fetchone(); return int(row["count"])
    def save_new_book_with_capacity(self, book: BookState, max_active_projects: int) -> None:
        with self.transaction():
            self._connection.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (book.owner_id,))
            row = self._connection.execute("SELECT COUNT(*) AS count FROM books WHERE data::jsonb ->> 'owner_id' = ?", (book.owner_id,)).fetchone()
            if int(row["count"]) >= max_active_projects: raise PermissionError("Project capacity reached for the current plan")
            self._connection.execute("INSERT INTO books(id, data) VALUES(?, ?)", (book.id, json.dumps(book.model_dump(mode="json"))))
    def get_book_identity(self, *, book_id: str) -> str | None:
        row = self._connection.execute("SELECT identity FROM book_usage_identities WHERE book_id = ?", (book_id,)).fetchone(); return str(row["identity"]) if row is not None else None
    def register_book_identity(self, *, book_id: str, identity: str) -> None: raise RuntimeError("Book identity must be registered as part of free-tier consumption")
    def consume_free_workflow_capacity(self, *, user_id: str, book_id: str, book_identity: str, period_start: str, idempotency_key: str, monthly_limit: int) -> bool:
        with self.transaction():
            self._connection.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (f"free-book:{book_identity}",))
            existing = self._connection.execute("SELECT 1 FROM workflow_usage WHERE user_id = ? AND period_start = ? AND idempotency_key = ?", (user_id, period_start, idempotency_key)).fetchone()
            if existing is not None: return True
            usage = self._connection.execute("SELECT COUNT(*) AS count FROM workflow_usage WHERE user_id = ? AND period_start = ?", (user_id, period_start)).fetchone()
            if int(usage["count"]) >= monthly_limit: return False
            identity_row = self._connection.execute("SELECT user_id FROM book_usage_identities WHERE identity = ?", (book_identity,)).fetchone()
            if identity_row is not None and identity_row["user_id"] != user_id: return False
            if identity_row is None: self._connection.execute("INSERT INTO book_usage_identities(book_id, identity, user_id) VALUES(?, ?, ?)", (book_id, book_identity, user_id))
            self._connection.execute("INSERT INTO workflow_usage(user_id, period_start, idempotency_key) VALUES(?, ?, ?)", (user_id, period_start, idempotency_key)); return True
    def consume_workflow_capacity(self, *, quota_subject: str | None = None, user_id: str | None = None, period_start: str, idempotency_key: str, monthly_limit: int) -> bool:
        if user_id is not None and quota_subject is None:
            with self.transaction():
                self._connection.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (user_id,))
                inserted = self._connection.execute("INSERT INTO workflow_usage(user_id, period_start, idempotency_key) SELECT ?, ?, ? WHERE (SELECT COUNT(*) FROM workflow_usage WHERE user_id = ? AND period_start = ?) < ? ON CONFLICT(user_id, period_start, idempotency_key) DO NOTHING RETURNING idempotency_key", (user_id, period_start, idempotency_key, user_id, period_start, monthly_limit)).fetchone()
                if inserted is not None: return True
                existing = self._connection.execute("SELECT 1 FROM workflow_usage WHERE user_id = ? AND period_start = ? AND idempotency_key = ?", (user_id, period_start, idempotency_key)).fetchone(); return existing is not None
        subject = quota_subject
        if subject is None: raise ValueError("Either quota_subject or user_id is required")
        with self.transaction():
            self._connection.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (subject,))
            inserted = self._connection.execute("INSERT INTO workflow_usage_scoped(quota_subject, period_start, idempotency_key) SELECT ?, ?, ? WHERE (SELECT COUNT(*) FROM workflow_usage_scoped WHERE quota_subject = ? AND period_start = ?) < ? ON CONFLICT(quota_subject, period_start, idempotency_key) DO NOTHING RETURNING idempotency_key", (subject, period_start, idempotency_key, subject, period_start, monthly_limit)).fetchone()
            if inserted is not None: return True
            existing = self._connection.execute("SELECT 1 FROM workflow_usage_scoped WHERE quota_subject = ? AND period_start = ? AND idempotency_key = ?", (subject, period_start, idempotency_key)).fetchone(); return existing is not None
    def save_chapter_version(self, book_id: str, chapter_number: int, version: int, draft: str) -> None:
        if version == 1:
            existing = self._connection.execute("SELECT id FROM chapter_versions WHERE book_id = ? AND chapter_number = ? AND version = 1 AND draft = ''", (book_id, chapter_number)).fetchone()
            if existing is not None:
                self._connection.execute("UPDATE chapter_versions SET draft = ? WHERE id = ?", (draft, existing["id"])); self._connection.commit(); return
        self._connection.execute("INSERT INTO chapter_versions(book_id, chapter_number, version, draft) VALUES(?, ?, ?, ?)", (book_id, chapter_number, version, draft)); self._connection.commit()
    def get_chapter_version(self, book_id: str, chapter_number: int, version: int) -> str:
        row = self._connection.execute("SELECT draft FROM chapter_versions WHERE book_id = ? AND chapter_number = ? AND version = ?", (book_id, chapter_number, version)).fetchone()
        if row is None or (version == 1 and str(row["draft"]) == ""):
            raise KeyError(f"Unknown chapter version: {chapter_number} v{version}")
        return str(row["draft"])
    def save_evidence(self, evidence: Evidence) -> None:
        self._connection.execute("INSERT INTO evidence(id, assertion_id, source_document_id, chunk_id, start_offset, end_offset, excerpt) VALUES(?, ?, ?, ?, ?, ?, ?)", (evidence.id, evidence.assertion_id, evidence.source_document_id, evidence.chunk_id, evidence.start_offset, evidence.end_offset, evidence.excerpt)); self._connection.commit()


class PostgresWorkflowRunStore:
    def __init__(self, database_url: str | ConnectionPool, *, min_size: int = 1, max_size: int = 10, timeout: float = 30.0) -> None:
        self._connection = _PostgresConnectionAdapter(database_url, min_size=min_size, max_size=max_size, timeout=timeout)
        self._connection.execute("""CREATE TABLE IF NOT EXISTS workflow_runs (id TEXT PRIMARY KEY, book_id TEXT NOT NULL, chapter_number INTEGER NOT NULL, idempotency_key TEXT NOT NULL, status TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(book_id, chapter_number, idempotency_key))""")
        self._connection.commit()
    def get_or_create(self, *, book_id: str, chapter_number: int, idempotency_key: str) -> ChapterWorkflowRun:
        row = self._connection.execute("SELECT state FROM workflow_runs WHERE book_id = ? AND chapter_number = ? AND idempotency_key = ?", (book_id, chapter_number, idempotency_key)).fetchone()
        if row is not None: return ChapterWorkflowRun.model_validate(json.loads(row["state"]))
        run = ChapterWorkflowRun(id=str(uuid.uuid4()), book_id=book_id, chapter_number=chapter_number, idempotency_key=idempotency_key)
        self._connection.execute("INSERT INTO workflow_runs(id, book_id, chapter_number, idempotency_key, status, state) VALUES(?, ?, ?, ?, ?, ?)", (run.id, run.book_id, run.chapter_number, run.idempotency_key, run.status.value, json.dumps(run.model_dump(mode="json")))); self._connection.commit()
        row = self._connection.execute("SELECT state FROM workflow_runs WHERE book_id = ? AND chapter_number = ? AND idempotency_key = ?", (book_id, chapter_number, idempotency_key)).fetchone()
        if row is None: raise RuntimeError("Workflow run could not be created")
        return ChapterWorkflowRun.model_validate(json.loads(row["state"]))
    def get(self, run_id: str) -> ChapterWorkflowRun:
        row = self._connection.execute("SELECT state FROM workflow_runs WHERE id = ?", (run_id,)).fetchone()
        if row is None: raise KeyError(run_id)
        return ChapterWorkflowRun.model_validate(json.loads(row["state"]))
    def latest(self, *, book_id: str, chapter_number: int) -> ChapterWorkflowRun | None:
        row = self._connection.execute("SELECT state FROM workflow_runs WHERE book_id = ? AND chapter_number = ? ORDER BY updated_at DESC, created_at DESC LIMIT 1", (book_id, chapter_number)).fetchone(); return ChapterWorkflowRun.model_validate(json.loads(row["state"])) if row is not None else None
    def save(self, run: ChapterWorkflowRun) -> None:
        self._connection.execute("UPDATE workflow_runs SET status = ?, state = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (run.status.value, json.dumps(run.model_dump(mode="json")), run.id)); self._connection.commit()
    @contextmanager
    def lock(self, *, book_id: str, chapter_number: int, idempotency_key: str) -> Iterator[None]:
        key = f"chapter-workflow:{book_id}:{chapter_number}:{idempotency_key}"
        # The session-level advisory lock is held on one locally borrowed
        # connection for the whole block; saves inside the lock keep their
        # own per-statement borrows (legacy autocommit-equivalent semantics).
        with self._connection.pool.connection() as connection:
            connection.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (key,)).fetchone()
            connection.commit()
            try:
                yield
            finally:
                connection.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (key,)).fetchone()
                connection.commit()
    def close(self) -> None: self._connection.close()
