from types import SimpleNamespace

from book_loop.infrastructure.database.postgres import PostgresWorkflowRunStore, _normalize_postgres_url


def test_normalize_postgres_url_accepts_psycopg_scheme() -> None:
    assert _normalize_postgres_url("postgresql+psycopg://user:pass@host/db") == "postgresql://user:pass@host/db"


def test_normalize_postgres_url_keeps_libpq_urls() -> None:
    url = "postgresql://user:pass@host/db?sslmode=require"
    assert _normalize_postgres_url(url) == url


def test_workflow_lock_is_released_after_an_error() -> None:
    class Result:
        def fetchone(self):
            return None

    class Connection:
        def __init__(self):
            self.calls = []

        def execute(self, sql, params=()):
            self.calls.append((sql, params))
            return Result()

        def commit(self):
            pass

    class PoolConnection:
        def __init__(self, connection):
            self._connection = connection

        def __enter__(self):
            return self._connection

        def __exit__(self, *args):
            return False

    class Pool:
        def __init__(self, connection):
            self._connection = connection

        def connection(self):
            return PoolConnection(self._connection)

    store = object.__new__(PostgresWorkflowRunStore)
    connection = Connection()
    store._connection = SimpleNamespace(pool=Pool(connection))

    try:
        with store.lock(book_id="book", chapter_number=2, idempotency_key="request"):
            raise RuntimeError("stop")
    except RuntimeError as exc:
        assert str(exc) == "stop"
    else:
        raise AssertionError("Expected the workflow error to propagate")

    assert len(connection.calls) == 2
    assert "pg_advisory_lock" in connection.calls[0][0]
    assert "pg_advisory_unlock" in connection.calls[1][0]
    assert connection.calls[0][1] == connection.calls[1][1]
