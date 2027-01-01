from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import ExitStack
from typing import Any

import psycopg
import pytest

from book_loop.infrastructure.database.postgres import close_owned_pools


@pytest.fixture(autouse=True)
def close_postgres_connections(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    connect = psycopg.connect
    with ExitStack() as connections:
        def tracked_connect(*args: Any, **kwargs: Any) -> Any:
            connection = connect(*args, **kwargs)
            connections.callback(connection.close)
            return connection

        monkeypatch.setattr(psycopg, "connect", tracked_connect)
        yield


@pytest.fixture(autouse=True)
def close_postgres_pools() -> Iterator[None]:
    """Close pools created from DATABASE_URL so test connections cannot leak."""
    yield
    close_owned_pools()


@pytest.fixture(autouse=True)
def isolate_postgres_database() -> None:
    """Reset the shared PostgreSQL test database before every test.

    Tests intentionally share one PostgreSQL instance, so deterministic IDs and
    emails must not leak from one test to another. CASCADE also handles foreign
    keys if they are introduced by future migrations.
    """
    database_url = os.environ.get("DATABASE_URL")
    if not database_url or not database_url.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
        return

    normalized_url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(normalized_url, autocommit=True) as connection:
        tables = connection.execute(
            """
            SELECT tablename
            FROM pg_catalog.pg_tables
            WHERE schemaname = 'public'
              AND tablename <> 'spatial_ref_sys'
            ORDER BY tablename
            """
        ).fetchall()
        if tables:
            quoted_tables = ", ".join(f'"{row[0].replace(chr(34), chr(34) * 2)}"' for row in tables)
            connection.execute(f"TRUNCATE TABLE {quoted_tables} RESTART IDENTITY CASCADE")
